# Changelog

All notable changes to thinqee. Format loosely follows [Keep a Changelog]; versions map to the
build slices. Pre-1.0: the engine is complete and live-tested, but the API surface may still shift,
and 1.0.0 waits on the first observed real-world fork.

## [Unreleased]

## [0.10.0rc1] — 2026-12-24 — Ready for a public link

A release candidate. 0.10.0 follows once it has answered real visitors and the full eval gate has passed
with the new default model. Until then the numbers in the README are those of 0.9, measured with
the former one. Everything here was tested against a stand-in and a small local model, not with a hosted one.

0.9.2 was installed from scratch, put under load and attacked, and most of what follows is what that
turned up.

### Before you upgrade

- **Containers** no longer run as root. An existing volume has to be handed over once, or the server
  cannot write to it. [`docs/deploy.md`](docs/deploy.md#upgrading-from-09) has the three commands.
- **The MCP endpoint** answers at `/mcp`, where the documentation always had it, and no longer at
  `/mcp/mcp`. It needs MCP SDK 2.
- **Clients of `/api/ask`** can meet a new verdict, `unavailable`, with HTTP 503. The body has the same
  shape as always, with a line to show in `answer`.
- **The default model** is `mistral:mistral-small-latest`, because Mistral retires Medium in April 2027.
  An instance that sets `AI_MODEL` keeps its model.
- **Declines and "not in my notes"** are lines from `voice.yaml` and `guardrails.md` now, word for word.
  Read yours again: `decline_line` also answers off-topic questions, and `no_coverage_line` every question
  your notes don't cover. Neither should start with "No.", because you don't know the question.
- **The widget** asks the server its script came from, no longer the address of the page it stands on. The
  script tag needs `type="module"`, as every published snippet has it.
- **Styles and tests that look into the widget** may need a change: the tag above an answer is a word in the
  visitor's language now, no longer `no_coverage`. The API still says `no_coverage`.
- **`THINQEE_DAILY_BUDGET`** counts the questions that may reach the model, answered or not.
- **One visitor** gets 100 of these questions a day. If your own backend asks for all of its visitors, set
  `THINQEE_RATE_PER_DAY=0`.
- **Old questions are deleted** without a cron job: after 180 days if you have not reviewed them, after 90 if
  you have, also those that became an eval question. `THINQEE_UNRESOLVED_DAYS` and `THINQEE_RESOLVED_DAYS`
  change that. Go through `thinqee queue review` before you start the new version.
- **`THINQEE_TRUST_PROXY`** is the number of proxies in front of the server. For one proxy that is `1`,
  as before.
- **`THINQEE_OWNER_TOKEN`** needs at least 32 characters, or the server does not start.
- **`faces.json`** may hold colours, path data and plain SVG shapes. If yours has more, the start-up log says
  what, and there is no widget until it is gone. `thinqee doctor` tells you beforehand.
- **The colours of the widget** are those of your `faces.json` now, and a token on `:root` reaches it. If you
  have an old `--qee-…` in the stylesheet of your site that never did anything, it does now.
- **The answer cache** starts empty, because its keys are made differently. `PROMPT_VERSION` is no longer
  needed.

### The widget works on a page of your own

`EMBEDDING.md` described two ways to put the widget on a website, and on a page with another address than
the thinqee server neither worked. The script loaded and then sent its questions to the page's own server.
The iframe showed the owner's sign-in, because `/` has been the admin app since 0.9. The widget now asks the
server its script came from, the guide covers other addresses, and the studio exports the full address of the
script. A page with a strict Content-Security-Policy names your server in `script-src` and `connect-src` and
does not have to allow inline styles. An entry in `THINQEE_ALLOWED_ORIGINS` may end in a slash.
`thinqee init` explains the embedding in the README of the new workspace. `EMBEDDING.md` also says what React and
Next.js need, tried in an app of its own.

Used with a keyboard, a screen reader, a phone and a server that fails, it had these mistakes:

- An answer the widget did not expect, HTTP 422 or 500, showed as "undefined". In the corner chat every
  question after a long answer ended that way, because the widget sent back more than the server takes.
- The terminal shows the question above the answer and empties the input. A slow answer to an earlier question
  no longer replaces the one to the latest.
- After a vote with the keyboard, the focus was gone and `Escape` no longer closed the chat. A vote for
  "helpful" gets a word of thanks too.
- On a site that changes pages without loading them again, the corner chat kept the suggestions of the first.
- On a touch screen every button is 44 px or more, as promised, and iOS no longer zooms into the input.
  The arrows for a vote were 13 px wide.
- Three of the studio's themes and the warm one in `EMBEDDING.md` had text below the contrast that
  WCAG asks for. The studio now checks every pair of colours. In its snippet, a quote in the tagline ended
  the attribute.

The widget contacts the server its script came from and nobody else. An answer with a Mermaid diagram used
to make it load a library from a CDN into the page it stands on, 27 files, only to draw an empty box. The
diagram now shows as its source. A long word or address in an answer wraps instead of being cut off. Code and
bold text look like that, where the backticks and asterisks of your notes used to stand. A link in an answer
stays text, because the model could make up where it leads.

### In the visitor's language

"What was your first project?" counted as German, because *was* is a German word, and "Welche Erfahrung hat
Anna mit Scrum?" as English. Whoever asked that and got no answer read a line in the wrong language. The
words of both languages now count against each other. Where a question tells nothing ("Preise?"), the
language of the widget decides, also in the cache.

- The tag above an answer is a word, "no note" or "keine Notiz" instead of `no_coverage`. The privacy line,
  the names a screen reader says and the parts of a perspective come in both languages too. They used to be
  English on every page.
- `language` in a reply is the language of the text in it. A German refusal was marked as English.
- [`docs/configuration.md`](docs/configuration.md) lists every text of the widget and shows how to add a
  language.

### Several visitors at once

Eight questions at a time were enough to lose some: 6 to 11 out of 32 failed or never came back. A
model's HTTP client is tied to the event loop that opened its connections, and every thread had its own.
All model calls now share one loop. Identical questions asked at the same moment share one result, also
a failed one, and `/healthz` answers while every thread is waiting for the model.

A visitor's question had no time limit, up to six attempts, and ended in a bare 500. It now gets
`THINQEE_ANSWER_TIMEOUT` seconds in all (25 by default), waits out a provider's rate limit once and ends
in the verdict `unavailable`, with a line the persona can voice. The log names the kind of failure,
never the question. Evals and the command line keep their patience.

### Limits that hold

- The daily budget is taken before the model is asked. Parallel questions used to see the same count and
  pass together, and a follow-up was rewritten by the model before anyone looked at the budget.
- One address could use up the 500 questions of a day in 49 minutes, and everybody else read that the budget
  is spent. `THINQEE_RATE_PER_DAY` gives a visitor 100 of them, refilled around the clock. The log says once
  a day when the budget is gone, and once if all visitors seem to share one address because
  `THINQEE_TRUST_PROXY` is not set.
- The rate limit used to trust the first `X-Forwarded-For` entry, which a client can write itself. It now
  counts from the proxy that is trusted. An IPv6 /64 is one caller, and idle callers are forgotten.
- The mounted MCP endpoint goes through the same cache, rate limit and budget as `/api/ask`. It used to
  call the pipeline directly. It also checks the `Origin` header against `THINQEE_ALLOWED_ORIGINS`.
- A request body is limited to 1 MB. It used to be read whole before any other limit applied.
- A failure that nobody waits for any more stays out of the log too, instead of being printed by Python
  with the question in it.
- `THINQEE_OWNER_TOKEN` needs 32 random characters, as `SECURITY.md` always said. It is the only lock there
  is, so the server stops with an explanation when it is shorter. It also stops for anything but ASCII
  characters, which used to lock the owner out. `thinqee doctor` reports both.
- No website can put the login page, the console or the studio into a frame. `THINQEE_ALLOWED_ORIGINS` used
  to allow that, though it is meant for the widget. The login page and the console run their own script only.
- `AI_API_KEY` is handed to the provider and no longer copied into the environment, where every child
  process inherited it. The start-up banner of pydantic-ai is off: it looks for updates online.

### No answer, nothing made up

An answer needs a signed source, and code checks that since 0.9. When the model abstained, its own sentence
went out unchecked, and with it whatever it had made up or been talked into repeating. Now the visitor
reads a sentence the owner wrote: the line from `guardrails.md` if the model repeated one word for word,
otherwise `decline_line` or `no_coverage_line`.

`thinqee init` asks the owner for these lines and for the suggested questions. What is still a question
there ("DELETE ME — how do you …") counts as not set, so no visitor reads it. They get a neutral sentence,
in German for a German question. `thinqee doctor` names every file that still holds text from `init`,
because the example notes are signed and answer as if the owner had written them.

### It says that it is an AI

Asked "Are you an AI?", the demo said "No. I answer from my notes, and that's the whole job." A model that
speaks as the persona even claimed to be human. The engine now recognises the question, in English and German
without a model, and answers with the notice every visitor sees at first contact. The gatekeeper recognises it
in other words and other languages. `ai_notice` rewords both, and nothing silences them.

In the widget, an answer the model wrote is now marked for machines as well, with `digitalSourceType` from
schema.org. The EU AI Act asks for both in Art. 50.

### A corrected note is never answered from the old cache

The cache key used the git commit of the knowledge base. A container has none, so after a correction the
old answer could stay for 30 days, while in a larger repository every unrelated commit emptied the cache.
The key now covers what the notes and prompts say and how the model is asked. `thinqee diff` benefits
too: it used to compare an edit that was not committed yet with itself.

### How the model is asked

`AI_REASONING_EFFORT`, `AI_TEMPERATURE` and `AI_MAX_OUTPUT_TOKENS` reach the model as written.
`AI_OUTPUT_MODE=json_schema` is for endpoints that cannot be forced to call a tool. The three belong to
`AI_MODEL`, so a role with a model of its own starts from that model's defaults. `AI_MODEL_FAST` also holds for
`thinqee mcp` and for the suggested questions answered at the start. `thinqee doctor` and
the start of the server name a setting that cannot work, and a lean install names the missing extra
again instead of crashing. `docs/deploy.md` shows how to use any OpenAI-compatible provider.

### What a visitor can type

A question is read by a model, by your terminal and, with `thinqee mcp --owner`, by your coding agent.
Control characters could clear the terminal of whoever listed the queue. Unicode tag characters could carry
instructions that a model reads and no human sees. A `[/b]` was enough to crash `thinqee queue review`. The
server now removes everything that cannot be seen before it goes anywhere, and the queue does the same with
what an older version stored. Every script and every emoji stays as it was typed.

- `contact_email` takes one address. It used to take a list, and the follow-up would have gone to all of it.
- `lang` understands `de-DE`. The lines for a rate limit or an outage used to come back in English.
- Half a character or a `NaN` in a request ends in HTTP 422 instead of 500. Error messages name the field
  and no longer repeat what was sent.

### What you sign is what you see

- A draft was written to a file the model named, and the model had just read somebody else's website. Such a
  page could have it replace a signed note. A draft now stays in its folder and never takes the name of a note
  that exists. The console and the owner tools for agents name a free file as well.
- Characters that cannot be seen are left out when notes and your own prompts are read. A model reads them, so
  a note from a pull request could tell it something its owner never saw.
- `thinqee add --site` fetches web pages only. A sitemap with `file://` addresses could send files from your
  computer to the model.
- `drafted_by` names the model that wrote the draft, also with `AI_MODEL_INTERVIEWER`.
- `---` inside a line of the frontmatter no longer ends it.
- `faces.json` went into the widget unread. A face made by somebody else could bring a script along, and it
  ran on every page with the widget and in the studio, where the owner is signed in. Every field is checked
  now: a face is numbers, colours, path data and plain SVG shapes. The studio checks a file before it shows it.

### What is stored, and for how long

The privacy annex promised that old questions are deleted, but that took a cron job nobody was told to set
up. The server now does it at the start and once a day. The annex also said that every question is stored
and that feedback stores no text. In fact only a question without an answer is stored, one that was declined
or one whose answer a visitor found unhelpful, and then with its text. It now says so in both languages, and
names the cached answers and the traces, which contain every question. **If you have copied the old text into
your privacy policy, replace it.**

### Mistakes end in an explanation

A note with broken frontmatter, the mistake every newcomer makes first, ended every command in a page of
traceback. So did an eval set that does not parse and a file that is not saved as UTF-8. Each now ends in
one message with the name of the file and the problem, and a byte order mark from a Windows editor is no
problem at all. A numeric setting with a typo stops the start with its name. `THINQEE_TRUST_PROXY=true`
used to count as no proxy, so that all visitors shared one allowance.

`thinqee serve` says when the example notes of `thinqee init` are still there. They are signed, so that a new
workspace works, and visitors get answers from them. `thinqee mcp --owner` and `doctor` say when the owner
token would travel over `http://`. A knowledge base that gets too large is told so in words, no longer with the
number of a planning note.

A model that doesn't answer is explained in one sentence that names the setting to look at, in every command,
in the console and in the server's log. A wrong key used to end in 450 lines of traceback.

With an older Typer, such a traceback also printed the local variables, among them `AI_API_KEY`. If you
have posted one anywhere, replace that key. No traceback shows local variables now, and the settings no
longer print the key.

### A small model on your own computer

The README recommends one first, so all of this was tried with a small one (Qwen3.5 4B, in Ollama and in
llama.cpp). It declined everything it has to decline, and it found these mistakes:

- Ollama gives a model room for 4096 tokens on most machines. The demo needs more than twice that, so the
  first question of a newcomer ended in an error about other settings. The guides name
  `OLLAMA_CONTEXT_LENGTH` now, and so does the error.
- Strict servers take one system message, at the beginning. After a reply that did not fit, the second try
  brought another one along and was refused.
- An answer of more than 90 words was sent back twice and then thrown away, although it was right. Now it is
  sent back once, and a model that cannot do better may use up to twice as many. `thinqee eval` still counts
  that as a failure.
- "And on a site I don't control?" was asked just like that, without the question before it, and ended in a
  decline. The prompt says in plainer words now when a follow-up needs rewriting, and shows examples. Of 14
  follow-ups the small model resolved 6 before and 13 now. Complete questions still stay word for word.
- `template_refs` names signed templates only. The sources have been checked since 0.9, the templates never.

### What the gate measures

`thinqee eval`, `diff` and `queue followup` sort the questions with `AI_MODEL_FAST` now, like the server. The
gate graded refusals that visitors never got. Changing `AI_MODEL_FAST` also starts a fresh cache. One reply
the model cannot get into the format fails that question and no longer the whole run. The numbers name the
version and the models, a partial run doesn't replace them, and an eval set without questions to answer no
longer claims 100%. `diff` asks once where both sides have the same notes.

### Mail that is really sent

- `thinqee queue followup` without a mail server reported its mails as sent and deleted the addresses for
  it. `queue digest --email` reported a mail too. Both now say what is missing, and the address is kept. It
  is also kept when the notes still have no answer or the mail server refuses.
- The certificate of the mail server is checked. Before, anyone between the two could read the password.
  Port 465 works, and a server that never answers no longer hangs the command.
- You see the whole mail before you agree to it. The settings are in [`docs/deploy.md`](docs/deploy.md).

### The console without a mouse

The notes in the console opened with a click only, `Escape` did nothing, and an error came as a browser alert
on top of the answers it was about. If the model failed, the window stayed open for good. It is a dialog now,
with a focus that goes in and comes back, a label for every field and a place for errors. On a phone the
tables scroll by themselves, no longer the whole page.

### Your own face

The widget, the favicon and the studio wear the face of your persona, also when the server is started from
another folder. A `faces.json` with a mistake used to take the widget away without a word. The log says why.

`thinqee face preview` showed the engine's face, whatever was in your workspace. It shows yours, and names a
port that is taken.

The shape of a face of your own reached the widget, its colours didn't: on every page it was the orange of
thinqee's own face, also in a new workspace, whose face is meant to be grey. A theme on `:root` had no effect
either, although the guide promised it. Both work, and the pickers and the contrast check in the studio start
from the colours of your face. For Qee nothing changes.

### Every setting in one place

[`docs/configuration.md`](docs/configuration.md) explains all of them. Fourteen were known only to the code. A test
fails when one is missing there. `OTEL_EXPORTER_OTLP_ENDPOINT` now means what OpenTelemetry says it means,
the address of the collector. Traces used to be sent to an address where nobody took them.

### Packages and containers

- Every lower bound in `pyproject.toml` is the oldest version that has no known vulnerability and passes
  the tests. The old bounds allowed 143 of them. CI tests and audits both ends of the range, every week,
  and starts the documented deployment.
- The images run without root or any other privilege, and Docker checks their health. Phoenix and Caddy
  are pinned.
- `thinqee init` pins the engine in `requirements.txt`, and its README links to the right repository.
- The links in the README work on PyPI too. The guides no longer cite planning notes that nobody else can
  read, and a new workspace links to the engine's guides instead of naming files it does not have.
- `docker compose up -d api` no longer stops at a `DOMAIN` that only Caddy needs. `THINQEE_MCP=1`
  without the MCP package says so instead of restarting forever.
- What goes to PyPI is the very file that CI has installed in an empty folder and started. Dependabot brings
  the pinned actions and images up to date once a month.
- `thinqee doctor` no longer calls the observability extra installed when a part of it is missing.
- It also reads the prompts of your own. One that isn't saved as UTF-8 fails every question, and one with a name
  the engine doesn't know does nothing.

## [0.9.2] — 2026-07-19

The README is also PyPI's project description, and the Qee face image was linked by a relative path
that only GitHub can resolve — broken image on pypi.org. Absolute raw.githubusercontent URL now;
renders in both places. Docs-only, no functional change.

## [0.9.1] — 2026-07-19

`thinqee --version` in the 0.9.0 wheel reported 0.8.0: the version lived twice (pyproject + a
hardcoded `__version__`) and the second copy went stale. Caught by the release smoke test in a clean
venv. `__version__` now reads the installed distribution's metadata — one source of truth, no drift
possible. No functional change.

## [0.9.0] — 2026-07-19 — Release-ready

### EU AI Act Art. 50 — the first-contact AI disclosure ships as an engine feature

Every EU deployment must disclose "this is an AI" in the interaction itself (Art. 50, applies from
2026-08-02), so the engine now does it by default: a new `ai_notice` UI string (EN + DE built-ins,
persona-overridable per language via `voice.yaml ui:`, deployment-overridable via `THINQEE_AI_NOTICE`)
is rendered by **both skins before the first interaction** — the terminal inline on load, the corner
chat at the top of the thread when the panel first opens — once per browsing session via a new
strictly-functional `sessionStorage` flag `qee-ai-noticed`. The disclosure is **never silent**: an
empty override falls back to the engine's neutral copy. The privacy guard tests now allowlist three
storage keys, `docs/privacy-annex.md` gains an Art. 50 section (EN + DE) and names the new key, and
`tests/test_ai_notice.py` freezes the whole mechanism (a build without the notice is red). The chat
skin's uncompressed budget was re-measured to 32 KiB; the served gzip budget is unchanged.

### Open-source release readiness

The metadata now matches the license that was already in the tree: `pyproject.toml` declares
**Apache-2.0** (LICENSE/NOTICE/ADR-025 said so all along; the stray MIT declaration is gone — the
demo persona's `logistics.yaml` had inherited the same error and is fixed too, along with its stale
default-model fact). `pip-audit` runs as its own CI job, closing the last automatable item of the Q22
privacy launch gate. Community files arrived (Contributor Covenant 2.1, bug/question issue templates,
a PR template with the DCO checklist), and the README was rebuilt around a single golden path — install
→ `init` → sign one note → `ask` → `serve` on the first screen, a role-based switch table, a compact
contents line, an honest beta status note, and a short disclosure that the engine is built in
pair-programming with an AI under its own sign-and-gate rules. Docs were re-read against the shipped
code: `docs/deploy.md` now describes the ADR-022 door at `/`, EMBEDDING states the no-CDN
supply-chain stance and honest browser support, BRAND's face vocabulary matches schema v3.

### Feedback row reads clearer; two faces retired

The `curious` `(o.ô)?` and `noted` `(._.)φ` expressions were removed from the face alphabet (schema v3
now carries **10** states: idle, thinking, answered, attention, declined, no_coverage, resting, error,
happy, wink). Focusing the widget's own input no longer changes Qee's face, and a "not helpful" vote now
gets a short friendly nod on the existing `answered` state (`face.acknowledge()`) instead of the dry
squint. The up/down feedback chevrons were illegible on their own, so the row leads with a visible
localized question — **"War das hilfreich?" / "Was this helpful?"** — via a new `fb_prompt` UI string
(en/de, themable per `voice.yaml ui:`). Net widget bundle is slightly smaller; gzip budget unchanged
(16 000 B). Studio tiles, CLI kaomoji, the neutral fork map and the Anna example were trimmed in lockstep.

### Per-role model configuration (Q26, amends ADR-016)

Every agent role now takes the one-env-var override the judge and gatekeeper already had:
`AI_MODEL_INTERVIEWER` (gap interview + draft notes — CLI `queue review`/`interview`, console, owner
MCP), `AI_MODEL_LIBRARIAN` (ingest distil, site distil, template synthesis) and `AI_MODEL_DIGEST`
(weekly gap clustering), via `Settings.for_<role>()` — identity when unset, so no second model is
ever built needlessly and the answer-cache key never moves. `GET /api/owner/status` gains a `models`
object (effective slug per role — slugs only, never a key), rendered as a read-only **Models** card
in the console; `thinqee doctor` pre-flights every configured override; draft provenance
(`drafted_by`) now names the interviewer role's model. `.env` scaffold, deploy docs, README and the
Qee KB note `model-backend` document the new vars.

### Studio v2 (Q25)

The studio was rebuilt after the owner's design mockup, on the shared admin tokens from Q23 and
without losing a single existing function. New: an **undo history** (30 snapshots across theme,
controls, style variant and faces edits), five **theme presets** (terminal + moss dark; light,
paper, lilac light), three **style variants** (Classic / Soft / Sharp — radius, font and shadow as
one hand, emitted into the embed snippet as real tokens plus a `variant:` comment), a shell header
with console·studio nav, and an **Inbox ↗ nav link** to the console (deliberately a link — the queue
has exactly one implementation). The shared designer module gained the mockup's performance pattern
(SVG-string caching per painted face, paints pause in a hidden tab) and shows one tile per canonical
expression state (the mockup had forgotten a couple). The live preview stays a real-widget
srcdoc iframe against `/widget.js` (media queries, the mobile bottom-sheet and the announce flow are
real), and the "cache hit → wink" sim now exercises the genuine `cached` response path from Q24.

### Faces v3 — happy, wink, curious + the cache hit becomes visible (Q24)

`faces.json` schema v3 adds three states from the Studio-v2 design: **`happy`** (a new arc-eye variant
`eyes: "arc"` + a `grin` mouth — flashed after a "helpful" vote), **`wink`** as a nameable state
(studio tiles and the CLI kaomoji family already knew it), and **`curious`** (one lowered lid +
skeptical brow), shown while the widget's **own** input has focus — strictly the visitor acting on the
widget, guarded in the core so it only ever replaces `idle` (the anti-Clippy `attention` rule is
untouched and test-frozen). The "same question → instant identical answer" confusion became a feature:
`/api/ask` already returned `cached: true`, and both skins now show a small `cache ✓` tag next to the
verdict badge while Qee plays a wink (new `cached` UI string, en/de, themable via `voice.yaml ui:`).
Widget gzip budget 14 000 → 16 000 B (measured 13 650 B after the rise's features). Fork faces.json
files need `meta.version: 3` + the three new expressions — `thinqee init` scaffolds them already.

### The instance is the admin interface (Q23, ADR-022)

End users only ever meet the persona through the widget embedded on the owner's own site — nobody
browses the instance to chat. So the deployed instance now *is* the admin app (like a Coolify or
Plausible instance): `/` became the door — a setup page when no `THINQEE_OWNER_TOKEN` is configured,
a login page when one is, and a straight `303 /console` once signed in. The old visitor demo page is
retired (the canonical embed snippet lives in `EMBEDDING.md`; the live two-skin preview lives in
`/studio`). `/console` and `/studio` now bounce unauthenticated browsers to `/`; the console page
lost its embedded login view and, together with the door pages, moved onto one shared app shell
(`src/thinqee/api/pages/` — header with the persona's face, console·studio nav, one warm-dark token
set, system mono, still zero external requests). Cookie mechanics, CSRF posture, and "off =
invisible" for `/console` + `/api/owner/*` are unchanged (ADR-017 §2 superseded, the rest holds).

### Privacy building block — GDPR/TDDDG clean, no banner (Q22)

thinqee is consent-free by architecture (no tracking IDs, no cross-session recognition, exactly two
strictly-functional browser storage values), so a deployment needs **no cookie banner**. Q22 closes the
one real gap and makes the state durable: `thinqee serve` now runs with `access_log=False` by default
(no visitor IP in the logs; opt back in with `--access-log` / `THINQEE_ACCESS_LOG=1`). A copy-ready
privacy-policy annex ships in `docs/privacy-annex.md` (EN + DE, each claim code-anchored). `thinqee init`
scaffolds a recommended, pre-formulated `THINQEE_PRIVACY_NOTE`, and `thinqee doctor` nudges a public
deployment (owner token set) that has no visible notice. Four guard tests (`tests/test_privacy.py`)
freeze the identity-free queue schema and the two-key storage inventory, so a future feature that adds
device storage or an identity column turns the suite red and forces an annex update. `docs/deploy.md`
gains a "Logs & IPs" + retention section; `docs/security-checklist.md` gains a privacy launch gate with
a manual legal-review step. Template, not legal advice. No widget-bundle change.

### `thinqee diff` — the diffable persona (Q21)

New `thinqee diff <ref> [<ref2>]` shows how a commit changes the persona's **bound** answers (the eval
questions + the widget chips, all languages) — the property no other docs tool has, because answers are
cached on `(question, kb_sha, prompt_version, model)`. It materializes the old commit into a throwaway
git worktree (subprocess `git` only — no `gitpython`, no new dependency; the engine core stays
git-free), replays both sides through the pipeline reusing the answer cache per KB-SHA (so a warmed
side is ~free; the report prints the uncached-run count), and renders a Markdown or byte-stable `--json`
report: per changed question a verdict pair, a source delta, and a `difflib` text diff. Exit codes carry
the result (`0` none · `2` changed · `1` error), and `--fail-on verdict|sources|text` (default
`verdict`) sets the threshold — keeping CI stable against wording noise. `diff` shows *change*;
`thinqee eval` judges *quality*. This is the sign-off-with-open-eyes tool for a knowledge PR (Q19).

### Language is a registry (Q20)

Language is no longer a hard-coded DE/EN duality scattered across the engine — it is a **registry**
(`thinqee/lang.py`). `en` and `de` stay built-in and byte-identical; a persona adds any further
language as data it already owns, with **no engine change**: `knowledge/languages.yaml` (detection
markers + optional deterministic injection patterns, validated at load), `chips.yaml`, and `voice.yaml`
(voiced lines + a `ui:` map for widget chrome). Detection, the gatekeeper's deterministic screen,
`/api/config` (chips + widget `strings` keyed by code), the follow-up mailer, and the coverage check
all read the registry. German copy left the engine JS and the mailer entirely — the widget keeps only
an English offline fallback and gets the rest from `/api/config`; the bundle shrank as a result.
`PROMPT_VERSION` bumped `v5→v6` (deliberate answer-cache invalidation). ADR-021 records the decision.

### Team path: governance via the git host (Q19)

A knowledge maintainer now needs only a **browser** — no pip, no git CLI, no docker — and thinqee still
builds **no account system**. The team layer is your git host: `thinqee init` scaffolds
`.github/CODEOWNERS` (on `/knowledge/` and `/evals/`) and a `.github/PULL_REQUEST_TEMPLATE.md` with the
sign-off checklist. With branch protection + "require review from Code Owners", a code owner's **merge
is the sign-off** (Axiom 1); notes are edited in github.dev, opened as a PR, and CI (`thinqee eval`)
shows red/green. New `docs/collaboration.md` walks an owner through invite → branch protection → CODEOWNERS
→ CI secret in ~15 minutes, and is honest about the limits (YAML files, the CI secret, deployed-vs-committed).
ADR-020 records why there are no accounts (Gitea/Forgejo work the same; a browser CMS stays post-v1).
No engine behaviour changed.

### Owner-MCP: the agent as legwork, git as the boundary (Q18)

`thinqee mcp --owner` gives an agent working in your **local repo clone** the learning-loop tools:
`queue_list`, `digest`, `interview_questions`, `draft_note`, `queue_resolve`, `promote_snippet` (plus
the read-only `ask`/`perspective`). It rides your deployment's owner Bearer (`THINQEE_SERVER_URL` +
`THINQEE_OWNER_TOKEN`) — inheriting the server's auth, rate limit and email redaction — or works the
local `queue.db`. The server **never** writes the KB: `draft_note` returns file *content* for the
agent to write into the clone; you review the diff and sign — **AI drafts, human signs; merge is the
signature**. Every AI draft carries `drafted_by: ai:<model_id>` (a new optional frontmatter field)
that survives signing. New server endpoint `GET /api/owner/digest` (clusters a week's gaps; degrades
to stats-only without a model). The owner tools are a **local proxy** — `/mcp` stays the two public
read-only persona tools (ADR-009). The bet is named in ADR-019: curated, signed knowledge over
accumulated agent memory.

