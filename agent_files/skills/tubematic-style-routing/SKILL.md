---
name: tubematic-style-routing
description: Pick a video's visual style before its script is written, when the person left it on Auto — read the candidate styles from get_video's style_routing, describe the topic, remove the styles that cannot make it, sketch the video each of the strongest few would make, pick the best one, and record the choice with choose_visual_style
---

# Tubematic style routing skill

**Invoke this skill when:** a video is at `TOPIC_APPROVED` and `get_video(video_id)` says
`style_routing.decided` is `false` (its `visual_style` is `"auto"`). Run it once, before the script
is written, then go back to the operator skill and write the script for the style you picked.

When `style_routing.decided` is `true`, do not run this skill: either Auto has already picked, or a
person chose the style. Never change a style a person chose.

---

## Why this matters

The style decides how the script is written (a walk through a system, a story with a protagonist, a
list of items, a chain of reasoning) and what every frame looks like. Your job is to find the style
in which **this topic makes the best video**: the one whose pictures use what is striking about the
topic. A style that merely suits the topic's category makes an average video, and an average video
is a failure of this step when another candidate would have made a great one. A person sees your
choice and your reason at the script checkpoint and can switch to your runner-up, but a switch
throws the script away, so get it right the first time.

## The candidates are data

`get_video(video_id).style_routing.candidates` lists every style you may pick, in a fixed order.
These are main styles: each carries a whole video. Insert styles (a short diagram of parts, a string or
number on screen) are never in this list. They are short scenes inside the main style, and the
tubematic-insert-routing skill decides them after you, so pick the main style that carries the whole
topic best and leave its diagram or string beats to the inserts. Each entry is:

