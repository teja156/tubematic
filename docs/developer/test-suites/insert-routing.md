# Insert routing

A video in a style a person chose may carry a few insert scenes (Code Scenes, Format Packs). The
`tubematic-insert-routing` skill decides which, before the script is written
([How a video gets its inserts](../10-scene-authoring.md#how-a-video-gets-its-inserts)). The decision
is a model's judgement, so no unit test can run it. Two checks cover it: a fixed topic set that CI
keeps runnable, and an eval you run by hand. A Freestyle video hosts no inserts, so the set holds no
case for it.

## The topic set

`tubematic_core/tests/fixtures/insert_routing_cases.json` holds topics a channel would get, each in
the style a person chose for it. The file has an `_about` note and a `cases` list. Each case is:

| Field | Holds |
|---|---|
| `title`, `brief` | The topic as the agent sees it at `TOPIC_APPROVED` |
| `style` | The video's style, a style pack id. It must be a pack that hosts inserts |
| `inserts_expect` | The insert styles the insert step should choose, `[]` for none, or `"any"` (also when absent) |
| `inserts_ok` | Insert styles that are also acceptable |

`scripts/tests/test_eval_insert_routing.py` checks it in CI: every case names a title, a brief and a
style, and every style is a pack that hosts inserts, so the eval can run it.

Most topics expect no insert, since the main style already shows the topic. They probe a main style
next to a topic that could tempt the step into adding one for variety, and several accept a Format
Packs or Code Scenes insert without requiring it.

The topics that expect an insert are the two cases the insert styles exist for. A few lines of code that
are one beat of a larger explanation (a race condition, the left-pad package, the Heartbleed fix)
expect a Code Scenes insert. A scam text read message by message expects a Format Packs insert. Topics
that are code the whole way through, in a Code Walkthrough video, expect none: that style hosts Format
Packs only, and the code is already its own cards.

Some topics expect `"any"`, where an insert or none is a fair answer, so the verdict does not score
them.

## The eval

`scripts/eval_insert_routing.py` sends every runnable topic through the insert-routing skill's text
and the `get_video` the agent would read, using the Claude Code CLI with no tools or, with
`--openrouter <model>`, an OpenRouter model. The video is in the case's own `style`, and its
`insert_routing` block lists every insert style that style hosts as a candidate, with the style's
`main_best_for`. The model answers with the insert styles it would choose, a reason and its beat
list. The eval scores each answer:

- **right**: every expected insert style is chosen, and nothing outside `inserts_expect` and
  `inserts_ok` is
- **wrong**: anything else
- **unscored**: the topic expects `"any"`, or nothing in particular
- **error**: the call timed out, or the reply held no `inserts` list

```bash
python3 scripts/eval_insert_routing.py                          # sonnet, every topic
python3 scripts/eval_insert_routing.py --model opus --only DNS  # one model, matching topics
python3 scripts/eval_insert_routing.py --openrouter deepseek/deepseek-v4.1-flash
```

| Flag | Does |
|---|---|
| `--model` | Model alias or id for the `claude` CLI, `sonnet` by default |
| `--openrouter` | Routes with this OpenRouter model id instead, with the key in `OPENROUTER_API_KEY` |
| `--only` | Runs only topics whose title contains the text |
| `--jobs` | Topics routed at once, 3 by default |
| `--timeout` | Seconds allowed per topic, 300 by default |
| `--out` | The report path |

It needs `claude` on the PATH and logged in, or with `--openrouter` an OpenRouter key, and nothing
else: no install, no database. It makes one short call per topic. Live agents often run cheaper
models through OpenCode, so run the eval on one of those as well as on Sonnet; the OpenRouter report
gives the run's cost.

The report is Markdown: the run, the model and the insert styles, the share of answers as expected,
the number of errors, a table of every topic with its style, expected inserts, chosen inserts,
verdict and reason, and a section per wrong answer giving its beats and reason. It goes to
`docs_private/reports/insert-routing/` unless `--out` names a file.

Run it before and after a change to an insert style, a pack's `routing` block, the insert-routing
skill or the topic set, and compare the two reports. Results vary between runs of the same model, so
read a change of one or two answers as noise and a change across several topics as a real effect.

`scripts/tests/test_eval_insert_routing.py` covers the eval's prompt, parsing and scoring without
calling a model ([the scripts suite](scripts.md#test_eval_insert_routingpy)).
