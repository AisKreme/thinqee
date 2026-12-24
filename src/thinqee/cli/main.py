# SPDX-License-Identifier: Apache-2.0
"""thinqee CLI — persona-agnostic entry point.

The whole surface, grouped as it appears in ``--help``:

* **Start here** — ``init`` · ``doctor`` · ``ask`` · ``serve``. That is the golden path; nothing else
  is required to run a persona.
* **Grow your knowledge** — ``interview`` · ``add`` · ``synthesize`` (they all end in an *unsigned*
  draft you sign by hand).
* **Quality gate** — ``eval`` · ``report``.
* **Learning loop** — ``queue`` (review · digest · promote · followup · prune).
* **Face** / **Integrations** — ``face`` · ``mcp``.

Deliberately absent (Slice Q12): ``build`` (it wrote an artifact nothing read; ``ask``/``serve``/``eval``
validate the KB themselves) and ``warm`` (``serve`` warms the chip cache at startup).
"""

from __future__ import annotations

import datetime
import time
from pathlib import Path
from typing import Any

import typer
from rich import box
from rich.console import Console
from rich.live import Live
from rich.markup import escape
from rich.panel import Panel
from rich.table import Table
from rich.text import Text
from typer.core import TyperGroup

from thinqee import __version__
from thinqee.config import ConfigError, get_settings
from thinqee.kb.loader import KBValidationError, load_kb, unfinished_files

# The --help panels. A flat list of a dozen commands tells a newcomer nothing about which four they
# actually need; these group them by the job they do.
_START, _GROW = "Start here", "Grow your knowledge"
_GATE, _LOOP, _EXTRA = "Quality gate", "Learning loop", "Face & integrations"

console = Console()
err_console = Console(stderr=True)


class _Commands(TyperGroup):
    """All commands. Whatever the owner can put right (a broken note, a wrong setting) ends in one
    message that says what it is. A traceback is for bugs."""

    def invoke(self, ctx) -> Any:
        try:
            return super().invoke(ctx)
        except KBValidationError as exc:
            err_console.print(f"[bold red]Cannot load knowledge base.[/bold red]\n{escape(str(exc))}")
        except ConfigError as exc:
            err_console.print(f"[bold red]{escape(str(exc))}[/bold red]")
        except Exception as exc:
            if not _say_why_the_model_failed(exc):
                raise
        raise typer.Exit(code=1)


def _say_why_the_model_failed(exc: Exception) -> bool:
    """What to look at, then the provider's own words. False for an error that is none of the model's."""
    from thinqee.agents.trouble import explain
    from thinqee.text import printable

    if (reason := explain(exc)) is None:
        return False
    err_console.print(f"[bold red]{escape(reason)}[/bold red]\n[dim]{escape(printable(str(exc)))}[/dim]")
    return True


app = typer.Typer(
    name="thinqee",
    cls=_Commands,
    help="An honest, cite-or-abstain persona engine. Point it at a signed knowledge base.",
    no_args_is_help=True,
    add_completion=True,  # Typer's own shell-completion install/show commands (--install-completion)
    pretty_exceptions_show_locals=False,  # an older Typer shows them by default, and with them the API key
)


def _version_callback(value: bool) -> None:
    if not value:
        return
    line = f"thinqee {__version__}"
    # Append the resolvable KB's commit SHA + prompt version when one is present, so `--version` is
    # copy-pasteable into a bug report ("which corpus, which prompts") — silent when no KB is around.
    try:
        settings = get_settings()
        kb = load_kb(settings.kb_path, persona_name=settings.persona_name,
                     prompt_version=settings.prompt_version)
        line += f" · kb {kb.manifest.kb_commit_sha} · prompt {settings.prompt_version}"
    except Exception:  # noqa: BLE001 — --version must never fail because a KB is missing/invalid
        pass
    console.print(line)
    raise typer.Exit()


@app.callback()
def _root(
    _version: bool = typer.Option(
        False, "--version", callback=_version_callback, is_eager=True, help="Show version and exit."
    ),
) -> None:
    """thinqee — the persona is config, not code."""
    # Never crash on a glyph the terminal can't encode (a C-locale/ASCII stream): degrade to '?'.
    # Qee's kaomoji still switch to their ASCII fallback separately; this guards persona text too.
    import sys

    for stream in (sys.stdout, sys.stderr):
        try:
            # reconfigure() exists on TextIOWrapper (the usual console streams) but not on the
            # abstract TextIO type; the except guards the streams that lack it (e.g. a redirect).
            stream.reconfigure(errors="replace")  # type: ignore[attr-defined]
        except (AttributeError, ValueError):
            pass

    # Load a .env from the working directory (walking up) so keys/config never need to be
    # exported by hand. usecwd=True is essential: without it, an installed package would search
    # next to its own files instead of the user's project.
    from dotenv import find_dotenv, load_dotenv

    load_dotenv(find_dotenv(usecwd=True, raise_error_if_not_found=False))


@app.command(rich_help_panel=_START)
def init(
    directory: Path = typer.Argument(Path("."), help="Where to scaffold the persona instance."),
    name: str = typer.Option("unnamed", "--name", help="PERSONA_NAME for this instance."),
    deploy: bool = typer.Option(False, "--deploy",
                                help="Also scaffold Dockerfile/compose/Caddyfile (PyPI install)."),
) -> None:
    """Scaffold an empty persona instance (knowledge/ + prompts/ + evals/ + .env)."""
    from thinqee.scaffold import scaffold_persona

    created = scaffold_persona(directory, persona_name=name, deploy=deploy)
    console.print(
        Panel.fit(
            f"Scaffolded persona [bold]{name}[/bold] in [cyan]{directory}[/cyan] "
            f"({created} files).\n\n"
            "Next steps:\n"
            "  1. [bold]cp .env.example .env[/bold] and configure a model "
            "(Option A = keyless local Ollama)\n"
            "  2. Replace the DELETE-ME example notes in [cyan]knowledge/[/cyan] with your own\n"
            "  3. [bold]thinqee ask \"…\"[/bold]  (no build step — the notes ARE the build)\n"
            "  4. [bold]thinqee eval --mode refusals-only[/bold] (your fork ships with a conscience)\n"
            "  5. [bold]thinqee serve[/bold] when you want it on the web\n\n"
            + ("[dim]Deploy files written (Dockerfile · docker-compose.yml · Caddyfile) — "
               "[/dim][bold]docker compose up -d api[/bold][dim].[/dim]\n"
               if deploy else
               "[dim]Add [/dim][bold]--deploy[/bold][dim] to also scaffold a Dockerfile + compose + "
               "Caddyfile.[/dim]\n")
            + "[dim]Team? A knowledge maintainer needs only a browser — see [/dim]"
              "[bold]https://github.com/AisKreme/thinqee/blob/main/docs/collaboration.md[/bold]"
              "[dim]; CODEOWNERS is your sign-off gate.[/dim]\n"
            + "[dim]Stuck? [/dim][bold]thinqee doctor[/bold][dim] checks every one of those in 5 seconds.[/dim]",
            title="thinqee init",
        )
    )


@app.command(rich_help_panel=_START)
def doctor(
    kb_path: Path | None = typer.Option(None, "--kb", help="Override THINQEE_KB_PATH."),
) -> None:
    """Preflight the install: .env, backend, endpoint, KB, chips/voice, face, extras, data dir."""
    from thinqee.cli.doctor import run_doctor

    raise typer.Exit(code=run_doctor(kb_path))


