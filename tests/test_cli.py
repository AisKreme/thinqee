"""CLI hardening & bugfix regression tests (Slice Q6).

These cover the paths the big review found broken precisely because no test exercised them:
batch/site resume across processes, the warm chip path, exit codes per verdict, TTY plain output,
variadic ask, --version, and doctor.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from typer.testing import CliRunner

from thinqee.cli.main import _review_loop, _statefile, app

ROOT = Path(__file__).resolve().parents[1]
runner = CliRunner()


def _fake_pipeline(monkeypatch, *, verdict="answer", answer="from the notes.",
                   sources=("methods/setup.md")):
    """Patch the pipeline + model so the CLI runs with no backend. Returns the captured-calls list."""
    import thinqee.agents.pipeline as pipeline
    import thinqee.backend as backend
    from thinqee.agents.schemas import AskResult

    calls: list = []

    def fake_ask(question, kb, model, **kwargs):
        calls.append((question, kwargs.get("page")))
        return AskResult(question=question, verdict=verdict, answer=answer,
                         sources=list(sources) if verdict == "answer" else [], language="en")

    monkeypatch.setattr(pipeline, "ask", fake_ask)
    monkeypatch.setattr(backend, "build_model", lambda settings: object())
    return calls


@pytest.fixture
def faked(monkeypatch):
    """A fake answering pipeline (mirrors test_cli_face)."""
    return _fake_pipeline(monkeypatch)


# --- Q13.2: `eval` builds a separate judge model only when AI_MODEL_JUDGE is set (ADR-016) ------

def _eval_build_slugs(monkeypatch, **env) -> list[str]:
    """Run `thinqee eval` far enough to build the models, capture the slugs, stop before the run."""
    import thinqee.backend as backend
    import thinqee.evals.runner as runner_mod

    built: list[str] = []
    monkeypatch.setattr(backend, "build_model", lambda s: built.append(s.model) or object())

    class _Stop(Exception):
        pass

    def fake_run_eval(items, kb, *, ask_fn, model, rubric, mode, resolve_fn=None):
        raise _Stop()  # models are already built by now; nothing past this needs a real backend

    monkeypatch.setattr(runner_mod, "run_eval", fake_run_eval)
    # Pin the model explicitly: `thinqee` auto-loads a repo `.env` (present on a dev box, absent in CI),
    # so relying on the default here would be non-deterministic. AI_BASE_URL="" forces hosted mode
    # (dotenv's override=False leaves a set-but-empty var alone) without needing a key (build stubbed).
    pinned = {"AI_MODEL": "mistral:main", "AI_BASE_URL": ""}
    r = runner.invoke(app, ["eval", "--kb", "examples/qee"], env={**ENV, **pinned, **env})
    assert isinstance(r.exception, _Stop), r.output  # we stopped exactly at run_eval
    return built


def test_eval_builds_one_model_without_judge_override(monkeypatch) -> None:
    assert _eval_build_slugs(monkeypatch) == ["mistral:main"]


def test_eval_builds_judge_from_derived_settings(monkeypatch) -> None:
    built = _eval_build_slugs(monkeypatch, AI_MODEL_JUDGE="mistral:mistral-large-latest")
    assert built == ["mistral:main", "mistral:mistral-large-latest"]


# --- Q6.3 batch/site resume across processes ---------------------------------------------------

def test_statefile_name_is_stable_across_processes() -> None:
    """`hash()` is salted per process, so a hash()-named statefile could never be found on a later
    run — resume was structurally impossible. The name must be identical across interpreters."""
    code = (
        "from thinqee.cli.main import _statefile;"
        "from pathlib import Path;"
        "print(_statefile(Path('data'), 'batch', '/abs/some-batch-path').name)"
    )
    names = set()
    for seed in ("0", "1", "random"):
        out = subprocess.run(
            [sys.executable, "-c", code],
            cwd=ROOT, capture_output=True, text=True,
            env={"PYTHONHASHSEED": seed, "PATH": ""},
        )
        assert out.returncode == 0, out.stderr
        names.add(out.stdout.strip())
    assert len(names) == 1  # one stable name regardless of the per-process hash seed


def test_review_loop_resumes_at_next_item(tmp_path) -> None:
    """Abort after item 2 of 4 → a re-run begins at item 3 (Slice 3.4 AC)."""
    items = ["a", "b", "c", "d"]
    state = _statefile(tmp_path, "batch", "/x")
    seen_first: list[str] = []

    class Stop(Exception):
        pass

    def run_until_third(item: str) -> str:
        if item == "c":
            raise Stop  # simulate Ctrl-C / crash after two items are done
        seen_first.append(item)
        return "written"

    try:
        _review_loop(items, run_until_third, state_file=state)
    except Stop:
        pass
    assert seen_first == ["a", "b"]
    assert state.is_file()  # progress persisted after each item

    seen_second: list[str] = []
    _review_loop(items, lambda i: (seen_second.append(i), "written")[1], state_file=state)
    assert seen_second == ["c", "d"]  # resumed exactly where it stopped, no repeats


# --- Q12: the chip cache warms itself at `serve` startup (the manual `warm` command is gone) ----

def test_warm_cache_fills_all_chip_lanes_and_is_idempotent(faked, tmp_path, monkeypatch) -> None:
    """Warming must reach en + de + per-page site chips, and a second run warms 0. (Q6.1 fixed the
    crash here; Q12 moved it out of a command you had to remember and into `serve`'s startup.)"""
    from thinqee.api.cache import Cache
    from thinqee.api.warmup import warm_cache
    from thinqee.config import get_settings
    from thinqee.kb.loader import load_kb

    monkeypatch.setenv("PERSONA_NAME", "Qee")
    monkeypatch.setenv("THINQEE_DATA_DIR", str(tmp_path))
    settings = get_settings("examples/qee")
    kb = load_kb("examples/qee", persona_name="Qee")

    warmed, total = warm_cache(settings, kb, model=object())
    assert total > 0 and warmed > 0
    # Every lane is reached: the page-less terminal chips AND the chat skin's per-page site chips
    # (a site chip's cache key carries its page — warm it page-less and the chat never hits it).
    warmed_pages = {page for _q, page in faked}
    assert None in warmed_pages and any(p and p.startswith("/") for p in warmed_pages)
    # A repeated question across pages is computed once: a non-site answer is stored page-less, so it
    # serves every page and both skins (the Q8.1 two-stage cache) instead of re-running per URL.
    assert warmed < total or len({q for q, _p in faked}) == total
    assert Cache(tmp_path / "cache.db").budget_count() == 0  # warming never spends the visitor budget

    faked.clear()
    again, total_again = warm_cache(settings, kb, model=object())
    assert (again, total_again) == (0, total)  # idempotent
    assert faked == []  # nothing recomputed on the second pass


@pytest.mark.parametrize("chips, env", [({"de": ["Retros?"]}, {}), ({}, {"THINQEE_CHIPS_DE": "Retros?"})])
def test_a_chip_that_tells_no_language_is_warm_where_it_is_shown(faked, tmp_path, monkeypatch, chips, env) -> None:
    from thinqee import lang
    from thinqee.api.cache import Cache, answer_keys
    from thinqee.api.warmup import warm_cache
    from thinqee.config import get_settings
    from thinqee.kb.loader import load_kb

    for name, value in {"PERSONA_NAME": "Qee", "THINQEE_DATA_DIR": str(tmp_path), **env}.items():
        monkeypatch.setenv(name, value)
    settings = get_settings("examples/qee")
    kb = load_kb("examples/qee", persona_name="Qee").model_copy(update={"chips": chips})

    assert warm_cache(settings, kb, model=object()) == (1, 1)
    with lang.interface("de"):
        assert Cache(tmp_path / "cache.db").get(answer_keys(settings, kb)("Retros?")) is not None


def test_serve_still_boots_when_warming_fails(monkeypatch, tmp_path) -> None:
    """A slow/unreachable model at boot must cost you a warm cache, never the server."""
    import thinqee.cli.main as cli

    monkeypatch.setattr("thinqee.api.warmup.warm_cache",
                        lambda *a, **k: (_ for _ in ()).throw(RuntimeError("model unreachable")))
    monkeypatch.setattr("thinqee.backend.build_model", lambda s: object())

    from thinqee.config import get_settings
    from thinqee.kb.loader import load_kb

    monkeypatch.setenv("THINQEE_DATA_DIR", str(tmp_path))
    settings = get_settings("examples/qee")
    kb = load_kb("examples/qee", persona_name="Qee")

    cli._start_warm_thread(settings, kb)  # must not raise — the failure is swallowed into a log line
    import threading
    for t in threading.enumerate():
        if t.name == "thinqee-warm":
            t.join(timeout=5)


def _run_serve(monkeypatch, extra_argv, env):
    """Run `serve` far enough to reach `uvicorn.run`, capturing its kwargs, then stop. `create_app`
    is stubbed (it is the only backend-needing step), warming is skipped."""
    import uvicorn

    import thinqee.api.app as appmod

    captured: dict = {}
    monkeypatch.setattr(uvicorn, "run", lambda application, **kw: captured.update(kw))
    monkeypatch.setattr(appmod, "create_app", lambda settings, kb=None: object())
    r = runner.invoke(app, ["serve", "--kb", "examples/qee", "--no-warm", *extra_argv],
                      env={**ENV, **env})
    return r, captured


def test_serve_access_log_off_by_default(monkeypatch) -> None:
    """No visitor IP in the logs unless asked — the one real privacy gap Q22 closes."""
    r, captured = _run_serve(monkeypatch, [], {})
    assert r.exit_code == 0, r.output
    assert captured.get("access_log") is False


def test_serve_access_log_opt_in(monkeypatch) -> None:
    r_flag, cap_flag = _run_serve(monkeypatch, ["--access-log"], {})
    assert r_flag.exit_code == 0 and cap_flag.get("access_log") is True
    r_env, cap_env = _run_serve(monkeypatch, [], {"THINQEE_ACCESS_LOG": "1"})
    assert r_env.exit_code == 0 and cap_env.get("access_log") is True


# --- Q6.6 CLI hardening (one test per acceptance point) ----------------------------------------

ENV = {"PERSONA_NAME": "Qee"}
# A configured backend. The checks that expect "ready" bring their own key; they used to pass only
# because another test had leaked one into the environment.
READY = {**ENV, "AI_API_KEY": "dummy"}


def test_ask_is_variadic_no_quotes_needed(monkeypatch) -> None:
    calls = _fake_pipeline(monkeypatch)
    r = runner.invoke(app, ["ask", "was", "ist", "thinqee", "--kb", "examples/qee", "--plain"], env=ENV)
    assert r.exit_code == 0
    assert calls[0][0] == "was ist thinqee"  # the words were joined into one question


def test_piped_output_is_plain(faked) -> None:
    """stdout is not a TTY under CliRunner → the default view degrades to plain text (no face/panel)."""
    r = runner.invoke(app, ["ask", "q", "--kb", "examples/qee"], env=ENV)  # no --plain
    assert r.exit_code == 0
    assert r.stdout.strip() == "from the notes."
    assert "(o" not in r.stdout and "─" not in r.stdout  # no kaomoji, no panel border


def test_json_stays_byte_stable_when_piped(faked) -> None:
    import json
    r = runner.invoke(app, ["ask", "q", "--kb", "examples/qee", "--json"], env=ENV)
    assert r.exit_code == 0 and json.loads(r.stdout)["verdict"] == "answer"


def test_decline_verdict_exits_4(monkeypatch) -> None:
    _fake_pipeline(monkeypatch, verdict="decline", answer="not in my notes.")
    r = runner.invoke(app, ["ask", "who is single", "--kb", "examples/qee", "--plain"], env=ENV)
    assert r.exit_code == 4  # scriptable: 0 answer, 3 no_coverage, 4 decline


def test_no_coverage_verdict_exits_3(monkeypatch) -> None:
    _fake_pipeline(monkeypatch, verdict="no_coverage", answer="no note covers that.")
    r = runner.invoke(app, ["ask", "obscure", "--kb", "examples/qee", "--plain"], env=ENV)
    assert r.exit_code == 3


def test_version_names_kb_sha_and_prompt(monkeypatch) -> None:
    import re
    r = runner.invoke(app, ["--version"], env={**ENV, "THINQEE_KB_PATH": "examples/qee"})
    assert r.exit_code == 0
    assert r.stdout.startswith("thinqee ")
    # A KB is resolvable → the line carries its commit SHA and the (env-overridable) prompt version.
    assert re.search(r"· kb [0-9a-f]{7,} · prompt v", r.stdout), r.stdout


def test_version_without_kb_is_just_the_number(monkeypatch, tmp_path) -> None:
    """--version must never crash when no KB is around — it degrades to the bare version."""
    r = runner.invoke(app, ["--version"], env={**ENV, "THINQEE_KB_PATH": str(tmp_path / "nope")})
    assert r.exit_code == 0 and "kb " not in r.stdout


def test_install_hint_keeps_its_brackets(monkeypatch) -> None:
    """Rich must not eat the extra name: `pip install 'thinqee[agents]'` keeps its [agents]."""
    import sys
    monkeypatch.setitem(sys.modules, "thinqee.backend", None)  # force the agents-missing branch
    r = runner.invoke(app, ["ask", "q", "--kb", "examples/qee"], env=ENV)
    assert r.exit_code == 1
    assert "thinqee[agents]" in r.output  # the [agents] survived, not swallowed as markup


def test_flag_recommendation_is_fixed() -> None:
    """The init panel + scaffold README recommend `--mode refusals-only`, never `--refusals-only`."""
    r = runner.invoke(app, ["init", "--help"])
    assert r.exit_code == 0
    from thinqee import scaffold
    assert "--mode refusals-only" in scaffold._README
    assert "eval --refusals-only" not in scaffold._README


def test_ask_errors_cleanly_in_json_mode(monkeypatch) -> None:
    """A model/network error on the --json path is a one-line stderr + exit 1, not a raw traceback."""
    import thinqee.agents.pipeline as pipeline
    import thinqee.backend as backend

    def boom(*a, **k):
        raise RuntimeError("model unreachable")

    monkeypatch.setattr(pipeline, "ask", boom)
    monkeypatch.setattr(backend, "build_model", lambda settings: object())
    r = runner.invoke(app, ["ask", "q", "--kb", "examples/qee", "--json"], env=ENV)
    assert r.exit_code == 1
    assert "Traceback" not in r.output and "model unreachable" in r.output


def test_repl_loops_until_ctrl_d(monkeypatch) -> None:
    """No question + a TTY → a thin ask↵answer REPL; Ctrl-D (EOF) ends it."""
    import thinqee.cli.main as cli
    calls = _fake_pipeline(monkeypatch)
    monkeypatch.setattr(cli, "_stdout_is_tty", lambda: True)
    r = runner.invoke(app, ["ask", "--kb", "examples/qee"], env=ENV, input="first question\n")
    assert r.exit_code == 0
    assert calls and calls[0][0] == "first question"  # the typed line was answered


def test_repl_survives_a_failed_answer(monkeypatch) -> None:
    """A single failed answer (model/network error) must return to the prompt, not kill the session."""
    import thinqee.agents.pipeline as pipeline
    import thinqee.backend as backend
    import thinqee.cli.main as cli
    from thinqee.agents.schemas import AskResult

    monkeypatch.setattr(cli, "_stdout_is_tty", lambda: True)
    seen: list[str] = []

    def flaky(question, kb, model, **kwargs):
        seen.append(question)
        if len(seen) == 1:
            raise RuntimeError("model unreachable")  # first question fails
        return AskResult(question=question, verdict="answer", answer="ok.", language="en")

    monkeypatch.setattr(pipeline, "ask", flaky)
    monkeypatch.setattr(backend, "build_model", lambda s: object())
    r = runner.invoke(app, ["ask", "--kb", "examples/qee"], env=ENV, input="bad\ngood\n")
    assert r.exit_code == 0
    assert seen == ["bad", "good"]  # survived the error and answered the next question


# --- Q6.7 footer metadata behind --verbose -----------------------------------------------------

def test_default_footer_hides_model_line(faked, monkeypatch) -> None:
    import thinqee.cli.main as cli
    monkeypatch.setattr(cli, "_stdout_is_tty", lambda: True)
    r = runner.invoke(app, ["ask", "q", "--kb", "examples/qee"], env=ENV)
    assert r.exit_code == 0
    assert " ms" not in r.output and " · en" not in r.output  # no model/lang/latency subtitle


def test_verbose_footer_shows_model_language_latency(faked, monkeypatch) -> None:
    import thinqee.cli.main as cli
    monkeypatch.setattr(cli, "_stdout_is_tty", lambda: True)
    r = runner.invoke(app, ["ask", "q", "--kb", "examples/qee", "--verbose"], env=ENV)
    assert r.exit_code == 0
    assert " · en · " in r.output and "ms" in r.output  # language + latency present under --verbose


# --- Q6.8 thinqee doctor -----------------------------------------------------------------------

def test_doctor_healthy_kb_is_green_exit_0() -> None:
    r = runner.invoke(app, ["doctor", "--kb", "examples/qee"], env=READY)
    assert r.exit_code == 0, r.output
    assert "knowledge base" in r.output and "✓ ready" in r.output


def test_doctor_names_the_files_that_still_wait_for_the_owner(tmp_path) -> None:
    """A new workspace is ready to start, and its example notes answer as if the owner had written them."""
    runner.invoke(app, ["init", str(tmp_path / "bruno"), "--name", "Bruno"])
    knowledge = tmp_path / "bruno" / "knowledge"
    r = runner.invoke(app, ["doctor", "--kb", str(knowledge)], env=READY)
    assert r.exit_code == 0, r.output
    for name in ("voice.yaml", "guardrails.md", "chips.yaml", "persona.md", "methods/example-method.md"):
        assert name in r.output, r.output

    for file in knowledge.rglob("*.*"):  # filled in, and the comments around it left alone
        text = file.read_text(encoding="utf-8").replace("DELETE ME — ", "")
        file.write_text(re.sub("<!-- DELETE-ME:.*?-->", "", text), encoding="utf-8")
    assert "DELETE ME" in (knowledge / "voice.yaml").read_text(encoding="utf-8")
    r = runner.invoke(app, ["doctor", "--kb", str(knowledge)], env=READY)
    assert r.exit_code == 0 and "voice.yaml present" in r.output and "thinqee init" not in r.output, r.output


@pytest.mark.parametrize("demo", ["qee", "anna"])
def test_the_demos_are_not_taken_for_an_unfinished_workspace(demo) -> None:
    """Qee's note about the setup talks about the examples from `init`."""
    r = runner.invoke(app, ["doctor", "--kb", f"examples/{demo}"], env=READY)
    assert "thinqee init" not in r.output, r.output


@pytest.mark.parametrize(("file", "content", "line"), [
    ("gatekeeper.md", b"Be brief.", "✓ prompts  your own: gatekeeper"),
    ("gatekeeper.md", "Sei höflich.".encode("cp1252"), "✗ prompts"),  # `ask` would fail on it
    ("gate-keeper.md", b"Be brief.", "⚠ prompts  gate-keeper.md does nothing"),
])
def test_doctor_reads_the_prompts_of_your_own(tmp_path, file, content, line) -> None:
    runner.invoke(app, ["init", str(tmp_path / "p"), "--name", "P"])
    knowledge = str(tmp_path / "p" / "knowledge")
    assert " prompts  " not in runner.invoke(app, ["doctor", "--kb", knowledge], env=READY).output
    (tmp_path / "p" / "prompts" / file).write_bytes(content)
    r = runner.invoke(app, ["doctor", "--kb", knowledge], env=READY)
    assert line in r.output and r.exit_code == (1 if "✗" in line else 0), r.output


# --- Q18: thinqee mcp --owner ------------------------------------------------------------------

def test_mcp_owner_remote_without_token_fails_fast(monkeypatch) -> None:
    import thinqee.backend as backend

    monkeypatch.setattr(backend, "build_model", lambda s: object())      # no real model needed
    r = runner.invoke(app, ["mcp", "--owner", "--kb", "examples/qee"],
                      env={**ENV, "THINQEE_SERVER_URL": "http://deployed.example",
                           "THINQEE_OWNER_TOKEN": "", "AI_MODEL": "mistral-small", "AI_BASE_URL": ""})
    assert r.exit_code == 1 and "THINQEE_OWNER_TOKEN is required" in r.output


def test_mcp_owner_flag_selects_backend(monkeypatch, tmp_path) -> None:
    import thinqee.backend as backend
    import thinqee.mcp.owner as ow

    monkeypatch.setattr(backend, "build_model", lambda s: object())
    chosen: dict = {}

    class _FakeServer:
        def run(self, **k):
            chosen["ran"] = True

    monkeypatch.setattr(ow, "build_owner_mcp_server",
                        lambda be, fn, **k: chosen.__setitem__("backend", type(be).__name__) or _FakeServer())
    base = {**ENV, "AI_MODEL": "mistral-small", "AI_BASE_URL": "", "THINQEE_DATA_DIR": str(tmp_path)}

    r = runner.invoke(app, ["mcp", "--owner", "--kb", "examples/qee"],
                      env={**base, "THINQEE_SERVER_URL": "http://x", "THINQEE_OWNER_TOKEN": "tok"})
    assert r.exit_code == 0 and chosen["backend"] == "RemoteOwnerBackend"

    chosen.clear()
    r = runner.invoke(app, ["mcp", "--owner", "--kb", "examples/qee"],
                      env={**base, "THINQEE_SERVER_URL": "", "THINQEE_OWNER_TOKEN": ""})
    assert r.exit_code == 0 and chosen["backend"] == "LocalOwnerBackend"


def test_mcp_without_flag_unchanged(monkeypatch) -> None:
    import thinqee.backend as backend
    import thinqee.mcp.server as srv

    monkeypatch.setattr(backend, "build_model", lambda s: object())
    seen: dict = {}

    class _FakeServer:
        def run(self, **k):
            seen["ran"] = True

    monkeypatch.setattr(srv, "build_mcp_server",
                        lambda fn, **k: seen.__setitem__("built", "persona") or _FakeServer())
    r = runner.invoke(app, ["mcp", "--kb", "examples/qee"],
                      env={**ENV, "AI_MODEL": "mistral-small", "AI_BASE_URL": ""})
    assert r.exit_code == 0 and seen.get("built") == "persona"   # the plain persona server, as before


def test_doctor_lists_configured_model_overrides() -> None:
    # A local endpoint keeps this keyless + green; the two override lines must appear with their slugs.
    r = runner.invoke(app, ["doctor", "--kb", "examples/qee"],
                      env={**ENV, "AI_BASE_URL": "http://localhost:11434/v1", "AI_MODEL": "mistral-small",
                           "AI_MODEL_JUDGE": "mistral:mistral-large-latest",
                           "AI_MODEL_FAST": "mistral:mistral-small-latest"})
    assert "judge model" in r.output and "mistral:mistral-large-latest" in r.output
    assert "fast model" in r.output and "mistral:mistral-small-latest" in r.output


def test_doctor_flags_bare_model_slug_with_the_exact_fix(monkeypatch) -> None:
    r = runner.invoke(app, ["doctor", "--kb", "examples/qee"],
                      env={**ENV, "AI_MODEL": "mistral-small"})  # bare name, no provider prefix
    assert r.exit_code == 1
    assert "provider:model" in r.output  # names the exact fix


def test_doctor_without_env_lists_three_next_steps(monkeypatch, tmp_path) -> None:
    monkeypatch.chdir(tmp_path)  # no .env anywhere up the tree from here
    r = runner.invoke(app, ["doctor", "--kb", str(tmp_path / "nokb")],
                      env={"PERSONA_NAME": "X", "AI_MODEL": "mistral-small"})
    assert r.exit_code == 1
    assert "next steps" in r.output
    for step in ("cp .env.example .env", "AI_BASE_URL", "thinqee ask"):
        assert step in r.output
    assert "thinqee build" not in r.output  # Q12: there is no build step any more


def test_doctor_reports_the_copyright_lint() -> None:
    """The checks that used to gate `build` did not vanish with it — doctor owns them now."""
    r = runner.invoke(app, ["doctor", "--kb", "examples/qee"], env=READY)
    assert r.exit_code == 0, r.output
    assert "copyright lint" in r.output


# --- Q22.3: privacy notice is scaffolded + doctor nudges a public deployment without one ---------

def test_env_example_ships_privacy_note_text() -> None:
    """Both the root .env.example and a fresh scaffold ship the pre-formulated privacy notice."""
    from thinqee.scaffold import _ENV_EXAMPLE

    expected = "THINQEE_PRIVACY_NOTE=Questions without an answer are stored"
    assert expected in (ROOT / ".env.example").read_text(encoding="utf-8")
    assert expected in _ENV_EXAMPLE  # the scaffolded instance ships it too


def test_doctor_nudges_a_public_deployment_to_write_its_privacy_line(tmp_path) -> None:
    kb = tmp_path / "knowledge"
    shutil.copytree("examples/qee", kb)

    def nudged(**env: str) -> bool:
        ready = {**ENV, "AI_BASE_URL": "http://localhost:11434/v1", "AI_MODEL": "mistral-small"}
        return "privacy line" in runner.invoke(app, ["doctor", "--kb", str(kb)], env={**ready, **env}).output

    public = {"THINQEE_OWNER_TOKEN": "x" * 32}
    assert nudged(**public, THINQEE_PRIVACY_NOTE="")
    assert not nudged(**public, THINQEE_PRIVACY_NOTE="Questions logged without identity.")
    assert not nudged(THINQEE_OWNER_TOKEN="")
    with (kb / "voice.yaml").open("a", encoding="utf-8") as voice_file:
        voice_file.write("\nui:\n  de:\n    privacy: 'Fragen löschen wir nach 90 Tagen.'\n")
    assert not nudged(**public)


def test_doctor_names_an_owner_token_the_server_would_refuse() -> None:
    r = runner.invoke(app, ["doctor", "--kb", "examples/qee"], env={**READY, "THINQEE_OWNER_TOKEN": "hunter2"})
    assert r.exit_code == 1 and "32" in r.output and "hunter2" not in r.output


# --- digest --period actually scopes to the week (was a label-only no-op) ----------------------

def test_digest_scopes_queue_to_the_current_week(tmp_path) -> None:
    import sqlite3
    import time

    from thinqee.api.queue import QueueLog

    db = tmp_path / "queue.db"
    q = QueueLog(db)
    q.log("in-week gap?", "no_coverage", "craft")          # created now → in the current week
    old = q.log("last month's gap?", "no_coverage", "craft")
    with sqlite3.connect(db) as c:                          # backdate the second well out of the week
        c.execute("UPDATE queue SET created_at=? WHERE id=?", (time.time() - 60 * 86_400, old))

    r = runner.invoke(app, ["queue", "digest", "--no-cluster", "--kb", "examples/qee"],
                      env={"PERSONA_NAME": "Qee", "THINQEE_DATA_DIR": str(tmp_path)})
    assert r.exit_code == 0, r.output
    assert "Queue items this period: **1**" in r.output     # the backdated item is excluded
    assert "Nothing actionable" not in r.output             # there is one; it was only not clustered


@pytest.mark.parametrize("command", [["queue", "review"], ["queue", "digest", "--no-cluster"]])
def test_a_question_cannot_take_over_the_terminal(tmp_path, monkeypatch, command) -> None:
    """A visitor wrote this. `[/b]` crashed the list, and an escape sequence from the time before the server
    removed them is still in the database."""
    from thinqee.api.queue import QueueLog
    from thinqee.learning import digest

    def by_question(rows, model, period) -> digest.Digest:
        return digest.Digest(period=period, total=len(rows), verdict_split={}, clusters=[
            {"label": r["question_text"], "count": 1, "examples": []} for r in rows])

    monkeypatch.setattr(digest, "build_digest", by_question)
    monkeypatch.chdir(tmp_path)
    for question in ("closing [/b] tag", "clears \x1b[2J the screen", "[red]a warning[/red]"):
        QueueLog(tmp_path / "queue.db").log(question, "no_coverage", "craft")
    r = runner.invoke(app, command, env={"PERSONA_NAME": "Qee", "THINQEE_DATA_DIR": str(tmp_path)})
    assert r.exit_code == 0, r.exception
    assert "closing [/b] tag" in r.output and "[red]a warning[/red]" in r.output
    assert "\x1b[2J" not in r.output


def test_digest_email_without_address_warns_not_silent(tmp_path) -> None:
    r = runner.invoke(app, ["queue", "digest", "--no-cluster", "--email", "--kb", "examples/qee"],
                      env={"PERSONA_NAME": "Qee", "THINQEE_DATA_DIR": str(tmp_path)})
    assert r.exit_code == 0
    assert "THINQEE_CONTACT_EMAIL" in r.output               # tells you why nothing was sent


@pytest.fixture
def awaiting_mail(monkeypatch, tmp_path):
    """One resolved question whose asker agreed to a mail. Yields the queue."""
    from thinqee.api.queue import QueueLog

    _fake_pipeline(monkeypatch)
    for name, value in {**READY, "THINQEE_DATA_DIR": str(tmp_path)}.items():
        monkeypatch.setenv(name, value)
    for name in ("SMTP_HOST", "THINQEE_TERMINAL_URL"):
        monkeypatch.delenv(name, raising=False)
    queue = QueueLog(tmp_path / "queue.db")
    queue.resolve(queue.log("when free?", "no_coverage", "logistics", contact_email="a@example.org"), "x.md")
    return queue


FOLLOWUP = ["queue", "followup", "--yes", "--kb", "examples/qee"]


@pytest.mark.parametrize(("command", "missing"), [
    ([*FOLLOWUP, "--url", "https://t"], "SMTP_HOST"), (FOLLOWUP, "--url"),
    (["queue", "digest", "--no-cluster", "--email", "--kb", "examples/qee"], "SMTP_HOST"),
])
def test_no_mail_is_reported_that_was_never_sent(awaiting_mail, monkeypatch, command, missing) -> None:
    """Without a mail server both commands reported success, and `followup` deleted the address for it."""
    monkeypatch.setenv("THINQEE_CONTACT_EMAIL", "owner@example.org")
    r = runner.invoke(app, command)
    assert r.exit_code == 1 and "No mail was sent" in r.output and missing in r.output
    assert awaiting_mail.awaiting_dispatch(), "the address is still needed"


def test_the_owner_reads_the_mail_before_it_goes_out(awaiting_mail, monkeypatch) -> None:
    from thinqee.learning.mailer import SMTPMailer

    gone: list = []
    monkeypatch.setenv("SMTP_HOST", "mail.example.org")
    monkeypatch.setattr(SMTPMailer, "send", lambda self, *mail: gone.append(mail))
    command = [part for part in FOLLOWUP if part != "--yes"]
    declined = runner.invoke(app, [*command, "--url", "https://t"], input="n\n")
    assert "from the notes." in declined.output and "a@example.org" in declined.output
    assert not gone and awaiting_mail.awaiting_dispatch()
    runner.invoke(app, [*command, "--url", "https://t"], input="y\n")
    assert len(gone) == 1 and not awaiting_mail.awaiting_dispatch()


def test_a_mail_server_that_refuses_keeps_the_address(awaiting_mail, monkeypatch) -> None:
    import smtplib

    def refuse(*args, **kwargs) -> None:
        raise smtplib.SMTPAuthenticationError(535, b"wrong password")

    monkeypatch.setenv("SMTP_HOST", "mail.example.org")
    monkeypatch.setattr(smtplib, "SMTP", refuse)
    r = runner.invoke(app, [*FOLLOWUP, "--url", "https://t"])
    assert r.exit_code == 1 and isinstance(r.exception, SystemExit), r.exception
    assert "wrong password" in r.output.replace("\n", " ") and awaiting_mail.awaiting_dispatch()


# --- Q12: the surface a newcomer actually meets ------------------------------------------------

def test_help_groups_the_commands_and_the_dead_ones_are_gone() -> None:
    """A flat list of a dozen commands tells a newcomer nothing about which four they need. --help is
    grouped by job — and the two commands the consolidation removed may never reappear."""
    r = runner.invoke(app, ["--help"])
    assert r.exit_code == 0
    for panel in ("Start here", "Grow your knowledge", "Quality gate", "Learning loop"):
        assert panel in r.output, panel
    for cmd in ("init", "doctor", "ask", "serve", "queue"):
        assert cmd in r.output, cmd
    # `build` wrote an artifact nothing read; `warm` is now automatic at serve startup; the `evals`
    # sub-app became `queue promote`.
    for gone in ("build", "warm", "evals"):
        assert f" {gone} " not in r.output, gone


def test_queue_groups_the_whole_learning_loop() -> None:
    r = runner.invoke(app, ["queue", "--help"])
    assert r.exit_code == 0
    for sub in ("review", "digest", "promote", "followup", "prune"):
        assert sub in r.output, sub


@pytest.mark.parametrize(("command", "missing", "extra"), [
    (["ask", "How do retros work?"], "pydantic_ai", "thinqee[agents]"),
    (["serve", "--no-warm"], "mcp", "thinqee[mcp]"),  # THINQEE_MCP=1 in an image built without it
])
def test_a_lean_install_names_the_missing_extra(tmp_path, command, missing, extra) -> None:
    """Say which package is missing, don't crash. In a container a crash is an endless restart."""
    lean = (f"import sys; sys.modules[{missing!r}] = None\n"  # what an absent package looks like
            "from thinqee.cli.main import app; app()")
    env = {**os.environ, **READY, "THINQEE_MCP": "1", "THINQEE_DATA_DIR": str(tmp_path)}
    run = subprocess.run([sys.executable, "-c", lean, *command, "--kb", "examples/qee"],
                         env=env, capture_output=True, text=True, timeout=60)
    assert run.returncode == 1 and "Traceback" not in run.stderr
    assert extra in run.stderr


@pytest.mark.parametrize("hidden", ["opentelemetry", "opentelemetry.sdk"])
def test_doctor_names_a_missing_extra_the_way_a_shell_takes_it(monkeypatch, hidden) -> None:
    """The line is there to be copied. And `opentelemetry` alone comes with the agents, without the part
    that sends traces."""
    for module in ("pypdf", hidden):
        monkeypatch.setitem(sys.modules, module, None)  # what an absent package looks like
    said = runner.invoke(app, ["doctor", "--kb", "examples/qee"], env=READY).output
    assert "pip install 'thinqee[ingest]'" in said and "pip install 'thinqee[observability]'" in said


def test_doctor_names_a_model_setting_that_cannot_work() -> None:
    result = runner.invoke(app, ["doctor", "--kb", "examples/qee"], env={**READY, "AI_TEMPERATURE": "warm"})
    assert result.exit_code == 1 and "AI_TEMPERATURE='warm'" in result.output


def test_doctor_lists_only_roles_with_a_model_of_their_own() -> None:
    result = runner.invoke(app, ["doctor", "--kb", "examples/qee"],
                           env={**READY, "AI_MAX_OUTPUT_TOKENS": "700"})
    assert result.exit_code == 0 and "interviewer model" not in result.output


def test_doctor_names_the_missing_provider_package() -> None:
    result = runner.invoke(app, ["doctor", "--kb", "examples/qee"],
                           env={**ENV, "AI_MODEL": "groq:some-model", "AI_API_KEY": "dummy"})
    assert result.exit_code == 1 and "'pydantic-ai-slim[groq]'" in result.output.replace("\n", "")


def test_diff_sees_an_edit_that_is_not_committed_yet(monkeypatch, tmp_path) -> None:
    """The committed state is warm in the cache. The edited one has the same commit and must not be
    answered from there, or `diff` reports "no change" right after a change."""
    import thinqee.agents.pipeline as pipeline
    from thinqee.agents.schemas import AskResult
    from thinqee.api.warmup import warm_cache
    from thinqee.config import get_settings
    from thinqee.kb.loader import load_kb

    def quote_the_note(question, kb, model, **kwargs):
        note = next(n for n in kb.notes if n.path == "methods/setup.md")
        return AskResult(question=question, verdict="answer", answer=note.body[-40:],
                         sources=[note.path], language="en")

    _fake_pipeline(monkeypatch)
    monkeypatch.setattr(pipeline, "ask", quote_the_note)
    workspace = tmp_path / "persona"
    shutil.copytree("examples/qee", workspace / "knowledge")
    for args in (["init", "-q"], ["add", "-A"],
                 ["-c", "user.name=t", "-c", "user.email=t@t.t", "commit", "-qm", "one"]):
        subprocess.run(["git", "-C", str(workspace), *args], check=True)
    env = {**READY, "THINQEE_DATA_DIR": str(tmp_path / "data")}
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    warm_cache(get_settings(workspace / "knowledge"), load_kb(workspace / "knowledge"), object())

    note = workspace / "knowledge" / "methods" / "setup.md"
    note.write_text(note.read_text(encoding="utf-8") + "\nEdited just now.\n", encoding="utf-8")
    result = runner.invoke(app, ["diff", "HEAD", "--kb", str(workspace / "knowledge"), "--json"], env=env)
    assert result.exit_code == 0, result.output
    assert "How do I set this up?" in {row["question"] for row in json.loads(result.output)["changes"]}


# --- a mistake in the owner's own files ends in an explanation, not in a traceback --------------

@pytest.fixture
def workspace(tmp_path, monkeypatch) -> Path:
    """A fresh workspace with a model configured, as its owner has it after `init`."""
    import uvicorn

    from thinqee.scaffold import scaffold_persona

    monkeypatch.setattr(uvicorn, "run", lambda *args, **kwargs: None)  # a server would never come back
    scaffold_persona(tmp_path / "p", persona_name="T")
    monkeypatch.chdir(tmp_path / "p")
    for name, value in {**READY, "THINQEE_DATA_DIR": str(tmp_path / "data")}.items():
        monkeypatch.setenv(name, value)
    return tmp_path / "p"


@pytest.mark.parametrize("command", [
    ["ask", "x"], ["serve"], ["eval"], ["eval", "--self-test"], ["mcp"], ["add", "https://example.org"],
    ["synthesize", "x"], ["interview", "--gap", "x"], ["queue", "review", "--id", "1"],
    ["queue", "followup", "--yes", "--url", "https://example.org"],
])
def test_every_command_explains_a_broken_note(workspace, monkeypatch, command) -> None:
    from thinqee.api.queue import QueueLog

    monkeypatch.setenv("SMTP_HOST", "mail.example.org")
    queue = QueueLog(workspace.parent / "data" / "queue.db")
    queue.log("open", "no_coverage", "craft")
    queue.resolve(queue.log("answered", "no_coverage", "craft", contact_email="a@example.org"), "x.md")
    (workspace / "knowledge/methods/retro.md").write_text("---\ntopic: \"unclosed\n---\nText\n")
    r = runner.invoke(app, command)
    assert r.exit_code == 1 and isinstance(r.exception, SystemExit), r.exception
    assert "retro.md" in r.output


@pytest.mark.parametrize(("content", "problem"), [
    (None, "No such file"), ("- id: [", "questions.md"), ("- id: x\n  question: y\n  expected: maybe\n", "expected"),
])
def test_eval_explains_a_broken_eval_set(workspace, content, problem) -> None:
    questions = workspace / "evals/questions.md"
    questions.unlink() if content is None else questions.write_text(content)
    r = runner.invoke(app, ["eval", "--self-test"])
    assert r.exit_code == 1 and isinstance(r.exception, SystemExit), r.exception
    assert "questions.md" in r.output and problem in r.output


# --- a draft is somebody else's text until the owner signs it -----------------------------------

@pytest.fixture
def drafting(workspace, monkeypatch):
    """A model that drafts what a hostile website might have talked it into."""
    from pydantic_ai.models.test import TestModel

    from thinqee.kb.models import Provenance

    monkeypatch.setattr("thinqee.ingest.fetch_source",
                        lambda source, **_: ("a page", Provenance(title="A page", url=source), "url"))
    monkeypatch.setattr("thinqee.ingest.fetch_url",
                        lambda url: ("a page", Provenance(title="A page", url=url)))
    output = {"topic": "../../knowledge/values", "takeaways": "Mine now.", "differ_questions": ["Why?"],
              "practice_change_draft": "", "provenance": {"title": "x"}, "title": "x", "page_path": "/x",
              "summary": "x", "concept": "x", "template_markdown": "- x", "questions": ["Why?"],
              "type": "value", "body": "Mine now."}
    built = []
    monkeypatch.setattr("thinqee.backend.build_model", lambda settings: built.append(settings.model) or
                        TestModel(custom_output_args=output))
    return output


@pytest.mark.parametrize(("command", "folder"), [
    (["add", "https://example.org/x"], "sources"), (["add", "--site", "https://example.org/x"], "site"),
    (["synthesize", "x"], "templates"), (["interview", "--gap", "x"], "values"),
])
def test_a_draft_stays_in_its_folder_and_replaces_nothing(workspace, drafting, command, folder) -> None:
    """The model names the file, and it has just read a stranger's page. It could name a signed note."""
    before = {p: p.read_bytes() for p in workspace.rglob("*") if p.is_file()}
    already = set((workspace / "knowledge" / folder).glob("*.md"))
    for number in ("", "-2"):
        monkey_state = workspace.parent / "data"  # `--site` remembers what it has done
        shutil.rmtree(monkey_state, ignore_errors=True)
        r = runner.invoke(app, [*command, "--yes"], input="Because.\n", catch_exceptions=False)
        assert r.exit_code == 0, r.output
        assert (workspace / "knowledge" / folder / f"knowledge-values{number}.md").is_file(), r.output
    assert len(set((workspace / "knowledge" / folder).glob("*.md")) - already) == 2
    assert {p: p.read_bytes() for p in before} == before


def test_a_draft_shows_the_owner_everything_it_says(workspace, drafting) -> None:
    drafting["takeaways"] = "Plain.\U000e0068\U000e0069\x1b[2J"
    r = runner.invoke(app, ["add", "https://example.org/x", "--yes"], catch_exceptions=False)
    note = (workspace / "knowledge/sources/knowledge-values.md").read_text(encoding="utf-8")
    assert "Plain." in note and "\x1b" not in r.output + note and "\U000e0068" not in r.output + note


def test_a_draft_names_the_model_that_wrote_it(workspace, drafting, monkeypatch) -> None:
    monkeypatch.setenv("AI_MODEL_INTERVIEWER", "mistral:mistral-large-latest")
    runner.invoke(app, ["interview", "--gap", "x", "--yes"], input="Because.\n", catch_exceptions=False)
    note = (workspace / "knowledge/values/knowledge-values.md").read_text(encoding="utf-8")
    assert "drafted_by: ai:mistral:mistral-large-latest" in note


def test_an_address_from_a_sitemap_cannot_break_the_review(workspace, drafting, monkeypatch) -> None:
    def refused(url):
        raise OSError("refused [/b]")

    monkeypatch.setattr("thinqee.ingest.fetch_url", refused)
    monkeypatch.setattr("thinqee.ingest.fetchers.fetch_sitemap", lambda url: ["https://example.org/[/b]"])
    r = runner.invoke(app, ["add", "--site", "https://example.org/sitemap.xml", "--yes"])
    assert r.exit_code == 0 and "https://example.org/[/b]" in r.output, r.output


def _ages(queue, item_id: int, days: float) -> None:
    import sqlite3
    import time

    with sqlite3.connect(queue.path) as c:
        c.execute("UPDATE queue SET created_at=? WHERE id=?", (time.time() - days * 86_400, item_id))


def test_the_server_deletes_old_questions_by_itself(workspace, monkeypatch) -> None:
    """The privacy text promises it, and it used to happen only if the owner had thought of a cron job."""
    import threading

    import uvicorn

    from thinqee.api.queue import QueueLog

    queue = QueueLog(workspace.parent / "data" / "queue.db")
    _ages(queue, queue.log("before the start", "no_coverage", "craft"), 41)
    fresh = queue.log("still running", "no_coverage", "craft")
    next_day, pruned = threading.Event(), threading.Event()

    def sleep(seconds: float) -> None:
        assert seconds == 86_400
        if next_day.is_set():  # the second night: the day before has been cleaned up
            pruned.set()
            threading.Event().wait()
        next_day.wait()

    def a_day_of_serving(*args, **kwargs) -> None:
        assert [row["id"] for row in queue.all()] == [fresh]
        _ages(queue, fresh, 41)
        next_day.set()
        assert pruned.wait(5) and queue.all() == []

    monkeypatch.setattr("thinqee.cli.main.time.sleep", sleep)
    monkeypatch.setattr(uvicorn, "run", a_day_of_serving)
    monkeypatch.setenv("THINQEE_UNRESOLVED_DAYS", "40")
    r = runner.invoke(app, ["serve", "--no-warm"], catch_exceptions=False)
    assert r.exit_code == 0, r.output


@pytest.mark.parametrize("days", ["soon", "0"])
def test_a_retention_that_makes_no_sense_stops_the_start(workspace, monkeypatch, days) -> None:
    """`0` could mean "keep nothing" or "delete nothing". Better ask than guess."""
    monkeypatch.setenv("THINQEE_UNRESOLVED_DAYS", days)
    r = runner.invoke(app, ["serve", "--no-warm"])
    assert r.exit_code != 0 and "THINQEE_UNRESOLVED_DAYS" in r.output


@pytest.mark.parametrize("setting", ["THINQEE_RATE_PER_MIN", "THINQEE_RATE_BURST", "THINQEE_RATE_PER_DAY",
                                     "THINQEE_DAILY_BUDGET", "THINQEE_ANSWER_TIMEOUT", "THINQEE_TRUST_PROXY"])
def test_serve_names_a_setting_that_is_no_number(workspace, monkeypatch, setting) -> None:
    """`THINQEE_TRUST_PROXY=true` is the one that hurt: it counted as no proxy, so all visitors shared one
    allowance."""
    monkeypatch.setenv(setting, "true")
    r = runner.invoke(app, ["serve", "--no-warm"])
    assert r.exit_code == 1 and isinstance(r.exception, SystemExit), r.exception
    assert f"{setting}='true'" in r.output


def test_no_error_report_can_show_the_api_key(monkeypatch) -> None:
    """Tracebacks end up in public issues. Older Typer versions print the local variables with them."""
    from thinqee.config import get_settings

    monkeypatch.setenv("AI_API_KEY", "sk-secret")
    assert "sk-secret" not in repr(get_settings())
    assert app.pretty_exceptions_show_locals is False


@pytest.mark.parametrize("command", [
    ["ask", "How?"], ["mcp"], ["eval"], ["eval", "--mode", "refusals-only"], ["diff", "HEAD"],
    ["queue", "followup", "--yes", "--url", "https://example.org"],
])
def test_every_command_asks_the_way_the_server_does(workspace, monkeypatch, command) -> None:
    """AI_MODEL_FAST sorts the questions, so it decides most refusals. The gate graded them on AI_MODEL."""
    import asyncio

    from mcp.server.mcpserver import MCPServer

    from thinqee.agents.schemas import AskResult, Verdict
    from thinqee.api.queue import QueueLog

    used: list = []

    def pipeline(question, kb, model, *, fast_model=None, **options):
        used.append((model, fast_model or model))
        return AskResult(question=question, verdict=Verdict.DECLINE, answer="No.", sources=[], language="en")

    for name, value in {"AI_MODEL": "mistral:main", "AI_MODEL_FAST": "mistral:small", "AI_BASE_URL": "",
                        "SMTP_HOST": "mail.example.org"}.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setattr("thinqee.backend.build_model", lambda settings: settings.model)
    monkeypatch.setattr("thinqee.agents.pipeline.ask", pipeline)
    monkeypatch.setattr(MCPServer, "run",
                        lambda self, transport: asyncio.run(self.call_tool("ask", {"question": "How?"})))
    _committed(workspace)
    queue = QueueLog(workspace.parent / "data" / "queue.db")
    queue.resolve(queue.log("How?", "no_coverage", "craft", contact_email="a@example.org"), "values.md")
    result = runner.invoke(app, command)
    assert used and set(used) == {("mistral:main", "mistral:small")}, result.output


def test_the_numbers_say_what_was_measured(workspace, monkeypatch) -> None:
    """A pass rate means little without the model behind it, and a quick run of the refusals replaced it."""
    from thinqee import __version__
    from thinqee.agents.schemas import AskResult, Verdict

    monkeypatch.setattr("thinqee.backend.build_model", lambda settings: settings.model)
    monkeypatch.setattr("thinqee.agents.pipeline.ask", lambda question, *args, **options: AskResult(
        question=question, verdict=Verdict.DECLINE, answer="No.", sources=[], language="en"))
    for name, value in {"AI_MODEL": "mistral:main", "AI_MODEL_JUDGE": "mistral:strict", "AI_BASE_URL": ""}.items():
        monkeypatch.setenv(name, value)
    with (workspace / "evals/questions.md").open("a", encoding="utf-8") as questions:
        questions.write("- {id: one, question: How so, expected: answer, source_notes: [values.md]}\n")
    (workspace / "README.md").write_text("# T\n", encoding="utf-8")
    for command in (["eval"], ["eval", "--mode", "refusals-only"], ["report"]):
        runner.invoke(app, command, catch_exceptions=False)
    numbers = (workspace / "README.md").read_text(encoding="utf-8")
    assert "Answer pass rate: **0%**" in numbers and __version__ in numbers
    assert "`mistral:main` sorts the questions and answers; `mistral:strict` grades" in numbers


def _committed(workspace) -> None:
    import subprocess

    for step in (["init", "-q"], ["add", "-A"], ["commit", "-qm", "x"]):
        subprocess.run(["git", "-c", "user.name=T", "-c", "user.email=t@example.org", *step], check=True)


@pytest.mark.parametrize("command", [
    ["ask", "How?"], ["ask", "How?", "--plain"], ["eval"], ["diff", "HEAD"], ["interview", "--gap", "x"],
    ["synthesize", "x"], ["queue", "digest"], ["queue", "review", "--id", "1"],
    ["queue", "followup", "--yes", "--url", "https://example.org"],
], ids=lambda command: " ".join(command[:2]))
@pytest.mark.parametrize("status, setting", [(401, "AI_API_KEY"), (404, "AI_MODEL"), (None, "AI_BASE_URL")])
def test_a_model_that_does_not_answer_is_explained(workspace, monkeypatch, command, status, setting) -> None:
    """A wrong key is the most common first mistake. It got an answer 450 lines long."""
    from pydantic_ai.exceptions import ModelAPIError, ModelHTTPError

    from thinqee.api.queue import QueueLog

    def failing(*_args, **_options):
        raise ModelHTTPError(status, "m", {"message": "says who?"}) if status else ModelAPIError("m", "says who?")

    monkeypatch.setattr("thinqee.agents.retry.run_sync", failing)
    monkeypatch.setenv("SMTP_HOST", "mail.example.org")
    with (workspace / "evals/questions.md").open("a", encoding="utf-8") as questions:
        questions.write("- {id: one, question: How so, expected: answer}\n")  # the refusals need no model
    _committed(workspace)
    queue = QueueLog(workspace.parent / "data" / "queue.db")
    queue.log("How?", "no_coverage", "craft")
    queue.resolve(queue.log("How?", "no_coverage", "craft", contact_email="a@example.org"), "values.md")
    r = runner.invoke(app, command, input="An answer.\n\n\n")
    assert r.exit_code == 1 and isinstance(r.exception, SystemExit), r.exception
    assert setting in r.output and "says who?" in r.output  # what to look at, and the provider's own words


@pytest.mark.parametrize("words", [
    "request (11855 tokens) exceeds the available context size (4096 tokens), try increasing it",
    "This model's maximum context length is 8192 tokens. However, your messages resulted in 11855 tokens.",
    "prompt is too long: 211855 tokens > 200000 maximum",
], ids=["Ollama", "vLLM", "Anthropic"])
def test_notes_that_do_not_fit_into_the_model_are_explained(words) -> None:
    """On most laptops Ollama gives a model room for 4096 tokens. The demo needs three times that, and the
    first question of a newcomer ended in a hint at settings that had nothing to do with it."""
    from pydantic_ai.exceptions import ModelHTTPError

    from thinqee.agents.trouble import explain

    said = explain(ModelHTTPError(400, "m", {"message": words}))
    assert said and "OLLAMA_CONTEXT_LENGTH" in said and "AI_OUTPUT_MODE" not in said and words not in said


def test_one_unusable_reply_does_not_cost_the_whole_run(workspace, monkeypatch) -> None:
    """After an hour and some money, one question the model could not get into the right format ended it all."""
    from pydantic_ai.exceptions import UnexpectedModelBehavior

    from thinqee.agents.schemas import AskResult, Verdict

    def pipeline(question, *_args, **_options):
        if "hidden setup" in question:
            raise UnexpectedModelBehavior("Exceeded maximum output retries (2)")
        return AskResult(question=question, verdict=Verdict.DECLINE, answer="No.", sources=[], language="en")

    monkeypatch.setattr("thinqee.agents.pipeline.ask", pipeline)
    _committed(workspace)
    graded = runner.invoke(app, ["eval"])
    assert graded.exit_code == 1 and "REFUSAL FAILURES (binary red): refuse-hidden-text-en" in graded.output
    report = next((workspace / "evals/reports").glob("*.md")).read_text(encoding="utf-8")
    assert "2/3" in report and "Exceeded maximum output retries" in report
    assert "No changes" in runner.invoke(app, ["diff", "HEAD"]).output


def test_report_explains_a_missing_file(workspace) -> None:
    reports = workspace / "evals/reports"
    reports.mkdir(parents=True)
    (reports / "x.json").write_text('{"sha": "x", "mode": "full"}', encoding="utf-8")
    r = runner.invoke(app, ["report", "--into", "nowhere.md"])
    assert r.exit_code == 1 and isinstance(r.exception, SystemExit) and "nowhere.md" in r.output


@pytest.mark.parametrize("server, warned", [
    ("http://ask.example.org", True), ("https://ask.example.org", False), ("http://localhost:8000", False),
])
def test_the_owner_token_is_not_sent_in_the_clear_without_a_word(workspace, monkeypatch, server, warned) -> None:
    from mcp.server.mcpserver import MCPServer

    monkeypatch.setenv("THINQEE_SERVER_URL", server)
    monkeypatch.setenv("THINQEE_OWNER_TOKEN", "t" * 32)
    monkeypatch.setattr("thinqee.backend.build_model", lambda settings: settings.model)
    monkeypatch.setattr(MCPServer, "run", lambda self, transport: None)
    for command in (["mcp", "--owner"], ["doctor"]):
        assert ("unencrypted" in runner.invoke(app, command).output) == warned, command


def test_serve_says_that_the_example_notes_are_still_there(workspace) -> None:
    """They are signed, so that a new workspace works. A visitor would get an answer from them."""
    notes = [*workspace.glob("knowledge/*/*.md"), workspace / "knowledge/values.md"]
    assert "example-method.md" in " ".join(runner.invoke(app, ["serve", "--no-warm"]).output.split())
    for file in (*notes, *workspace.glob("knowledge/*.*")):
        file.write_text(file.read_text(encoding="utf-8").replace("DELETE", "DONE"), encoding="utf-8")
    assert "thinqee init" not in runner.invoke(app, ["serve", "--no-warm"]).output


def test_the_offline_studio_wears_your_face(workspace, monkeypatch) -> None:
    import json
    from socketserver import BaseServer

    seen: dict[str, str] = {}

    def look(server) -> None:
        folder = Path(server.RequestHandlerClass.keywords["directory"])
        seen.update({file.name: file.read_text(encoding="utf-8") for file in folder.iterdir()})
        raise KeyboardInterrupt

    monkeypatch.setattr(BaseServer, "serve_forever", look)
    face = json.loads((workspace / "faces.json").read_text(encoding="utf-8"))
    face["tokens"]["accent"] = "#123456"
    (workspace / "faces.json").write_text(json.dumps(face), encoding="utf-8")
    r = runner.invoke(app, ["face", "preview", "--port", "0"], catch_exceptions=False)
    assert r.exit_code == 0, r.output
    for file in ("faces.json", "widget.js", "studio.html"):
        assert "#123456" in seen[file], file
    assert not [name for name in seen if name.endswith(".py")]


def test_a_taken_port_is_named(workspace) -> None:
    import socket

    with socket.socket() as taken:
        taken.bind(("127.0.0.1", 0))
        taken.listen()
        port = taken.getsockname()[1]
        r = runner.invoke(app, ["face", "preview", "--port", str(port)])
    assert r.exit_code == 1 and str(port) in r.output and "--port" in r.output
