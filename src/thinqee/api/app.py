# SPDX-License-Identifier: Apache-2.0
"""FastAPI app factory — the hardened public surface (Slice 04, consolidated in Q12; ADR-022 in Q23).

The instance is the admin interface (ADR-022): end users only meet the persona through the widget
embedded on the owner's own site (`/widget.js` + EMBEDDING.md), never through these pages.

    GET  /           the door. No token configured → setup page; token but not signed in → login
                     page; signed in → 303 /console. Never contains KB content or the token.
    GET  /console    the owner's dashboard (only exists when THINQEE_OWNER_TOKEN is set; 303 / when
                     not signed in) — the questions the notes could not answer, the KB inspector.
    GET  /studio     the design tool (face · theme · states), with a live preview of both skins.
                     Open without a token (a fork designs locally); 303 / when a token is set and
                     the request isn't signed in.

    POST /api/ask    normalize → rate-limit → cache → budget-guard → single-flight → pipeline
    GET  /api/config persona name, chips, mailto, privacy note (for the widget)
    GET  /healthz    KB manifest loaded?
    /api/owner/*     token-gated owner data (absent entirely without a token — see api/owner.py)

The model key lives only as a server env var; no response or log ever contains it.

NB: no ``from __future__ import annotations`` here — FastAPI must resolve the endpoint parameter
types (AskRequest, Request), which are imported inside ``create_app``; stringized annotations
would break body/param detection.
"""

import json as _json
import logging
import os
from datetime import date
from typing import Any, Callable

from thinqee import voice
from thinqee.config import ConfigError, Settings, env_number, get_settings

# The rate-limit and budget lines are spoken AS the persona, so the engine keeps only neutral
# service copy (thinqee/voice.py) and the persona voices them in its `voice.yaml`. Same reason there
# are no default chips here: a suggested question only makes sense for the persona answering it, so
# chips come from `chips.yaml`. In both cases an env var still overrides. A persona that sets
# neither still works — it just gets a plain free-text box and a machine's phrasing, which is honest.

# No client of this API sends more; the longest body it knows is the transcript of an owner's interview.
MAX_BODY_BYTES = 1_000_000

# Verdicts that are not an answer to the question but a state of the service. Every other one is a 200.
_STATUS_FOR_VERDICT = {"rate_limited": 429, "unavailable": 503}

_log = logging.getLogger("thinqee")


def _csv(name: str, default: list[str]) -> list[str]:
    raw = os.environ.get(name)
    return [x.strip() for x in raw.split(",") if x.strip()] if raw else default


def _languages(kb) -> list[str]:
    """Every language this deployment speaks: the built-ins, whatever the persona registered, and any
    language that only has chips. A new one needs no engine change."""
    from thinqee import lang

    with_chips = [code for code in kb.chips if code != "site"] if kb is not None else []
    return list(dict.fromkeys([*lang.codes(kb), *with_chips]))


def _chips(kb, lang: str) -> list[str]:
    """Chips for one language: env override wins, else the KB's own, else none."""
    from_kb = (kb.chips.get(lang) or []) if kb is not None else []
    return _csv(f"THINQEE_CHIPS_{lang.upper()}", [str(c) for c in from_kb])


def _default_ask_fn(settings: Settings, kb, override_dir: str) -> Callable[[str, str], object]:
    """The real pipeline: build the model once, answer via gatekeeper+answerer (or perspective)."""
    from thinqee.agents.pipeline import ask as run_pipeline
    from thinqee.backend import build_model

    model = build_model(settings)
    # AI_MODEL_FAST (ADR-016) runs only the gatekeeper on a cheaper model; for_fast() is `self` when
    # unset, so we skip a second build and fast_model stays the main model (unchanged behaviour).
    fast_settings = settings.for_fast()
    fast_model = model if fast_settings is settings else build_model(fast_settings)
    return lambda question, mode="qa", page=None: run_pipeline(
        question, kb, model, override_dir=override_dir, mode=mode, page=page, fast_model=fast_model,
    )