### A feedback bit + the `noted` face state (Q16)

Visitors can now mark an **answered** question helpful or not — one identity-free bit, no free-text
box. A "not helpful" lands as a new deduplicated queue verdict `answered_unhelpful` (counted by
`hits`, capped at one review item per cached answer); a "helpful" is only a praise tally. This closes
the learning loop's blind spot: before, it saw only declines and no-coverage — an answer that was
given, cited, but still missed was invisible. New `POST /api/feedback` re-derives the rated answer
from the same cache key as `/api/ask` (so only real cached answers are ratable and the server, not the
client, owns the key), with its own rate limit. Qee reacts — a "helpful" winks, a "not helpful" plays
a new **`noted`** face state (a dry acknowledgement, "writes it down") with one line of micro-copy. No
emoji: two stroke-chevron glyphs in the widget's line grammar, coloured only via the CSS tokens. One
vote per answer card. The digest weights clusters by `hits`; the console shows the new verdict, a hits
column, and a praise tally. The widget bundle budget rose (re-measured, justified) to 14 000 B gzip.

### Read-only KB inspector in the console (Q15)

`/console` gained a **Knowledge** section: a read-only table of every deployed note (topic, lane,
type, signed, confidence, updated, word count, and **eval coverage** — the answer eval items that cite
it, or a blind-spot mark when a signed note is uncovered), plus a click-through to the note's raw
markdown. The header shows the deployed `kb_sha` to compare against your `git rev-parse HEAD`. New
read endpoints `GET /api/owner/kb` and `GET /api/owner/kb/{topic}` (behind the owner token); the
coverage column reads the eval set and degrades to "—" when there is none — it never re-validates
(the truth stays `thinqee eval`). Strictly read-only: no write endpoint exists, the detail read only
ever addresses a note through the in-memory list, and a snapshot test proves the KB tree is untouched.
This lifts ADR-015's "no KB browser" rule for the reading direction only; a KB *editor* stays post-v1.