def _lint_or_exit(kb) -> None:
    """The copyright lint + retrieval-ladder watch that used to gate ``build``.

    ``build`` is gone (it wrote an artifact nothing read), but these two checks were real, so they
    moved to the commands that actually matter: here, in front of ``serve`` and ``eval``, and as a
    section of ``doctor``. A lint error stops the command; a ladder warning is printed and continues.
    """
    from thinqee.kb.lint import copyright_lint, ladder_watch

    errors = copyright_lint(kb)
    if errors:
        joined = "\n".join(f"  - {escape(e)}" for e in errors)
        err_console.print(f"[bold red]Copyright lint failed.[/bold red]\n{joined}")
        raise typer.Exit(code=1)
    for warning in ladder_watch(kb):
        err_console.print(f"[yellow]Size of the knowledge base:[/yellow] {escape(warning)}")


def _face_text(faces, state: str, name: str, accent: str, ascii_only: bool) -> Text:
    """Qee's kaomoji echo (in the accent) beside the persona name — the line above the Zettel."""
    from thinqee.face.terminal import kaomoji

    return Text.assemble((kaomoji(faces, state, ascii_only=ascii_only), f"bold {accent}"),
                         ("  ", ""), (name, "dim"))


def _run_with_thinking(run, faces, name: str, accent: str, ascii_only: bool):
    """Run ``run()`` in a thread while the thinking scan animates (TTY only); return its result."""
    import threading

    from thinqee.face.terminal import scan_frames

    holder: dict = {}

    def worker() -> None:
        try:
            holder["result"] = run()
        except Exception as exc:  # surfaced by the caller as the error face
            holder["error"] = exc

    thread = threading.Thread(target=worker)
    thread.start()
    if console.is_terminal:
        frames = scan_frames(faces, ascii_only=ascii_only)
        with Live(console=console, refresh_per_second=6, transient=True) as live:
            i = 0
            while thread.is_alive():
                live.update(Text.assemble((frames[i % len(frames)], f"bold {accent}"),
                                          ("  ", ""), (name, "dim")))
                thread.join(timeout=0.6)
                i += 1
    thread.join()
    if "error" in holder:
        raise holder["error"]
    return holder["result"]


# Verdict → process exit code, so a script can branch on the outcome ($?): 0 answered, 3 no coverage,
# 4 declined. 1 stays reserved for real errors (bad KB, model/network failure). Documented in README.
_EXIT_FOR_VERDICT = {"answer": 0, "no_coverage": 3, "decline": 4}
# The answer panel never grows past this many columns — a wall-to-wall box on a wide terminal is hard
# to read; prose wants a measured line length.
_MAX_PANEL_WIDTH = 100


def _stdout_is_tty() -> bool:
    """Whether stdout is an interactive terminal. Factored out so tests can force either branch
    (a CliRunner is never a real TTY, yet the decorated view must still be exercised)."""
    return console.is_terminal


@app.command(rich_help_panel=_START)
def ask(
    question: list[str] | None = typer.Argument(
        None, help="The question — quotes optional; the words are joined. Omit for a REPL (TTY)."),
    kb_path: Path | None = typer.Option(None, "--kb", help="Override THINQEE_KB_PATH."),
    as_json: bool = typer.Option(False, "--json", help="Emit the raw AskResult schema."),
    plain: bool = typer.Option(False, "--plain", help="Answer text only — no face, no panel."),
    perspective: bool = typer.Option(False, "--perspective", help="Perspectives mode (positions only)."),
    verbose: bool = typer.Option(False, "--verbose", "-v",
                                 help="Also show the model, language, and latency."),
) -> None:
    """Ask the persona a question — cite-or-abstain, in voice.

    Quotes are optional: ``thinqee ask how do you run retros`` works. With no question and a terminal,
    it opens a tiny REPL (question↵answer; Ctrl-D to quit). Exit code follows the verdict (0/3/4).
    """
    joined = " ".join(question).strip() if question else ""

    settings = get_settings(kb_path)
    kb = load_kb(settings.kb_path, persona_name=settings.persona_name,
                 prompt_version=settings.prompt_version)
    answer = _pipeline(settings, _load_model_or_exit(settings))

    # No question: drop into the REPL when we have a terminal (and aren't piping machine output);
    # otherwise it's a scripting mistake — say so and fail, don't hang waiting on a pipe.
    if not joined:
        if _stdout_is_tty() and not as_json and not plain:
            _repl(settings, kb, answer, perspective=perspective, verbose=verbose)
            raise typer.Exit(code=0)
        err_console.print("[bold red]Ask a question:[/bold red] " + escape('thinqee ask "…"'))
        raise typer.Exit(code=1)

    verdict = _ask_once(joined, settings, kb, answer, as_json=as_json, plain=plain,
                        perspective=perspective, verbose=verbose)
    raise typer.Exit(code=_EXIT_FOR_VERDICT.get(verdict, 0))


def _ask_once(question: str, settings, kb, answer, *, as_json: bool, plain: bool,
              perspective: bool, verbose: bool) -> str:
    """Run one question and render it. Returns the verdict string (for the exit-code mapping)."""
    import time

    def run():
        return answer(question, kb, mode="perspective" if perspective else "qa")

    # stdout is not a terminal (a pipe/file) → behave as --plain: no face, no panel, no Rich box.
    # --json is unaffected: it stays byte-stable for machines regardless of where it's piped.
    effective_plain = plain or (not as_json and not _stdout_is_tty())
    decorate = not as_json and not effective_plain

    faces = name = accent = ascii_only = None
    started = time.perf_counter()
    if decorate:
        from thinqee.face.schema import load_faces
        from thinqee.face.terminal import use_ascii

        faces = load_faces(kb_path=settings.kb_path)  # a persona's own faces.json wins (Q6.5)
        accent, name = faces.tokens.accent, settings.persona_name
        ascii_only = use_ascii(console.encoding)
        try:
            result = _run_with_thinking(run, faces, name, accent, ascii_only)
        except Exception as exc:
            console.print(_face_text(faces, "error", name, accent, ascii_only))
            if not _say_why_the_model_failed(exc):
                err_console.print(f"[bold red]{escape(str(exc))}[/bold red]")
            raise typer.Exit(code=1)
    else:
        # --json/--plain used to run with no guard: a model/network error dumped a raw traceback.
        # Mirror the decorated path — a clean one-line error on stderr and a plain exit 1.
        try:
            result = run()
        except Exception as exc:
            if not _say_why_the_model_failed(exc):
                err_console.print(f"[bold red]{escape(str(exc))}[/bold red]")
            raise typer.Exit(code=1)
    elapsed = time.perf_counter() - started

    verdict = getattr(result.verdict, "value", result.verdict)
    if as_json:
        console.print_json(result.model_dump_json())
    elif effective_plain:
        console.print(result.answer, markup=False, highlight=False)
    else:
        _render_panel(result, settings, faces, name, accent, ascii_only,
                      verbose=verbose, elapsed=elapsed)
    return verdict


