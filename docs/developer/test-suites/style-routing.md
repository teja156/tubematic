# Style routing

Auto picks a video's style from the style packs before its script is written
([How Auto picks a style](../10-scene-authoring.md#how-auto-picks-a-style)). The pick is a model's
judgement, made by the `tubematic-style-routing` skill, so no unit test can run it. Two checks cover
it instead: a fixed topic set that CI keeps honest, and an eval you run by hand.

## The topic set

`tubematic_core/tests/fixtures/style_routing_cases.json` holds topics a channel would get.
Each case is:

| Field | Holds |
|---|---|
| `title`, `brief` | The topic as the agent sees it at `TOPIC_APPROVED` |
| `expect` | The right outcome, best first: a pack id or `free_drawing` |
| `ok` | Outcomes that are acceptable but not the best |
| `future` | A coming style expected to take the topic over once its pack ships, or `""` |
| `note` | Why the expectation is what it is, when that is not obvious |
| `inserts_expect` | The insert styles the insert step should choose for the picked main style, `[]` for none, or `"any"` (also when absent) |
| `inserts_ok` | Insert styles that are also acceptable |

`tubematic_core/tests/test_style_routing.py` checks it in CI: every id is a real outcome, and every
main pack and `free_drawing` is the first expectation of at least three topics. An insert style is never a
topic's main expectation; it is expected as an insert in at least three topics, and at least three
topics expect no inserts, so the eval can see an insert added for variety
([Main styles and inserts](../10-scene-authoring.md#main-styles-and-inserts)).

Low-Poly Skit takes the second-person what-if chains that climb in scale, with a pair probe where a
crowd is on screen but the topic is a mechanism explained, and the contests told round by round, such
as a password against a guessing attack.

An invisible process goes by its subject. Cells, organs and bacteria expect Flat Vector Science, two
sides handing each other a key or a request expect Paper Diorama, and one thing passing named stages
expects Isometric Infographic. Serious history told through its records expects Editorial Collage, and
an overturned belief told as a story through time expects Storybook Atlas.

Night Signal, Flat Vector Science and Isometric Infographic each take at least three topics, with
pair probes against the styles they could be confused with (Case File Story and Bean Explainer for
Night Signal, Photo Explainer and Bean Explainer for Flat Vector Science, Under the
Hood for Isometric Infographic).

Code Walkthrough takes topics where code is read on screen the whole way through (a mutable default argument,
an off-by-one, a closure in a loop, a query written with string formatting). The code topics that only show
one snippet inside an explanation stay with their own main style, expect a Code Scenes insert, and accept
Code Walkthrough, so the eval sees both the whole-video and the insert answer.

Most topics probe a pair of styles that could be confused (Bean Explainer and Storybook Atlas, a story
style and Illustrated), or an older style next to a newer neighbour
that is the wrong answer for it. The `note` names the pair. A probe in each direction is what shows
whether a pack's `avoid_for` holds.

The real-event topics are failures with a technical cause (a rocket, a spacecraft, a trading firm,
an outage), each with a brief written the way research writes one: one idea, often a number, and a
beat list. They expect Photo Explainer and accept free drawing and Storybook Atlas. A brief built
around a number reads as a number story, so these topics check that the routing skill's real-failure
question and each pack's `cannot_show` keep a text or diagram style from taking the story of a real
rocket or company. Two negative controls keep the rule from reaching too far: the same number with no
event in it expects free drawing, and a flaw in a piece of software with
nothing to see beyond its code expects Paper Diorama with a Code Scenes insert for the faulty line.

The insert probes check the insert step. Topics where a few lines of code are one beat of a larger
explanation (a race condition, the left-pad package, the Heartbleed fix) expect a Code Scenes insert.
Topics that are code the whole way through (`==` against `is`, a missing bounds check) expect Code
Walkthrough, which hosts no Code Scenes insert. Topics about a command typed
at a shell and what it prints (`chmod 777`, `curl -v`) expect no insert, since they show no source
code. Scam texts read message by message expect a Format Packs insert.
A topic with no code and no messages (a city fire, a cat's habit) expects none.

A ticket that adds a pack adds at least three topics that expect it, and moves the topics whose
`future` names it to `expect`. CI fails until it does.

## The eval

`scripts/eval_style_routing.py` sends every topic through the routing skill's text and the candidate
list `routing_candidates` builds (every style available), using the Claude Code CLI with no tools or,
with `--openrouter <model>`, an OpenRouter model, and scores each pick:

- **best**: the first expectation
- **ok**: another expectation, or an `ok` outcome
- **wrong**: anything else

```bash
python3 scripts/eval_style_routing.py                          # sonnet, every topic
python3 scripts/eval_style_routing.py --model opus --only DNS  # one model, matching topics
python3 scripts/eval_style_routing.py --openrouter deepseek/deepseek-v4.1-flash
```

For a picked style that takes insert scenes, a second short call runs the `tubematic-insert-routing`
skill with the insert candidates `insert_candidates` builds, and the chosen insert styles are scored
against the topic's `inserts_expect`: **right** when every expected insert style is chosen and
nothing outside `inserts_expect` and `inserts_ok` is, **wrong** otherwise. `--no-inserts` skips that
call ([Main styles and inserts](../10-scene-authoring.md#main-styles-and-inserts)).

It needs `claude` on the PATH and logged in, or with `--openrouter` an OpenRouter key in
`OPENROUTER_API_KEY`, and nothing else: no install, no database. It makes one or two short calls per
topic.
Live agents often run cheaper models through OpenCode, so run the eval on one of those as well as on
Sonnet; the OpenRouter report gives the run's cost. The report is Markdown, with a table of every pick and a section per wrong
pick giving the agent's description of the topic, its reason and its treatments. The report also counts the picks by style and by kind, and the ideas and treatments `choose_visual_style` would refuse (`visual_styles.idea_errors`, `visual_styles.treatment_errors`). It goes to
`docs_private/reports/style-routing/` unless `--out` names a file.

Run it before and after a change to a pack's `routing` block, the routing skill or the topic set,
and compare the two reports. Results vary between runs of the same model, so read a change of one
or two picks as noise and a change across several topics as a real effect.

`scripts/tests/test_eval_style_routing.py` covers the eval's prompts (the main pick and the insert
step), parsing and scoring without calling a model.
