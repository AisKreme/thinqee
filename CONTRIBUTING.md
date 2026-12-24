# Contributing to thinqee

Thanks for your interest. thinqee is a small, deliberately-scoped engine — contributions that keep
it sharp and honest are very welcome.

## Principle: the engine stays persona-free

The single most important rule: **no persona-specific content in `src/`**. A person's voice, values,
decline lines, and facts are always *data* (a knowledge base + config), never code. A test enforces
this (`tests/test_separation.py`); please keep it green.

## Principle: the upstream test

Before proposing a feature, apply the **upstream test**: a feature belongs in the engine only if any
other product would want it *and* it needs no user identity, state, or app context. Anything that
needs user identity, its own data, or app state is built by the embedder in their own layer, against
the contract (`POST /api/ask` + `faces.json`). This is what keeps the engine neutral and small —
it's the reason conversational context is a client-held transcript resolved into a standalone
question, and never a server-side session.

## Dev setup

```bash
pip install -e ".[dev,agents,ingest,api,observability]"
pytest -q
ruff check src tests
```

Tests run without any API key — the model is mocked via `pydantic-ai`'s `TestModel`. Please don't
add tests that require network or a key.

## Before you open a PR

- `ruff check src tests` and `pytest -q` are green.
- New user-facing behavior has a test.
- The eval gate still passes: `thinqee eval --self-test --kb examples/qee`.
- No new dependency without a clear, failing requirement (principle 7 — climb the ladder only when
  forced). Heavy/optional deps go behind an extra in `pyproject.toml`.

## Scope

thinqee v0.x has an intentional **feature freeze** on the core: it should do a few things well, not
many things vaguely. New feature ideas belong in [`post-v1.md`](post-v1.md) for discussion first.
Good contributions right now: bug fixes, more languages for the deterministic injection screen,
docs, additional model-provider coverage, accessibility of the web terminal.

## Commit style

Small, focused commits with a clear message.

## Numbers in the comments

Comments, tests and the changelog cite `ADR-…`, `Q…`, axioms and slices. These come from the maintainer's
planning notes, which are not published. You don't need them: the comment itself has to explain the code,
and if one doesn't, that is worth an issue. Guides and scaffolded files don't cite them
(`tests/test_docs.py`).

## Sign-off (DCO) and license

thinqee is licensed under [Apache-2.0](LICENSE). Contributions are accepted under the
[Developer Certificate of Origin](https://developercertificate.org/) (DCO) 1.1 — a lightweight
statement that you wrote the patch or otherwise have the right to submit it under the project's
license. There is **no CLA**: you keep the copyright in your contribution, licensed to the project
under Apache-2.0.

Certify each commit by signing it off — add a `Signed-off-by` trailer matching the commit author:

```
git commit -s -m "your message"
# → adds: Signed-off-by: Your Name <you@example.com>
```

By signing off you agree to the DCO. Unsigned commits will be asked to amend with `git commit -s --amend`.

## AI-assisted contributions

Welcome — the engine itself is developed in pair-programming with an AI. The rule mirrors the
product's own: the **human contributor signs**. Your DCO sign-off certifies that you have the right
to submit the change and that you reviewed and stand behind every line, however it was drafted.
Please don't open PRs you can't explain.