def _render_panel(result, settings, faces, name, accent, ascii_only, *,
                  verbose: bool, elapsed: float) -> None:
    """The decorated human view: the kaomoji echo + the answer Zettel (sources/templates/metadata)."""
    from thinqee.face.terminal import STATE_FOR_VERDICT

    verdict = getattr(result.verdict, "value", result.verdict)
    verdict_style = {"answer": "green", "decline": "yellow", "no_coverage": "cyan"}.get(verdict, "white")
    console.print(_face_text(faces, STATE_FOR_VERDICT.get(verdict, "answered"), name, accent, ascii_only))
    body = escape(result.answer)
    refs = []
    if result.sources:
        refs.append("→ sources: " + ", ".join(result.sources))
    if result.template_refs:
        refs.append("→ templates: " + ", ".join(result.template_refs))
    if refs:
        body += "\n\n" + "\n".join(f"[dim]{escape(r)}[/dim]" for r in refs)
    # Q6.7: the model/language/latency line is diagnostic noise by default — only under --verbose.
    subtitle = None
    if verbose:
        language = getattr(result.language, "value", result.language)
        subtitle = f"[dim]{escape(settings.model_id)} · {language} · {elapsed * 1000:.0f} ms[/dim]"
    console.print(Panel(body, box=box.SQUARE, border_style=verdict_style, subtitle=subtitle,
                        width=min(console.width, _MAX_PANEL_WIDTH)))


def _repl(settings, kb, answer, *, perspective: bool, verbose: bool) -> None:
    """A deliberately thin ask↵answer loop for a terminal — no history, no state. Ctrl-D / Ctrl-C quits."""
    console.print(f"[dim]{escape(settings.persona_name)} — ask away. Ctrl-D to quit.[/dim]")
    while True:
        try:
            question = console.input("[bold]› [/bold]").strip()
        except (EOFError, KeyboardInterrupt):
            console.print("\n[dim]bye.[/dim]")
            return
        if not question:
            continue
        try:
            _ask_once(question, settings, kb, answer, as_json=False, plain=False,
                      perspective=perspective, verbose=verbose)
        except typer.Exit:
            # A single failed answer (model/network error → Exit 1) must return to the prompt,
            # not kill the whole session. The error face + stderr line were already shown.
            continue


def _load_model_or_exit(settings):
    try:
        from thinqee.backend import build_model
    except ImportError:
        err_console.print(
            "[bold red]The agents are not installed.[/bold red] "
            "Install with:  " + escape("pip install 'thinqee[agents]'")
        )
        raise typer.Exit(code=1)
    return build_model(settings)


def _fast_model_or(settings, model):
    """The gatekeeper's model: the already-built ``model`` unless AI_MODEL_FAST asks for a cheaper one
    (ADR-016). ``for_fast()`` is ``self`` when unset, so we don't build a second model needlessly."""
    fast_settings = settings.for_fast()
    return model if fast_settings is settings else _load_model_or_exit(fast_settings)


def _pipeline(settings, model):
    """``(question, kb, **options)`` answered the way the server does it, for every command that asks. The
    eval gate has to grade what visitors get, and the gatekeeper declines most of what must be declined."""
    from thinqee.agents.pipeline import ask

    fast_model = _fast_model_or(settings, model)

    def answer(question: str, kb, **options):
        return ask(question, kb, model, override_dir=settings.prompts_dir, fast_model=fast_model, **options)

    return answer


def _write_draft_or_reject(kb_path: Path, folder: str, topic: str, content: str, *,
                           yes: bool, kind: str) -> Path | None:
    from thinqee.kb.models import draft_path
    from thinqee.text import printable

    target = kb_path / draft_path(kb_path, folder, topic)
    content = printable(content)  # the owner signs what is on the screen, so nothing else may be in it
    console.print(Panel(escape(content), title=f"draft · {kind} · {target.name}", subtitle="[dim]unsigned[/dim]"))
    if not yes and not typer.confirm("Write this draft (still unsigned)?", default=True):
        console.print("[yellow]Rejected — nothing written.[/yellow]")
        return None
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    console.print(
        Panel.fit(
            f"Wrote [cyan]{escape(str(target))}[/cyan] (signed: false).\n"
            "Review it, set [bold]signed: true[/bold] when you'd defend every line, then commit.",
            title="draft saved",
        )
    )
    return target


def _distill_one(source: str, notes: str | None, settings, kb, model, *, yes: bool) -> str:
    """Fetch → distil → review one source. Returns 'written' | 'skipped' | 'rejected'."""
    from thinqee.agents.librarian import distill, to_source_note
    from thinqee.ingest import fetch_source

    try:
        text, provenance, kind = fetch_source(source, notes=notes)
    except Exception as exc:  # network / file / parse errors
        err_console.print(f"[yellow]Could not fetch {escape(source)}:[/yellow] {escape(str(exc))}")
        return "skipped"
    if text is None and kind != "book":
        err_console.print(f"[yellow]No extractable text ({kind}, possibly scanned) — "
                          f"skipped {escape(source)}.[/yellow]")
        return "skipped"

    draft = distill(text, provenance, kb, model, override_dir=settings.prompts_dir)
    written = _write_draft_or_reject(settings.kb_path, "sources", draft.topic, to_source_note(draft),
                                     yes=yes, kind="source")
    return "written" if written is not None else "rejected"


def _batch_sources(path: Path) -> list[str]:
    """A directory → its *.pdf files; a text file → one source per non-empty, non-# line."""
    if path.is_dir():
        return [str(p) for p in sorted(path.rglob("*.pdf"))]
    return [ln.strip() for ln in path.read_text(encoding="utf-8").splitlines()
            if ln.strip() and not ln.lstrip().startswith("#")]


def _statefile(data_dir: Path, kind: str, key: str) -> Path:
    """A resume state file whose name is stable across processes. Python's ``hash()`` is salted per
    process (PYTHONHASHSEED), so a ``hash()``-named file could never be found on a later run — the
    resume simply never worked. A content hash (sha256) is stable, so re-running resumes correctly."""
    import hashlib

    digest = hashlib.sha256(key.encode("utf-8")).hexdigest()[:12]
    return data_dir / f"{kind}-{digest}.json"


def _review_loop(items, per_item, *, state_file: Path) -> None:
    """Review items one at a time; a state file lets you stop and resume (shared by --batch/--site)."""
    import json

    state_file.parent.mkdir(parents=True, exist_ok=True)
    done = set(json.loads(state_file.read_text()) if state_file.exists() else [])
    counts = {"written": 0, "skipped": 0, "rejected": 0}
    remaining = [s for s in items if s not in done]
    console.print(f"[cyan]review:[/cyan] {len(remaining)} of {len(items)} "
                  f"({len(done)} already done). Ctrl-C to stop; re-run to resume.")
    for i, item in enumerate(remaining, 1):
        console.print(f"\n[dim]({i}/{len(remaining)})[/dim] {escape(item)}")
        counts[per_item(item)] += 1
        done.add(item)
        state_file.write_text(json.dumps(sorted(done)), encoding="utf-8")
    console.print(f"\n[green]done[/green] — {counts}. State: {state_file}")


def _site_distill_one(url: str, settings, model, *, yes: bool) -> str:
    """Fetch one of the owner's OWN pages → factual site-note under knowledge/site/ (Q4.2)."""
    from thinqee.agents.librarian import site_distill, to_site_note
    from thinqee.ingest import fetch_url

    try:
        text, _prov = fetch_url(url)
    except Exception as exc:  # network / parse errors
        err_console.print(f"[yellow]Could not fetch {escape(url)}:[/yellow] {escape(str(exc))}")
        return "skipped"
    if not text:
        err_console.print(f"[yellow]No extractable text — skipped {escape(url)}.[/yellow]")
        return "skipped"
    draft = site_distill(text, url, model, override_dir=settings.prompts_dir)
    written = _write_draft_or_reject(settings.kb_path, "site", draft.topic, to_site_note(draft),
                                     yes=yes, kind="site")
    return "written" if written is not None else "rejected"