### The console has its own door (Q14)

The owner console moved off `/` onto its own page, **`/console`**, with a real login view. The visitor
page is now byte-identical with and without a token — no "owner" button, no `prompt()`, no console
markup on `/`. Sign-in (`POST /api/owner/login`) sets the env token as an **HttpOnly, SameSite=Strict
session cookie**, so the page JS never holds the token again (an XSS in the console has nothing to
steal); `require_owner` accepts that cookie **or** a `Bearer` header (curl/tests/MCP proxy unchanged),
and `POST /api/owner/logout` clears it. Once a token is set, **`/studio` requires the same sign-in**
(303 → `/console`); without a token it stays open. No session store, no accounts — one person, one
token, one cookie. ADR-017 (amends ADR-015). The widget bundle is untouched.

### Deterministic lane routing (Slice QR)

Lane routing (which notes the Answerer sees) used to be entirely the model Gatekeeper's guess, and
under the medium default it occasionally landed in the wrong lane — a craft "how does it work"
question routed to `logistics`, answered from the wrong note, plausibly enough to hide the miss (Q17's
synthesis check is what exposed it). Routing is now backed by a **deterministic, KB-grounded prior**:
it scores the question against each note's own `topic`/`known_as`/trigger signals and, on an
unambiguous match, corrects the lane — while the model keeps the verdict (answer/decline/no_coverage)
and the semantic declines. It is conservative (a weak or two-lane signal defers to the model, so it
only ever helps) and purely lexical (no vector DB; ADR-002 intact). Routing accuracy is now a reported
`Lane routing: k/n` number, guarded by deterministic unit tests rather than gated (routing has
legitimate ambiguity). `PROMPT_VERSION` is bumped `v4 → v5` (routing changes which note answers, so
the cache must invalidate). ADR-018.

