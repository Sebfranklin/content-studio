# v6 — Shouting at the AI doesn’t make it any better

Built 2026-12-22 from `SLIDES-BRIEF-FOR-NEXT-AI.md` (brief, both skill files in
full, research/plan, assets). No pipeline was used: no `studio.py`, no Sail writer,
no `render_carousel`. One self-contained HTML file, six 1080×1080 slides, local
fonts embedded as base64, JPG exports in this folder.

## Quality definition (one line)
Loud enough to stop a thumb on slide 1, and plain enough that you can rewrite your
next prompt from slide 6 without rereading anything.

## Audience and job
- Personal account, `@thefranklinseb`, X and TikTok, square 1080×1080, read on a phone.
- Job: make shouting at the model feel useless in one second, then hand over the
  four-part message that works, with a real example shown in full.
- Every slide stands alone in a feed: slide 1 hooks, slide 4 is the proof,
  slide 6 is the save/share beat.

## Look, picked from the subject
The subject is a typed message and the gap between what you meant and what the
model can actually see. So the deck is a **marked-up proof sheet**:
- cool blue-grey paper (`--paper`), the colour of a printed page under a desk lamp,
  not warm cream;
- a book face (C059, Century Schoolbook) for the human voice — the part that explains;
- a compressed industrial sans (Nimbus Sans Narrow Bold) for the shouting and for
  code-like fragments — narrow so a long shout fits the column without shrinking;
- one correction-pen grammar, meaning fixed to colour:
  **red = the shout** (what you typed in anger), **ink strike = the line to drop**,
  **teal pen = the clear instruction / margin note** (what you add).
- square corners, flat colour, no borders, no rules, no gradients, no emoji.
- the two generated photos are ignored on purpose: the story lives in the words on
  screen, and a stock-style reaction photo adds noise and a bad-crop risk.

## Token system

### Colour (named by job)
| Token | Hex | Job |
|---|---|---|
| `--paper` | `#E8EFF1` | page background, cool blue-grey |
| `--surface` | `#FCFEFE` | the sent message sheet on slide 4 |
| `--ink` | `#050D12` | primary text, headline, pen strike |
| `--muted` | `#41525D` | captions and asides |
| `--red` | `#C2122E` | shouting / failed attempts |
| `--teal` | `#0B5560` | clarity, margin notes, reply panel |
| `--teal-wash` | `#CFE3E5` | hard offset shadow + soft tone |

WCAG 2.2 contrast ratios, computed with the relative-luminance formula
(`scripts` in the session log; every pair used for text):
- `--ink` on `--paper`: **16.82:1** (AAA)
- `--ink` on `--surface`: **19.34:1** (AAA)
- `--muted` on `--paper`: **6.97:1** (AA body, AAA large)
- `--muted` on `--surface`: **8.01:1** (AAA)
- `--red` on `--paper`: **5.28:1** (AA body)
- `--red` on `--surface`: **6.07:1** (AA body)
- `--teal` on `--paper`: **7.27:1** (AAA)
- `--teal` on `--surface`: **8.36:1** (AAA)
- `--paper` on `--teal`: **7.27:1** (AAA)
- `--teal-wash` on `--teal`: **6.35:1** (AA body)
- `--ink` strike on `--red`: **3.19:1** (graphical mark, passes 3:1)

### Type (local, base64 in the HTML)
- **C059** (Roman, Bold, Italic) — Century Schoolbook. The voice: plain, warm,
  authoritative at 100px and readable at 30px. The index-card/notebook feel comes
  from this face.
- **Nimbus Sans Narrow** (Bold, Regular) — compressed industrial sans. Only for
  the shout, the code fragments and the margin notes.
- Neither is on the banned list (no Inter, Roboto, Poppins, Montserrat, Open Sans,
  Lato, Archivo, DM Sans, Manrope, Plus Jakarta, Space Grotesk, Geist, Funnel,
  Instrument Serif, Playfair, Fraunces).