def _default_resolve_fn(settings: Settings, kb, override_dir: str):
    """The follow-up resolver (QD1): ``(question, history, mode) -> (resolved, rewritten)``.

    Two guarantees live here, not in the pipeline:
      * **Screen before condense.** The raw follow-up is run through the deterministic screen first; an
        obvious injection is refused downstream and NEVER reaches the condense LLM (same guarantee the
        gatekeeper's fast-path gives — flagged input meets no model).
      * **Authoritative ``rewritten``.** It is normalized string inequality, not the model's say-so — a
        model that mislabels its own output can't desync the transparency line QD1b renders.

    The fast model is built lazily on the first follow-up: a deployment that only ever gets first turns
    (and every existing test, which sends no history) builds nothing here."""
    import thinqee.agents.condense as condense_mod
    from thinqee.agents.gatekeeper import deterministic_screen
    from thinqee.api.cache import normalize_question

    _box: dict = {}

    def _model():
        if "m" not in _box:
            from thinqee.backend import build_model
            _box["m"] = build_model(settings.for_fast())  # AI_MODEL_FAST, else the main model
        return _box["m"]

    def resolve(question: str, history, mode: str = "qa", context: str | None = None) -> tuple[str, bool]:
        if not history and not context:
            return question, False  # QD2: no history AND no context → the pre-QD1 byte-identical path
        if deterministic_screen(question, kb) is not None:
            return question, False  # flagged now: refuse downstream, never feed it to the rewriter
        resolved = condense_mod.condense(question, history, _model(),
                                         context=context, override_dir=override_dir)
        return resolved, normalize_question(resolved) != normalize_question(question)

    return resolve