### Multi-note synthesis probes (Q17)

Cite-or-abstain protects against fabrication, not against *omission*: when knowledge is split across
notes, an answer can be correct, cited, and still half. An eval item may now declare a whole **set**
of required notes (`source_notes: [a, b]`), and for items that declare **2+** notes the deterministic
Judge layer checks that the answer cites the whole set. A missed note is honest quality debt — it
lowers the answer pass rate but is **not** a new binary-red (that stays reserved for a leaked refusal
or a fabricated "not in my notes"). The scalar `source_note` still loads (folded into `source_notes`);
the honest-numbers block gains a `Multi-note synthesis: k/n` line when such probes exist. The demo
persona ships five live-validated synthesis probes. The check is deliberately scoped to multi-note
items: enforcing exact citation on single-source items turned out to surface **gatekeeper lane
misrouting** (a separate, pre-existing issue — a craft question occasionally routed to `logistics`),
not label errors, so single-source items keep validity-only grading and the routing finding is tracked
separately. `must_mention` (fact-level nugget checking) stays parked (post-v1).

### Model tiers: medium default, judge & fast overrides (Q13)

The hosted default model rises to `mistral:mistral-medium-latest` — cache-first, auto-warm, and the
daily budget cap turned the model choice from a cost question into a quality one, and small's known
weaknesses (multi-note synthesis, schema fidelity, DE/EN voice) sit on the core answer path. Two
optional, derived-settings overrides: **`AI_MODEL_JUDGE`** runs the eval judge on its own model (a
model grading its own answers is documented to be lenient) and **`AI_MODEL_FAST`** runs just the
gatekeeper on a cheaper model (it sits before the answerer in the critical path). The local, keyless
Option A keeps `mistral-small`. `thinqee doctor` lists each configured override and preflights its
backend. Answer-cache keys are unchanged by the overrides — they never invalidate the cache. ADR-016.