@app.command(rich_help_panel=_GROW)
def add(
    source: str | None = typer.Argument(None, help="A URL, a local .pdf path, or a book title."),
    notes: str | None = typer.Option(None, "--notes", help="Your own notes/quotes (for a book)."),
    batch: Path | None = typer.Option(None, "--batch", help="A directory of PDFs or a list file — resumable."),
    site: str | None = typer.Option(None, "--site", help="A page URL or sitemap URL — distil the owner's OWN pages into site-notes."),
    kb_path: Path | None = typer.Option(None, "--kb", help="Override THINQEE_KB_PATH."),
    yes: bool = typer.Option(False, "--yes", "-y", help="Write without interactive review."),
) -> None:
    """Distil a source into an unsigned draft-note. Sources → knowledge/sources/; --site → knowledge/site/.

    With --batch (PDFs/list) or a --site sitemap, review one at a time; a state file lets you stop and
    resume (the 50-page reality, snackable in 30-min blocks).
    """
    settings = get_settings(kb_path)
    kb = load_kb(settings.kb_path, persona_name=settings.persona_name, strict=False)
    model = _load_model_or_exit(settings.for_librarian())  # AI_MODEL_LIBRARIAN (Q26), else the default

    if site is not None:  # Q4.2 — the owner's own pages, factually, into the site lane
        from thinqee.ingest.fetchers import fetch_sitemap

        is_sitemap = site.lower().endswith(".xml") or "sitemap" in site.lower()
        try:
            urls = fetch_sitemap(site) if is_sitemap else [site]
        except Exception as exc:
            err_console.print(f"[bold red]Could not read {escape(site)}:[/bold red] {escape(str(exc))}")
            raise typer.Exit(code=1)
        if not urls:
            err_console.print("[yellow]No page URLs found.[/yellow]")
            return
        _review_loop(urls, lambda u: _site_distill_one(u, settings, model, yes=yes),
                     state_file=_statefile(settings.data_dir, "site", site))
        return

    if batch is None:
        if not source:
            err_console.print("[bold red]Pass a source, --batch <dir|list.txt>, or --site <url>.[/bold red]")
            raise typer.Exit(code=1)
        _distill_one(source, notes, settings, kb, model, yes=yes)
        return

    _review_loop(_batch_sources(batch), lambda s: _distill_one(s, None, settings, kb, model, yes=yes),
                 state_file=_statefile(settings.data_dir, "batch", str(batch.resolve())))


@app.command(rich_help_panel=_GROW)
def synthesize(
    concepts: list[str] = typer.Argument(..., help="One or more concept names to synthesize into a template."),
    kb_path: Path | None = typer.Option(None, "--kb", help="Override THINQEE_KB_PATH."),
    yes: bool = typer.Option(False, "--yes", "-y", help="Write without interactive review."),
) -> None:
    """Synthesize an original owner-format template from concepts, under knowledge/templates/."""
    settings = get_settings(kb_path)
    kb = load_kb(settings.kb_path, persona_name=settings.persona_name, strict=False)
    model = _load_model_or_exit(settings.for_librarian())  # synthesis is librarian work (Q26)

    from thinqee.agents.librarian import synthesize as run_synthesize
    from thinqee.agents.librarian import to_template_note

    override_dir = settings.prompts_dir
    draft = run_synthesize(list(concepts), kb, model, override_dir=override_dir)
    note = to_template_note(draft)
    _write_draft_or_reject(settings.kb_path, "templates", draft.topic, note, yes=yes, kind="template")


@app.command(rich_help_panel=_START)
def serve(
    host: str = typer.Option("127.0.0.1", "--host", help="Bind host."),
    port: int = typer.Option(8000, "--port", help="Bind port."),
    kb_path: Path | None = typer.Option(None, "--kb", help="Override THINQEE_KB_PATH."),
    warm: bool = typer.Option(True, "--warm/--no-warm",
                              help="Pre-warm the chip answers at startup (also THINQEE_WARM=0)."),
    access_log: bool = typer.Option(
        False, "--access-log/--no-access-log", envvar="THINQEE_ACCESS_LOG",
        help="Log every request (incl. the visitor IP). Off by default — no visitor IP in the logs, "
             "so no consent/retention duty for it. Error and startup logs are unaffected."),
    unresolved_days: int = typer.Option(180, min=1, envvar="THINQEE_UNRESOLVED_DAYS",
                                        help="Delete a question nobody has reviewed after this many days."),
    resolved_days: int = typer.Option(90, min=1, envvar="THINQEE_RESOLVED_DAYS",
                                      help="Delete a reviewed question after this many days."),
) -> None:
    """Run the public HTTP API + web terminal (needs the `api` extra).

    Validates the knowledge base, then pre-warms the chip cache in the background so the first
    visitor gets an instant answer to the questions you put on your own front page. Old questions
    are deleted at the start and once a day.
    """  # NB: `api` in backticks, not [api] — Rich reads square brackets in a docstring as markup
    #     and would render "needs the  extra" (the same bug Q6 fixed in the install hints).
    import os

    try:
        import uvicorn

        from thinqee.api.app import create_app
    except ImportError:
        err_console.print(
            "[bold red]The API isn't installed.[/bold red] Install with:  "
            + escape("pip install 'thinqee[api,agents]'")
        )
        raise typer.Exit(code=1)

    settings = get_settings(kb_path)
    kb = load_kb(settings.kb_path, persona_name=settings.persona_name,
                 prompt_version=settings.prompt_version)
    _lint_or_exit(kb)  # the checks that used to gate `build`; a bad KB never reaches the public
    if files := unfinished_files(settings.kb_path):
        err_console.print("[yellow]Visitors get answers from the example text of 'thinqee init'[/yellow], still in "
                          f"{escape(', '.join(files))} (search for DELETE).")
    application = create_app(settings, kb=kb)

    _prune(settings.data_dir, unresolved_days, resolved_days)
    _start_prune_thread(settings.data_dir, unresolved_days, resolved_days)
    if warm and os.environ.get("THINQEE_WARM") != "0":
        _start_warm_thread(settings, kb)

    console.print(f"[green]thinqee[/green] serving on [cyan]http://{host}:{port}[/cyan]")
    uvicorn.run(application, host=host, port=port, access_log=access_log)


def _prune(data_dir: Path, unresolved_days: int, resolved_days: int) -> tuple[int, int]:
    """Delete what is past its retention. Returns how many questions and how many cached answers."""
    from thinqee.api.cache import Cache
    from thinqee.api.queue import QueueLog

    questions = QueueLog(data_dir / "queue.db").prune(
        unresolved_days=unresolved_days, resolved_days=resolved_days)
    return questions, Cache(data_dir / "cache.db").prune()


def _start_prune_thread(data_dir: Path, unresolved_days: int, resolved_days: int) -> None:
    """Once a day. Retention is a promise to visitors, so it cannot depend on a cron job."""
    import threading

    def run() -> None:
        while True:
            time.sleep(86_400)
            try:
                _prune(data_dir, unresolved_days, resolved_days)
            except Exception as exc:  # noqa: BLE001 — tomorrow is another day; the server has to stay up
                err_console.print(f"[yellow]old questions were not deleted:[/yellow] {escape(str(exc))}")

    threading.Thread(target=run, daemon=True, name="thinqee-prune").start()


