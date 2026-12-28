# v5 fresh — Shouting at the AI doesn't make it any better

## Quality definition (one line)
Reads like a marked-up page from a working notebook: loud enough to stop a thumb on slide 1, calm and specific enough that you rewrite your next prompt by slide 6.

## Audience and job
- Personal account for X and TikTok, 6 square 1080×1080 slides, read on a phone.
- Job: make "shouting at the model" feel obviously useless, then give one concrete message pattern (context, symptom, what I tried, ask for steps) that can be copied today.
- Each slide must stand alone in a feed; slide 1 is the hook, slide 4 is the proof, slide 6 is the save/share beat.

## Look, picked from the subject
The subject is the words typed into a chat box. Not a SaaS dashboard, not a photo essay.
The deck is a **proof sheet**: cool blue-grey paper, bookish serif for the human voice, ultra-condensed sans for the shouting, and one correction-pen grammar.
- Red = the shout / the thing that failed.
- Teal = the clear instruction / the correction mark.
- The photos (`img-frustration.png`, `img-specific.png`) are ignored: the story lives in the words on screen, and a stock-style reaction photo would add noise and risk a bad crop. The type and pen marks are the imagery.

## Token system

### Colour (named by job)
| Token | Hex | Job |
|---|---|---|
| `--paper` | `#EAF1F2` | base background, cool blue-grey |
| `--surface` | `#FCFEFE` | the sent message sheet on slide 4 |
| `--ink` | `#0E1E28` | primary text, headline |
| `--muted` | `#41525D` | small captions / asides |
| `--red` | `#C2122E` | shouting / failed attempts |
| `--teal` | `#0B5560` | clarity, annotations, response panel |
| `--teal-wash` | `#D2E4E5` | hard offset shadow + soft panel tone |

Calculated WCAG 2.2 contrast pairs (relative luminance formula):
- `--ink` on `--paper`: **14.87:1** (AA, AAA body/large)
- `--muted` on `--paper`: **7.09:1** (AA, AAA body)
- `--red` on `--paper`: **5.37:1** (AA body, AAA large)
- `--teal` on `--paper`: **7.40:1** (AA, AAA body)
- `--ink` on `--surface`: **16.80:1**
- `--teal` on `--surface`: **8.36:1**
- `--paper` on `--teal`: **7.40:1**
- `--red` on `--surface`: **6.07:1**

### Type (local, embedded as base64)
Two families only:
- **C059** (Roman, Bold, Italic) — a sturdy Century Schoolbook-style book face. It carries the personal-account voice: plain, warm of tone but cool of colour, authoritative at 100px and readable at 34px. Used for headlines, body, captions.
- **Nimbus Sans Narrow Bold / Regular** — compressed industrial sans. Used only where the story is loud or mechanical: the five "FIX IT!!!" lines and the margin annotations. Its narrowness makes the shout fit the column without shrinking type.

Neither family is on the banned list (no Inter, Grotesk, Poppins, Instrument Serif, Playfair, Fraunces, etc.).
Why this pairing: a book voice vs. a compressed shout is the whole argument of the post set in type.

Type scale (1080 canvas):
- display 112–118px / 1.02
- h2 64–92px / 1.04
- lead 40–42px / 1.42
- body 34–38px / 1.45
- note 28–32px / 1.3
- shout 46px / 1.0 (Nimbus Sans Narrow Bold, red)

### Layout
- Canvas 1080×1080, 72px margins on all sides (safe on TikTok photo mode and X crop).
- Left-aligned type, one shared edge at x=72. Nothing centred.
- Square corners (radius 0). No card grid, no pills, no borders, no horizontal rules, no gradients, no emoji.
- Structure comes from space, scale and two flat surfaces: white message sheet on slide 4, teal reply panel on slide 5.
- The only decorative marks are hand-drawn SVG pen strokes: an ink strike through the fifth shout (slide 1) and teal pen underlines under the four ingredients / the word "describing" (slides 3 and 6). Highlight grammar = proofreader's pen, one idea used sparingly.

