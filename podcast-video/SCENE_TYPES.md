# Scene-style episodes

Full-screen designed scenes, timed to the spoken words, over the unchanged episode audio.
Approved by Joe on 2026-12-30. Renderer: `scene_video.py`. The older card overlay
(`generate_broll.py build`) still works for any plan without `"style": "scenes"`.

## storyboard-plan.json

```json
{
  "style": "scenes",
  "date": "2026-12-30",
  "sourceTranscript": "edit/source_transcript/transcripts/<stem>.humanized.json",
  "opener": { "headline": "Invisible\n*to AI?*", "question": "Who can fix my bike tonight?" },
  "scenes": [ { "type": "...", "at": "words copied from the transcript" } ]
}
```

Stage 2 adds `"intro"` (scenes during Joe's intro, after the opener), `"outro"` (scenes) and
`"end": {"at", "question", "line"}` to `hf-broll/storyboard.json`.

**Titles are one color** (Joe, 2027-01-01: a highlighted or recolored second half reads as AI-made). Do not use `*stars*`. Also avoid the matching writing habit: "Not this, this" contrasts and two-part slogan titles. Name the thing plainly. `\n` = new line. Every scene needs `"at"`: 4-10 words copied exactly,
in spoken order. A scene lasts until the next one starts.

## Draw it (Joe, 2027-01-01)

Slides of text lose the viewer. **Picture the idea, then label it.** `check-plan` fails a plan where two
text-only scenes are neighbours, or more than a quarter are text only. Text only means `statement`,
`list`, a `title` with no side (or a `box` side), and a `compare` of two boxes.

## The board style (Joe, 2027-01-01)

Circuit board on a drafting sheet: dotted navy, a drawn frame with
connector pins, a title block top left, traces and solder points, monospace labels, one-color captions.
The renderer does all of it; nothing in the plan changes. JBS brand colors only, teal or periwinkle
accent alternating by date (`"theme"` overrides; `scene_video.py theme --episode-dir <ep>` prints it).

The camera travels across one dark board from scene to scene; the renderer does it, and the plan
does not change.

## 3D objects

Each icon name below is drawn as a rendered 3D object from `hf-broll-assets/objects/` (`person` is a
stylized mascot; do not ask for realistic people). To add or change one, edit
`objects-src/make_objects.py` and run it by hand (sandboxed Bob). The daily run never runs Bob.

## Picture scenes (animated)

All take `type`, `at` and `title` (34). Each thing is `{"icon", "label" (18), "at"}`.

| type | fields | use for |
|---|---|---|
| `flow` | `steps` 2-4 things; dots travel between them | a process, a handoff |
| `hub` | `hub` thing, `items` 2-4 things feeding it | many inputs, one place |
| `inspect` | `subject` thing, `flags` 1-3 of `{text (22), at, tone: "bad" or "good"}` | what is wrong or right with one object |
| `change` | `before`, `after` things (`after.at` = when it flips), `also` up to 3 flags | before and after |
| `many` | `thing` (label 34): multiplies into a grid | "it happens all the time", volume |
| `stack` | `layers` 2-4 things (label 22), first is the bottom | building something up |
| `drawing` | `svg`, `cues` (below) | the episode's main example, drawn |

Icons: person, phone, laptop, document, checklist, chat, mail, folder, server, database, calendar,
clock, money, search, gear, chip, video, image, cube, shop, truck, wrench, pin, star, bell, lock,
question, check, cross, code, chart.

### `drawing`: draw the example itself

Use 1-3 a video, for the thing the hosts actually describe (the noodle clip, the shop counter). Write
`edit/drawings/<name>.svg` with `viewBox="0 0 1600 700"`, flat simple shapes, no text needed, and an
`id` on every part that changes. Colors: classes `c` (panel), `k` (panel with accent line), `a`
(accent line), `l` (light line), `s` (accent fill), `f` (text color), `teal`, `sky`, `peri`, `amber`,
`bad`; or brand hex. No scripts, images or links.

```json
{"type": "drawing", "at": "...", "title": "What comes back", "svg": "edit/drawings/noodles.svg",
 "cues": [{"do": "hide", "id": "hands", "at": "..."},
          {"do": "circle", "x": 695, "y": 460, "r": 95, "at": "tubes for hands"}]}
```

Cues: `show` (hidden until then), `hide`, `move` (`x`, `y` offset), `pulse`, `circle` (`x`, `y`, `r`).
Look at the still for every drawing and fix it if it does not read as the thing at a glance.

## Scene types (character limits are per line and enforced)

| type | fields |
|---|---|
| `title` | `title` (3 lines; 14 chars with a side panel, 13 without), `sub` (2 lines), `side` (panel) |
| `list` | `title` (34), `items` 1-3 of `{title (38), hint (55), at}`, `note`, `noteAt` |
| `statement` | `text` (2 lines x 24), `textAt`, `note` (80) |
| `compare` | `title` (34), `left`, `right` (page, code, chat or box panel), `note` (80) |
| `search` | `query` (44), then `results` (up to 4 `{text}`) or `answer` `{who, text (3 x 50)}`; `title`, `strike: true`, `note` |
| `chart` | `title` (34), `bars` 2-4 of `{label (10), value, highlight, at}`, `prefix`, `suffix`, `note` (50). `value` is a plain number; mark one bar `highlight: true` at most |
| `stat` | `value` (a plain number; counts up), `prefix`, `suffix`, `label` (2 lines x 34), `chip` (18); `valueAt`, `labelAt`, `chipAt` |
| `art` | the cover art again, with `title` (3 x 11) and `sub`. Use at most once, and only when the opener has art |

## Panels

| kind | fields |
|---|---|
| `page` | `address` (34), `title` (24), `rows` 1-3 of `{text (30), at, mark}`, `note` (40) |
| `code` | `label` (34), `lines` 1-6 of `{text (28), at, mark}` |
| `chat` | `who`, `prompt` (100, typed out), `reply` (70), `replyAt` |
| `box` | `label` (30), `text` (60), `accent: true` |
| `bubbles` | `items` 1-3 of `{text (30), at}`, `note` (side panel only) |
| `grid` | many pages multiplying (side panel only) |

`mark`: `highlight`, `strike` or `dim`; `markAt` sets when. An item without `at` appears about a
second after the one before it.

## How to write a good plan

- One scene every 8-20 seconds, about 18-24 for a 6-minute episode. Change what is on screen when
  the speakers change idea.
- Show the thing being talked about (a page, a prompt, a source view). Do not put a topic label on screen.
- **No eyebrow or section labels**, no running header (Joe, 2026-12-30). The logo is added for you.
- `chart` and `stat` only when the episode says the numbers: every value, unit and comparison comes
  from the words (a made-up example keeps saying it is made up, on screen). Never estimate, round up
  or fill in a bar. No spoken numbers, no chart: use another type.
- Vary the types; do not run the same one twice in a row unless it is a deliberate callback.
- Carry one made-up example business through the episode, and say it is made up where it first
  appears. An illustrative AI answer always uses `search.answer`, which reads "<who> might say…".
- Put nothing on screen that the episode does not say: no invented numbers, results, rankings or
  reviews. Claims that needed attribution keep it.
- Opener headline: the hook from the primary thumbnail. With a `graphic` cover as option 1 its art
  is used on the right; otherwise the headline stands alone.

## Commands

```
# Stage 1, free: validate the plan and write the review fragment
.venv/bin/python3 podcast-video/scene_video.py check-plan --episode-dir <ep> --html edit/scene-plan.html

# Stage 1, after the thumbnails: one still per scene for the dashboard review
.venv/bin/python3 podcast-video/scene_video.py stills --episode-dir <ep>

# Stage 2, after build_video.py, from the episode folder
generate_broll.py stage --episode-dir . --video daily-ai-pulse-<date>-final.mp4
scene_video.py build --episode-dir .           # first run copies the plan into hf-broll/storyboard.json
# add intro, outro and end to hf-broll/storyboard.json
scene_video.py build --episode-dir . --render
generate_broll.py finalize --episode-dir .     # video from the render, audio from the approved episode
```

## Vertical shorts

`shorts/portrait_clip.py` sees `"style": "scenes"` in `hf-broll/storyboard.json` and lays the same
scenes out at 1080x1920 (column inside the cross-platform safe zone, clip headline on top, big
captions, "Full video in bio" at the end). The clip spec needs only `slug`, `start`, `end`,
`headline` and `cover`; `cards` are ignored.

A failed anchor or a too-short scene is listed by name; fix that entry and re-run.
