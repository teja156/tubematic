# Using Tubematic

What you do from day to day, once Tubematic and an agent are [installed](02-installing.md). You do
all of it on the dashboard at `http://localhost:3000`. [The Dashboard](04-dashboard.md) describes
each page.

---

## The daily loop

### 1. See what is waiting

Open the **Pipeline** page. **Quick Actions** lists every video that needs a decision from you,
grouped as Topic Proposed, Script Ready and Video Ready.

Tubematic can also tell you. On **Settings → Notifications**, enter a Discord webhook URL and choose
which events send a message: new topics, a script ready, a video ready, a publish that partly
failed, a video that failed.

### 2. Decide on topics

For each proposed topic, press **Approve**, **Reject** or **Revise**.

A topic that research proposed carries an angle: one sentence saying what the video's opening will
use. It shows under the topic's title, with its kind and a score. See [The angle](#the-angle).

Before you approve, set the choices that are fixed from then on:

- the **angle**, if you want the video to open on something else. Open the topic and press **Edit**
  on its **Topic** tab,
- the **script profile**, if you want a particular writing style,
- the **formula**, in the video's window, if you want a particular script structure. Left on
  **Auto**, the agent picks one for the topic (see [Script formulas](#script-formulas)),
- the **visual style** and, optionally, a **mascot**
  (see [Visual Styles and Mascots](13-visual-styles-and-mascots.md)),
- the **voice**, if you want one that uses a different model. The agent writes the script
  for the voice's model, so this is the time to switch. The picker reads **Agent picks** when
  nobody picked a voice for the video and your voices have descriptions: the agent then chooses
  the voice with the script. Pick a voice here to choose it yourself. See
  [Descriptions](05-settings.md#descriptions).

Leave a picker alone to keep what the video already has.

### 3. Read and approve scripts

Press **Read** to open the script. The agent leaves a comment explaining what it wrote.

Above the script, the **Script** tab shows what the agent built it on:

- **Formula** is the structure the script follows. See [Script formulas](#script-formulas).
- **Openings considered** lists the three openings the agent drafted, with the one it used marked.
  To have the script start with another one, press **Use this opening** under it. The agent
  rewrites the script from that opening, in the same formula.
- **Script warnings** are automatic checks on the script's words, such as an ending that asks
  viewers to follow, a "not this, but that" contrast, a stock phrase, a script longer than its
  formula runs, or fewer than three voice tags on an Eleven v4 voice. They are advice for you and the
  agent, and you can approve a script that has them.

A script with nothing recorded shows none of these.

**Approve** starts the voiceover, and ElevenLabs charges from this point (a voice on your own speech server costs nothing). **Revise** asks the agent
to rewrite.

**Voice speed** in the video's window is how fast the voiceover will be spoken. The agent picks it
for each video, from 0.90x to 1.25x: faster for a quick list, slower for a script dense with
numbers or a calm story. Change it before you press **Approve Script** if the pace is wrong.
**Voice default** uses the voice's own speed from Settings. Once the video is voiced, its window
shows the speed it was voiced at.

If the finished voiceover is too fast or too slow, press **Revise** at **Video Ready** and say so.
The agent changes the speed and speeds up or slows down the recording it already has, which costs
no ElevenLabs credits. A video voiced before version 2.3.0 is voiced again instead.

A voice is greyed out here when its model cannot speak the script as written. To use that voice,
press **Revise** and name the voice in your comment. The agent rewrites the script for it.

When your voice list has two or more voices, each segment on the **Script** tab has its own voice
picker. **Video voice** speaks the segment in the video's voice. Pick another voice to have that
segment spoken by it. The change is saved at once, and a voice that cannot speak the segment as
written is greyed out. Splitting a script across several voices costs no extra credits.

In a dialogue the agent has already given each character a voice, and the pickers show it line by
line. A character's lines each have their own picker, so change every one of them to move the
character to another voice. One character speaks in the video's voice, and its lines read **Video
voice**: the **Voice** picker beside **Approve Script** changes all of those lines at once.

### 4. Watch and approve videos

Press **Watch**, and watch the whole video. **Approve** moves it to Video Approved. **Revise** sends
it back with your notes.

Approving does not post anything.

### 5. Publish, or take the file

With publishing set up, open the approved video and press **Publish…**. See
[Publishing](06-publishing.md).

Without it, play the video in its window, or take the mp4 from
`~/.tubematic-data/output_videos/`, and post it yourself.

### Leaving a comment

**Revise** is the only way to comment on a video. It opens a dialog where you say what to change,
and the agent acts on it. The **Comments** tab in a video's window shows everything you and the
agent have said, and you cannot type there.

---

## Where topics come from

Every video belongs to a domain: a subject area such as "Python Internals". Topics reach a domain in
four ways.

| Source | How it works | Set it up on |
|---|---|---|
| You | You type a title and a topic | The **New Video** page |
| Curriculum | Research lists sub-topics of a domain you describe | The **Topics** page: add a domain as a curriculum seed |
| Trending | Research looks for video topics in what is popular on GitHub Trending, Hacker News, Lobsters and Dev.to | **Settings → Research** chooses the sites. The first two are on by default |
| Mining | Research hands YouTube videos you list to Gemini, which picks out ideas they mention in passing | The **Topics** page, under **Mining Sources**. Needs a Gemini key |

Curriculum, trending and mining are the three research modes. Switch each on or off with the
toggles at the top of the **Topics** page. With all three off, research does not run.

Research gives each topic two scores. The topic score, from 1 to 10, says how well the pipeline can
show the topic in a short explainer video. The angle score, from 0 to 10, says how strong a reason
the topic gives a viewer to keep watching. Research files only topics that score 5 or more on both. Each research
run files at most 2 topics per mode, or 2 per curriculum seed. You can change those numbers on
**Settings → Research**.

A video you create on the **New Video** page is not scored. It is filed under a domain called
**Manual Videos**.

### The angle

An angle is one sentence, up to 300 characters, that says what a video's opening will use: the
contradiction, the failure, the wrong belief or the incident that makes the topic worth watching.
Research takes it from what it already read for the topic and files it with the topic. A subject
that offers no angle is left out. The agent ends each research run with a summary that lists the
subjects it left out, with the reason for each, before the topics it filed. The **Logs** page shows
it with the agent's output.

Every angle has a kind. The kind tells the script writer which [script formula](#script-formulas)
to start from.

| Kind | The topic has | The script starts from |
|---|---|---|
| Paradox | Something you own or use that works in a way that seems impossible | Paradox, Mechanism, Reframe |
| Broken expectation | A tool that did something that looks wrong | Broken Expectation |
| Process | A process with a natural order and an end you have not seen | Follow the Flow |
| Myth | A belief most people hold that is wrong | Myth, Break, Model |
| Design question | A design decision that looks stupid from outside | Why Don't They Just |
| Incident | A real outage, loss or bug with a timeline | Incident File |
| Scheme | A scam, fraud or loophole that works as a loop | Scheme Machine |
| Anomaly | Evidence that looked wrong | Anomaly File |
| Scene | One person inside one moment | Scene Story |
| Measure | Something with a natural measure, such as size, cost or speed | Escalating Ladder |

You can change the sentence and its kind while the topic waits at Topic Proposed, on the **Topic**
tab of the video window. An angle you write has no score, and editing an angle clears the score the
agent gave it. You can edit the angle only until you approve the topic. A revision you request
after that can still ask the agent for a different one.

A topic of your own can come without an angle. The **New Video** page has an optional **Angle**
field. When you leave it empty, the agent looks for an angle in your topic before it writes the
script and records it on the video. When your topic offers none, the agent says so in a comment
and writes the script from the topic alone. The same happens to a topic that was proposed before
angles existed.

![The Topics page: three research mode switches, a list of mining sources, the form that adds a domain with its description box, one row per domain with its pause button and its Edit domain button, and a closed Paused group. The second domain is open and shows its description, style with Allow 3D turned on, inserts, voice, formula, agent and topic cap](../images/topics.png)

### Adding a domain

On the **Topics** page, under **Curriculum Seed Domains**, fill in **Add Domain**:

1. Enter a name, for example "Python Internals".
2. Describe the domain in up to 2000 characters. Research works from this description, so say what
   belongs in the domain and what does not. The agent also follows it on every video in the
   domain, so you can add instructions for this domain alone: the audience, the tone, subjects to
   leave out, or a look or a structure to use. See [Domain instructions](#domain-instructions).
3. Leave **Curriculum seed** ticked to have research propose topics for it.
4. Optionally choose what its videos start with: the visual style, mascot, voice and script
   profile, and the agent with its model and effort.
5. Press **Add Domain**.

To change the description or the same choices later, press **Edit domain** on the domain's row.
Each change is saved as you make it, and the row says **✓ Saved**, or why the change was not saved.
The description is saved when you click away from its box. The row lists the choices the domain has
made, and says "Install defaults for everything" when it has made none.

### Domain instructions

The agent reads a domain's description as that domain's standing instructions. Research proposes
topics inside its scope. When a video's formula is left on Auto, the pick follows what it
says about the structure: a structure it rules out is not picked, and a formula it
asks for is picked when it suits the topic. On a Freestyle video the agent also reads what it says
about the look before it writes the video's idea
([Freestyle](13-visual-styles-and-mascots.md#freestyle)). To use one formula whatever the topic, set it as the
domain's **Formula** under **Edit domain**; every new video in the domain starts with it. The
domain's **Visual style** sets the style of the topics curriculum research finds for it
([When you pick the style](13-visual-styles-and-mascots.md#when-you-pick-the-style)). The
script follows what it says about the audience, the tone and the wording.

The [Preferences](05-settings.md#preferences) you write in **Settings** apply to every domain. Where
a domain's description and your preferences disagree, the agent follows the description. Neither
can skip a step that waits for your approval, and neither overrides the rules the agent's skills
set for every script.

An example description:

```
How the Linux kernel schedules, allocates and isolates. Not: shell commands, distributions.
Audience: developers who have never read kernel code. Keep the tone calm, no jokes.
Prefer diagrams to photos.
```

A domain's agent starts every new video in that domain, whichever research mode found the topic.
Leave it on **Automatic** to share the domain's videos between your agents
([Choose which agent makes a video](12-agents.md#choose-which-agent-makes-a-video)).

### Mining sources

Add YouTube video links under **Mining Sources** on the **Topics** page, up to 50. A link to a video,
a Short or a live video is accepted, in the `youtube.com/watch?v=…` or `youtu.be/…` form. A link to
a channel or a playlist is not. Removing a link takes effect at once and offers **Undo** for a few
seconds, which puts that link back.

While no Gemini key is stored, the **Mining** toggle is greyed out. It works again once you add a
key on **Settings → API Keys**.

---

## Limiting how many topics arrive

Five controls bound what research produces, and so what it costs.

| Control | Where | Default | What it does |
|---|---|---|---|
| Research modes | Toggles on the **Topics** page | All on | Turns curriculum, trending or mining off |
| Pause a domain | **Pause topic generation** on a seed's row on the **Topics** page | Not paused | Stops research filing topics in that domain. A paused domain moves to the **Paused** group |
| Delete a domain | **Delete** on a paused seed's row, under **Paused** | Not deleted | Removes the domain and every topic and video filed under it |
| Topic cap | **Topic cap**, under **Edit domain** on a domain's row | 100 | The most topics a domain may hold over its lifetime, from 25 to 750 |
| Pending-topic limit | **Research pending cap** on **Settings → Research** | 15 | Research does not run while this many topics are waiting for your decision |
| Research runs per day | **Max research runs per day** on **Settings → Research** | 8 | The most research runs in any 24 hours |

### Pausing a domain

A paused domain receives no researched topics, including trending and mining topics that match it.
Videos already in it carry on, and you can still create a video in it yourself.

You can pause a curriculum seed only. Other domains receive topics that research found elsewhere,
so a pause on them would stop nothing. To stop those topics, reject them or turn the research mode
off.

A paused seed moves from the list of active domains to a **Paused** group under it. The group is
closed until you open it.

### Deleting a domain

A paused curriculum seed has a **Delete** button. Open the **Paused** group on the **Topics** page
and select it. Tubematic asks you to confirm, and says how many topics and videos go with the
domain: their rendered files, comments and publishing records. Posts already live on YouTube,
Instagram, TikTok or Facebook stay up there, and your spending history is kept. Deleting cannot be
undone.

Tubematic refuses while a video in the domain is still being worked on (rendering, scheduled or
publishing). Wait for it to finish, then try again. Pausing first is required, so you cannot delete
a domain with one click. An agent cannot delete a domain.

### The topic cap

Research checks each new idea against every topic the domain has had, including ones you rejected
or deleted, so that it does not propose the same thing twice. The cap keeps that history short
enough for the agent to read.

A domain at its cap shows **EXPIRED**, and research files nothing more in it. To continue, press
**Edit domain** on the domain's row and raise **Topic cap**. The row shows how many topics the
domain has had against its cap, for example "42 / 100 topics".

### The two research limits

The pending-topic limit stops research while you have a backlog. It clears as you approve or reject
topics.

The daily limit covers the case where research runs and files nothing, for example because every
idea scores too low. Without it, research would run again each time Tubematic checks for work.
**Settings → Scheduling** shows how many runs the last 24 hours used.

---

## How work gets done

A scheduled job, the poller, checks for work at the poll interval you chose during the install, 30
minutes by default. When it finds work it starts the agent.

- Each agent session works on one video and does one stage: a script, the voice, the scenes, or a
  revision.
- Up to 3 sessions run at once. When one finishes, the poller starts the next stage without waiting
  for the next check.
- When no work is left, the poller exits. The next check starts it again.

So the poll interval sets how soon an idle install notices new work. It does not slow down a video
that is under way.

Each session is a paid run of your agent's model. On a tight budget, set the number of sessions to 1
on **Settings → Scheduling**. The same tab sets how long a session may run before Tubematic stops
it, 90 minutes by default.

Research runs once each time the poller starts, if the two research limits allow it.

To change the poll interval, run `python3 onboard.py --step cron` from the install directory.

### When a video is STUCK

If three sessions in a row leave a video where they found it, the poller stops picking it up and
marks its card **STUCK**. Open the video and read its comments to see why. Then press
**Retry agent**, or fix the cause first.

![A stuck video's window. The Actions panel says the agent ran three sessions without moving the video forward, above a Retry agent button](../images/stuck-video.png)

---

## Pausing everything

The switch above the tabs on the **Settings** page pauses the pipeline. It applies at once.

While paused, Tubematic starts no new work on videos and no research, and Auto Pilot approves
nothing. Sessions that are running finish, and renders that are queued still render. Script profiles
and mascots are still built. You can still approve by hand.

---

## Script profiles

A script profile teaches the agent to write in the style of YouTube videos you choose.

1. Add a youtube-transcript.io key on **Settings → API Keys**.
2. Open **Profiles** and create a profile with a name and up to 10 YouTube links.
3. Wait for the next agent session, which writes the style. The profile then shows **Ready**.
4. Pick the profile on a topic before you approve it, or make it a domain's default on the
   **Topics** page.

You cannot edit a profile. Delete it and create another.

A profile decides how a script sounds: its tone, its vocabulary and its phrasing. The
[formula](#script-formulas) decides how the script is built, so the agent does not copy a
profile's structure or its sign-off.

---

## Script formulas

A formula is the structure of a script: its parts in order, how it opens, where it turns and how
it ends. Each video gets one before its script is written, and the agent then writes the script
in that formula and in your script profile's voice.

### How a video gets its formula

Left on **Auto**, the agent picks the formula once the topic is approved and, for a Freestyle
video, its idea is written. It scores every formula against the kind of topic it is, and it avoids the formula of the
domain's previous two videos when another one fits, so a domain's videos do not all share one
structure. The opening varies in the same way.

You can choose the formula yourself in two places:

- For one video, with the **Formula** picker in its window at Topic Proposed, or on the
  **New Video** page.
- For a domain, with the **Formula** picker under **Edit domain** on its row on the **Topics**
  page. Every new video in
  the domain then starts with that formula, whichever research mode found it.

Your choice is the formula the script is written in. The agent still records the formula it would
have picked, with its reason.

### Learning from your own viewers

Once your videos are published and Tubematic reads their analytics, Auto also learns which
formulas and openings hold viewers in each domain. It reads the share of each video viewers
watched, on each account separately, from posts at least a week old. A formula counts once at
least 20 of the domain's videos with figures use it on one account. A formula that holds viewers
clearly better than the domain's videos as a whole is favoured, and one that holds them clearly
worse counts against it.

Auto is told to weigh these figures only among formulas that already fit the topic, so that a
topic does not get a formula that does not suit it because that formula did well elsewhere. They
decide between two formulas that fit the topic about equally well. Every fourth pick in a
domain is a trial pick, which favours formulas the domain has too few videos of, so Auto keeps
learning about the formulas it has not tried. When two openings the agent drafts are equally
strong, it keeps the type that holds the domain's viewers better.

With publishing off, or before a domain has enough published videos, Auto picks from the topic
alone. **Learn from watch figures** in [Preferences](05-settings.md#preferences) switches it off.

### Changing the formula at Script Ready

In the video's window, **Formula** names the formula and **Why this formula** gives the reason and
the runner-up. The formula's name follows the word Auto when the agent picked it. When Auto read
your watch figures for the pick, a line under the reason says whether the pick leaned on them or
was a trial pick, and how many videos and accounts were behind them. A formula you chose shows no
such line, because the script is written in your choice whatever the figures say.

- **Switch to <runner-up>** has the script rewritten in the runner-up formula. On a video whose
  formula you chose, the runner-up is the formula Auto would have picked, or Auto's second choice
  when Auto picked the same formula as you.
- **Use this opening**, on the **Script** tab, has the script rewritten from another of the three
  openings.

Both discard the current script, and the agent writes a new one on its next session. For a new
video nothing has been paid for at this point. For a video you sent back for revision after it was
voiced, the new script is voiced again when you approve it.

### The formulas

| Formula | The agent picks it for |
|---|---|
| Paradox, Mechanism, Reframe | A thing the viewer owns or uses every day works in a way that seems impossible |
| Broken Expectation | A tool did something that looks wrong |
| Follow the Flow | A process with a natural order: a request, a boot, a login, a payment, a signal through the body |
| Myth, Break, Model | A belief most people hold is wrong |
| Why Don't They Just | A design decision that looks stupid from outside |
| Incident File | An outage, a loss or a bug with a timeline |
| Scheme Machine | A scam, a fraud, a loophole or an exploit that works as a loop |
| Anomaly File | Evidence that looked wrong: every gauge normal during a failure, a record that should not exist |
| Scene Story | One person inside one moment: a near miss, a strange true incident, an ordinary life in a big event |
| Escalating Ladder | Something with a natural measure: size, cost, speed, time to break, risk, depth |

These formulas are experimental. Auto picks them only while **Experimental formulas** is on in
[Preferences](05-settings.md#preferences). You can choose one yourself at any time.

| Formula | Suits |
|---|---|
| Normal World, Then the Exploit | A weakness or a class of attack on a system that otherwise works |
| Result First, Then Rewind | The rise or the fall of a product, a company or a technology |
| Stake-First List | Practical advice or a set of checks |
| News Take | Something that happened in the last few weeks, with one actor and one surprising act |
| Prize and Barrier | A "why do we not have this yet" topic |
| Strange Sight, Hidden Cause | A curiosity about an animal, the body or an object, with one strange thing to show |
| Test Case, Answered Last | A system of rules, tested on one famous case |
| Contender, Then Champion | A superlative with a countable measure and a winner that is not the obvious one |

Each formula has its own length, so scripts are not all the same length. The agent writes every
script to fit inside three minutes.

A script ends on its payoff, with no closing line after it. To have scripts end with a line of
your own, such as asking viewers to follow, say so in
[Preferences](05-settings.md#preferences).

---

## Checking on it

| To see | Look at |
|---|---|
| What the agent did in each session | `~/.tubematic-agent/logs/poll.log` |
| Errors from any part of Tubematic | The **Logs** page, filtered to errors |
| What happened to one video | The **Comments** and **Logs** tabs in its window |
| Whether everything is running | `python3 scripts/service.py status` |
| What the next scheduled run would do | `python3 scripts/poll.py --dry-run` |

The containers start with Docker after a reboot. If you stopped them, start them with
`python3 scripts/service.py start`.

If something looks wrong, see [Troubleshooting](08-troubleshooting.md).