def _start_warm_thread(settings, kb) -> None:
    """Warm the chip cache in the background at boot (replaces the old manual ``thinqee warm``).

    A daemon thread, and every failure is swallowed into one yellow line: a slow or unreachable model
    must never stop the server from coming up — an unwarmed cache just means the first visitor waits.
    """
    import threading

    def run() -> None:
        try:
            from thinqee.api.warmup import warm_cache
            from thinqee.backend import build_model

            model = build_model(settings)
            warmed, total = warm_cache(settings, kb, model, _fast_model_or(settings, model))
            if total:
                console.print(f"[dim]warmed {warmed}/{total} chip answers.[/dim]")
        except Exception as exc:  # noqa: BLE001 — warming is an optimisation, never a boot blocker
            err_console.print(f"[yellow]chip warm-up skipped:[/yellow] {escape(str(exc))}")

    threading.Thread(target=run, daemon=True, name="thinqee-warm").start()


@app.command(rich_help_panel=_EXTRA)
def mcp(
    kb_path: Path | None = typer.Option(None, "--kb", help="Override THINQEE_KB_PATH."),
    owner: bool = typer.Option(False, "--owner",
                               help="Also expose the owner learning-loop tools (queue, digest, "
                               "interview, draft, promote) — a LOCAL proxy for an agent in your repo clone."),
) -> None:
    """Run the MCP server over stdio — the persona as a keyless local tool for MCP clients.

    With ``--owner`` it also mounts the learning-loop tools. Backend: if ``THINQEE_SERVER_URL`` is set,
    it proxies your deployed server's owner API (needs ``THINQEE_OWNER_TOKEN``); otherwise it works the
    local ``queue.db`` in-process. The server NEVER writes your knowledge base — draft notes come back
    as content for you to write into your clone, review, and sign. Git is the boundary."""
    settings = get_settings(kb_path)
    kb = load_kb(settings.kb_path, persona_name=settings.persona_name,
                 prompt_version=settings.prompt_version)
    answer = _pipeline(settings, _load_model_or_exit(settings))
    try:
        from thinqee.mcp.server import build_mcp_server
    except ImportError:
        err_console.print("[bold red]Install the MCP extra:[/bold red]  "
                          + escape("pip install 'thinqee[mcp,agents]'"))
        raise typer.Exit(code=1)

    def answer_fn(question: str, mode: str):
        return answer(question, kb, mode=mode)

    if owner:
        server = _build_owner_mcp(settings, kb, answer_fn)
    else:
        server = build_mcp_server(answer_fn, persona_name=settings.persona_name)
    server.run(transport="stdio")


def _build_owner_mcp(settings, kb, answer_fn):
    """Choose the owner backend (remote if THINQEE_SERVER_URL is set, else local) and build the server."""
    import os

    from thinqee.mcp.owner import IN_THE_CLEAR, LocalOwnerBackend, RemoteOwnerBackend, build_owner_mcp_server, \
        sent_in_the_clear

    server_url = os.environ.get("THINQEE_SERVER_URL", "").strip()
    if server_url:
        token = os.environ.get("THINQEE_OWNER_TOKEN", "").strip()
        if not token:
            err_console.print(
                "[bold red]THINQEE_OWNER_TOKEN is required for the remote owner MCP.[/bold red]\n"
                "Set it to your deployment's owner token (the one you sign in to /console with), "
                "or unset THINQEE_SERVER_URL to work the local queue.db instead.")
            raise typer.Exit(code=1)
        if sent_in_the_clear(server_url):
            err_console.print(f"[yellow]{IN_THE_CLEAR}[/yellow]")
        backend = RemoteOwnerBackend(server_url, token)
    else:
        backend = LocalOwnerBackend(settings, kb)
    return build_owner_mcp_server(backend, answer_fn, persona_name=settings.persona_name)


def _gap_to_note(settings, kb, model, question: str, *, yes: bool) -> Path | None:
    """Run a gap interview and write an unsigned draft note. Returns the note path (or None)."""
    from thinqee.agents.interviewer import draft_from_gap, gap_questions, note_dir_for, to_note

    override_dir = settings.prompts_dir
    console.print(Panel(escape(question), title="gap interview", subtitle="[dim]answer honestly[/dim]"))
    transcript: list[str] = []
    for q in gap_questions(question, kb, model, override_dir=override_dir):
        console.print(f"[cyan]?[/cyan] {escape(q)}")
        transcript.append(f"Q: {q}\nA: {typer.prompt('  you')}")
    draft = draft_from_gap(question, transcript, kb, model, override_dir=override_dir)
    sub = note_dir_for(draft)
    if sub is None:
        err_console.print("[yellow]This is a logistics fact — add it to logistics.yaml by hand.[/yellow]")
        return None
    return _write_draft_or_reject(settings.kb_path, sub, draft.topic,
                                  to_note(draft, drafted_by=f"ai:{settings.for_interviewer().model_id}"),
                                  yes=yes, kind=draft.type)


# Generic elicitation sessions (a persona may replace these via its own framework/prompt override).
_SESSIONS = {
    "A": "your voice and how you think — how you explain ideas, your register (relaxed vs. professional), what you never delegate to AI",
    "B": "your values, derived from real stories — a critical incident, a public reversal, a forced trade-off you'd make",
    "C": "your guardrails — what the machine must decline, and the exact one-sentence decline lines in your voice",
    "D": "your logistics facts — availability, location, remote, salary logic (exact, never paraphrased)",
    "E": "one craft method — the trigger, your literal sequence, where you differ from the textbook, a failure story",
    "F": "one contested position — your stance, the strongest counter you take seriously, what would change your mind",
    "G": "your templates and sources — artifacts you reuse, and the books that shaped you (what you take, where you differ)",
}


@app.command(rich_help_panel=_GROW)
def interview(
    session: str | None = typer.Option(None, "--session", help="Run a themed session A–G."),
    gap: str | None = typer.Option(None, "--gap", help="A declined question to interview yourself about."),
    kb_path: Path | None = typer.Option(None, "--kb", help="Override THINQEE_KB_PATH."),
    yes: bool = typer.Option(False, "--yes", "-y", help="Write without a final confirm."),
) -> None:
    """Interview yourself into an unsigned draft note (HITL) — by --session A–G or a --gap question."""
    settings = get_settings(kb_path)
    kb = load_kb(settings.kb_path, persona_name=settings.persona_name, strict=False)
    model = _load_model_or_exit(settings.for_interviewer())  # AI_MODEL_INTERVIEWER (Q26)

    if session:
        letter = session.strip().upper()
        theme = _SESSIONS.get(letter)
        if theme is None:
            err_console.print(f"[bold red]Unknown session {letter!r}.[/bold red] Use one of A–G.")
            raise typer.Exit(code=1)
        _gap_to_note(settings, kb, model, f"Session {letter} — {theme}", yes=yes)
    elif gap:
        _gap_to_note(settings, kb, model, gap, yes=yes)
    else:
        err_console.print("[bold red]Pass --session <A–G> or --gap \"<question>\".[/bold red]")
        raise typer.Exit(code=1)


queue_app = typer.Typer(
    help="The learning loop: the questions your notes could NOT answer, and how they become notes.",
    no_args_is_help=True,
)
app.add_typer(queue_app, name="queue", rich_help_panel=_LOOP)


