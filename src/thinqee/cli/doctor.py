# SPDX-License-Identifier: Apache-2.0
"""``thinqee doctor`` — a 5-second preflight that replaces an hour of "why does nothing work?".

Each check prints one ✓/⚠/✗ line. ✗ means broken and sets a non-zero exit; ⚠ is a heads-up (an
optional extra, no chips) that still lets you run. Deliberately one file, no network framework: a
single optional TCP ping for a configured local endpoint, everything else is local inspection.
"""

from __future__ import annotations

import importlib.util
import os
import socket
from pathlib import Path
from urllib.parse import urlparse

from rich.console import Console
from rich.markup import escape
from rich.panel import Panel

from thinqee import voice

console = Console()

_OK, _WARN, _FAIL = "[green]✓[/green]", "[yellow]⚠[/yellow]", "[red]✗[/red]"
_EXTRAS = [("agents", "pydantic_ai"), ("api", "fastapi"), ("ingest", "pypdf"),
           ("mcp", "mcp"), ("observability", "opentelemetry.sdk")]


class _Report:
    def __init__(self) -> None:
        self.fails = 0

    def line(self, status: str, label: str, detail: str = "") -> None:
        if status is _FAIL:
            self.fails += 1
        console.print(f"{status} [bold]{label}[/bold]" + (f"  [dim]{escape(detail)}[/dim]" if detail else ""))


def _installed(module: str) -> bool:
    try:
        return importlib.util.find_spec(module) is not None
    except ModuleNotFoundError:  # not even the package around it
        return False


def _ping(base_url: str) -> bool:
    """One TCP connect (3 s) to a configured endpoint — reachable or not. Never raises."""
    parsed = urlparse(base_url)
    host = parsed.hostname or "127.0.0.1"
    port = parsed.port or (443 if parsed.scheme == "https" else 80)
    try:
        with socket.create_connection((host, port), timeout=3):
            return True
    except OSError:
        return False


def run_doctor(kb_path: str | Path | None = None) -> int:
    """Run all checks, print a report, and return a process exit code (non-zero iff something is ✗)."""
    from dotenv import find_dotenv

    from thinqee.config import PROVIDER_ENV, get_settings

    r = _Report()
    console.print("[bold]thinqee doctor[/bold]\n")

    dotenv = find_dotenv(usecwd=True)
    env_ok = bool(dotenv)
    r.line(_OK if env_ok else _WARN, ".env",
           f"loaded from {dotenv}" if env_ok else "none found — using process env / defaults")

    settings = get_settings(kb_path)
    backend_ok = _check_backend(r, settings, PROVIDER_ENV)

    # Per-role model overrides (ADR-016, roles completed in Q26): one line each, and the backend check
    # runs against every configured slug so a typo'd or key-less override is caught here, not mid
    # eval / mid request.
    for label, derived in (("judge model", settings.for_judge()), ("fast model", settings.for_fast()),
                           ("interviewer model", settings.for_interviewer()),
                           ("librarian model", settings.for_librarian()),
                           ("digest model", settings.for_digest())):
        if derived.model == settings.model:
            continue  # the role follows the main model, nothing extra to check
        r.line(_OK, label, derived.model)
        backend_ok = _check_backend(r, derived, PROVIDER_ENV) and backend_ok

    if settings.is_custom_endpoint and settings.base_url:
        reachable = _ping(settings.base_url)
        r.line(_OK if reachable else _WARN, "endpoint",
               f"{settings.base_url} reachable" if reachable
               else f"{settings.base_url} not reachable (is the local server running?)")

    kb = _check_kb(r, settings)
    if kb is not None:
        _check_lint(r, kb)
        langs = [c for c in kb.chips if c != "site" and kb.chips.get(c)]
        site = " + site" if kb.chips.get("site") else ""
        r.line(_OK if langs else _WARN, "chips",
               ("/".join(langs) + site) if langs else "none — the widget shows a plain input box")
        r.line(_OK if kb.voice else _WARN, "voice",
               "voice.yaml present" if kb.voice else "none — refusals use neutral engine copy")
        _check_examples(r, settings)

    _check_prompts(r, settings)
    _check_face(r, settings)

    for extra, module in _EXTRAS:
        present = _installed(module)
        r.line(_OK if present else _WARN, f"extra: {extra}",
               "installed" if present else f"absent — pip install 'thinqee[{extra}]'")

    _check_data_dir(r, settings)
    _check_owner_mcp(r)

    _check_owner_token(r)

    # A public deployment (owner token set) whose privacy line is still the engine's — a nudge, not a gate.
    ours = {"", *(words["privacy"] for words in voice.UI_STRINGS.values())}
    if os.environ.get("THINQEE_OWNER_TOKEN") and ours >= {
            voice.ui_strings(kb, code)["privacy"] for code in voice.UI_STRINGS}:
        r.line(_WARN, "privacy",
               "no privacy line of your own under the widget — set THINQEE_PRIVACY_NOTE, or `privacy` per "
               "language in voice.yaml (https://github.com/AisKreme/thinqee/blob/main/docs/privacy-annex.md)")

    if not env_ok or not backend_ok or r.fails:
        _next_steps()
    console.print(("\n[bold red]✗ not ready[/bold red] — fix the ✗ lines above."
                   if r.fails else "\n[bold green]✓ ready.[/bold green]"))
    return 1 if r.fails else 0


