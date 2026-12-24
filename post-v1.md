# Ideas that wait

The core of thinqee is frozen on purpose: it should do a few things well. New ideas collect here until version
1.0 has proven itself in a deployment that isn't ours. Nothing on this page is a promise. If you need one of
these things, say so in an [issue](https://github.com/AisKreme/thinqee/issues). An idea moves when somebody who
runs thinqee has a use for it.

## Better answers

- **Choosing single notes.** The model reads every note of a topic area with each question. That works up to
  about 100 notes, and `thinqee doctor` tells you when you get near. The next step would be embeddings that are
  computed once and kept in a file, still without a vector database.
- **Finding the topic across languages.** Before the model sorts a question into a topic area, the engine
  compares its words with the names of your notes. A German question finds nothing that way in English notes,
  and the model decides alone.
- **Naming every source.** An answer drawn from two notes sometimes names only one of them. The eval gate
  notices that, the server does not.
- **Lists.** Asked for the five items of a list, a model may take two from your note and make up the rest. A
  check of the names against the note would catch it.
- **Facts an answer must contain.** A test question names the notes an answer has to cite. It could name facts
  too. Only a model can judge that, so the exact check came first.

## Widget and studio

- **Streaming.** An answer appears in one piece, because its sources are checked when it is complete. Text
  that streams in might have to be taken back.
- **Bot protection.** Limits per visitor and a daily budget cap the cost, but a script can still use up the
  budget. A small puzzle that the visitor's browser solves would make that expensive.
- **Where the visitor is.** The API accepts a sentence about what is on the screen (`context`), and a client of
  your own can send it. The widget does not have an attribute for it.
- **Native apps.** Hooks for the app around the widget, such as a vibration when the face changes. A check by
  hand on real iPhones and Android phones is open too.
- **The note that opens the chat** fades out while the panel grows. One element that turns into the other would
  look better.
- **A demo without a key**, with a small model that runs in the browser.
- **A face that grows older** with its knowledge base.
- **An icon as PNG.** The SVG works in current browsers, and drawing a PNG needs a large dependency.
- **A microphone button** is left out on purpose. In Chrome, what it hears usually goes to a server of
  Google. The keyboard of a phone can take dictation anyway.

## Working on the notes

- **Editing in the console.** The console shows your notes and cannot change them. A change on the server would
  be gone with the next deploy, and nobody would have signed it. It would have to become a pull request.
- **Longer interviews.** `thinqee interview --session` follows a general guide. It could follow one of yours.
- **Skills for more agents** than the two in `skills/`.

## Tests

- **A browser in the CI.** The tests read the source of the widget. Nothing clicks through it yet.
- **Recorded answers.** The part of the eval gate that needs a model runs before a release only. With recorded
  answers it could run for every pull request.

## Not planned

Fine-tuning, memory that learns by itself, accounts and payments, a vector database at this size, voice and
avatars, passing on other people's templates, templates made for a visitor on the spot, personas of other
people.
