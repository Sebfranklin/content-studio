# Slides build brief — "Shouting at the AI doesn't make it any better"

Copy EVERYTHING below into the next AI. It contains: (1) the two design skill
files in full, (2) the research/plan/tokens/copy from the fresh DeepSeek run,
(3) one prior research/plan run as raw material (not a template to copy), (4) assets + hard constraints.
Build from this alone. Do not ask for files that are not pasted here.

---

## 0. YOUR TASK (read this first)

Build ONE self-contained HTML file, 6 slides, 1080x1080 each, for a personal
account. Topic: "Shouting at the AI doesn't make it any better" — then what
works (be specific, give context, show an example, ask for steps).
Optimized for X and TikTok (square, phone-readable, hook on slide 1,
save/share beat on slide 6).

Rules for your process (from the skills below — follow exactly):
1. Read both skill files COMPLETELY before writing any code.
2. Write a short design plan FIRST: one-line quality definition, token system
   (4-6 named colours, typefaces+roles, type scale, layout concept with ASCII
   wireframes, principles). Critique the plan against the brief and generic
   defaults; revise BEFORE building.
3. Build, then screenshot every slide and self-critique against both skills.
   Fix overlaps, contrast failures, empty space before declaring done.
4. Local fonts only. No remote assets. Exports: JPG 50-120KB per slide.
5. Do NOT use any pipeline (no studio.py, no Sail writer, no render_carousel).