- Why this pair: a book voice against a compressed shout is the whole argument of
  the post, set in type.

Type scale (1080 canvas):
- shout 84–146px / 0.88–0.92 (Nimbus Narrow Bold, red)
- display 104px / 1.02 (C059 Bold)
- h2 64–84px / 1.04 (C059 Bold)
- list 62–66px / 1.06 (C059 Bold)
- lead 42px / 1.42 (C059 Roman)
- body 34–39px / 1.42–1.45 (C059 Roman)
- note 30–32px / 1.32 (C059 Italic, muted)
- tag 27px / 1.16 (Nimbus Narrow Regular, teal)
- code 30–34px (Nimbus Narrow Bold)

### Layout concept
- Canvas 1080×1080, 72px margin on all sides, everything left-aligned on one edge
  at x = 72. Nothing centred.
- Radius 0 everywhere. No borders, no horizontal rules, no gradient, no pill, no
  uppercase tracked label.
- Structure comes from space, scale and two flat surfaces:
  a white message sheet on slide 4 and a solid teal reply panel on slide 5, each
  with the same hard offset shadow (`12px 12px 0 var(--teal-wash)`).
- The only marks are hand-drawn SVG pen strokes: an ink strike through the fifth
  shout (slide 1), teal pen underlines under the four ingredients (slide 3) and
  under “describing” (slide 6).

### ASCII wireframes
```
S1  FIX IT!!!                      (84, red)
    NO. STILL BROKEN.              (96, red)
    WHY IS IT BROKEN???            (104, red)
    FIX IT NOW!!!                  (118, red)
    FIX IT!!!                       (136, red, ink strike)
    Shouting at the AI
    doesn’t make it any better.    (display, ink)
    A true story about a booking
    page and twenty wasted minutes. (note)

S2  Here’s what I never told it.           (h2)
    I was building a booking page for a
    barber shop in Lagos. On an iPhone 12,
    the Book button slid off the right edge
    of the card.                            (lead)
    What I typed            │ What was on my screen
    FIX IT!!!                │ A booking page for a barber shop.
    NO. STILL BROKEN.       │ An iPhone 12. The Book button
    WHY IS IT BROKEN???     │ hanging off the card.
                              │ max-width: 100% and a smaller
                              │ font, already tried.
    It can only answer what the
    message actually says.                  (note)

S3  So I stopped shouting and
    wrote four things.                      (h2)
    What I’m building.       (64, teal pen)
      The page, the business, who uses it.
    What I can see.          (64, teal pen)
      The device, the screen, the exact thing that broke.
    What I already tried.    (64, teal pen)
      So it doesn’t hand me the same fix again.
    What I want next.        (64, teal pen)
      Three steps, and which line to replace.
    Same model. Clearer question.           (note)

S4  Here’s the exact message I sent.        (h2)
    ┌────────────────────────────────────────────┐
    │ I’m building a booking page for a          │ what I’m building
    │ barber shop in Lagos.                      │
    │ On an iPhone 12, the Book button slides    │ what I see
    │ past the right edge of the card.           │
    │ I tried max-width: 100% and a smaller      │ what I tried
    │ font. Both failed.                         │
    │ Show me the fix in three steps, and tell   │ what I ask for
    │ me which line to replace.                  │
    └────────────────────────────────────────────┘  (white sheet, teal wash shadow)
    Word for word. That’s the whole prompt.     (note)

S5  It didn’t get smarter.
    I got clearer.                          (h2)
    The reply named the bad line, explained
    the overflow, and gave three steps. Four
    minutes later the button sat inside the
    card.                                    (lead)
    ██████ solid teal panel ██████
    █ 1 On .card, change width: 340px to
    █   width: 100%.
    █ 2 Add box-sizing: border-box to the card.
    █ 3 On the button, remove margin-left: 220px.
    ████████████████████████████████
    Shortened from its reply.               (note)

S6  Stop shouting.
    Start describing.                       (display, teal pen on “describing.”)
    Name what you’re building.
    Show what’s wrong.
    Say what you already tried.
    Ask for steps.                          (lead)
    Save this for the next time you
    type “FIX IT!!!”                         (body)
    Send it to the friend who types in caps. (note)
```