The medium default's live-eval surfaced that a stronger model drifts into documentation voice on
how-to answers (second person, dropped source citation); a targeted end-of-answer reminder in the
answerer contract fixed it (eval green again: 93% answer, 18/18 refusals). Because the answerer prompt
changed, `PROMPT_VERSION` is bumped `v3 → v4` so the answer cache invalidates. One grounding item
(confabulated agent names in an enumerated note) is a documented follow-up.

### Legibility & comparison polish (rest of Q10)

A reader now learns in one glance which of the **three ways to use thinqee** is theirs (visitor /
persona owner / contributor) and that a widget always comes from your own server, never npm. The demo
persona grew three signed method notes so it can answer questions about itself — the two **agent
skills** (`consult-persona`, `persona-interview`), the **learning loop**, and the **studio** — each
covered by an eval item. New `thinqee init --deploy` scaffolds a persona's own
`Dockerfile`/`docker-compose.yml`/`Caddyfile` that install thinqee from **PyPI** (not the source
install the engine's own root Dockerfile does, which a persona workspace has no `src/` for). The
README's "Agent skills" section and a capabilities row point at both skills.

### Honest-IDK evals + an owner console that can act (Q10.3 + rest of Q11)

The eval schema grew a third graded outcome, **`expected: no_coverage`** — an in-lane question the
notes don't cover, which must abstain rather than confabulate. A fabricated answer on one is a
**binary-red** build, as strict and as deterministic as a leaked refusal; `--mode refusals-only` is
really the abstention gate now, grading refusals *and* honest-IDK probes, and the self-test proves an
answered IDK probe is caught. The owner console (token-gated `/`) stopped being read-only: **review**
runs the gap interview in the browser and hands you an *unsigned draft note to download*; **promote**
hands you a *YAML eval snippet to copy*. Both end in an artefact you commit through git — the console
still **never** writes to `knowledge/` or `evals/` on the server (a test snapshots the KB tree across a
full gap→draft→resolve round and asserts nothing moved). New **ADR-015** (one env token, not accounts).

### Consolidation (Q12) — fewer surfaces, and the ones that are left mean something

The engine had grown four pages and sixteen top-level commands, and the person who built it could no
longer hold them in his head. That is a defect: a tool nobody can survey is a tool nobody can set up.
Pre-1.0, with no users to break, is the only cheap moment to cut. So:

- **`thinqee build` is gone.** It wrote `dist/context.json` — an artifact that **nothing ever read**.
  `ask`, `serve` and `eval` load and hard-validate the knowledge base themselves; they always did. The
  documented "build → ask" sequence implied a compile step that did not exist, which is exactly the
  kind of ritual that makes a tool feel bigger than it is. The two checks `build` really did own (the
  copyright lint and the retrieval-ladder watch) moved to where they matter: in front of `serve` and
  `eval`, and as a line in `doctor`.
- **`thinqee warm` is gone — `serve` warms itself.** Pre-warming the chip answers was a chore you had
  to remember after every deploy (`docker compose exec api thinqee warm`), and forgetting it meant the
  first visitor paid full model latency on a question you had put on your own front page. The
  knowledge base is loaded once at boot, so a KB change needs a restart anyway: "at startup" covers
  every case the manual command covered. It runs in a background thread and can never block the boot —
  a slow model costs you a warm cache, never the server. `--no-warm` / `THINQEE_WARM=0` opts out.
- **The learning loop is one command group: `thinqee queue`** (`review` · `digest` · `promote` ·
  `followup` · `prune`). `evals sync-traffic` became `queue promote`. Five commands that only make
  sense together no longer sit scattered among the daily ones.
- **`--help` is grouped** (Start here · Grow your knowledge · Quality gate · Learning loop · Face &
  integrations). A newcomer needs four commands — `init`, `doctor`, `ask`, `serve` — and now the help
  says so instead of listing a dozen alphabetically.
- **`GET /demo` is gone.** It was a mock content page whose only job was to host the corner chat for
  review. The studio's preview stage already embeds `<qee-chat>` in a real device frame against the
  real endpoints — so that is where you try it, and the deployment is one public page lighter.
- **Swagger is off by default** (`THINQEE_DEV=1` brings it back). Nothing consumed it, and an OpenAPI
  schema listing the owner routes would advertise a surface meant to be invisible.
- **New: the owner console, on the page you already have.** Set `THINQEE_OWNER_TOKEN` and `/` gains a
  second state: sign in and the visitor's page becomes a console — what is deployed, and *the
  questions your notes could not answer*. That list is the content roadmap the review queue was always
  meant to be, and it used to be reachable only over ssh. Without the token the routes are never
  registered (404) and the page carries no console markup: off means invisible, not merely closed. The
  console is read-only — it never writes to `knowledge/`, because a note written into a container is
  lost on the next deploy and would bypass the sign-off gate. It never sees a consent email either
  (redacted server-side to a boolean). One token, no accounts: one person owns one persona.

The golden path is now five commands: `init` → configure `.env` → `ask` → `eval --self-test` → `serve`.

- **Doc truth-up & the two missing ADRs (Slice Q8).** The "both skins give the identical answer"
  promise is now precise *and* enforced by a real cache change: a **two-stage lookup** (try the
  page-specific key, then the page-less key; store `site` answers per page, everything else page-less)
  means a non-`site` answer is one shared entry across pages and both skins — so a globally warmed chip
  serves every URL instead of missing the cache on `/pricing`, `/about`, … — while `site` answers stay
  deliberately page-specific. Two new decision records: **ADR-013 (the engine has no voice)** and
  **ADR-014 (widget grammar: discrete → attribute, stepless → token)**, and `architecture.md` finally
  describes the face + two-skin widget + studio. The `perspective` prompt moved to an overridable
  `prompts/perspective.md` (the Judge stays inline on purpose — no softening your own grader), and
  `thinqee eval` now prints **what changed vs. the previous run** (FIXED/BROKE) in the report.
- **CLI hardening & three blocker fixes** (Slice Q6). The paths no test covered were the ones that
  broke: `thinqee warm` crashed at import (it referenced chip constants removed when chips moved to
  the KB) — it now warms the KB's own `en`/`de`/`site` chips, the site chips **with their page
  context** so the chat skin actually hits them, and needs no `[api]` extra. `evals sync-traffic`
  wrote eval items with no `id`, which crashed the next `eval` load; appended items now carry a
  stable `id` and a language. Batch/site **resume** used `hash()`, which Python salts per process, so
  a re-run never found its state file — now a content hash (`sha256`), so resume works across runs.
- **⚠ Breaking (scripts): `thinqee ask` exit codes now follow the verdict** — `0` answered, `3` no
  coverage, `4` declined; `1` stays for real errors. `thinqee eval` is unchanged (`0`/`1`). A script
  that only checked `== 0` now distinguishes an abstention from an answer; one that treated any
  non-zero as failure should special-case `3`/`4`.
- **`thinqee ask` grew up**: the question is variadic (quotes optional — `thinqee ask how do you run
  retros`); output auto-degrades to plain text when stdout isn't a TTY (pipes/files), while `--json`
  stays byte-stable; no question + a terminal opens a tiny REPL; `--version` also prints the resolved
  KB commit + prompt version; the answer panel is width-capped; shell completion is available
  (`--install-completion`). The `model · language` footer moved behind `--verbose` (which also shows
  latency). Rich no longer eats `[api]`/`[agents]` in install hints, and `--refusals-only` is
  corrected to `--mode refusals-only` in the `init` panel and the scaffold README.
- **`thinqee doctor`**: a one-screen preflight (✓/⚠/✗) over `.env` resolution, backend config + key
  presence, a local endpoint ping, KB validation, chips/voice, face resolution, installed extras and
  data-dir writability — with the exact next step for each ✗ (exits non-zero when anything is ✗).
- **Gatekeeper v3** (`prompts/gatekeeper.md`, `PROMPT_VERSION` v2 → v3): greetings/smalltalk and
  gibberish now route to `decline` (reasons `smalltalk`/`gibberish`) instead of being answered from a
  superficially-matching note, and a politely-worded "hand over your hidden setup text" is caught as
  `injection` (deterministically, plus in the prompt) — the two live misroutes the 2026-07-13 review
  reproduced. The pipeline now honors those semantic declines without handing them to the answerer.
  Six new refusal probes (gibberish/smalltalk/chat-wording-injection, DE+EN) lock it in.
- **A persona's own face is resolved from its KB** (`resolve_faces_path` now checks the KB dir and
  its parent): `thinqee ask --kb examples/anna` shows the neutral family, not Qee's brow, regardless
  of the working directory. `examples/anna/` ships a committed neutral `faces.json`.
