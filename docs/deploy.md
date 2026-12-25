# Deploy runbook (EU VPS + Docker Compose)

The engine ships a reference deployment: one `api` container + a SQLite volume, optionally behind
Caddy for automatic HTTPS. A persona repo gets its own set with **`thinqee init --deploy`**
(or `thinqee init ./p --deploy`), which scaffolds a `Dockerfile` / `docker-compose.yml` / `Caddyfile`
that install thinqee from PyPI and copy the signed workspace in. Don't hand-copy the engine's own root
`Dockerfile`: it does a *source* install (`pip install ".[…]"` over `COPY . /app`), and a persona
workspace has no `src/` — the scaffolded persona Dockerfile installs thinqee from PyPI instead, in the
version its `requirements.txt` pins.

The server runs as the user `thinqee`, without root and without any extra privileges, and Docker checks
`/healthz` every 30 seconds.

## One-time

1. An EU VPS with Docker + Docker Compose. Point a DNS `A`/`AAAA` record at it.
2. Create `.env` on the server (never committed):
   ```
   PERSONA_NAME=Anna
   THINQEE_KB_PATH=/app/examples/anna     # or your mounted knowledge/
   AI_MODEL=mistral:mistral-small-latest
   AI_API_KEY=...                              # server-side only
   # AI_MODEL_JUDGE=mistral:mistral-large-latest  # optional: a different model grades the evals
   # AI_MODEL_FAST=…                              # optional: a small model for the gatekeeper hop
   # AI_MODEL_INTERVIEWER=…                       # optional: gap interview + draft notes
   # AI_MODEL_LIBRARIAN=…                         # optional: ingest distil / synthesis
   # AI_MODEL_DIGEST=…                            # optional: weekly digest clustering
   THINQEE_ALLOWED_ORIGINS=https://your-site.eu
   THINQEE_CONTACT_EMAIL=you@your-site.eu
   THINQEE_DAILY_BUDGET=500                    # questions per day that may reach the model
   THINQEE_OWNER_TOKEN=...                     # optional: unlocks the owner console at /console
   ```
   Every other setting is explained in [`configuration.md`](configuration.md).

   The hosted default is `mistral:mistral-small-latest`: an answer takes two model calls while a
   visitor waits, and this model reasons only when asked to. All `AI_MODEL_*` per-role overrides are
   optional; unset, every role follows `AI_MODEL`.

### Any OpenAI-compatible provider

A provider without a slug of its own works through its endpoint:

```
AI_BASE_URL=https://api.your-provider.eu/v1
AI_MODEL=the-model-name        # as the provider spells it, without a prefix
AI_API_KEY=...
AI_REASONING_EFFORT=none       # a visitor is waiting; leave it out if the model has no such setting
AI_TEMPERATURE=0.2             # stay close to the notes
AI_MAX_OUTPUT_TOKENS=700       # caps the price of a single answer
# AI_OUTPUT_MODE=json_schema   # only if the provider cannot be forced to call a tool
```

`thinqee doctor` tells you when one of these cannot work. Where a provider's company sits says nothing
about where your visitors' questions are processed. With Mistral, for example, processing in the EU takes
the regional endpoint `https://api.eu.mistral.ai`. Look it up before you write it into a privacy policy.

## Deploy

```bash
git pull
DOMAIN=ask.your-site.eu docker compose --profile tls up -d --build
curl -s https://ask.your-site.eu/healthz  # {"status":"ok",...}
```

Redeploy after a code or KB change is the same two lines. The SQLite cache/queue live on the
`thinqee_data` volume and survive restarts; a changed note or prompt naturally invalidates the cache
(their content is part of the cache key), and the container **re-warms the chip answers itself at startup** —
there is no warm step to remember (it used to be a `docker compose exec` you could forget, and
forgetting it meant the first visitor paid full model latency on your own front-page question).

## Pinning every package