def _check_backend(r: _Report, settings, provider_env: dict) -> bool:
    if settings.is_custom_endpoint:
        return _check_model(r, settings, _OK, f"custom endpoint · model {settings.model}")
    if ":" not in settings.model:
        r.line(_FAIL, "backend", f"AI_MODEL={settings.model!r} is a bare name — use 'provider:model' "
               "(e.g. mistral:mistral-small-latest) or set AI_BASE_URL for a local endpoint")
        return False
    prefix = settings.provider_prefix
    if prefix not in provider_env:
        return _check_model(r, settings, _WARN,
                            f"provider {prefix!r} unknown to the preflight — deferring to pydantic-ai")
    env_name = provider_env[prefix]
    if settings.api_key or os.environ.get(env_name):
        return _check_model(r, settings, _OK, f"hosted {settings.model} · key present")
    r.line(_FAIL, "backend", f"AI_MODEL={settings.model!r} needs a key — set AI_API_KEY or {env_name}")
    return False


def _check_model(r: _Report, settings, mark: str, detail: str) -> bool:
    """Build the client for real, which contacts nobody. A setting that cannot work and a provider
    package that is missing show up here instead of at the first question."""
    from thinqee.config import ConfigError

    try:
        from thinqee.backend import build_model
        build_model(settings)
    except ConfigError as exc:
        r.line(_FAIL, "backend", str(exc))
        return False
    except ImportError:
        pass  # a lean install; the list of extras below says so
    r.line(mark, "backend", detail)
    return True


def _check_kb(r: _Report, settings):
    from thinqee.kb.loader import KBValidationError, load_kb

    try:
        kb = load_kb(settings.kb_path, persona_name=settings.persona_name,
                     prompt_version=settings.prompt_version, strict=True)
        r.line(_OK, "knowledge base", f"{kb.manifest.note_count} notes · {kb.manifest.kb_commit_sha[:12]}")
        return kb
    except KBValidationError as exc:
        problems = [ln.strip(" -") for ln in str(exc).splitlines() if ln.strip()]
        r.line(_FAIL, "knowledge base", "; ".join(problems[:3]))
    except Exception as exc:  # noqa: BLE001 — any load failure is a ✗ the forker must see, not a crash
        r.line(_FAIL, "knowledge base", f"{settings.kb_path}: {exc}")
    return None


def _check_lint(r: _Report, kb) -> None:
    """The copyright lint + retrieval-ladder watch that used to gate the removed ``build`` command.

    They were real checks, so they live on: here as a ✗/⚠ line, and in front of ``serve``/``eval``.
    """
    from thinqee.kb.lint import copyright_lint, ladder_watch

    errors = copyright_lint(kb)
    if errors:
        r.line(_FAIL, "copyright lint", "; ".join(errors[:2]))
    else:
        r.line(_OK, "copyright lint", "clean")
    warnings = ladder_watch(kb)
    r.line(_WARN if warnings else _OK, "size", " ".join(warnings) or "the notes still fit into a question")