def create_app(settings: Settings | None = None, *, kb=None, ask_fn=None, resolve_fn=None):
    """Build the FastAPI app. Pass ``ask_fn`` (question→AskResult) to test without a model; pass
    ``resolve_fn`` ((question, history, mode, context)→(resolved, rewritten)) to test QD1/QD2 follow-up
    resolution without a model (the default builds the fast model lazily, only on a request that carries
    history or context)."""
    from fastapi import FastAPI, Request
    from fastapi.exceptions import RequestValidationError
    from fastapi.middleware.cors import CORSMiddleware
    from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
    from starlette.concurrency import run_in_threadpool
    from starlette.middleware.body_limit import RequestBodyLimitMiddleware

    from thinqee.agents.retry import time_limit
    from thinqee.api.cache import Cache, answer_keys
    from thinqee.api.caller import caller, trusted_proxies
    from thinqee.api.queue import QueueLog
    from thinqee.api.ratelimit import RateLimiter
    from thinqee.api.schemas import AskRequest, AskResponse, ConfigResponse, FeedbackRequest
    from thinqee.api.singleflight import SingleFlight
    from thinqee.kb.loader import load_kb
    from thinqee.lang import interface

    from thinqee.observability import setup_tracing

    settings = settings or get_settings()
    setup_tracing(service_name=f"thinqee-{settings.persona_name}")  # no-op unless configured
    if kb is None:
        kb = load_kb(settings.kb_path, persona_name=settings.persona_name,
                     prompt_version=settings.prompt_version)
    override_dir = settings.prompts_dir
    if ask_fn is None:
        ask_fn = _default_ask_fn(settings, kb, override_dir)
    if resolve_fn is None:
        resolve_fn = _default_resolve_fn(settings, kb, override_dir)

    cache = Cache(settings.data_dir / "cache.db")
    queue = QueueLog(settings.data_dir / "queue.db")
    limiter = RateLimiter(
        rate_per_min=env_number("THINQEE_RATE_PER_MIN", "10"),
        burst=env_number("THINQEE_RATE_BURST", "5"),
    )
    # The same per day, for questions that reach the model: an allowance that refills around the clock.
    per_day = env_number("THINQEE_RATE_PER_DAY", "100")
    day_limiter = RateLimiter(rate_per_min=per_day / 1440, burst=per_day)
    # Feedback (Q16) has its own tighter, separate bucket: a click is cheaper than a question, and it
    # must not eat the ask allowance. Dedupe on the answer key already caps the queue damage per answer.
    feedback_limiter = RateLimiter(rate_per_min=5, burst=5)
    singleflight = SingleFlight()
    trusted_proxies()  # read per request, but a typo has to stop the start: all visitors would count as one
    daily_budget = env_number("THINQEE_DAILY_BUDGET", "500")
    # Seconds a visitor's question may take in all, however many model calls it needs.
    answer_timeout = env_number("THINQEE_ANSWER_TIMEOUT", "25", float)
    # The 429/budget lines are resolved per-request so they can mirror the caller's `lang` (Q9.1).
    mailto = os.environ.get("THINQEE_CONTACT_EMAIL")
    # A browser sends its origin without the slash an address copied from it ends in.
    origins = [o.rstrip("/") for o in _csv("THINQEE_ALLOWED_ORIGINS", [])]

    # Optional remote MCP transport (ADR-009): mount the persona's MCP server on this service so it
    # inherits the cache, rate limit, budget guard, and tracing. Opt-in to keep the default lean.
    mcp_http: Any = None
    mcp_lifespan: "Callable[..., Any] | None" = None
    if os.environ.get("THINQEE_MCP") == "1":
        from contextlib import asynccontextmanager

        try:
            from mcp.server.transport_security import TransportSecuritySettings
        except ImportError:
            raise ConfigError("THINQEE_MCP=1 needs the MCP extra: pip install 'thinqee[mcp]'") from None

        from thinqee.mcp.server import build_mcp_server

        async def ask_over_mcp(question: str, mode: str, request: Request) -> AskResponse:
            return await answer(AskRequest(question=question, mode=mode), caller(request))

        mcp_server = build_mcp_server(ask_over_mcp, persona_name=settings.persona_name)
        # Stateless: both tools are single questions, so there is no session worth keeping in memory
        # for an anonymous caller. The Origin check is what the MCP spec asks for (a web page must not
        # drive this endpoint through a visitor's browser); the Host check is off because the server
        # cannot know the public name a reverse proxy gives it.
        mcp_http = mcp_server.streamable_http_app(
            stateless_http=True,
            transport_security=TransportSecuritySettings(validate_host=False, allowed_origins=origins),
        )

        @asynccontextmanager
        async def _mcp_lifespan(_app):  # noqa: ANN001 — FastAPI lifespan signature
            async with mcp_server.session_manager.run():
                yield

        mcp_lifespan = _mcp_lifespan  # distinct def name so it doesn't redeclare the annotated var

    # Swagger is off by default: nothing consumes it, and an OpenAPI schema that lists the owner routes
    # would advertise a surface that is meant to be invisible without a token. THINQEE_DEV=1 brings it
    # back for development.
    _dev = os.environ.get("THINQEE_DEV") == "1"
    app = FastAPI(title="thinqee", lifespan=mcp_lifespan,
                  docs_url="/api/docs" if _dev else None,
                  openapi_url="/api/openapi.json" if _dev else None)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type"],
    )
    app.add_middleware(RequestBodyLimitMiddleware, max_body_size=MAX_BODY_BYTES)
    app.state.kb = kb
    app.state.ask_fn = ask_fn  # tests may swap this
    app.state.cache = cache
    app.state.queue = queue

    base_url = os.environ.get("THINQEE_BASE_URL", "")  # instance config: turns site page_path → href

    key = answer_keys(settings, kb)

    def _lookup(question: str, mode: str, page: str | None,
                context: str | None = None) -> dict | None:
        """Two-stage read: the page-specific key, then the page-less key. A hit on the page-less key is,
        by the store rule below, a non-`site` answer — page-independent, so it's valid for any page.
        This is what lets one warmed chip serve every page instead of one cache entry per URL. ``context``
        (QD2) rides inside the key, so different app context never collides."""
        for p in (page, None):
            hit = cache.get(key(question, mode=mode, page=p, context=context))
            if hit is not None:
                return hit
        return None

    @app.get("/healthz")
    async def healthz() -> dict:  # async: must answer even while every worker thread awaits the model
        return {"status": "ok", "notes": kb.manifest.note_count, "kb": kb.manifest.kb_commit_sha}

    @app.get("/api/config", response_model=ConfigResponse)
    def config() -> ConfigResponse:
        langs = _languages(kb)
        return ConfigResponse(
            persona_name=settings.persona_name,
            chips={code: _chips(kb, code) for code in langs if _chips(kb, code)},
            strings={code: voice.ui_strings(kb, code) for code in langs},
            mailto=mailto,
            privacy_note=voice.ui_strings(kb, "en")["privacy"],
        )

    def _notice(req: AskRequest, verdict: str, line: str) -> AskResponse:
        """A line about the service in place of an answer. Never cached, and nothing was rewritten."""
        return AskResponse(answer=voice.line(line, kb, lang=req.lang or "en"), verdict=verdict,
                           language=req.lang or "en", resolved_question=req.question)

    async def answer(req: AskRequest, asker: str) -> AskResponse:
        """One question from one caller, through every guard. `/api/ask` and the remote MCP tools both
        end here, so neither of them is a way around the rate limit or the budget."""
        try:
            with time_limit(answer_timeout), interface(req.lang):
                return await _guarded(req, asker)
        except Exception as exc:  # noqa: BLE001 — whatever broke, a visitor gets a clean reply
            # Kind and status only: the message may repeat the question or parts of the request.
            _log.warning("question not answered: %s %s", type(exc).__name__,
                         getattr(exc, "status_code", ""))
            return _notice(req, "unavailable", "unavailable")

    spent_on: date | None = None

    def may_ask_model(asker: str) -> bool:
        """One question's share of the day. The visitor's own comes first, so nobody can use up everybody's."""
        nonlocal spent_on
        if per_day and not day_limiter.allow(asker):
            return False
        if cache.budget_take(daily_budget):
            return True
        if spent_on != date.today():
            spent_on = date.today()
            _log.warning("All %s questions of today are used up (THINQEE_DAILY_BUDGET). Visitors get cached "
                         "answers until tomorrow.", daily_budget)
        return False

    async def _guarded(req: AskRequest, asker: str) -> AskResponse:
        if not limiter.allow(asker):
            return _notice(req, "rate_limited", "rate_limited")

        # QD1/QD2: resolve a follow-up to a standalone question BEFORE the cache/pipeline, so routing and
        # the cache both see real words. No history AND no context → the pre-QD1 path, byte-identical (no
        # threadpool hop, no model). With `context` the condense call is a deliberate, opt-in extra cost
        # (ADR-028). The resolver screens the raw follow-up first, so an injection never reaches the rewriter.
        resolved, rewritten = req.question, False
        paid = False  # a question takes its share of the day once, before its first model call
        if req.history or req.context:
            paid = may_ask_model(asker)
            if not paid:
                return _notice(req, "budget", "budget_exhausted")
            resolved, rewritten = await run_in_threadpool(
                resolve_fn, req.question, req.history, req.mode, req.context)

        def _fin(resp: AskResponse) -> AskResponse:
            # rewritten/resolved_question are request-scoped — stamped onto every response (cache hit or
            # miss), and deliberately NOT part of the cached payload (a shared answer, a per-thread bit).
            resp.rewritten = rewritten
            resp.resolved_question = resolved
            return resp

        hit = _lookup(resolved, req.mode, req.page, req.context)
        if hit is not None:
            return _fin(AskResponse(**hit, cached=True))

        # Single-flight on the page-specific key. Known small gap: two concurrent *first* requests of the
        # same non-`site` question from different pages race — their page keys differ, so single-flight
        # doesn't dedupe them; both compute and both write the same page-less entry. Rare and harmless.
        # (A second known gap, QD1: two identical concurrent follow-ups resolve once each — resolution is
        # before single-flight. Also rare and harmless.)
        key_page = key(resolved, mode=req.mode, page=req.page, context=req.context)

        async def compute() -> AskResponse:
            if not paid and not may_ask_model(asker):
                return _notice(req, "budget", "budget_exhausted")
            result = await run_in_threadpool(app.state.ask_fn, resolved, req.mode, req.page)
            payload = _result_to_payload(result, kb=kb, base_url=base_url)
            if payload["verdict"] in ("decline", "no_coverage"):
                # Log the RESOLVED question so the owner sees a real gap ("why not X?"), not a bare "why?".
                queue.log(resolved, payload["verdict"], payload["lane"],
                          contact_email=req.contact_email, rewritten=rewritten)
            cache.set(store_key(payload["lane"], key_page,
                                key(resolved, mode=req.mode, context=req.context)), payload)
            return AskResponse(**payload)

        resp, joined = await singleflight.run(key_page, compute)
        # A copy: the result is shared, `cached` and the rewrite are about this request alone.
        return _fin(resp.model_copy(update={"cached": joined and resp.verdict != "budget"}))

    @app.post("/api/ask", response_model=AskResponse)
    async def ask(req: AskRequest, request: Request) -> AskResponse | JSONResponse:
        # Returns AskResponse normally; a raw JSONResponse where the verdict has its own HTTP status
        # (serialization is driven by response_model=AskResponse either way — the union just keeps the
        # type-checker honest).
        resp = await answer(req, caller(request))
        status = _STATUS_FOR_VERDICT.get(resp.verdict)
        return JSONResponse(status_code=status, content=resp.model_dump()) if status else resp

    @app.post("/api/feedback")
    def feedback(req: FeedbackRequest, request: Request) -> JSONResponse:
        """One identity-free bit on an *answered* question (Q16): up = a praise counter, down = a
        deduped `answered_unhelpful` review item. The answer is re-derived from the same cache path as
        `/api/ask`, so only real cached answers are ratable and the server — not the client — owns the
        key. Always `{ok: true}` (2xx) except 429; an unknown question or a non-`answer` verdict is a
        silent no-op (no cache oracle beyond what `cached:true` already tells the caller)."""
        if not feedback_limiter.allow(caller(request)):
            return JSONResponse(status_code=429, content={"ok": False})
        with interface(req.lang):
            hit = _lookup(req.question, req.mode, req.page, req.context)
            page_key = key(req.question, mode=req.mode, page=req.page, context=req.context)
            pageless_key = key(req.question, mode=req.mode, context=req.context)
        if hit is not None and hit.get("verdict") == "answer":
            answer_key = store_key(hit.get("lane"), page_key, pageless_key)
            if req.signal == "down":
                queue.log_unhelpful(req.question, hit.get("lane"), answer_key, rewritten=req.rewritten)
            else:
                queue.praise_increment(answer_key)
        return JSONResponse(content={"ok": True})

    @app.exception_handler(RequestValidationError)
    async def _malformed(_request: Request, exc: RequestValidationError) -> JSONResponse:
        """Which field and why. The default adds what came in, whatever its size, and fails on half a
        character or a NaN, which cannot be sent back."""
        return JSONResponse(status_code=422, content={
            "detail": [{key: error[key] for key in ("type", "loc", "msg")} for error in exc.errors()]})

    @app.middleware("http")
    async def _security_headers(request: Request, call_next):
        resp = await call_next(request)
        resp.headers.setdefault("X-Content-Type-Options", "nosniff")
        resp.headers.setdefault("Referrer-Policy", "no-referrer")
        return resp

    # Assemble the served widget bundle (qee-core + <qee-terminal> + the face block from the resolved
    # faces.json) ONCE at startup — same builder as `thinqee face build-widget`, no second SVG path.
    # A face/bundle problem never breaks the API: /widget.js just goes unavailable, and the log says why.
    try:
        from thinqee.face.schema import load_faces, resolve_faces_path
        from thinqee.face.svg import render_svg
        from thinqee.face.widget import (
            FACE_DESIGNER_JS,
            STUDIO_HTML,
            bake_studio,
            bundle_etag,
            rendered_bundle,
        )

        faces = load_faces(kb_path=settings.kb_path)
        _faces_json = resolve_faces_path(kb_path=settings.kb_path).read_text(encoding="utf-8")
        _bundle = rendered_bundle(faces)
        _favicon = render_svg(faces, "idle")
        _etag = bundle_etag(_bundle)
        # The Q5 owner studio: one assembler (bake_studio) fills the shared navbar (ADR-022) + the
        # resolved face + version marker, so /studio always matches the served bundle and wears the
        # same header as the console, even for a fork's own face.
        _studio = bake_studio(STUDIO_HTML.read_text(encoding="utf-8"), faces)
        _designer_js = FACE_DESIGNER_JS.read_text(encoding="utf-8")
    except Exception as exc:  # noqa: BLE001 — the widget is optional decoration; the API must still start
        _log.error("There is no widget: /widget.js and the studio are switched off. %s", exc)
        _bundle, _favicon, _etag = None, None, '"none"'
        _studio = _designer_js = _faces_json = None

    # The per-page curated chips + `announce` flag the chat skin fetches (Q4.4 / Q4.5 mechanism).
    # These are persona content, so they come from the KB's `chips.yaml` under `site:`. A deployment
    # can still point THINQEE_SITE_CHIPS at its own JSON file. The engine ships none of its own; a
    # missing/broken source just yields no curated chips, and the chat falls back to free text.
    _site_chips = "{}"
    _site_chips_path = os.environ.get("THINQEE_SITE_CHIPS")
    if _site_chips_path:
        try:
            from pathlib import Path as _P

            _site_chips = _P(_site_chips_path).read_text(encoding="utf-8")
        except Exception:  # noqa: BLE001 — optional config; absence just means no curated chips
            _site_chips = "{}"
    elif kb is not None and kb.chips.get("site"):
        _site_chips = _json.dumps(kb.chips["site"])

    # The door (Q23, ADR-022): the instance is the admin interface, so `/` is where the owner signs
    # in. Three cases, none of which ever carries KB content or the token: no token configured → the
    # setup page; token but not signed in → the login page; signed in → straight to the console.
    from thinqee.api.owner import authenticated, check_owner_token, owner_token
    from thinqee.api.pages import CONSOLE_PAGE_HTML, login_page, page_headers, setup_page

    check_owner_token()
    _login_page = login_page(settings.persona_name)
    _setup_page = setup_page(settings.persona_name)

    @app.get("/", response_class=HTMLResponse)
    def door(request: Request):
        if not owner_token():
            return HTMLResponse(_setup_page, headers=page_headers(_setup_page))
        if authenticated(request):
            return RedirectResponse("/console", status_code=303)
        return HTMLResponse(_login_page, headers=page_headers(_login_page))

    # The owner console. Only registered when a token is configured, so it 404s on a deployment that
    # never opted in ("off = invisible"). Gated server-side: without the login cookie the browser is
    # sent back through the door — the page itself is purely the signed-in app (ADR-022).
    if owner_token():
        @app.get("/console", response_class=HTMLResponse)
        def console(request: Request):
            if not authenticated(request):
                return RedirectResponse("/", status_code=303)
            return HTMLResponse(CONSOLE_PAGE_HTML, headers=page_headers(CONSOLE_PAGE_HTML))

    @app.get("/site-chips.json")
    def site_chips() -> Response:
        return Response(_site_chips, media_type="application/json",
                        headers={"Cache-Control": "no-cache"})

    if _studio is not None:
        @app.get("/studio", response_class=HTMLResponse)
        def studio(request: Request):
            # Once an owner identity exists, owner tools bind to it (Q14): the studio is the owner's
            # design surface, so a deployment with a token sends an un-signed-in browser back through
            # the door on `/` (ADR-022). Without a token it stays open — a fork designs its face
            # locally. The studio holds no data either way; this is role clarity, not secrecy.
            if owner_token() and not authenticated(request):
                return RedirectResponse("/", status_code=303)
            # Same page as the offline `thinqee face preview` studio — real endpoints answer here.
            return HTMLResponse(_studio, headers=page_headers(_studio, previews=True))

        @app.get("/qee-face-designer.js")
        def face_designer_js() -> Response:
            return Response(_designer_js, media_type="text/javascript",
                            headers={"Cache-Control": "no-cache"})

        @app.get("/faces.json")
        def faces_json() -> Response:
            # The resolved character spec the studio's Face tab tunes (fork faces.json wins via resolution).
            return Response(_faces_json, media_type="application/json", headers={"Cache-Control": "no-cache"})

    if _bundle is not None:
        @app.get("/widget.js")
        def widget_js(request: Request) -> Response:
            if request.headers.get("if-none-match") == _etag:
                return Response(status_code=304)
            return Response(_bundle, media_type="text/javascript",
                            headers={"ETag": _etag, "Cache-Control": "no-cache"})

        @app.get("/favicon.svg")
        def favicon() -> Response:
            return Response(_favicon, media_type="image/svg+xml",
                            headers={"Cache-Control": "no-cache", "ETag": _etag})

    # The owner console's data API. Registered ONLY when a token is configured — a deployment that
    # hasn't opted in doesn't advertise the surface at all (404, and absent from any schema).
    from thinqee.api.owner import build_owner_router

    for owner_router in build_owner_router(settings, kb, queue) or []:
        app.include_router(owner_router)

    if mcp_http is not None:
        # Its one route already is `/mcp`. Mounting the app there as well would serve `/mcp/mcp`.
        app.router.routes.extend(mcp_http.routes)

    return app


