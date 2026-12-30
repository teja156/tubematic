---
name: tubematic-style-routing
description: Decide what a video looks like before its script is written, when the person left the style on Auto — write the topic's strongest pictures first, then pick a style only when it can draw them, or free drawing when none can, and record it with choose_visual_style
---

# Tubematic style routing skill

**Invoke this skill when:** a video is at `TOPIC_APPROVED` and `get_video(video_id)` says
`style_routing.decided` is `false` (its `visual_style` is `"auto"`). Run it once, before the script
is written, then go back to the operator skill and write the script for the style you picked.

When `style_routing.decided` is `true`, do not run this skill: either Auto has already picked, or a
person chose the style. Never change a style a person chose.

---

## Why this matters

A viewer remembers pictures. So the pictures come first: you decide what the best video of **this topic**
would show, and only then who draws it. A style is a set of finished parts with a look. When its parts can
draw your pictures it is the quickest way to a clean video. When they cannot, the video is drawn freely,
scene by scene, and that is as good an outcome. The one failure of this step is an idea made smaller so
that it fits a style.

A person sees your choice and your reason at the script checkpoint and can switch to your runner-up, but a
switch throws the script away, so get it right the first time.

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
| `custom_scenes` | `true` when a video in this style may carry a few short scenes written for it alone (Step 5) |
| `routing.best_for` | The kinds of topic the style is made for |
| `routing.signals` | Things that, when true of this topic's script, point to the style |
| `routing.requires` | What the script must be able to do. The style cannot make the video without every one of them |
| `routing.cannot_show` | What the style cannot put on screen at all |
| `routing.holds` | How much it can put on screen: how many things at once, how large, what can move. `""` when nothing is stated |
| `routing.avoid_for` | Where the style is weak. Evidence against it in Step 5, never a rule-out on its own |
| `routing.moods` | The tones the style suits |
| `routing.yields_ties` | When `true`, the style loses a tie to any candidate without it (Step 6) |
| `images` | Generated images a video in this style uses, at most. Never a reason to pick or skip a style |
| `experimental` | The style is new. Never a reason to pick or skip it |
| `available`, `unavailable_reason` | Whether this install and this video can have the style now |

The last candidate is always `free_drawing`, free drawing: you write every scene for this video alone, in 2D or
3D, with no parts and no built-in look. It is part of Auto and a person cannot pick it as a style.

Read the styles only from this list. Never pick a style from memory, from another video or from
these instructions: the list changes as styles are added, and it is the only place that says what
each style is for and whether this install can make it.

`style_routing.domain` is the video's domain `{name, description}`: who the channel is for and, when
its description says so, how its videos should look. The description is the domain's standing
instructions, written by a person: Steps 2 to 6 follow what it says about the look.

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

## Step 2: Write the idea

Before you look at any candidate, write the best video of this topic in three pictures, one sentence each
(at most 240 characters):

- **Opening:** what a viewer sees in the first second that makes them stop.
- **Middle:** the picture that carries the topic, and how it changes while the narrator talks.
- **Payoff:** the picture they would describe to a friend afterwards.

Write what is **seen**: things, places, sizes, movement. "Every car on a night road stops, then all of them
cross to the other side at once" is a picture. "A timeline of the switch with a label for each step" is a layout.
Name no style, card, pin, panel or template. Ask of each one: could it only be from this topic? If it would suit ten
other videos, think again. When the domain's description asks for a look, imagine the pictures in that look.

## Step 3: Remove the styles that cannot make this video

Remove a candidate only when one of these holds:

- `available` is `false`. Note its `unavailable_reason`: if it would have won, the reason you record
  says so, so a person can fix the install.
- Its `cannot_show` plainly covers something you wrote under "what must be seen" in Step 1. A style
  that cannot show the subject makes an unwatchable video. "Plainly" means a reader would agree at
  once; a stretch is not a match. `free_drawing` is never removed on this ground.
- One of its `routing.requires` entries cannot be met by an honest script for this topic. A style
  whose video must end on a choice between two options cannot take a topic with no choice in it.
- The domain's description rules it out: it says the domain's videos should not have that look
  ("no cartoons", "no generated pictures"). `free_drawing` is never removed on this ground.

An `avoid_for` entry does not remove a candidate. It is the style's own account of where it is weak,
and you weigh it in Step 5.

## Step 4: Shortlist

From what is left, shortlist the **two to four** candidates most likely to draw your idea. Read every remaining candidate's `best_for` and `signals` and match their meaning,
never a shared word: "social network" does not match "networking and protocols", and "the history
of encryption" is a history topic even though it mentions encryption.

- Put on the shortlist every candidate whose `best_for` names this topic's kind squarely.
- Add the candidates most of whose `signals` will plainly be true of this video's script.
- A `narrow` style whose `requires` this topic meets belongs on the shortlist: it was built for
  this kind of video.
- Do not fill the shortlist with general-purpose styles because they are safe. A `broad` style is
  on it when its `best_for` fits, like any other.
- `free_drawing` goes on the shortlist whenever you doubt that a style can draw all of the idea.

## Step 5: Can it draw the idea?

Hold each shortlisted candidate against the idea and write four lines, one sentence each:

1. **Opening:** what its frame 0 would show for your opening.
2. **Payoff:** what it would show for your payoff.
3. **Cannot draw:** what of the idea is lost in it. Read `holds` and `cannot_show`, and count: how many things must be
   on screen together, how large, moving how? `""` only when the opening, the middle and the payoff would
   all be there as you wrote them. A smaller, emptier or symbolic version is a loss: a pin that says 4:50 is not
   every car stopping.