### Principles (what makes it this deck and not a template)
- The argument is carried by scale and colour: the shout is red and huge, the clear
  message is serif, calm and annotated.
- One boldness only: the red shout stack on slide 1. Everything after is quiet and
  specific, so the eye has nowhere else to go.
- Every annotation is a real part of the message (what I’m building / what I see /
  what I tried / what I ask for). No label exists for decoration.
- Numbers appear only where the content is a real sequence: the three steps in the
  reply (slide 5). The four ingredients are a checklist, so they carry pen marks,
  not numbers.
- Plain English, first person, concrete nouns: barber shop, Lagos, iPhone 12,
  Book button, `width: 340px`.

## Plan critique against the brief, and what changed before building
- **Generic default #1: cream + serif + terracotta talking-head carousel.**
  Rejected. Ground is cool blue-grey; red is the pen of frustration, teal the pen
  of clarity. Reads like a marked proof sheet, not an AI thought-leader post.
- **Generic default #2: near-black with an acid accent.** Rejected: no dark mode at
  all; the paper is light and only the shout is red.
- **Generic default #3: four identical rounded cards for the four ingredients.**
  Rejected. Slide 3 is a plain typographic list with pen underlines.
- **Generic default #4: `01 / 02 / 03 / 04` over the ingredients.** Rejected: the
  four ingredients are a checklist, not a sequence. Numbers stay only on slide 5,
  where the reply really is a numbered sequence.
- **Generic default #5: eyebrow labels and `A · B · C` chips.** Rejected. No small
  uppercase tracked label anywhere; slide 4’s margin notes are sentence-case teal
  notes that name a real part of the message.
- **Generic default #6: a stat row (“5 shouts / 1 fix / 4 min”).** Rejected. The
  headline “It didn’t get smarter. I got clearer.” already carries the contrast and
  stat blocks are the template move.
- **Revised after critique:** my first wireframe for slide 3 set the four
  ingredients at 66px with no gloss. That fails the teaching job — “What I can see.”
  alone does not tell a reader what to write. Each item now carries one plain
  sentence under it (e.g. “The device, the screen, the exact thing that broke.”).
- **Revised after critique:** first slide 4 plan put the four margin notes at 24px
  to fit. That fails the readability floor and the phone test, so the message column
  was narrowed to 660px and the notes set at 27px; the row copy was cut to two lines
  each instead.
- **Revised after critique:** first slide 6 was headline + three short lines and left
  the bottom third empty (the weakness noted in the reference renders). It now
  carries the four-line recap and a bottom save/share block.

## Slide copy (final)
1. FIX IT!!! / NO. STILL BROKEN. / WHY IS IT BROKEN??? / FIX IT NOW!!! / FIX IT!!!
   (struck) → “Shouting at the AI doesn’t make it any better.” / “A true story
   about a booking page and twenty wasted minutes.”
2. “Here’s what I never told it.” + the booking-page story + two columns (what I
   typed / what was on my screen) + “It can only answer what the message actually says.”
3. “So I stopped shouting and wrote four things.” + the four ingredients with one
   plain line each + “Same model. Clearer question.”
4. “Here’s the exact message I sent.” + the four-stanza message with teal margin
   notes + “Word for word. That’s the whole prompt.”
5. “It didn’t get smarter. I got clearer.” + the outcome + the three steps in the
   teal panel + “Shortened from its reply. The three steps were the whole answer.”
6. “Stop shouting. Start describing.” + the four-line recap + the save/share block.