def _check_examples(r: _Report, settings) -> None:
    """The example notes from `init` are signed, so they answer as if the owner had written them."""
    from thinqee.kb.loader import unfinished_files

    files = unfinished_files(settings.kb_path)
    if files:
        r.line(_WARN, "examples", f"still the text from 'thinqee init' in {', '.join(files)} "
               "(search for DELETE)")


def _check_prompts(r: _Report, settings) -> None:
    """A prompt of your own that cannot be read fails every question. One with a name of its own does nothing."""
    from thinqee.agents.prompts import load_prompt_text, names
    from thinqee.config import ConfigError

    used = []
    for path in sorted(Path(settings.prompts_dir).glob("*.md")):
        if path.stem in names():
            try:
                load_prompt_text(path.stem, override_dir=path.parent)
                used.append(path.stem)
            except ConfigError as exc:
                r.line(_FAIL, "prompts", str(exc))
        elif path.name != "README.md":
            r.line(_WARN, "prompts", f"{path.name} does nothing, the engine knows: {', '.join(names())}")
    if used:
        r.line(_OK, "prompts", f"your own: {', '.join(used)}")


def _check_face(r: _Report, settings) -> None:
    from thinqee.face.schema import load_faces, resolve_faces_path

    try:
        path = resolve_faces_path(kb_path=settings.kb_path)
        char = load_faces(kb_path=settings.kb_path).meta.character
        r.line(_OK, "face", f"{char} ← {path}")
    except Exception as exc:  # noqa: BLE001 — a bad faces.json is a ✗, not a traceback
        r.line(_FAIL, "face", str(exc))


def _check_owner_token(r: _Report) -> None:
    """`serve` refuses to start with a token like this. In a container that is an endless restart."""
    from thinqee.api.owner import check_owner_token
    from thinqee.config import ConfigError

    try:
        check_owner_token()
    except ConfigError as exc:
        r.line(_FAIL, "owner token", str(exc))


def _check_owner_mcp(r: _Report) -> None:
    """Only when an owner-MCP context is configured (Q18): report the two env vars it reads. Silent
    otherwise — a plain persona fork never needs them."""
    server_url = os.environ.get("THINQEE_SERVER_URL", "").strip()
    token = os.environ.get("THINQEE_OWNER_TOKEN", "").strip()
    if not server_url and not token:
        return  # no owner-MCP context — nothing to report
    if server_url:
        from thinqee.mcp.owner import IN_THE_CLEAR, sent_in_the_clear

        if sent_in_the_clear(server_url):
            r.line(_WARN, "owner token", IN_THE_CLEAR)
        r.line(_OK if token else _FAIL, "owner MCP (remote)",
               f"{server_url} · token set" if token
               else f"{server_url} · THINQEE_OWNER_TOKEN missing — 'thinqee mcp --owner' will fail")
    else:
        r.line(_OK, "owner MCP (local)", "no THINQEE_SERVER_URL — works the local queue.db in-process")


def _check_data_dir(r: _Report, settings) -> None:
    dd = settings.data_dir
    try:
        dd.mkdir(parents=True, exist_ok=True)
        probe = dd / ".doctor-write-test"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
        r.line(_OK, "data dir", f"writable · {dd}")
    except OSError as exc:
        r.line(_FAIL, "data dir", f"not writable ({dd}): {exc}")


def _next_steps() -> None:
    console.print(Panel.fit(
        "1. [bold]cp .env.example .env[/bold] (a fresh fork ships one)\n"
        "2. Configure a model: [bold]AI_BASE_URL[/bold] for a local, keyless server (Ollama/vLLM), "
        "or [bold]AI_MODEL[/bold]+[bold]AI_API_KEY[/bold] for a hosted provider\n"
        "3. [bold]thinqee ask \"…\"[/bold] — there is no build step; the signed notes are the build",
        title="next steps"))
