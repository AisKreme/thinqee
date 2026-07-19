<img src="assets/qee-idle.svg" alt="Qee" height="72" align="left" />

# Qee — the face

Qee is thinqee's face: an assistant character **born from text** — its silhouette is a pair of
parentheses `( )`, its eyes are little screens, and each pupil is a **block cursor** that blinks like
a terminal waiting for input. It is deliberately dry: the widest smile is a gentle curve, skepticism
is a single lowered lid, never a frown. Qee is one spec, two renderers — a Web SVG and a CLI kaomoji
echo — both generated from **`src/thinqee/face/faces.json`**. Nothing here is hand-drawn artwork; every
shape is a parameter.

<br clear="left" />

## A role, not a persona

Qee is an **actor**, not a personality. In thinqee it wears thinqee's configured persona; a different
product can cast the same character with its own — the casting happens entirely through the
**token/persona interface** (colour tokens + the persona's knowledge base), never by editing Qee's
geometry. This is why the state names are *Qee vocabulary*, not thinqee vocabulary.

**On the demo persona also being called "Qee".** `examples/qee/` is a knowledge base whose owner is
this project: the actor cast in its own product, explaining the engine it runs on. That is this
section in action, not an exception to it — the casting still happens through the knowledge base,
and the geometry is untouched. The second example persona in `examples/` casts the same actor as
someone else entirely, and it reads nothing like it. If the two were the same thing, the face would
be a personality — and it isn't.

## Fixed (the signature)

These make Qee recognisably Qee across everything, and are defined once in `faces.json` — see it for the
exact parameters; this document never re-states numbers:

- **Parentheses silhouette** — Qee is visibly made of text.
- **Screen-eyes with a block-cursor pupil** — the blink means "ready for input", not decoration.
- **Lid-skepsis** — doubt is a lowered lid (and a brow that touches the eye), never a floating element.
- **The three-channel model** — expression · gaze · overlay compose; they are never multiplied out into
  a matrix of hand-made faces.
- **Understatement register** — trocken, wach, sparsam.
- **The state vocabulary** — `idle · thinking · answered · attention · declined · no_coverage ·
  resting · error · happy · wink` (plus the `blink` overlay). Generic to any assistant, which is what
  keeps the character reusable.

## Yours per product (the casting)

- **Accent palette** — set `--qee-accent` / `--qee-bg` / `--qee-pupil` (the Q2 token interface). thinqee's
  own widget takes the widget theme; you take yours.
- **Persona & content** — the knowledge base and voice.
- **Chip curation**, and **product-specific overlays** — but only ever with a real pipeline trigger. A
  motion without a trigger is the first step toward the emoji death.

## The `attention` badge

`attention` ("I have a note for you") is the one state a product wires to a curated, static source (never
to watching user input). Its functional companion is a **badge**: a single **6 px dot** in `--qee-accent`,
top-right of the launcher, with a 1 px background ring. **Never red, never a number, never pulsing.** The
badge is visible **iff** the expression is `attention` — one truth, two renderings. The launcher then
carries an `aria-label`; the dot itself is `aria-hidden`. (thinqee's own terminal never fires `attention`
— it has no launcher; the state waits in the alphabet for the first product that does.)

## Fork convention

A fork gets a **neutral default face** from `thinqee init` (Qee's mechanics without its signature — no
brow, symmetric lids, a grey palette) and the **playground** (`qee-playground.html`) to design its own:
sliders, not drawing. Qee's exact signature is the mark of *this* project; forks either keep the neutral
default or build a face of their own.

*See also [`EMBEDDING.md`](EMBEDDING.md) for wiring the widget into a page.*
