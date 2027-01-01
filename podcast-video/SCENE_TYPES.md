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

`*stars*` = accent colour. `\n` = new line. Every scene needs `"at"`: 4-10 words copied exactly,
in spoken order. A scene lasts until the next one starts.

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