def store_key(lane: str | None, key_page: str, key_pageless: str) -> str:
    """Which key an answer is cached under: a ``site`` answer is page-specific (its key carries the
    page); everything else is page-independent and shares ONE entry across pages and both skins — so a
    globally warmed chip is not re-keyed per URL. Shared by the API and ``thinqee warm`` so they agree."""
    return key_page if lane == "site" else key_pageless


def _source_objects(paths, kb, base_url: str) -> list[dict]:
    """Enrich cited paths into {path, title, href?} from SIGNED frontmatter (Q4 Addendum A).

    A source link is never model-made: ``href`` comes from a site-note's ``page_path`` (+ the instance
    base URL) or an explicit ``href`` field. ``title`` falls back to the note's file stem.
    """
    from pathlib import Path as _Path

    by_path = {n.path: n for n in kb.notes} if kb is not None else {}
    out: list[dict] = []
    for p in paths:
        fm = getattr(by_path.get(p), "frontmatter", None)
        title = (fm.title if fm and fm.title else _Path(p).stem)
        href = None
        if fm:
            if fm.page_path and base_url:
                href = base_url.rstrip("/") + fm.page_path
            elif fm.href:
                href = fm.href
        obj = {"path": p, "title": title}
        if href:
            obj["href"] = href
        out.append(obj)
    return out


def _result_to_payload(result, *, kb=None, base_url: str = "") -> dict:
    """Normalize an AskResult (or dict) into the cacheable, JSON-safe response payload."""
    data = result.model_dump(mode="json") if hasattr(result, "model_dump") else dict(result)
    return {
        "answer": data["answer"],
        "verdict": data["verdict"],
        "sources": _source_objects(data.get("sources", []), kb, base_url),
        "template_refs": data.get("template_refs", []),
        "lane": data.get("lane"),
        "language": data.get("language", "en"),
    }