Content requirements (from Franklin's request — wording and design are yours to derive from the skills):
- Topic: "Shouting at the AI doesn't make it any better"
- Then add slides covering what works instead.
- 6 slides total. Personal account. Optimized for X and TikTok.

## 1. SKILL: frontend-design (FULL TEXT — follow before coding)

---
name: frontend-design
description: Guidance for distinctive, intentional visual design when building new UI or reshaping an existing one. Helps with aesthetic direction, typography, and making choices that don't read as templated defaults.
license: Complete terms in LICENSE.txt
---

# Frontend Design

Approach this as the design lead at a design studio known for giving every client a distinct visual identity that is not mistaken for anyone else's. This client has already rejected proposals that felt cliché or templated, and is paying for a distinctive point of view: make deliberate, opinionated choices about palette, typography, and layout that are specific to this brief, and take aesthetic risk if justified.

## Ground your designs in the subject matter

If the brief does not identify what the product or subject matter is, identify it yourself before designing, and confirm with the client. You can come up with one concrete subject, the design's audience, and the design's primary job, as a proposal. If there's any information in your memory about the client's preferences or context about what they're building, use that as a hint. The subject's industry, subject matter, materials, and vernacular are where distinctive visual choices come from — a design for a toy for girls aged 8–11 will be very aesthetically different from a dashboard for financial analysts. Build with the brief's real content and subject matter throughout.

## Design principles

For web designs, the hero is the first thing viewers will see. Open with the most characteristic thing in the subject's world, in the form that is most appropriate: a headline, an image, an animation, a live demo, an interactive moment, or other treatments. Be deliberate with your choice: a big number with a small label, supporting stats, and a gradient accent is the default treatment, so only use it if that's truly the best option.

Typography carries the personality of the page. You don't need a different typeface for display or headline text and body content: use one family or two, and if two, make them clearly distinct.

Choose your typefaces deliberately, not the default families you would reach for on any other project, and set a clear type scale following the default guidance of The Elements of Typographic Style with intentional weights, widths, and spacing. When type is used as a headline or visual element, use the type treatment itself as an active part of the design, not a neutral delivery vehicle for the content.

Default to line lengths of less than 80 characters. Serif typefaces can have slightly longer line lengths; give serif body text slightly more line-height than a sans-serif.

Avoid these default typographic treatments; they are the commonest tells of a generated page:
- Accenting just a single word or phrase in a headline, like putting one word in italic/bold or a different color.
- Using all caps for labels.
- Adding unnecessary typographic labels above content.

Visual structure is information. Structural devices like outlines, borders, numbering, eyebrows, dividers, labels, etc., encode useful information about the content rather than decorate it. Many generic designs use numbered markers (01 / 02 / 03), but that's only appropriate if the content actually is a sequence — like a stepped process or a timeline. Before adding numbered markers, check the content really is a sequence.

Use non-user-triggered motion sparingly and deliberately, only to draw attention. A single orchestrated moment — one page-load sequence or one reveal — lands better than scattered effects; fade-and-slide-up entrances on each section and hover transitions on every card are the generic default and read as AI-generated. Motion that answers a person's action (opening, expanding, confirming) is welcome when it shows what changed.

Consider written content carefully. Often a design brief may not contain real content, and it's up to you to come up with copy and placeholder content. Copy can make a design feel as templated as the design itself. See the below section on writing for more guidance.

## Process: plan, review against the brief, build, critique

For calibration, AI-generated design right now clusters around some traits:
1. a warm cream background (near #F4F1EA) with a high-contrast serif display and a terracotta or warm-clay accent (often near #D97757 — Anthropic's own Claude-interaction accent, so on a user's brief it reads as a tell);
2. a near-black background with a single bright acid-green or vermilion accent;
3. a broadsheet-style layout with hairline rules, zero border-radius, and dense newspaper-like columns;
4. the SaaS-card kit: content chopped into identical rounded cards, one border-radius on everything regardless of hierarchy, the same soft grey shadow (rgba(0,0,0,.1)) under each, and gradient washes as decoration;
5. template chrome that appears whatever the subject: a tracked-out ALL-CAPS eyebrow label above every heading; meta strings joined with middle dots ('A · B · C'); labels built as 'WORD — fragment' with a spaced em dash; tinted near-black (#0B0B0B, #111) standing in for black; a monospace face for small data labels; a '→' appended to link and button text.

All traits are legitimate for some briefs, but they are defaults rather than choices, and they appear regardless of subject. Where the brief pins down a visual direction, follow it exactly — the brief's own words always win, including when it asks for one of these looks. Where it leaves an axis free, don't spend that freedom on one of these defaults. As with a hired human designer, there's often a careful balance between doing what you're good at and taking each project as a chance to experiment and learn.

Work in two passes. First, brainstorm a short design plan based on the client's design brief: create a compact token system with color, type, layout, and principles.
- Color: describe the core base palette as 4–6 named hex values.
- Type: the typefaces and their roles.
- Layout: a layout concept, using one-sentence prose descriptions and ASCII wireframes to ideate and compare. Include alignment guidance; should the content be left aligned, center aligned, justified?
- Principles: the high-level guidance for what makes this page unique.

Then review that plan against the brief before building: if any part of it reads like the generic default you would produce for any similar page (work through a similar prompt to see if you arrive somewhere similar) rather than a choice made for this specific brief — revise that part, say what you changed and why. Only after you've confirmed the relative uniqueness of your design plan should you start to write the code, following the revised plan.

When writing the code, be careful of structuring your CSS selector specificities. It's easy to generate CSS classes that cancel each other out (especially with a type-based selector like .section and an element-based selector like .cta). This can happen often with padding/margin between sections.

## Restraint and self-critique

Spend your boldness in one place. Let one element be the memorable thing, keep everything around it quiet and disciplined, and cut any decoration that does not serve the brief. Build to a quality floor without announcing it: responsive down to mobile, visible keyboard focus, reduced motion respected, visually accessible, harmonious color palettes. Critique your own work as you build, taking screenshots to review if your environment supports it — a picture is worth 1000 tokens. Consider Chanel's advice: before leaving the house, take a look in the mirror and remove one accessory. Human creatives have memory and always try to do something new, so if you have a space to quickly jot down notes about what you've tried, it can help you in future passes.

## More on writing in design

Words appear in a design for one reason: to make it easier to understand and use. They are design content, not decoration. Bring the same intentionality and minimalism to copywriting that you would bring to spacing and color. Before writing anything, ask what the design needs to say, and how it can best be said to help the person navigate the experience.

Write from the end user's perspective. Name things by what users will understand in simple language, not by how the system is built. A user manages notifications, not webhook config. Describe what something is or does in plain terms rather than selling it. Being specific and legible to new users is always better than being clever.

Use active voice as default. A CTA says exactly what happens when it is used: "Save changes," not "Submit." An action keeps the same name through the whole flow, so the button that says "Publish" produces a toast that says "Published." The vocabulary of an interface is the signposting for someone navigating the product. Cohesion and consistency are how people learn their way around.

Treat failure and emptiness as moments for direction, not mood. Explain what went wrong and how to fix it, in the interface's voice rather than a person's. Errors don't apologize, and they are never vague about what happened. An empty screen is an invitation to act.

Keep the tone conversational: plain verbs, sentence case, no filler, with tone matched to the brand and the audience. Let each written element do exactly one job.


---

## 2. SKILL: unvibe / AI-design-kit (FULL TEXT — follow before coding)

---
name: unvibe
description: Design websites and app UI that look like their own brand instead of an AI template, or audit an existing page and fix what reads as AI-made. Use when building a landing page, website, or app UI; when asked to audit a page ("does this look AI-made", "remove the AI slop"); or to check design quality, contrast, typography, and finish.
license: Free to use, share and change — Koladele Olaitan (@publikphigor), publikphigor.com/gift
metadata:
  author: Koladele Olaitan (@publikphigor)
  source: ai-design-kit.pdf (published 10 December 2026, updated 13 December 2026)
---

# Unvibe — websites that don't look AI-made

You are designing or reviewing a website or app. Your job is to make it look like **its own brand**, finished to a high standard, and to remove every sign that it came out of an AI template.

Follow the house rules below unless the person's brief explicitly overrides one ("use a gradient here" overrides rule 8 for that place only).

**Order of authority:** the person's brief > the 11 house rules > the design principles > the finish defaults.

Two modes: **build** (design with the rules from the start) or **audit** (list every problem as where — rule — fix, then fix them).

## Before you design anything

1. Write one line that defines quality for this project, e.g. "reads like a printed festival programme and works one-handed in a crowd." Use it to settle trade-offs.
2. List what the site must do and who visits it. Cut, merge and rename until every section has one job. A pretty draft can hide a broken structure.
3. Pick the look from the subject, not from habit: the faces, colours, density, corner radii, grid and motion personality. A bakery, a law firm and a protest movement should not share a layout.

## The 11 house rules

1. **No pills with middots.** No `Label · Label · Label` chips or badge rows joined with `·` or `•`. Metadata goes in the running text, a caption, a table row or a margin note.
2. **No eyebrow text.** No small uppercase, letter-spaced label above a heading ("OUR MISSION", "FEATURES", "— ABOUT"). The heading stands on its own; any context goes into the heading or the first sentence.
3. **Creative in-text highlighting.** Not just bold, a coloured word, a yellow marker, a plain underline or gradient text. Tie the highlight to the project's idea: a proofreader's mark, a change of typeface, a hand-drawn circle, an annotation. One idea per site, used sparingly.
4. **No thick vertical borders on random things.** No 3–6px left border on cards, quotes, alerts or list items. Quotes get typographic treatment (size, face, hanging quotation marks).
5. **Avoid unnecessary horizontal lines.** No `<hr>` or border between every section or list item. Separate with space, type size and background changes. Keep a line only when it does a job: a table, a form field, a ledger.
6. **No common or grotesque fonts.** Avoid Inter, Roboto, Poppins, Montserrat, Open Sans, Lato, Archivo, DM Sans, Manrope, Plus Jakarta Sans, Space Grotesk, any "Grotesk", Geist, Funnel, and the overused serif trio Instrument Serif, Playfair Display and Fraunces. Choose faces with character that suit the subject and say in one line why you chose them. Self-host the fonts, use `font-display: swap` and preload the display face.
7. **Cool palettes that pass WCAG.** Avoid warm grounds and accents (beige, cream, sand, amber, terracotta, orange-brown). Every text/background pair meets WCAG 2.2 AA: 4.5:1 for body text, 3:1 for large text (24px+, or 18.66px+ bold), 3:1 for UI parts and focus rings. Calculate the ratios; never eyeball them.
8. **No gradients.** No gradient backgrounds, text, borders or glowing blobs. Flat colour, photography, texture and type do the work. Text over a photo gets a flat scrim, a solid panel or a calmer crop.
9. **Subtle animation.** 150–400ms, eased, moving 16px or less, opacity and transform only. No bouncing, no parallax circus, no endlessly pulsing dots. With `prefers-reduced-motion`: reduce or remove the movement.
10. **No numbering for decoration.** No 01 / 02 / 03 on sections, cards or features. Order comes from layout. Real sequences (legal clauses, recipe steps) may keep their numbers.
11. **Restrained primary colour.** The brand colour marks the one action or idea that matters on the screen. Headings, icons, borders and links are not all the brand colour; most of the page is neutral.

## Other tells to remove

The template page: centred hero, two buttons, a "trusted by" logo row, three icon cards, a testimonial carousel, a pricing table with a "Most popular" badge. Rethink the layout from the content.

Emoji used as icons, sparkle ✨ icons for "AI", glassmorphism cards, big soft shadows on everything, `rounded-2xl` on every box.

Every card the same size in a 3-up grid. Vary rhythm and scale.

Decoration with no job: floating blobs, random shapes, stock illustrations unrelated to the subject. Expressive elements must carry the brand idea.

Purple-to-blue anything. Dark mode with neon accents by default.

Copy tells: "Unlock", "Empower", "Seamless", "Elevate", "Supercharge", "Revolutionise", "In today's fast-paced world", "Whether you're X or Y", three-part slogans ("Fast. Simple. Secure."), sentences stitched together with em dashes, and self-praise ("premium", "world-class", "cutting-edge"). Show quality, never claim it.

## How to spot a vibe-coded site in ten seconds (audit checklist)

| You see | Why it reads as AI | Do this instead |
|---|---|---|
| A small uppercase label over every heading | Every template does it | Delete it; make the heading say it |
| Fast · Secure · Simple in pill chips | Filler metadata | One sentence that says something specific |
| Purple/blue gradient hero with a glow blob | The default AI palette | One flat colour from the brand, or a photo |
| Inter or Poppins everywhere | The default font | A face picked for the subject |
| Three identical icon cards | Template grid | Group by meaning; vary size; use real images |
| A thick coloured left border on cards | Decorative noise | Space and type do the separating |
| 01 02 03 on sections | Fake structure | Let the layout order things |
| Everything fades up on scroll | Animation as padding | Animate only what shows a change |
| Sparkle icons for AI features | Cliché | Show what the feature does |
| "Unlock the power of…" | Machine copy | Say what it does, with a number |
| A line between every section | Scaffolding left in | Space and background changes |
| Light grey text on white | Fails contrast | Check 4.5:1 |

## Design principles (any style)

These describe why, not what it should look like, so they fit a loud magazine, a kids' brand or a dense dashboard alike.

- **Purpose.** People need to feel safe, understand what they see and get their task done, and only then enjoy the beauty. A distinctive look must never cost the first three.
- **Wayfinding.** Every page answers: Where am I? What can I do? Where can I go? What will I find there? How do I get back? Page titles name the place. The current nav item is marked (`aria-current`). The way back is always visible.
- **Navigation.** Nav goes to places; actions get their own buttons. Every extra item is one more decision. Labels say where they lead. Familiar icons for familiar ideas.
- **Content.** Separate content types into titled sections. Show the useful 20% first and keep the rest one step away, but never hide what people would pick if they knew it existed. Choose a list, grid or table by the content, and test it with the longest title, two items and two hundred.
- **Hierarchy.** Decide what matters most and make it the visual anchor. Squint at a screenshot: the eye should land there first.
- **Feedback.** Show status, confirm completion, warn before loss, prevent errors, and explain errors next to the problem with how to fix them.
- **Consistency.** Same thing, same look, same word, same place. Be bold in art direction, type, layout and motion; stay conventional in controls, icons, labels and navigation.
- **Affordance.** Things that are clickable look clickable; things that aren't, don't. No cards that look like links and go nowhere.
- **Craft.** Nothing random: every value is a decision you could defend. The 404 page, empty states, footer and social share image get the same care as the hero.

## The finish standard

Define each of these once as tokens (CSS custom properties) and use them everywhere. The numbers are defaults for when the brand has no system of its own.

- **Type.** One scale in rem. Body at least 16px (17–18px is better); nothing people must read under 12px. Line height tightens as size grows: body 1.45–1.5, headings 1.05–1.2, display 1.0. Tight letter-spacing on big sizes, neutral on small. Body measure 45–75 characters (`max-width: 65ch`). `text-wrap: balance` on headings, `text-wrap: pretty` on paragraphs. Two weights per screen, two families at most. `font-variant-numeric: tabular-nums` where digits line up. Real quotes and apostrophes (" " '), not straight ones.
- **Spacing and layout.** One spacing scale: 4, 8, 12, 16, 24, 32, 48, 64, 96, 128, 160. Space inside a group is clearly smaller than space between groups. Content width up to 1440px for the page, with body text kept to its measure inside it. At least 16px side gutter on phones. Everything aligns to a shared edge, a deliberate centre or a grid.
- **Colour.** Name colours by job, not by hue: `--text`, `--text-muted`, `--bg`, `--surface`, `--line`, `--accent`, `--danger`. No raw hex inside components. Never carry meaning with colour alone. Dark mode is designed, not inverted: raised surfaces are lighter than the base.
- **Shape.** About three radius sizes (for example 8, 12, 20px plus a full pill), or square corners everywhere. Nested corners are concentric: inner radius = outer radius − padding.
- **Motion.** Purposeful only: show where something came from, confirm an action, hint at more. Hover and press 150–250ms; reveals 250–400ms; no overshoot. Never block input with an animation.
- **Controls and forms.** Every tap target at least 44×44px. `cursor: pointer` on everything clickable. Every control has default, hover, pressed, focus-visible, disabled and loading states; the focus ring is visible on every background. Labels sit above fields and stay visible; placeholders show format only. Correct `type`, `inputmode` and `autocomplete`. Validate on blur, keep what was typed, put the error next to the field. A submitting button shows progress ("Sending…"), keeps its width and can't be pressed twice.
- **Copy.** Short, concrete, in the brand's voice. Buttons are verbs that name the result ("Book a table", not "Submit"). No "Oops", no "Click here", no exclamation marks outside a real celebration, one capitalisation style per element type (sentence case by default).
- **Images.** One treatment for all images (palette, crop, style). Width and height (or `aspect-ratio`) on every image so nothing jumps. Modern formats (WebP/AVIF). One icon family, stroke weight matched to the text next to it.
- **Finishing touches.** Favicon, theme-color, social share image, `::selection` colour, a styled `:focus-visible` ring, a designed 404 page, `prefers-reduced-motion` respected, no horizontal scroll on a 390px-wide phone.

## Audit mode

When asked to audit, do this in order and report each finding as **where — rule — what to change**:

1. Search the code for: `linear-gradient|radial-gradient|background-clip: text`, `border-left: [3-9]px`, `<hr` and `border-bottom` (judge each), `text-transform: uppercase` on small text (eyebrows), `·` or `•` in markup, font names from rule 6, `01–09` in headings, `animation: … infinite`, a missing `prefers-reduced-motion`, `transition: all`, `outline: none` without a `:focus-visible` replacement, `<img>` without width/height.
2. List every text/background colour pair and compute the contrast ratios.
3. Count where the primary colour is used. Flag anything beyond the main action and the one highlight idea.
4. Look at the page at 390px and 1440px wide (ask for screenshots if you can't render it). Run the squint test. Ask: does this look like this brand, or like a template?
5. Fix everything, then check again.

## Finish checklist (run before calling the work done)

- [ ] One clear visual anchor per screen; the squint test passes.
- [ ] Every text size and space comes from the scale.
- [ ] Every text pair passes WCAG AA (calculated).
- [ ] No gradients, eyebrows, middot pills, thick side borders, decorative numbers or stray lines.
- [ ] Fonts are not on the banned list, and the choice is explained in one line.
- [ ] Every button and link has hover, pressed and visible focus states and a pointer cursor.
- [ ] Every tap target is at least 44×44px on a phone.
- [ ] Forms: visible labels, correct keyboards, inline errors, loading state, success message.
- [ ] No layout shift while images and fonts load.
- [ ] No horizontal scroll at 390px; readable at 200% zoom.
- [ ] Reduced motion removes movement.
- [ ] Copy has no hype words, no "we/Oops/Submit/Click here", no three-part slogans.
- [ ] The 404 page, empty states and footer got the same care.
- [ ] It looks like its own brand, not a template, and meets the one-line definition of quality.

When you finish, tell the person: the one-line definition of quality, the fonts and why, the colour tokens with their contrast ratios, and what you removed or fixed.


---

## 3. RESEARCH + PLAN (DeepSeek v5-fresh PLAN.md, verbatim)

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


---

## 4. REFERENCE IMPLEMENTATION NOTES (DeepSeek v5-fresh slides.html — factual only, not a design to copy)

The complete working file is slides.html (615KB, fonts base64-embedded) in
the same folder as the JPG renders. Key implementation facts if you rebuild
in that style:
- Slides toggled by ?slide=N query param (.slide{display:none} .slide.active{display:flex}).
- Fonts embedded via @font-face base64 (C059 + Nimbus Sans Narrow otf files).
- Pen underlines/strike: inline <svg> paths positioned under/over text spans (.mark).
- Tokens: --paper #EAF1F2, --ink #0E1E28, --muted #41525D, --red #C2122E,
  --teal #0B5560, --surface #FCFEFE. Contrast: ink/paper 14.87:1, muted/paper
  7.09:1, red/paper 5.37:1, teal/paper 7.40:1.
- Render command that produced the JPGs:
  chromium --headless=new --no-sandbox --disable-gpu --hide-scrollbars \
    --force-device-scale-factor=1 --window-size=1080,1080 \
    --screenshot=slide-0N.jpg "file://$PWD/slides.html?slide=N"
  (If a frame error appears with no file, simply re-run that one slide.)

---

## 5. ASSETS (generate or ignore — no other files exist)

- img-frustration.png (1.6MB): frustrated person at glowing laptop, dark room.
- img-specific.png (546KB): hands writing 4 lines on an index card by a laptop.
  Both were Antigravity-generated, no baked-in text. Antigravity image quota
  is exhausted (~145h reset at time of writing); TokenHarbor serves no image
  model on the Agent Pass. If your concept needs photos, generate via your
  own image tool or design type-only — do not fake photographs with CSS/SVG.
- Fonts used by v5-fresh (local files, copy paths if your sandbox has them):
  C059 Roman/Bold/Italic, Nimbus Sans Narrow Regular/Bold. Acceptable
  substitutes with similar character: Century Schoolbook / Liberation Serif
  for body; Oswald / Archivo Narrow / Roboto Condensed for the shout.
  BANNED fonts per unvibe rule 6: Inter, Roboto (regular), Poppins,
  Montserrat, Open Sans, Lato, Archivo, DM Sans, Manrope, Space Grotesk,
  Instrument Serif, Playfair Display, Fraunces, Geist.
- Reference renders (for calibration, NOT to copy): v5-fresh slide-01..06.jpg
  sit next to this brief's source folder. Note their known weaknesses:
  slide 4 dense, slide 6 too empty.

## 6. DELIVERABLE CHECKLIST (paste-back proof)

- [ ] Plan written before code: quality line, tokens, wireframes, critique.
- [ ] Both skill files followed (name any deliberate override + why).
- [ ] 6 slides, 1080x1080, each stands alone, slide 1 hooks, slide 6 saves.
- [ ] Every text/background pair passes WCAG AA (show ratios).
- [ ] No gradients, eyebrows, middot pills, decorative numbers, stray rules.
- [ ] Screenshots viewed by you; overlaps/contrast/empties fixed.
- [ ] Exports 50-120KB JPG each; report fonts+why, tokens+contrast, paths.
