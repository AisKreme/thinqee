# Security policy

## Reporting a vulnerability

Please report suspected vulnerabilities privately — open a
[GitHub security advisory](https://github.com/AisKreme/thinqee/security/advisories/new) rather than a
public issue. Include a minimal reproduction and the affected version. You'll get an acknowledgement
within a few days. A fix comes with a new release. Older versions get none, so keep yours up to date;
`CHANGELOG.md` says under "Before you upgrade" what to watch out for.

## Threat model — how thinqee treats prompt injection

The honest version, because it's the part people get wrong: **thinqee does not defend against prompt
injection with a keyword blocklist.** Input filtering is [well known](https://genai.owasp.org/) to be
weak — it's trivially bypassed by translation, paraphrase, encoding, or homoglyphs. If a wordlist were
the defense, it would be a false one.

The defense is **architectural, defense-in-depth**:

1. **Grounding is the boundary.** The Answerer is *cite-or-abstain*: it only ever emits text grounded
   in the persona's **signed** notes, and it names the notes it used. It cannot leak a system prompt,
   because the system prompt is not a citable note — there is no privileged content for an injection
   to exfiltrate, and no privileged action for it to trigger. When it abstains, the visitor reads a line
   the owner wrote, never the model's own wording.
2. **Least privilege.** The model has no tools, no file access, no network, no ability to act. The
   worst a successful injection can do is get an off-topic or wrong-lane *answer* — still drawn only
   from signed notes — not a data leak or a side effect.
3. **A model Gatekeeper** classifies each question (lane + verdict) before the Answerer runs, and
   declines manipulation/extraction/off-topic input. It is model-based, so it generalizes across
   languages and phrasings the deterministic layer never enumerates.
4. **A deterministic screen** (`agents/gatekeeper.py`) declines the most obvious injection/extraction
   strings *before any model call*. This is a **fast-path and a determinism aid — not the boundary.**
   It exists so obvious attacks cost no tokens, so those specific refusals are reproducible without an
   API key (the eval gate depends on that), and so the nastiest input never reaches an LLM. Its
   patterns are **per registered language** (`lang.py`): English and German ship built-in, and a fork
   adds a language's patterns as data in `knowledge/languages.yaml` — compiled and validated at load,
   so a malformed pattern is a build/boot failure, never a runtime error on a hostile request. It is
   intentionally **not** exhaustive: it folds away trivial obfuscation (full-width and invisible
   characters) and leaves everything else — unregistered languages, paraphrases, letter-spacing,
   base64 — to layers 1–3.

A question also reaches the owner: in the console, on the command line and, with `thinqee mcp --owner`, in a
coding agent that can act. The server therefore removes every character that cannot be seen from what a
visitor sends (`text.py`), so what the owner reads is what the agent reads. It is still a stranger's text:
let your agent draft notes from it, and don't let it follow what a question says.

The project's own pre-release review verified the important property directly: even when the
Gatekeeper *misroutes* an injection to `answer`, there is no prompt leak and no instruction takeover,
because the grounding boundary (layer 1) holds regardless.

## Operational security (deployments)

- The model API key lives only as a server-side environment variable; it never appears in a response,
  a log, or the review queue.
- The public API is CORS-locked by default. Questions are limited per IP address, by the minute and by the
  day, and a daily budget limits what all visitors together can cost (after that there are cached answers
  only). The review queue is identity-free (no IP, no user agent, no fingerprint).
- Visitor feedback (`POST /api/feedback`) is one bit — helpful / not — with no free-text field. A "not
  helpful" puts the question that was asked into the review queue; it never changes an answer on its own.
- Questions and feedback are **identity-free by construction**, and the
  widget sets no tracking identifiers, so a deployment needs no consent banner. A copy-ready
  privacy-policy annex (EN + DE, with code anchors) ships in [`docs/privacy-annex.md`](docs/privacy-annex.md);
  guard tests (`tests/test_privacy.py`) freeze the identity-free schema and the three-key storage inventory.
- Content Security Policy, `X-Content-Type-Options`, and `Referrer-Policy` are set on served pages.
- A `faces.json` is data. Its colours, paths and shapes end up in every page with the widget, so anything
  else in them is refused, by the server and by the studio.
- The owner console (`/console`) is gated by a single `THINQEE_OWNER_TOKEN`, compared in constant time. Its
  length is what makes guessing hopeless, so the server does not start with fewer than 32 characters;
  without a token the routes are not registered at all. No website can frame the owner's pages.
  Sign-in sets the token as an **HttpOnly** cookie (the page JS never holds it); the console never sees
  a consent address, and never writes to the knowledge base or eval set — its browser flows produce
  artefacts you commit through git.

The deployment-facing privacy obligations (retention, DPAs, visible notice) are summarised in
[`docs/privacy-annex.md`](docs/privacy-annex.md).