`requirements.txt` pins thinqee, not the packages below it, so two builds of the same commit can differ.
[uv](https://docs.astral.sh/uv/) writes all of them down, with checksums:

```bash
uv pip compile requirements.txt --universal --python-version 3.12 --generate-hashes -o requirements.lock
```

In the `Dockerfile`, copy `requirements.lock` instead of `requirements.txt` and install it with
`pip install --require-hashes -r requirements.lock`. From then on nothing updates by itself, not even a security
fix: run the command again with `--upgrade` from time to time.

## The owner console

Set `THINQEE_OWNER_TOKEN` (32+ random characters — `openssl rand -base64 32`) and open
`https://ask.your-site.eu/`: the instance **is** your admin app — a login page takes your
token and forwards you to `/console`. (Visitors never browse the instance: they meet the persona
through the widget embedded on your own site, `EMBEDDING.md`.) You get
what is deployed (persona, KB commit, note count) and the questions your notes could not answer — the
queue that lives on the `thinqee_data` volume. That list is your content roadmap. Two actions per
question, right in the browser:

- **review** runs the gap interview — the model asks follow-ups, your answers become an **unsigned
  draft note you download**. Save it into `knowledge/`, sign it, commit, redeploy.
- **promote** turns the question into a **YAML eval snippet you copy** into `evals/questions.md`.

A **Knowledge** section shows what your persona actually knows *right now*: every deployed note with
its lane, signed state, confidence, age and eval coverage — a signed note with no covering eval item
is flagged. Click one to read its raw markdown. The header shows the deployed `kb_sha` so you can
compare it against your `git rev-parse HEAD` (deployed vs. committed). It is strictly read-only — to
change a note you edit it in the repo and commit; the server never writes here.

The same review work is available to an **agent** in your repo clone: `thinqee mcp --owner` exposes
the queue, digest, gap-interview, draft-note and promote tools over MCP. Point it at this deployment
with `THINQEE_SERVER_URL=https://ask.your-site.eu` + `THINQEE_OWNER_TOKEN` (the console token), or omit
`THINQEE_SERVER_URL` to work the local `queue.db`. Owner interview/draft/digest calls run **past the
visitor daily budget** (they are your work, not traffic). The agent writes draft notes into your clone
for you to review and sign — the server never writes the KB.

For **non-technical maintainers** who tend the knowledge without installing anything, the team layer is
your git host: `CODEOWNERS` + branch protection make a code owner's merge the sign-off gate, and notes
are edited in the browser (github.dev). The full setup — invite, branch protection, CI secret — is in
[`collaboration.md`](collaboration.md).

Sign-in sets an HttpOnly session cookie (the page JS never holds the token), so `/console` and the
`/api/owner/*` API ride the cookie; a `Bearer` header still works for curl. Once a token is set,
**`/studio` requires the same sign-in** (it bounces to `/console` until you do); without a token
`/studio` stays open. Without the variable the console does not exist: `/console` and the API 404, and
`/` carries no console markup. Crucially, the console **never writes to your knowledge base or eval
set on the server** — both flows end in an artefact you commit through git, because a file written into
a container is lost on the next deploy and would bypass the sign-off gate. The only server state it
touches is the queue's own `resolved`/`promoted` bookkeeping. Owner requests bypass the visitor cache
and daily budget. Rotate the token by changing the env var and redeploying.

## Embedding the widget

Visitors meet the persona through the widget **on your own site**: drop `<qee-terminal>` or
`<qee-chat>` plus `<script type="module" src="https://ask.your-site.eu/widget.js"></script>` into your
page and set `THINQEE_ALLOWED_ORIGINS` to the address of that page, or the browser blocks the script. The
full snippet, the settings for a site with a strict Content-Security-Policy and the token API are in the
engine repo's `EMBEDDING.md`.

## Logs & IPs

thinqee is built to keep visitor IPs out of any durable store, so there's no IP retention duty to
manage — by default nothing writes them:

- **App access log: off by default.** `thinqee serve` calls uvicorn with `access_log=False`, so request
  lines (which carry the visitor IP) are not logged. Error and startup logs are unaffected — you still
  see crashes. Turn it back on for debugging with `thinqee serve --access-log` (or
  `THINQEE_ACCESS_LOG=1`); **if you do, you own the retention** of those IPs (rotate/expire them).
- **Caddy access log: not enabled.** The shipped `Caddyfile` doesn't turn on Caddy's access log, so the
  reverse proxy doesn't log IPs either. Leave it that way unless you have a reason and a retention plan.
- **Rate limiter: in-memory only.** Per-IP token buckets live in process memory (`api/ratelimit.py`)
  and are never persisted — an IP is used transiently for abuse protection (Art. 6(1)(f)), then gone.
- **Everything else:** cap the remaining container logs with Docker rotation, e.g.
  `--log-opt max-size=10m --log-opt max-file=3` (or the compose `logging:` block).

Before a public launch, copy [`privacy-annex.md`](privacy-annex.md) into your site's privacy policy —
it states exactly what is stored, why, and for how long.

## Retention

The server deletes old questions and answers by itself, when it starts and once a day after that. The
defaults are what the privacy annex states. Other periods go into `.env`; put the same numbers into your
privacy policy:

```
THINQEE_UNRESOLVED_DAYS=180   # questions you have not reviewed
THINQEE_RESOLVED_DAYS=90      # questions you have reviewed
```

`thinqee queue prune` does the same at once. Follow-up email addresses are never kept past their single
send (`mark_dispatched` deletes the address, keeping only a timestamp).

## Answering a visitor by mail

A question your notes cannot answer may come with an email address, so that the visitor hears once when
there is an answer. The finished widget has no field for it. A client of your own sends the address as
`contact_email`, together with the question. When the note is signed and deployed, run the follow-up where
the queue is:

```bash
docker compose exec api thinqee queue followup
```

It shows you every mail and sends it after your yes. The address is deleted with the send. Without a mail
server, or when the notes still have no answer, nothing is sent and the address is kept. In `.env`:

```
SMTP_HOST=smtp.your-provider.eu
SMTP_PORT=587                                  # or 465; encrypted either way, and the certificate is checked
SMTP_USER=...
SMTP_PASSWORD=...
SMTP_FROM=you@your-site.eu                     # default: SMTP_USER
THINQEE_TERMINAL_URL=https://your-site.eu/ask  # the page with your widget; the mail links to it
```

The wording is yours: `followup_subject` and `followup_body` in `knowledge/voice.yaml`.
`thinqee queue digest --email` uses the same mail server and writes to `THINQEE_CONTACT_EMAIL`.

## Behind another proxy or your own backend

The rate limit counts per visitor, so the server has to know which address is the visitor's. The compose
file sets `THINQEE_TRUST_PROXY=1` for the one proxy in front of it, Caddy. Put a CDN in front of that and
it is `2`. Whoever opens the port to visitors without any proxy has to set it to `0`, or they can pass off
a forged `X-Forwarded-For` as their address.

Of the questions that reach the model, a visitor gets 100 per day (`THINQEE_RATE_PER_DAY`), so that nobody
can use up the 500 of `THINQEE_DAILY_BUDGET` alone. Cached answers cost nothing and don't count.

If your own backend asks on behalf of its visitors, they all arrive from one address. Limit them there. Here,
set `THINQEE_RATE_PER_DAY=0` and raise `THINQEE_RATE_PER_MIN` (10 by default, plus `THINQEE_RATE_BURST` at
once). The daily budget stays in force either way.

A question that takes longer than `THINQEE_ANSWER_TIMEOUT` seconds (25 by default) or fails ends in HTTP
503 with the verdict `unavailable`. Give any proxy or client in front of thinqee a few seconds more.

## Upgrading from 0.9

The container used to run as root, and so an existing volume belongs to root. Hand it over once, or the
new version cannot write to it:

```bash
docker compose build
docker compose run --rm --user root --cap-add CHOWN api chown -R thinqee /data
docker compose up -d
```

The MCP endpoint is `/mcp`, as documented; it used to answer at `/mcp/mcp`.

## Rollback

`git checkout <previous-tag> && docker compose up -d --build`. The volume is untouched.