| Field | Meaning |
|---|---|
| `id`, `label` | What you pass to `choose_visual_style`, and its name |
| `kind` | How the style is authored: `free` (every scene is written for the video), `template` (one built-in scene filled with the video's content), `world` (a 3D world built for the video) |
| `scope` | How many kinds of topic the style was built for: `narrow` (one format), `medium` (a family of topics), `broad` (most topics) |
| `custom_scenes` | `true` when a video in this style may carry a few short scenes written for it alone (Step 4) |
| `routing.best_for` | The kinds of topic the style is made for |
| `routing.signals` | Things that, when true of this topic's script, point to the style |
| `routing.requires` | What the script must be able to do. The style cannot make the video without every one of them |
| `routing.cannot_show` | What the style cannot put on screen at all |
| `routing.avoid_for` | Where the style is weak. Evidence against it in Step 4, never a rule-out on its own |
| `routing.moods` | The tones the style suits |
| `routing.yields_ties` | When `true`, the style loses a tie to any candidate without it (Step 5) |
| `images` | Generated images a video in this style uses, at most. Never a reason to pick or skip a style |
| `experimental` | The style is new. Never a reason to pick or skip it |
| `available`, `unavailable_reason` | Whether this install and this video can have the style now |

The last candidate is always `scenes`, the mixed scene system: you write every scene yourself, each
beat drawn with whatever suits it, on a canvas chosen later. It has the most freedom and the least
built-in look. It is the right pick when the topic needs two treatments no single style has (its
`best_for` names them), or when no style's video in Step 4 is a strong one.

Read the styles only from this list. Never pick a style from memory, from another video or from
these instructions: the list changes as styles are added, and it is the only place that says what
each style is for and whether this install can make it.

`style_routing.domain` is the video's domain `{name, description}`: who the channel is for and, when
its description says so, how its videos should look. The description is the domain's standing
instructions, written by a person: Steps 2, 4 and 5 follow what it says about the look.

## Step 1: Describe the topic

Read the video's `title`, its `topic` (the brief) and the domain. Read the comments too: a person may
have asked for a look when approving or revising the topic. Then write down, in a few words each:

1. **Subject shape**, one or two of:
   - a path something travels through a system (a request, a packet, a payment, a signal)
   - how a physical thing works inside
   - reasoning worked out step by step, a formula, a chain of causes
   - a list of named items (types, tricks, mistakes, facts)
   - quantities over time, a ranking, a comparison of numbers
   - a place, and what happens in it
   - a person with something at stake, a story with a plot
   - the history of an idea, an invention or a person
   - a rule, a warning or a scam
   - text, code, a password, a cipher, letters being transformed
   - a set of real, specific things the viewer came to see (products, buildings, artworks, named people)
   - an idea or a feeling with nothing concrete to show
2. **People in it:** none, generic roles ("the user", "an attacker"), named real people, one
   protagonist, or recurring characters the viewer must recognise from scene to scene.
3. **What must be seen:** pictures of real named things, a place moved through, a mechanism or
   flow, numbers, text, or nothing concrete. Before you write it, answer one question: is the
   whole video the story of one real failure, accident or disaster that happened to a named
   machine, product, place or company (a launch that went wrong, a crash, an outage, a collapse),
   one the viewer would want to see (the rocket, the aircraft, the control room, the trading floor,
   the screens across the world)? If it is, pictures of that real thing are part of what must be
   seen, whatever the brief's angle is: a brief built around one idea (a number, a unit, a line of
   code) still tells the story of the real thing it happened to. Not this: a list of several
   things, each one item; history told as a story that is not a failure (an invention, a
   discovery, a famous first, a walk through a real place in the past), whose people and places
   can be drawn; a flaw in a piece of software with nothing to see beyond its code and the
   requests through it; and a real thing whose own text, code or number is the whole subject (a
   famous cipher, an inscription, a number's limit), which is seen through that text. For these,
   describe what must be seen as you would without this question.
4. **Form:** how-it-works explainer, list, story, history, comparison, warning.
5. **Mood:** the tone the narration wants (calm, curious, dramatic, playful, sober, warm).

Describe the topic as it is, not as a style would like it to be. Describe it before you read the
candidates' `best_for`, so the description is not bent toward one of them.

## Step 2: Remove the styles that cannot make this video

Remove a candidate only when one of these holds:

- `available` is `false`. Note its `unavailable_reason`: if it would have won, the reason you record
  says so, so a person can fix the install.
- Its `cannot_show` plainly covers something you wrote under "what must be seen" in Step 1. A style
  that cannot show the subject makes an unwatchable video. "Plainly" means a reader would agree at
  once; a stretch is not a match. `scenes` is never removed on this ground.
- One of its `routing.requires` entries cannot be met by an honest script for this topic. A style
  whose video must end on a choice between two options cannot take a topic with no choice in it.
- The domain's description rules it out: it says the domain's videos should not have that look
  ("no cartoons", "no generated pictures"). `scenes` is never removed on this ground.

An `avoid_for` entry does not remove a candidate. It is the style's own account of where it is weak,
and you weigh it in Step 4.

## Step 3: Shortlist

From what is left, shortlist the **three or four** candidates most likely to make a strong video of
this topic. Read every remaining candidate's `best_for` and `signals` and match their meaning,
never a shared word: "social network" does not match "networking and protocols", and "the history
of encryption" is a history topic even though it mentions encryption.

- Put on the shortlist every candidate whose `best_for` names this topic's kind squarely.
- Add the candidates most of whose `signals` will plainly be true of this video's script.
- A `narrow` style whose `requires` this topic meets belongs on the shortlist: it was built for
  this kind of video.
- Do not fill the shortlist with general-purpose styles because they are safe. A `broad` style is
  on it when its `best_for` fits, like any other.
- `scenes` is on the shortlist when the topic needs two treatments no single style has, or when
  fewer than two styles made it.

## Step 4: Sketch each video, then pick the best one

For each shortlisted candidate, write three lines about the video it would make of **this** topic.
Be concrete: name what is on screen.

1. **Opening:** what frame 0 shows.
2. **Payoff:** the strongest picture of the video, the one a viewer would remember.
3. **Weakest beat:** the part of this topic the style shows worst, and what would cover it. In a
   candidate whose `custom_scenes` is `true`, one or two such beats can be scenes written for this
   video alone, in the style's colours, a few seconds each. An insert (decided by the next skill)
   can carry a snippet of code or a phone screen. Say `none` when the style shows every beat well.

Then compare the sketches and pick the candidate whose video is the best one:

- The video that shows the topic's most striking thing most directly wins. Ask which sketch a
  viewer would stop scrolling for, and which one could only have been made about this topic.
- A style built for this kind of topic usually beats a general-purpose one, because every one of its
  frames is designed for it. Pick the general-purpose style only when its sketch is as strong.
- A weakest beat that a custom scene or an insert covers is not a reason to drop the style. A style
  whose weak beats are most of the video is: more than about a third of the video in custom scenes
  means the style does not fit.
- An `avoid_for` entry that plainly describes this topic counts against the style here: its sketch
  must show why it still makes the better video, or it loses.
- Cost, the number of images, the order of the list and how new a style is never count.
- When the domain's description asks for one style for its videos, by name or by a look only one
  candidate has, and that style is on the shortlist with a sound sketch, pick it and say in the
  reason that the description asks for it. A style the description asks for that cannot make this
  topic (Step 2) or whose sketch is plainly weak is not picked: a style forced onto the wrong topic
  makes a worse video.
- Never pick for variety. The right style for this topic is right even if the last three videos
  used it.

## Step 5: Break a tie, in this order

Only when two sketches are equally strong:

1. **Yielding.** A candidate whose `routing.yields_ties` is `true` loses to one without it.
2. **A person's hint.** The domain's description or a comment asks for a look one candidate has.
3. **Scope.** `narrow` beats `medium` beats `broad`: the style built for fewer kinds of topic was
   built for this one.
4. **Mood.** The candidate whose `moods` match the mood from Step 1.

## Step 6: Choose a runner-up

The runner-up is the shortlisted candidate with the second-best sketch: the one a person is most
likely to want instead. When the shortlist had only one style, the runner-up is `scenes`. When you
picked `scenes`, the runner-up is the best style on the shortlist, or `""` if there was none.

## Step 7: Record it

```
choose_visual_style(video_id, style=<id>, reason=<one sentence>, runner_up=<id or "">,
                    treatments=[{"style": <id>, "opening": "...", "payoff": "...", "weakest": "..."}, ...])
```

- `treatments` is your Step 4 sketches: two to four entries, each for a different available
  candidate, the picked style and the runner-up among them. Each line is one sentence. The tool
  writes them to the video's comments, so the person can see what you compared.
- `reason` is one sentence of at most 300 characters, written for the person who approves the
  script: what makes this style's video of the topic the best one ("The fake invoice lands on your
  desk and the meters climb until the term card stamps it as fraud."). When a better fit was
  unavailable, name it and why ("A 3D world fits, but no renderer has a working GPU.").
- The call returns the video's new `visual_style` and its `style`, including `style.script`: that
  style's guidance for writing the narration and each segment's `visual` brief. The script-writing
  skill follows it.

If the call refuses:

- **already picked, or chosen by a person:** someone decided first. Read `get_video` again and
  write the script for the style it now has.
- **not available:** the install changed since you read the list. Read `get_video` again and decide
  again from the new list.
- **the tool does not exist:** the server is older than these instructions. Leave the video at
  `TOPIC_APPROVED`, add a comment saying the style could not be picked, and stop; the next run picks
  it up after the server is updated.

## Worked example

The ids below are invented for the example; your list will differ.

A video titled "What happens when you press Enter on a URL" with the brief "The path of a web
request: DNS, TCP and TLS, the load balancer, the app server, the database, and the response back."

- Step 1: a path something travels through a system; generic roles at most (the browser, the
  server); a flow must be seen; how-it-works; calm and curious.
- Step 2: `world_3d` is unavailable (no working GPU). `case_story` requires a story that ends on a
  choice, and this topic has none: removed. `photo_led`'s `cannot_show` is "figures acting out a
  step", which this topic does not need, so it stays.
- Step 3: `city_board` (`best_for`: "a flow between places laid out as a map"), `acted_roles`
  ("how a system works, told with its parts as roles") and `board_reasoning` ("a chain of causes",
  a neighbour). `photo_led` has nothing real to photograph and stays off.
- Step 4:
  - `city_board`: opens on a small city with the browser's house lit; payoff is the whole route
    drawn across the board, every stop glowing in order; weakest is the TLS handshake, a custom
    scene of two keys meeting.
  - `acted_roles`: opens on a figure pressing Enter; payoff is the figures handing the page back
    down the line; weakest is none.
  - `board_reasoning`: opens on the word "Enter" being written; payoff is the finished chain of
    boxes; weakest is that every beat is boxes and arrows.
  `city_board` wins: the route across the city is the one picture that could only be this topic,
  and its single weak beat is covered. `acted_roles` is a sound video but a general one.
- Step 6: the runner-up is `acted_roles`.
- Step 7: `choose_visual_style(video_id, "city_board", "The request's whole route drawn across one
  city, stop by stop, from the browser's house to the database and back.", "acted_roles",
  treatments=[...the three sketches...])`.

## Checklist

- [ ] `style_routing.decided` was `false` and the video is at `TOPIC_APPROVED`
- [ ] Topic described on the five axes before reading the candidates
- [ ] Asked whether the topic is a real failure, accident or disaster of a named thing, and if so
      put its pictures under "what must be seen"
- [ ] Removed only: unavailable candidates, candidates whose `cannot_show` covers what must be
      seen, candidates whose `requires` the topic cannot meet, and looks the domain's description
      rules out. No candidate removed for an `avoid_for` entry
- [ ] Three or four candidates shortlisted by the meaning of `best_for` and `signals`
- [ ] Opening, payoff and weakest beat written for each, and the best video picked, never the
      safest or the cheapest
- [ ] A tie broken by yielding, a person's hint, scope, then mood
- [ ] `choose_visual_style` called with a one-sentence reason, a runner-up and the treatments