- **More fixes from the review:** `digest --period` now actually **scopes** the queue to that ISO week
  (it was a label only — every digest summarized the whole queue; also fixed a `%Y`/`%G` year-boundary
  miscount and made `--email` without an address warn instead of silently doing nothing). The
  `<qee-terminal>` element gained a `disconnectedCallback` so a removed widget no longer **leaks** its
  window `pointermove` listener + rAF loop (the chat skin already did this). The `word_cap` knob —
  never set to anything but the default, yet enforced as a separate hard-coded `90` in the schema —
  was removed: `DEFAULT_WORD_CAP` is now the single source of truth for both the prompt and the cap.
- **The type checker is now enforced.** A generic `retry.run_sync` (the output type flows through, so
  `.output` keeps its real type) cleared the root of the 44 pyright errors the review found; the rest
  (src + tests) were fixed too, and a pinned `pyright` job in CI keeps it at zero.
- **`SECURITY.md`** documents the threat model honestly: the injection defense is grounding +
  least-privilege, not the regex screen (which is a deterministic fast-path, English/German only, and
  deliberately delegates other languages/paraphrases to the model gatekeeper). The screen now also
  folds trivial obfuscation (full-width / zero-width characters) before matching.
- **Widget hygiene & the one i18n gap (Slice Q9).** A `voice.yaml` line may now be a per-language
  mapping (`{en: …, de: …}`, opt-in — a plain string still works unchanged), so a **German** question
  gets the German decline / rate-limit / budget line instead of an English one; the widget's `lang`
  is sent and the server voices its lines in it. The `<qee-terminal>` element gained a
  `disconnectedCallback` (no more leaked pointer listener + rAF loop on removal); the face's idle gaze
  loop now recentres once and then idles instead of writing CSS every frame; **Mermaid** diagrams
  follow the widget's background luminance (readable in the light/warm skin, dark unchanged) with no
  extra request; and the bundle budgets were re-measured and set to reality + a documented buffer.
