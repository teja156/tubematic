# Code Walkthrough: field reference

`props.codeWalkthrough` of the one `CodeScenes` scene. Frames are the video's own (the timeline's word
frames).

```json
{"cards": [
  {"start": 0, "lang": "python", "file": "bag.py", "tag": "Default argument",
   "steps": [{"at": 0, "code": "...", "label": "the bug", "focus": [1, 2, 3]}, ...]},
  {"start": 469, "lang": "python", "tag": "The fix", "steps": [...]}
]}
```

| Field | Holds |
|---|---|
| `cards` | 1 to 10 cards, in order; card 1 starts at 0 |

## A card

| Field | Holds |
|---|---|
| `start` | The frame it starts on. Card 1: 0. Later cards: within 2 frames of a word's start. A card lasts until the next card starts (the last: to the end of the video), at least 90 frames. A card whose code is a version of the card before it carries on in the same editor; any other is a cut |
| `lang` | One of `python`, `javascript`, `typescript`, `sql`, `c`, `java`, `go`, `rust`, `json`, `yaml`, `html`, `css` |
| `file` | Optional file name on the card's tab, at most 24 characters |
| `tag` | Optional topic tag above the card, at most 24 characters |
| `steps` | One to four steps, in time order |

## A step

| Field | Holds |
|---|---|
| `at` | The frame it starts on. Step 1: the card's `start`. Later steps: within 2 frames of a word's start |
| `code` | The whole code as text, from this step on. Step 1 must have it; leave it out to keep the code as it was |
| `label` | Optional short label for the counter, at most 24 characters |
| `focus` | Optional line numbers (from 1) the narration is about: the camera goes in to them, the marker boxes what is named on them and the other lines dim. Left out, the camera shows the whole snippet |
| `error` | Optional `{"line", "match", "text"}`: the line, characters on it as written to underline, a message of at most 48 characters |
| `output` | Optional `{"lines", "label"}`: up to 3 lines of at most 40 characters the code prints, and an optional label of at most 12 characters. No lines needs a label ("0 rows") |
| `reveal` | Step 1 of a card after card 1 only, `"type"`: types the code in, for a line or two (at most 120 characters) |

## Limits that come from the video, not the card

- At most 10 cards; a card lasts at least 90 frames.
- Nothing holds still for more than 4 seconds inside a card (a voiced pause or an insert window does not count).
- The last card's last step has `focus` and an output pane with at least one line.
- The sandbox runs the last output pane of each card of Python, JavaScript and TypeScript, at most 6 runs
  a video.