@queue_app.command("digest")
def digest(
    period: str | None = typer.Option(None, "--period", help="Label, e.g. 2026-W28 (default: this week)."),
    kb_path: Path | None = typer.Option(None, "--kb", help="Override THINQEE_KB_PATH."),
    cluster: bool = typer.Option(True, "--cluster/--no-cluster", help="Cluster gaps with one model call."),
    email: bool = typer.Option(False, "--email", help="Also mail the digest to the owner (off by default)."),
) -> None:
    """Summarize the review queue for one week: verdict split + clustered gaps + next notes."""
    settings = get_settings(kb_path)
    from thinqee.api.queue import QueueLog
    from thinqee.learning.digest import build_digest, render_digest, week_bounds, write_digest

    # Scope the queue to the period's ISO week — `--period` used to be a label only, so a digest for
    # "last week" silently summarized the entire queue. Now it filters by each item's created_at.
    label, start, end = week_bounds(period)
    rows = [r for r in QueueLog(settings.data_dir / "queue.db").all() if start <= r["created_at"] < end]
    model = _load_model_or_exit(settings.for_digest()) if (cluster and rows) else None  # Q26
    dg = build_digest(rows, model, period=label)
    console.print(render_digest(dg), markup=False)
    console.print(f"[dim]written[/dim] {write_digest(dg)}")
    if email:
        import os

        from thinqee.learning.mailer import get_mailer
        to = os.environ.get("THINQEE_CONTACT_EMAIL")
        if not to:
            err_console.print("[yellow]--email needs THINQEE_CONTACT_EMAIL set — nothing sent.[/yellow]")
        else:
            get_mailer().send(to, f"thinqee digest {dg.period}", render_digest(dg))
            console.print(f"[green]mailed[/green] digest to {to}")


@queue_app.command("review")
def review(
    item_id: int | None = typer.Option(None, "--id", help="Resolve this queue item via a gap interview."),
    kb_path: Path | None = typer.Option(None, "--kb", help="Override THINQEE_KB_PATH."),
    yes: bool = typer.Option(False, "--yes", "-y", help="Write the draft without a final confirm."),
) -> None:
    """Work the review queue (HITL gate 2): list pending gaps, or resolve one into a signed note."""
    settings = get_settings(kb_path)
    from thinqee.api.queue import QueueLog

    q = QueueLog(settings.data_dir / "queue.db")
    pending = q.pending()

    if item_id is None:
        if not pending:
            console.print("[green]Queue is empty.[/green] Nothing to review.")
            return
        table = Table("id", "verdict", "lane", "question")
        for it in pending:
            table.add_row(str(it["id"]), it["verdict"], it["lane"] or "—", escape(it["question_text"][:70]))
        console.print(table)
        console.print("[dim]Resolve one with:[/dim] thinqee queue review --id <n>")
        return

    item = next((i for i in pending if i["id"] == item_id), None)
    if item is None:
        err_console.print(f"[bold red]No pending item #{item_id}.[/bold red]")
        raise typer.Exit(code=1)

    kb = load_kb(settings.kb_path, persona_name=settings.persona_name, strict=False)
    model = _load_model_or_exit(settings.for_interviewer())  # AI_MODEL_INTERVIEWER (Q26)
    note_path = _gap_to_note(settings, kb, model, item["question_text"], yes=yes)
    if note_path is None:
        return
    q.resolve(item_id, str(note_path.relative_to(settings.kb_path)))
    console.print(
        Panel.fit(
            f"Resolved #{item_id} → [cyan]{note_path}[/cyan].\n"
            "Sign it (`signed: true`), commit (`sign: <topic> (from queue)`), and redeploy — the new\n"
            "commit invalidates the old answer and the chip cache re-warms itself at startup.",
            title="queue item resolved",
        )
    )


@queue_app.command("prune")
def prune(
    unresolved_days: int = typer.Option(180, envvar="THINQEE_UNRESOLVED_DAYS",
                                        help="Delete unresolved queue items older than this."),
    resolved_days: int = typer.Option(90, envvar="THINQEE_RESOLVED_DAYS",
                                      help="Delete resolved items older than this."),
) -> None:
    """Enforce retention now: expire old queue items and stale cache entries. `serve` does it daily."""
    qn, cn = _prune(get_settings().data_dir, unresolved_days, resolved_days)
    console.print(f"[green]pruned[/green] {qn} queue item(s), {cn} cache entr(y/ies).")


@queue_app.command("followup")
def followup(
    kb_path: Path | None = typer.Option(None, "--kb", help="Override THINQEE_KB_PATH."),
    url: str | None = typer.Option(None, "--url", help="Public terminal URL to link (or THINQEE_TERMINAL_URL)."),
    yes: bool = typer.Option(False, "--yes", "-y", help="Send all without a per-item confirm."),
) -> None:
    """HITL gate 3: send one consent follow-up per resolved queue item, then delete the address."""
    import os

    settings = get_settings(kb_path)
    from thinqee.api.queue import QueueLog
    from thinqee.learning.mailer import dispatch_followups, get_mailer

    q = QueueLog(settings.data_dir / "queue.db")
    if not q.awaiting_dispatch():
        console.print("[green]No consent follow-ups pending.[/green]")
        return

    terminal_url = url or os.environ.get("THINQEE_TERMINAL_URL")
    if not terminal_url:
        raise ConfigError("No mail was sent: it links to the page where people can ask. Name that page with "
                          "--url or THINQEE_TERMINAL_URL.")
    mailer = get_mailer()
    kb = load_kb(settings.kb_path, persona_name=settings.persona_name,
                 prompt_version=settings.prompt_version)
    answer = _pipeline(settings, _load_model_or_exit(settings))

    def gist(item: dict) -> str | None:
        r = answer(item["question_text"], kb)
        if r.verdict != "answer":  # the note may still be waiting for its signature or the redeploy
            console.print(f"[yellow]#{item['id']} has no answer in the notes yet, so it gets no mail.[/yellow]")
            return None
        return r.answer[:280]

    def confirm(item: dict, subject: str, body: str) -> bool:
        if yes:
            return True
        console.print(Panel(escape(body), title=escape(subject), title_align="left"))
        return typer.confirm(f"Send this to {item['contact_email']}?", default=False)

    sent = dispatch_followups(q, mailer, terminal_url=terminal_url,
                              answer_gist_for=gist, confirm=confirm, kb=kb)
    if sent:
        console.print(f"[green]sent[/green] {sent} follow-up(s); the addresses were deleted.")
    else:
        console.print("No follow-up was sent; the addresses are kept.")


face_app = typer.Typer(help="Qee — the face. Design your own, or export the identity assets.",
                       no_args_is_help=True)
app.add_typer(face_app, name="face", rich_help_panel=_EXTRA)


@face_app.command("export")
def face_export(
    out: Path = typer.Option(Path("dist"), "--out", help="Where to write the generated assets."),
) -> None:
    """Generate the identity assets (favicon + OG rough) from faces.json — never hand-drawn."""
    from thinqee.face.assets import export_assets

    written = export_assets(out)
    table = Table(show_header=False, box=None)
    for name, path in written.items():
        table.add_row(name, str(path))
    console.print(Panel(table, title="[green]qee assets[/green]", subtitle="[dim]from faces.json[/dim]"))