4. **Weakest beat:** the part of the topic it shows worst, and what would cover it. In a
   candidate whose `custom_scenes` is `true`, one or two middle beats can be scenes written for this
   video alone, in the style's colours, a few seconds each; never the opening or the payoff. An insert (decided by the
   next skill) can carry a snippet of code or a phone screen. Say `none` when every beat is shown well.

For `free_drawing`, write how you would draw the idea, and leave **Cannot draw** empty.

Then pick:

- **A style that loses nothing:** pick it. Between two, take the one whose frames come closest to the idea,
  and the one built for this kind of topic when they are equal.
- **Every style loses something:** pick `free_drawing`. The tool refuses a style whose `cannot_draw` you filled in. Never
  empty that line to get a style through, and never rewrite the idea to fit one.
- **The domain's description asks for one style**, by name or by a look only one candidate has: that is a person's
  decision. When the style can make the topic at all, write the idea in its terms and pick it, and say in the reason
  that the description asks for it.
- An `avoid_for` entry that plainly describes this topic counts against the style: its sketch
  must show why it still draws the idea.
- Cost, the number of images, the order of the list and how new a style is never count.
- Never pick for variety. The right choice for this topic is right even if the last three videos
  made it too.

## Step 6: Break a tie, in this order

Only when two styles draw the idea equally well:

1. **Yielding.** A candidate whose `routing.yields_ties` is `true` loses to one without it.
2. **A person's hint.** The domain's description or a comment asks for a look one candidate has.
3. **Scope.** `narrow` beats `medium` beats `broad`: the style built for fewer kinds of topic was
   built for this one.
4. **Mood.** The candidate whose `moods` match the mood from Step 1.

## Step 7: Choose a runner-up

The runner-up is what a person is most likely to want instead. When you picked a style, it is the next style that
draws the idea, or `free_drawing`. When you picked `free_drawing`, it is the style that loses the least, or `""` if there was none.

## Step 8: Record it

```
choose_visual_style(video_id, style=<id>, reason=<one sentence>, runner_up=<id or "">,
                    idea={"opening": "...", "middle": "...", "payoff": "..."},
                    treatments=[{"style": <id>, "opening": "...", "payoff": "...", "cannot_draw": "...", "weakest": "..."}, ...])
```

- `idea` is Step 2, as you wrote it. The script and the scenes are written from it.
- `treatments` is your Step 5 lines: two to four entries, each for a different available
  candidate, the picked style and the runner-up among them. The tool writes the idea and
  these to the video's comments, so the person can see what you compared.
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
- Step 2: opening: "a finger comes down on Enter and a single light shoots out of the key and off the edge of the
  frame"; middle: "one light runs across a dark city, and each building it reaches lights up and passes it on"; payoff:
  "the whole route glowing end to end, and the light arriving back in the key, all inside one blink".
- Step 3: `world_3d` is unavailable (no working GPU). `case_story` requires a story that ends on a
  choice, and this topic has none: removed.
- Step 4: `city_board` (`best_for`: "a flow between places laid out as a map"), `acted_roles`
  ("how a system works, told with its parts as roles") and `free_drawing`.
- Step 5:
  - `city_board` (`holds`: "one board with at most 14 buildings, 3 routes and 4 moving things"): the city, the one light and the
    buildings lighting up in order all fit, the board can start on the browser's house with the key in it, and the payoff is
    the finished route. Cannot draw: `""`. Weakest beat: the TLS handshake, a custom scene of two keys meeting.
  - `acted_roles`: opens on a figure pressing Enter. Cannot draw: "the city and the route: it has figures in a row and no place".
  - `free_drawing`: the same city drawn as one long camera move. Cannot draw: `""`.
  `city_board` wins: it loses nothing.
- The same steps for "The minute a whole country changed lanes", whose middle is "a road packed with cars from edge to edge,
  all sliding across at once": `city_board` holds four moving things, so its line is "the packed road crossing together", and
  the pick is `free_drawing`.
- Step 7: the runner-up is `free_drawing`.
- Step 8: `choose_visual_style(video_id, "city_board", "The request's whole route drawn across one
  city, stop by stop, from the browser's house to the database and back.", "free_drawing", idea={...}, treatments=[...])`.

## Checklist

- [ ] `style_routing.decided` was `false` and the video is at `TOPIC_APPROVED`
- [ ] Topic described on the five axes, then the idea written as three pictures, before reading the candidates
- [ ] Asked whether the topic is a real failure, accident or disaster of a named thing, and if so
      put its pictures under "what must be seen"
- [ ] Removed only: unavailable candidates, candidates whose `cannot_show` covers what must be
      seen, candidates whose `requires` the topic cannot meet, and looks the domain's description
      rules out. No candidate removed for an `avoid_for` entry
- [ ] Two to four candidates shortlisted by the meaning of `best_for` and `signals`
- [ ] Each one held against the idea with its `holds` and `cannot_show`, and what it loses written down as it is
- [ ] A style picked only when it loses nothing, `free_drawing` otherwise, and the idea never changed to fit
- [ ] A tie broken by yielding, a person's hint, scope, then mood
- [ ] `choose_visual_style` called with a one-sentence reason, a runner-up, the idea and the treatments
