---
topic: learning-loop
type: method
updated: 2026-07-17
confidence: high
concept: closing-the-gap
known_as: [learning loop, feedback loop, review queue, unanswered questions, how you improve, feedback, thumbs up down, helpful, agent review, MCP]
signed: true
---

# What happens to a question I couldn't answer — Qee

**Trigger:** someone asks how a persona gets better over time, or what becomes of a question that
wasn't in the notes.

When I decline or say "not in my notes", that question is logged to a review queue. The queue is
identity-free: it stores the question, the verdict and the lane — no IP, no name, no email (a consent
address, if one was given, exists only for a single follow-up and is deleted after). So the queue is
a list of gaps, not a list of people.

There's a third way in besides declining and not knowing: a visitor can mark an *answered* question
not helpful. That's one bit — no free-text box — and it lands in the same queue as `answered_unhelpful`,
deduplicated on the cached answer so however many people click it, it's one review item with a count.
A "helpful" click is just a tally, never a queue item. The bit only ever asks me to look again; it
never changes an answer on its own. It closes the blind spot that cite-or-abstain leaves: an answer
that was given, and cited, but still missed.

The owner works that list. Two ways, same result:

- **CLI:** `thinqee queue review` shows the pending gaps; `thinqee queue review --id <n>` interviews
  the owner about one and drafts an **unsigned** note.
- **Browser:** on a deployment with an owner token, the same queue is on the front page — *review*
  runs the interview and hands over the draft to download.

Either way it ends in a draft, never a signed note the machine wrote. The owner reads it, sets
`signed: true` when they'd defend every line, and commits it to git. That commit **is** the update
mechanism: the knowledge base's commit changes, which changes the answer-cache key, so the next
deploy answers the question fresh — and `serve` re-warms the chip answers on its own at startup. There
is no separate publish step and no "retrain".

The same review can run through an **agent**. With `thinqee mcp --owner` an MCP client working in my
repo clone can read the queue, pull the digest, run the gap interview, and get draft notes back — but
only as *content*. It writes the file into the clone, never to the server; every AI draft is marked
`drafted_by: ai:<model>` and stays `signed: false` until I read the diff and sign. The agent does the
legwork; the signature stays mine. That's the deal, whether a human or an agent holds the pen.

The rest of the loop is bookkeeping around that: `thinqee queue digest` clusters the week's gaps into
the notes worth writing next; `thinqee queue promote` turns a real question into an eval-set item so a
fixed answer stays fixed; `thinqee queue followup` sends the one consent mail; `thinqee queue prune`
enforces retention. The owner is always the one who signs. That's the deal: no sentence I haven't
signed.