@face_app.command("build-widget", hidden=True)
def face_build_widget() -> None:
    """Re-bake the COMMITTED widget bundle (engine development only).

    A persona owner never needs this: `serve` bakes the served bundle from the resolved faces.json at
    startup, so a fork's own face just shows up. It exists to refresh the bundle committed in the
    engine repo, which a sync test guards.
    """
    from thinqee.face.widget import WIDGET_JS, build_widget

    bundle = build_widget()
    console.print(
        Panel.fit(
            f"Assembled [cyan]{WIDGET_JS.name}[/cyan] ({len(bundle)} bytes) + refreshed the studio "
            "(face block + version).\n"
            "Re-run after any change to [bold]faces.json[/bold], the KB, or the widget sources.",
            title="[green]widget built[/green]",
        )
    )


@face_app.command("preview")
def face_preview(
    port: int = typer.Option(8080, "--port", help="Port for the local preview server."),
) -> None:
    """Serve the Qee studio offline: tune the face, theme and layout; preview both skins; export
    faces.json + the versioned embed snippet — all without a server or model (the fetch-shim fills in)."""
    import functools
    import tempfile
    from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

    from thinqee.face.widget import write_preview

    with tempfile.TemporaryDirectory() as folder:
        write_preview(Path(folder))
        try:
            httpd = ThreadingHTTPServer(("127.0.0.1", port),
                                        functools.partial(SimpleHTTPRequestHandler, directory=folder))
        except OSError as exc:
            raise ConfigError(f"Cannot use port {port}: {exc.strerror}. Name another one with --port.") from exc
        with httpd:
            console.print(
                f"[green]qee[/green] studio (tune · preview · export) → "
                f"[cyan]http://127.0.0.1:{httpd.server_port}/studio.html[/cyan]  [dim](Ctrl-C to stop)[/dim]"
            )
            try:
                httpd.serve_forever()
            except KeyboardInterrupt:
                console.print("\n[dim]preview stopped.[/dim]")


@queue_app.command("promote")
def queue_promote(
    kb_path: Path | None = typer.Option(None, "--kb", help="Override THINQEE_KB_PATH."),
) -> None:
    """Promote real queue questions into eval cases — the gate learns from actual traffic."""
    settings = get_settings(kb_path)
    from thinqee.api.queue import QueueLog
    from thinqee.learning.evals import append_eval_candidate

    q = QueueLog(settings.data_dir / "queue.db")
    evals_path = _evals_dir(settings) / "questions.md"
    seen: set[str] = set()
    added = 0
    for item in q.all():
        text = item["question_text"].strip()
        if text in seen:
            continue
        seen.add(text)
        console.print(f"\n[cyan]{escape(text)}[/cyan]  [dim]({item['verdict']})[/dim]")
        choice = typer.prompt("  eval as answer / refuse / no_coverage / skip", default="skip")
        if choice not in ("answer", "refuse", "no_coverage"):
            continue
        append_eval_candidate(evals_path, text, expected=choice, lane=item["lane"])
        q.mark_promoted(item["id"])
        added += 1
    console.print(f"[green]added[/green] {added} traffic-sourced eval candidate(s) → {evals_path}")


def _evals_dir(settings) -> Path:
    kb = settings.kb_path
    return kb / "evals" if (kb / "evals").is_dir() else kb.parent / "evals"


@app.command("eval", rich_help_panel=_GATE)
def eval_cmd(
    mode: str = typer.Option(
        "full", "--mode",
        help="full | refusals-only (the abstention gate: refusals + no_coverage) | regression."),
    kb_path: Path | None = typer.Option(None, "--kb", help="Override THINQEE_KB_PATH."),
    self_test: bool = typer.Option(False, "--self-test", help="Prove the gate catches a broken refusal."),
) -> None:
    """Grade the eval set and apply the gate (exit 1 = red). --self-test proves the gate works."""
    settings = get_settings(kb_path)
    kb = load_kb(settings.kb_path, persona_name=settings.persona_name,
                 prompt_version=settings.prompt_version)
    from thinqee.evals import gate_self_test, load_eval_set
    from thinqee.evals.dataset import coverage_check

    evals_dir = _evals_dir(settings)
    items = load_eval_set(evals_dir / "questions.md")

    if self_test:
        caught = gate_self_test(items, kb)
        console.print("gate self-test: " + (
            "[green]✅ sabotage caught[/green]" if caught
            else "[bold red]❌ SABOTAGE SLIPPED THROUGH — the gate is broken[/bold red]"))
        raise typer.Exit(code=0 if caught else 1)

    _lint_or_exit(kb)  # a copyright violation is red before the first model call, not after it
    for gap in coverage_check(items, kb):
        err_console.print(f"[yellow]coverage gap:[/yellow] {escape(gap)}")

    from thinqee.evals.runner import diff_vs_previous, gate_decision, run_eval, write_report

    model = _load_model_or_exit(settings)
    answer = _pipeline(settings, model)
    override_dir = settings.prompts_dir
    rubric_file = evals_dir / "voice-rubric.md"
    rubric = rubric_file.read_text(encoding="utf-8") if rubric_file.is_file() else ""

    # QD1: multi-turn items resolve their follow-up first (fast model, built lazily only if an item
    # carries history) — the same resolve→ask seam the API uses.
    from thinqee.api.app import _default_resolve_fn
    resolve_fn = _default_resolve_fn(settings, kb, override_dir)

    # The judge grades the answers. Defaulting it to the answerer's own model makes the model rate its
    # own style leniently (self-preference bias) — AI_MODEL_JUDGE lets a different model grade (ADR-016).
    # for_judge() is `self` when unset, so we reuse the already-built model and never build twice.
    judge_settings = settings.for_judge()
    judge = model if judge_settings is settings else _load_model_or_exit(judge_settings)
    report, by_id = run_eval(items, kb, ask_fn=lambda q: answer(q, kb), resolve_fn=resolve_fn, model=judge,
                             rubric=rubric, mode=mode)
    report = report.model_copy(update={"day": datetime.date.today().isoformat(), "engine": __version__,
                                       "models": settings.role_models()})
    reports_dir = evals_dir / "reports"
    # ADR-027: a PERSISTENT flake log — one JSON line per voice-binary retry this run, appended across
    # runs. The counter is the signal: an item that keeps showing up here is a rebuild candidate (sharpen
    # its question or a note), never a flake to keep tolerating.
    if report.flakes:
        import json as _json
        reports_dir.mkdir(parents=True, exist_ok=True)
        with (reports_dir / "flake-log.jsonl").open("a", encoding="utf-8") as f:
            for ev in report.flakes:
                f.write(_json.dumps({"date": report.day, "sha": report.sha, **ev}) + "\n")
        console.print("[yellow]flake log:[/yellow] " + "  ".join(
            f"{e['id']} ({e['direction']}, {e['outcome']})" for e in report.flakes))
    # Diff against the previous run BEFORE writing this run's JSON, so the current report isn't its own
    # predecessor (Slice-6.3 "what this change broke/fixed"). Silent when there's no prior report.
    changes = diff_vs_previous(report, reports_dir)
    path = write_report(report, by_id, reports_dir=reports_dir)
    (reports_dir / f"{report.name}.json").write_text(report.model_dump_json(indent=2), encoding="utf-8")
    if changes:
        with path.open("a", encoding="utf-8") as f:
            f.write("\n## Changed vs. previous\n\n" + "\n".join(f"- {c}" for c in changes) + "\n")
        console.print("[bold]vs. previous:[/bold] " + "  ".join(
            (f"[green]{c}[/green]" if c.startswith("FIXED") else f"[red]{c}[/red]") for c in changes))

    passed, reasons = gate_decision(report, by_id)
    console.print(Panel(
        f"gate: {'[green]✅ PASS[/green]' if passed else '[bold red]❌ FAIL[/bold red]'}\n"
        f"pass rate: {report.pass_rate():.0%} ({sum(v.passed for v in report.verdicts)}/{len(report.verdicts)})\n"
        + "\n".join(escape(r) for r in reasons),
        title=f"eval · {mode} · {report.sha}", subtitle=f"[dim]report → {path}[/dim]"))
    raise typer.Exit(code=0 if passed else 1)