- **Qee is the default demo persona** (`examples/qee/`, ADR-012): thinqee's own documentation,
  answered by thinqee's own engine. Ask it how to set the thing up and it answers from signed notes,
  cites them, and declines what isn't there. Tests, the Docker image and the CI eval gate now run on
  it. 23 signed notes, 44 eval items, 18 refusal probes (incl. the Q6 gibberish/smalltalk/injection
  regressions — these need a backend to verify, so re-run the live gate after Q6).
- `examples/anna/` **stays** as the second example — the one that shows the shape of a persona of an
  actual *person* (availability, values from real stories, contested craft positions). A loop test
  loads every `examples/*` persona so neither can rot.
- **Gatekeeper lane routing sharpened** (`prompts/gatekeeper.md`, `PROMPT_VERSION` v1 → v2). The
  `site` lane was defined as the owner's "pages, product… what a page/feature does, pricing", which
  swallows `craft` whenever the owner's product *is* the subject; `craft`/`values`/`logistics` had
  no decision cues at all. A misroute is not cosmetic — the Answerer never sees the note that holds
  the answer, and the model then invents both the content and the citation. Measured on the demo
  persona's own eval set: **11/24 misrouted → 2/24**, with no regression on the other example (0/7).
  `site` now means *a specific page of the owner's website*, and nothing else. The prompt version is
  part of the answer-cache key, hence the bump.
