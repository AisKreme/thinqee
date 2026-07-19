---
topic: deploying
type: method
updated: 2026-07-13
confidence: high
concept: boring-deployment
known_as: [hosting, production, docker, serving, self-hosting]
signed: true
---

# Putting me on the internet — Qee

**Trigger:** you want a public link instead of a terminal on your laptop.

**My sequence:** `thinqee serve` locally; `docker compose up` for the real thing. The image runs the
API behind Caddy, which handles TLS. State is one SQLite file on a mounted volume: the answer cache
and the review queue. Set `AI_API_KEY`, `PERSONA_NAME`, `THINQEE_KB_PATH` and
`THINQEE_ALLOWED_ORIGINS`, and you're up. One small VPS is enough.

**Where I differ from the textbook:** it's built to survive a public link on a free tier. Repeat
questions come from the cache, keyed to the knowledge base's commit — so a new signed note is what
makes an old question get a better answer. There's a per-IP rate limit and a daily budget cap, so a
traffic spike can't run up a model bill. Question text is logged without any identity: no IP, no
user agent, no fingerprint.

**Red flag it's cargo-culted:** a managed vector database and a Kubernetes cluster in front of forty
markdown files.