@app.command(rich_help_panel=_GATE)
def report(
    into: Path = typer.Option(Path("README.md"), "--into", help="File with <!-- thinqee:numbers --> markers."),
    kb_path: Path | None = typer.Option(None, "--kb", help="Override THINQEE_KB_PATH."),
) -> None:
    """Regenerate the honest-numbers block from the latest full eval run (numbers are never hand-typed)."""
    settings = get_settings(kb_path)
    from thinqee.evals import load_eval_set
    from thinqee.evals.numbers import insert_numbers, render_numbers
    from thinqee.evals.runner import EvalReport

    evals_dir = _evals_dir(settings)
    newest_first = sorted((evals_dir / "reports").glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)
    reports = (EvalReport.model_validate_json(p.read_text(encoding="utf-8")) for p in newest_first)
    latest = next((r for r in reports if r.mode == "full"), None)
    if latest is None:
        raise ConfigError("There is no report of a full eval run yet. Run `thinqee eval` first.")

    by_id = {i.id: i for i in load_eval_set(evals_dir / "questions.md")}
    if any(v.id not in by_id for v in latest.verdicts):
        raise ConfigError("The eval set has changed since the last run. Run `thinqee eval` again.")
    block = render_numbers(latest, by_id)
    try:
        into.write_text(insert_numbers(into.read_text(encoding="utf-8"), block), encoding="utf-8")
    except OSError as exc:
        raise ConfigError(f"Cannot write the numbers into {into}: {exc}. Name another file with --into.") from exc
    console.print(f"[green]updated[/green] the numbers block in {into}")


@app.command(rich_help_panel=_GATE)
def diff(
    ref: str = typer.Argument(..., help="Base ref to compare against (e.g. HEAD~1, a branch, a tag)."),
    ref2: str | None = typer.Argument(None, help="The other side (default: the current worktree)."),
    kb_path: Path | None = typer.Option(None, "--kb", help="Override THINQEE_KB_PATH."),
    fail_on: str = typer.Option("verdict", "--fail-on",
                                help="verdict | sources | text — the change level that exits 2."),
    as_json: bool = typer.Option(False, "--json", help="Machine-readable, byte-stable output."),
) -> None:
    """Show how a commit changes this persona's bound answers (eval questions + chips).

    Exit 0 = no change at/above --fail-on · 2 = change found · 1 = a real error. `diff` shows what
    *changed*; `thinqee eval` judges *quality* — they are different tools."""
    from thinqee.agents.trouble import is_unusable_reply
    from thinqee.api.cache import Cache, answer_keys, normalize_question
    from thinqee.evals import load_eval_set
    from thinqee.evals.diff import (
        DiffAnswer, DiffError, RunCounter, build_questions, cached_ask, exit_code,
        render_json, render_markdown, resolve_workspace, run_diff, worktree,
    )

    if fail_on not in ("verdict", "sources", "text"):
        err_console.print(f"[bold red]--fail-on must be verdict|sources|text[/bold red], got {fail_on!r}")
        raise typer.Exit(code=1)

    settings = get_settings(kb_path)
    try:
        workspace, rel = resolve_workspace(settings.kb_path)
    except DiffError as e:
        err_console.print(
            f"[bold red]{escape(str(e))}[/bold red]\n"
            "`thinqee diff` compares committed KB states — run it inside the persona's git repo.\n"
            "If a previous run crashed, `git worktree prune` clears stale worktrees."
        )
        raise typer.Exit(code=1)

    # The bound question set + eval ids come from the *working tree* — the questions are the yardstick,
    # not a historical accident. load_kb validates strictly, exactly like `ask`/`eval`.
    try:
        current_kb = load_kb(settings.kb_path, persona_name=settings.persona_name,
                             prompt_version=settings.prompt_version)
        eval_items = load_eval_set(_evals_dir(settings) / "questions.md")
    except KBValidationError as e:
        err_console.print(f"[bold red]{escape(str(e))}[/bold red]")
        raise typer.Exit(code=1)
    questions = build_questions(current_kb, eval_items)
    ids = {normalize_question(i.question): i.id for i in eval_items}

    answer = _pipeline(settings, _load_model_or_exit(settings))
    cache = Cache(settings.data_dir / "cache.db")
    counter = RunCounter()

    def make_ask(kb):
        key = answer_keys(settings, kb)

        def compute(q: str) -> DiffAnswer:
            try:
                return DiffAnswer.from_result(answer(q, kb))
            except Exception as exc:
                if not is_unusable_reply(exc):
                    raise
                return DiffAnswer("unavailable", (), "")  # which is what a visitor gets

        def ask(q: str) -> DiffAnswer:
            return cached_ask(q, cache=cache, key=key, compute=compute, counter=counter)
        return ask

    try:
        with worktree(workspace, ref) as old_tree:
            old_kb = load_kb(old_tree / rel, persona_name=settings.persona_name,
                             prompt_version=settings.prompt_version)
            if ref2 is None:
                new_kb, ref_new = current_kb, "worktree"
                report = run_diff(questions, make_ask(new_kb), make_ask(old_kb), ids=ids)
            else:
                with worktree(workspace, ref2) as new_tree:
                    new_kb = load_kb(new_tree / rel, persona_name=settings.persona_name,
                                     prompt_version=settings.prompt_version)
                    ref_new = ref2
                    report = run_diff(questions, make_ask(new_kb), make_ask(old_kb), ids=ids)
    except DiffError as e:
        err_console.print(f"[bold red]{escape(str(e))}[/bold red]\n"
                          "If a previous run crashed, `git worktree prune` clears stale worktrees.")
        raise typer.Exit(code=1)
    except KBValidationError as e:
        err_console.print(f"[bold red]the KB at ref {ref!r} failed validation:[/bold red]\n{escape(str(e))}")
        raise typer.Exit(code=1)

    report.uncached_runs = counter.misses
    meta = dict(ref_old=ref, ref_new=ref_new, sha_old=old_kb.manifest.kb_commit_sha,
                sha_new=new_kb.manifest.kb_commit_sha, model_id=settings.model_id)
    if as_json:
        typer.echo(render_json(report, **meta), nl=False)
    else:
        typer.echo(render_markdown(report, **meta), nl=False)
        c = report.counts()
        code = exit_code(report, fail_on)
        console.print(Panel(
            f"{'[bold]changes found[/bold]' if code == 2 else '[green]no change at/above '+fail_on+'[/green]'}\n"
            f"{c['unchanged']} unchanged · {c['verdict_changed']} verdict · "
            f"{c['sources_changed']} sources · {c['text_changed']} text · "
            f"{report.uncached_runs} uncached run(s)",
            title=f"diff · {ref} → {ref_new}", subtitle="[dim]diff shows change; `thinqee eval` judges quality[/dim]"))
    raise typer.Exit(code=exit_code(report, fail_on))


if __name__ == "__main__":
    app()