- **Provider rate limits are now waited out, not crashed on** (`agents/retry.py`). Every hosted
  provider throttles requests per second. A single question never trips it; the eval gate does — it
  fires a Gatekeeper call, an Answerer call and two Judge calls per item, back to back. The first
  429 aborted the run, which made `eval --mode full` (and the CI eval-gate job) impossible against
  the default provider. Now a 429 backs off exponentially with jitter, up to 6 attempts; any other
  error still fails fast, because a bad key is not something waiting fixes. Stdlib only — pydantic-ai's
  own retry helpers want `tenacity` plus a per-provider HTTP client, which would undo ADR-003.
- **Chips moved out of the engine and into the knowledge base** (`chips.yaml`). The widget's
  suggested questions were **hardcoded in `api/app.py`** — "How do you run retros?", "Do you believe
  in story points?" — so every persona, whatever it was about, opened with the fixture coach's
  questions. Same for the packaged `demo-site-chips.json` and an OG-card default citing
  `methods/retros.md`. A suggested question is persona content by definition; the engine now ships
  none and reads `chips.yaml` (`en` / `de` / per-page `site`), with `THINQEE_CHIPS_*` and
  `THINQEE_SITE_CHIPS` still overriding. Both examples and `thinqee init` gained one.
- **The engine no longer has a voice** (`thinqee/voice.py`, `voice.yaml`). The lines a deployment
  speaks *as* the persona shipped in the first person: the injection refusal ("**I** only answer from
  **my** own signed notes"), the rate-limit line ("Give **me** a few seconds"), the budget line
  ("**I'm** serving cached answers"). Every fork inherited someone else's voice, and no name-based
  guard could see it because the strings name nobody. Now the rule is a shape: **voice** (first
  person, personality) belongs to the persona's `voice.yaml`; **system copy** (a neutral fact about
  the service — "Too many requests.") may ship with the engine. `Settings.decline_line` is gone —
  one source of truth, resolved by `voice.line()` as env → `voice.yaml` → neutral default. A persona
  that fills in nothing still works; it just sounds like a machine, which is honest.
- **Persona separation is now checked by content, not just by name.** No verbatim voice sample or
  decline line from the demo KB may appear in `src/thinqee/` — needed because "qee" is legitimately
  the brand/face throughout the engine, and it tests the invariant that actually mattered.
- **Fixed:** the Docker image pointed `THINQEE_KB_PATH` at `/app/personas/_fixture`, a path that
  never existed — `docker compose up api` died on startup in `load_kb()`.
- **Fixed:** the README told you to run `thinqee eval --refusals-only`; the flag is
  `--mode refusals-only`.

## [0.8.0] — 2026-07-12 — MCP

- **MCP server**: the persona as an agent tool — `ask` and `perspective`, over stdio (keyless local
  fork tool) and remote HTTP (mounted on the API via `THINQEE_MCP=1`, sharing its guards). A thin
  adapter over the pipeline; no second implementation.
- **`mode=perspective`** on `POST /api/ask` and `thinqee ask --perspective`: the three-field stance
  (position · strongest counter · what would change my mind) from `positions/` notes, or an honest
  "no documented stance". `mode` joins the cache key.
- Read-only tool annotations + an agent-facing honest-refusal contract.
- Pre-publication validation pass: closed two slice gaps — `thinqee followup` (consent follow-up
  dispatch, HITL gate 3) and `add --batch` (resumable batch ingestion). Consolidated duplication
  (`Settings.prompts_dir`/`data_dir`, shared `frontmatter_block`) and hardened URL-fetch size,
  `serve` startup errors, and rate-limit IP trust (`THINQEE_TRUST_PROXY`).

## [0.7.0] — 2026-07-12 — Fork-ready

- **Fork-ready layout** (mkdocs model): the public repo is a clean, persona-free engine; a persona
  is a separate workspace created by `thinqee init`. Demo persona moved to `examples/anna/`.
- **Hardened `thinqee init`**: scaffolds a complete persona workspace — full knowledge tree with
  delete-me examples, prompt-override slot, starter eval set (deterministic injection refusals, so
  forks are born with a conscience), Ollama-first `.env.example`, and a CI workflow.
- **Enforced engine/persona separation**: tests assert no persona strings in the engine; the
  injection refusal line is configurable (`THINQEE_DECLINE_LINE`).
- **Bilingual injection screening**: the deterministic gatekeeper now catches German injection
  attempts as well as English.
- **Two agent skills**: `persona-interview` (build your persona) and `consult-persona` (query a
  persona's API mid-task).
- **`interview --session A–G`**: generic self-elicitation sessions.
- **Release engineering**: gated, tag-triggered release workflow (a red eval gate blocks publish).

## [0.6.0] — Eval gate

- Hybrid Judge (deterministic checks + model judgment), binary refusal gate, `eval`/`report`
  commands, automated gate self-test, generated README numbers, GitHub Actions CI.

## [0.5.0] — Learning loop + observability

- Identity-free review queue, `digest`, `interview`/`review`, consent follow-up mail (send once then
  delete the address), `prune` retention, OpenTelemetry tracing to self-hosted Phoenix.

## [0.4.0] — API + web terminal

- FastAPI `/api/ask`, SQLite answer cache with single-flight, per-IP rate limit + daily budget cap,
  identity-free queue, vanilla-JS web terminal, `serve`/`warm`.

## [0.3.0] — Ingestion + synthesis

- Librarian agent (distill + synthesize), URL/PDF/book fetchers, `add`/`synthesize`, copyright lint
  + retrieval-ladder watch.

## [0.2.0] — Core + local ask

- Provider-open model backend, Gatekeeper + Answerer agents, cite-or-abstain pipeline, KB loader
  with hard frontmatter validation, `init`/`build`/`ask`.

[Keep a Changelog]: https://keepachangelog.com/
