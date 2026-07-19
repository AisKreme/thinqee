# Collaborating on a persona (the team path)

Setting a persona up and *tending its knowledge* are different jobs. The person who writes and
maintains the notes should need **no pip, no git CLI, no docker** — just a browser. thinqee makes that
work without building an account system of its own: **the team layer is your git host.** GitHub or a
self-hosted Gitea/Forgejo already give you identity, permissions, review, and an audit trail;
`CODEOWNERS` + branch protection turn thinqee's sign-off gate into enforced infrastructure; the
in-browser editor (github.dev) is the markdown editor nobody has to build; and CI (`thinqee eval` on
every PR) is the red/green quality gate a maintainer reads without installing anything.

Why no accounts inside thinqee? Because a second identity store would be worse than the git host's:
another thing to secure, recover, and audit, duplicating what the host does well. (Recorded as
ADR-020, "the team layer is the git host".)

## The roles

| Role | Needs | Does |
|---|---|---|
| **Owner / setter** | pip, git, docker | deploys, holds the console token, sets branch protection, **signs by merging** |
| **Knowledge maintainer** | a browser + a repo invite | writes/edits notes in github.dev, opens a PR, reads CI |
| **Agent** (optional, ADR-019 "curated over accumulated") | MCP + a local clone | pulls the queue, drafts notes — **never signs** |

The console token (ADR-015/017) stays the **ops console** — one person, deploy-side. **Knowledge
governance with real people lives in the git host.** A code owner's merge **is** the sign-off (Axiom 1:
no sentence I haven't signed), enforced by branch protection.

## 1. Owner sets it up (once, ~15 minutes)

Do this first — the gate is only as strong as the branch protection.

1. **Make the persona a repo** on GitHub (private or internal is fine) or your Gitea/Forgejo instance.
   `thinqee init` already scaffolded `.github/CODEOWNERS` and `.github/PULL_REQUEST_TEMPLATE.md` for you.
2. **Invite the maintainer** with the **Write** role (Settings → Collaborators, or Members → the team).
   Write is enough: they open PRs, they don't merge.
3. **Protect the default branch** (Settings → Branches → Add branch protection rule for `main`):
   - ✅ **Require a pull request before merging**
   - ✅ **Require review from Code Owners** ← *this* is what makes CODEOWNERS real; without it the file
     is decoration and anyone with Write could merge unsigned notes.
   (Gitea/Forgejo: Settings → Branches → Protect the branch → enable "Require approval from code owners".)
4. **Fill in CODEOWNERS.** Edit `.github/CODEOWNERS` and replace `@OWNER` with your handle
   (e.g. `@yourname` or `@your-org/knowledge-team`). It already covers `/knowledge/` and `/evals/`.
5. **Set the CI secret.** Add `AI_API_KEY` (Settings → Secrets and variables → Actions) so the eval
   gate can run the model layer on PRs. Without it, CI still runs the deterministic self-test (refusal
   safety) keylessly; the full grounding/voice eval runs only where the secret exists.

That's it. From now on, no change to the knowledge base or eval set reaches `main` without your review.

## 2. A maintainer contributes (browser only)

1. **Pick a gap.** The owner forwards a question from the review queue / weekly digest, or — on a
   deployment with an owner token — reads it from the console (`/console`).
2. **Open the editor.** On the repo page, press <kbd>.</kbd> (period) — GitHub opens **github.dev**, a
   full VS Code in the browser. No install, no clone.
3. **Write the note.** Create a file under `knowledge/methods/`, `positions/`, `values/`, `sources/`,
   or `templates/`. Minimal frontmatter:

   ```markdown
   ---
   topic: how-i-run-retros
   type: method
   updated: 2026-07-17
   confidence: high
   known_as: [retrospective, retro, team review]
   signed: false
   ---

   I timebox retros to 45 minutes and leave with exactly one experiment. …
   ```

   Leave `signed: false`. Signing is the reviewer's act, not the author's.
4. **Add an eval item.** In `evals/questions.md`, add at least one `expected: answer` question whose
   `source_notes` names your new note — the coverage check flags a note no probe covers.
5. **Open a PR.** github.dev's Source Control panel commits to a branch and opens the pull request; the
   PR template's sign-off checklist appears automatically. CI runs `thinqee eval` and shows **red or
   green** right on the PR — the maintainer sees whether the note holds without running anything locally.
6. **Review → merge.** The owner (code owner) reviews, comments, and merges. **The merge is the
   signature:** whoever approves flips `signed: true` in the review commit — they're the one vouching
   for every line. That commit changes the knowledge base's SHA, which changes the answer-cache key, so
   the next deploy answers the question fresh. Before signing, the owner can run `thinqee diff
   <pr-branch>` to see exactly which answers the PR changes (verdict, sources, wording) — sign-off with
   open eyes, not just a read of the diff of note files.

## Honest limits

- **`logistics.yaml` and `voice.yaml` are YAML, not notes.** A maintainer editing them in the browser
  should mind indentation — a broken YAML fails `load_kb` (and CI catches it, but the error is a parse
  error, not a friendly one). Prefer notes for anything that isn't a stored fact or the voice config.
- **The live eval needs the CI secret.** Without `AI_API_KEY`, a PR's CI proves refusal safety
  (deterministic self-test) but not grounding/voice — the owner runs the full `thinqee eval` before
  trusting a green.
- **"Deployed == committed" is the owner's check.** Merging updates the repo; a redeploy updates the
  server. The console's **Knowledge** tab shows the
  deployed `kb_sha` to compare against `git rev-parse HEAD`.
- **This is a git-host dependency for the team case.** A single fork with one owner needs none of it —
  `thinqee init` + local `thinqee eval` is the whole loop. The team path is opt-in.