### ASCII wireframes
```
S1  | FIX IT!!! x5 (red, condensed)          |
    | [strike through last line]              |
    | The AI had no idea what "it" was.       |
    | italic note bottom                      |

S2  | Here's what I never told it.            |
    | I was building a booking page...        |
    | What I typed      What it needed        |
    | FIX IT!!!         What I was building.  |
    | NO. STILL BROKEN. Which button moved... |
    | WHY IS IT...      What I'd already tried|
    | italic bottom line                      |

S3  | Then I stopped shouting and             |
    | wrote four things.                      |
    | What I'm building.  (teal pen)          |
    | What I can see.     (teal pen)          |
    | What I already tried.(teal pen)         |
    | What I want next.   (teal pen)          |
    | italic bottom line                      |

S4  | Here's the exact message I sent.        |
    | +-------------------------------------+ |
    | | I'm building a booking page...  |what I'm building |
    | | On an iPhone 12, the Book...    |what I see   |
    | | I tried max-width...            |what I tried |
    | | Show me the fix in three steps..|ask for steps|
    | +-------------------------------------+ |
    | italic caption                          |

S5  | It didn't get smarter.                  |
    | I got clearer.                          |
    | short paragraph                         |
    | + teal panel, 3 numbered steps +        |
    | small caption                           |

S6  | Stop shouting.                          |
    | Start describing.   (teal pen)          |
    | Name what you're building...            |
    | Save this for the next “FIX IT”.        |
```

### Shape / motion
- Radius 0 everywhere; square paper. One hard offset shadow (`12px 12px 0 var(--teal-wash)`) on the message sheet only.
- Static image deck: no motion, no animation loops; nothing to respect for reduced motion beyond none existing.

## Plan critique against the brief (before building)
- **Generic default #1: cream + serif + terracotta.** Rejected. Ground is cool blue-grey `#EAF1F2`, accent is proofreader red + clear teal. Reads like an editor's proof sheet, not an "AI thought-leader" carousel.
- **Generic default #2: near-black + acid green/vermilion.** Rejected. No dark mode at all; paper is light and only the shout is red.
- **Generic default #3: four identical rounded cards for the four ingredients.** Rejected. Slide 3 is one plain sentence stack with pen underlines; no cards, no icons, no numbering (they are a checklist, not a sequence). Real numbering is kept only on slide 5's three reply steps, which are an actual sequence.
- **Generic default #4: eyebrow labels / `A · B · C` chips.** Rejected. No small uppercase tracked labels anywhere; the margin notes on slide 4 are sentence-case teal margin notes, doing real explanatory work.
- **Brief check:** topic (shouting doesn't help) covered in S1–S2; what works (context, specific example, ask for steps) covered in S3–S4; a real example shown in full on S4; personal account voice throughout (first person, one concrete booking-page afternoon); X/TikTok: square, large type, one idea per slide, hook and save/share beat.
- **One more accessory removed:** dropped the planned before/after stat row ("5 shouts / 1 fix") from S5; the headline "It didn't get smarter. I got clearer." already carries the contrast, and stat blocks are the template move.
- **Photos:** skipped on purpose (words are the subject; unverified crops would be noise). Copy is specific enough to stand without photography.

## Slide copy (final)
1. FIX IT!!! ×5 → "The AI had no idea what “it” was." / "A true story about 20 wasted minutes."
2. "Here’s what I never told it." → booking page, barber shop, iPhone, Book button off the right edge. Two columns: what I typed / what it needed.
3. "Then I stopped shouting and wrote four things." → What I’m building. What I can see. What I already tried. What I want next.
4. "Here’s the exact message I sent." → 4 annotated stanzas (building / what I see / what I tried / ask for steps).
5. "It didn’t get smarter. I got clearer." → 3-step reply in teal panel, fixed in four minutes.
6. "Stop shouting. Start describing." → Name it, show it, say what you tried, ask for steps. Save for next “FIX IT”.
