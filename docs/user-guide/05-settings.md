# Settings

Every setting on the dashboard's **Settings** page, tab by tab: what it does, its default, and when
to change it.

A change applies to the next piece of work. You do not restart anything.

---

## How the page works

The switch at the top, **Pipeline state**, pauses and resumes the pipeline. It applies when you
click it. See [Pausing everything](03-using-tubematic.md#pausing-everything).

Below it are fifteen tabs. Every change is saved as you make it, and no tab has a Save button:

- A switch, a list or a tick box saves when you change it.
- A number or a text field saves when you press Enter or click elsewhere.
- The **Preferences** text saves a second after you stop typing.

Beside each field you see **Saving…**, then **✓ Saved**. A value that is not allowed is not saved,
and a message beside it or under its row says why. On most tabs a number or text you typed stays in
its field so you can correct it, and press Enter to send it again. A switch or a list goes back to
the stored value, and so do the fields on **Auto Pilot** and a voice's name and ID. The line at the top right of the page says **All changes saved**, **Saving…**, or how
many changes were not saved. While a change is still saving, the browser asks before you close or
reload the page.

A few changes ask you first, because they act outside the dashboard: turning **Publishing** on,
turning **Auto Pilot** on or adding a domain to it, and removing a renderer. Removing a voice or
resetting a price you entered takes effect at once and offers **Undo** for a few seconds.

---

## AI Review

AI review sends each rendered video to Gemini, which looks for defects. If it finds any, the video
goes back to the agent for a revision before you see it. It is experimental and needs a Gemini key.

| Setting | Default | What it does |
|---|---|---|
| **Gemini review** | Off | Turns the review on |
| **Review model** | `gemini-2.5-flash` | The Gemini model that watches the video. The 3.x models cost about 1.4 times as much per video |
| **Sampling rate** | 10 | How many frames a second Gemini looks at, from 1 to 24. The cost of a review rises in step with it |
| **Max review rounds** | 1 | How many times the review may send a video back, 1 or 2. After that the video comes to you with its findings |

If the review itself fails, for example because Gemini is unreachable, the video comes to you as if
it had passed. Check the video's comments to see whether a review ran.

Turn it on if you want a first pass on visual defects before you watch. Leave it off if you watch
every video anyway, or if its findings send good videos back.

## Research

These limit how many topics research proposes. [Using Tubematic](03-using-tubematic.md#limiting-how-many-topics-arrive)
explains how they work together.

| Setting | Default | What it does |
|---|---|---|
| **Curriculum topics per run** | 2 | The most topics one research run proposes for each curriculum seed |
| **Trending topics per run** | 2 | The most topics one run proposes from the trending sites |
| **Mining topics per run** | 2 | The most topics one run proposes from your mining sources. 0 turns mining off |
| **Research pending cap** | 15 | Research does not run while this many topics are waiting for your decision |
| **Max research runs per day** | 8 | The most research runs in any 24 hours. 0 stops research |
| **Trending Sources** | GitHub Trending, Hacker News | The sites trending research reads. Lobsters and Dev.to are also offered |
| **Research agent** | Default agent | The agent that runs topic research. Videos, script profiles and mascots keep their own agent |
| **Research model** | The agent's first model | A model of the research agent. Pick an agent first |
| **Research effort** | The agent's own effort | `low`, `medium`, `high`, `xhigh` or `max` for research runs only |

Lower the per-run numbers if topics arrive faster than you review them. Raise the pending cap if
research stops before you have enough to choose from.

Research is a good job for a cheaper model or a lower effort than the one your videos use. If you
uninstall the research agent, research goes back to the default agent until you pick another.

## Voice

The list of voices videos can use. A voice is spoken by ElevenLabs or by your own speech server. A new install with an ElevenLabs key starts with two voices, Bill and Adam.

![Settings, Voice tab: four voices, each with a name, a voice ID, a model, a speed, a default marker and a preview button, and a description box under each; Teja on eleven_v4 is at 1.10x, Adam on eleven_v3 at 1.00x and described as a deep, slow voice for horror stories, Narrator on eleven_multilingual_v2 at 1.15x, and Emily on Own server (Chatterbox) with the model name chatterbox and an Experimental tag beside it](../images/settings-voice.png)

For each voice you set:

- a name, which is what the pickers show,
- the voice's ID: its ElevenLabs ID from your ElevenLabs voice library, or its name on your speech server,
- the model it speaks with: an ElevenLabs model, or **Own server (Chatterbox)**, which shows a model name field (default `chatterbox`) and an **Experimental** tag,
- its speed, from 0.70x to 1.20x. 1.00x is ElevenLabs' normal pace,
- a description, in the box under the voice. It is optional and holds up to 300 characters.

A warning appears when the list holds a server voice and no server address is set. See [Voicing with Chatterbox](16-chatterbox.md).

Mark one voice as **default**. Videos use it unless their domain or you choose another. The **▶**
button plays a sample, which spends a few ElevenLabs credits the first time (a server voice costs nothing) you play it for a voice,
model and speed.

Speed works on every model. `eleven_v3` and `eleven_v4` ignore ElevenLabs' own speed setting, so
Tubematic records those voices at their normal pace and then speeds the recording up or slows it
down, keeping the pitch. A speed of 1.15x is close to the pace of popular narrated Shorts, about 180
words a minute.

A voice's speed is where each video starts. The agent picks a speed for every video it scripts,
from 0.90x to 1.25x, and you can change it when you approve the script. See
[Read and approve scripts](03-using-tubematic.md#3-read-and-approve-scripts).

### Descriptions

A description says what a voice suits, in your own words. For example: "Deep, slow male voice.
Horror stories and true crime." or "Bright young woman. Upbeat explainers, a teenager in a
dialogue." The agent reads the descriptions and chooses by them in two places.

The first is the voice of a video. When your list has at least two voices and one of them has a
description, the agent picks the voice of every video that nobody picked a voice for. It picks the
voice whose description fits the topic, and it uses your default voice when no description fits
better. A video keeps the voice you picked for it, and the voice of its domain when the domain has
one. The voice pickers show **Agent picks** where the choice is the agent's. See
[Decide on topics](03-using-tubematic.md#2-decide-on-topics).

The second is the voice of each speaker. When a script is a dialogue, for example a skit between
two characters, the agent gives each character its own voice from this list, chosen by
description, and the character keeps that voice on every line. Say who a voice could play (age,
gender, temper) to help it cast well. A script with one speaker keeps one voice. You need at least
two voices for a dialogue in more than one voice, and it costs no extra credits. At Script Ready
you can change the voice of any line. See
[Read and approve scripts](03-using-tubematic.md#3-read-and-approve-scripts).

To keep a voice for one kind of video, say so in its description ("only for horror stories").
Without any description, every video nobody picked a voice for uses your default voice.

You can have up to 10 voices.

The model matters because the agent writes the script for it. Different models accept different
pronunciation and pause markup. If you change a voice's model, scripts already written for that
voice may be refused at approval. Request a revision on those, and the agent rewrites them.

## Images

| Setting | Default | What it does |
|---|---|---|
| **Image model** | `gpt-image-2.5-flare` | The OpenAI model that draws scene images |
| **Character model** | `gpt-image-2.5-flare` | The OpenAI model that draws characters in the Illustrated style |

Both offer `gpt-image-2.5-flare` and `gpt-image-2.5-sunburst`. Your OpenAI key's project must have
access to the model you choose. If it does not, the first image fails with an error that names the
project and the model.

In the Illustrated style, a character's first image is a new image and each further pose is an edit
of it. An edit costs about three times as much as a new image, so a character with many poses costs
mostly its poses.

## Rendering

| Setting | Default | What it does |
|---|---|---|
| **Render stall timeout** | 10 minutes | If a render makes no progress for this long, Tubematic stops it and tries again |
| **Render timeout** | 180 minutes | The longest one render may take, whatever its progress |
| **Max render retries** | 1 | How many times a render that crashed or timed out is tried again before the video is marked Failed |
| **Watermark** | On | Puts the "Made with tubematic.ai" mark in the top right corner of every video rendered from now on |
| **Sound effects** | On | Adds quiet sound effects under the narration of every video submitted for rendering from now on. See [Sound effects](13-visual-styles-and-mascots.md#sound-effects) |
| **Default mascot (experimental)** | No mascot | The mascot new videos start with. See [Mascots](13-visual-styles-and-mascots.md#mascots) |

Raise the render timeout on a slow CPU if long videos fail with a timeout. Leave the stall timeout
alone unless renders are stopped while they are still working.

### Renderers

Below those settings, the **Renderers** panel has a card for each machine that renders for this
install. The renderer on this machine is first and is marked **BUILT-IN**. Actions on a card apply
at once.

![Settings, Rendering tab: the render settings, then the Renderers panel with the built-in renderer online and rendering on the CPU](../images/settings-rendering.png)

| Status | Meaning |
|---|---|
| online | Connected and idle |
| busy | Rendering. The card names the video |
| offline | Not heard from. The card says when it was last seen |
| disabled | You disabled it. It takes no new work |
| needs upgrade | It runs a different version from this install, and takes no work until you upgrade it |
| credential expired | Its credential ran out, so it cannot connect. Remove it and add it again |

Each card also shows the machine's CPUs and memory, its GPU and whether the GPU test passed, and its
last error.

| Button | What it does |
|---|---|
| **Disable** / **Enable** | Stops or resumes work on that renderer |
| **Rename** | Changes the name shown here |
| **Test GPU** | Runs the GPU test again. Shown when the renderer has a GPU |
| **Remove** | Removes a renderer on another machine |
| **Add renderer** | Creates the one-time token that adds another machine |

You choose the built-in renderer's GPU with `python3 onboard.py --step gpu`. See
[GPU Rendering](10-gpu-rendering.md). To add machines, see
[Remote Renderers](11-remote-renderers.md).

## Logs

| Setting | Default | What it does |
|---|---|---|
| **Keep logs for** | 14 days | How long log records are kept, from 1 to 365 days |

This is the one setting that does not apply at once. Old logs are removed once a day and when a
container starts.

## Retention

Tubematic can delete videos' files to free disk. The video's record, its post links and its view
counts stay, on the **Archive** page. A deleted file cannot be recovered.

| Setting | Default | What it does |
|---|---|---|
| **Delete published videos after** | 7 days | Deletes a video's files this many days after it was published. 0 keeps them |
| **Delete failed and rejected videos after** | 0, which keeps them | Deletes a failed or rejected video's files this many days after it last changed |

The tab also shows how many failed and rejected videos there are and how much disk they use.

Set the first to 0 if you want to keep every mp4. Turn the second on when failed videos fill the
disk. A failed video cannot be retried once it is archived.

## API Keys

One field each for ElevenLabs, Gemini, OpenAI, youtube-transcript.io and postforme.dev, and two for your own speech server: **Chatterbox server address** and **Chatterbox server key**, right after ElevenLabs. The address carries an **Experimental** tag, because voicing with your own server is experimental. See [Voicing with Chatterbox](16-chatterbox.md).

A stored key shows as dots and its last four characters. Type over it to replace it, or clear the
field to remove it. The key saves when you press Enter or click elsewhere, and is used from the
next call.

This page stores a key without checking it with its provider. To have a key checked as you enter it,
run `python3 onboard.py --step install_config`.

Keys are stored in the database file in plain text. See
[Where things are](02-installing.md#where-things-are).

## Publishing

| Setting | Default | What it does |
|---|---|---|
| **Publishing** | Off | Lets you post approved videos from the dashboard. Needs the postforme.dev key. Turning it on asks you to confirm first |

See [Publishing](06-publishing.md).

## Notifications

Tubematic can send a message to a Discord channel when a video needs you.

| Setting | Default | What it does |
|---|---|---|
| **Webhook URL** | Not set | The Discord webhook messages go to. Create one under the channel's Integrations → Webhooks |
| **Dashboard URL** | Not set | The address you open the dashboard at, such as `http://192.168.1.20:3000`. Messages link to it. Left blank, messages have no links |
| **Topics are proposed** | Off | One message for each research run that proposed topics |
| **A script is ready** | Off | A message when a script waits for your approval |
| **A video is ready** | Off | A message when a video waits for your approval |
| **A publish partly fails** | Off | An alert when a post reached some accounts and failed on others. It names each failed account and its error |
| **A video fails** | Off | An alert when a video becomes Failed, with the reason |

Nothing is sent until you set the webhook URL and turn on at least one of the switches. Saving checks
that the webhook exists, without posting to it.

Treat the webhook URL as a password. Anyone who has it can post to that channel.

Two details:

- A video sent back to you after a revision is announced again.
- If a webhook is set, Tubematic also sends an alert when a video sits in Voicing without being
  voiced, whatever the switches say. See
  [Troubleshooting](08-troubleshooting.md#a-video-is-stuck-in-voicing).

## Scheduling

| Setting | Default | What it does |
|---|---|---|
| **Concurrent sessions** | 3 | How many videos the agent works on at once, from 1 to 10 |
| **Session timeout** | 90 minutes | How long one agent session may run before Tubematic stops it |

Each session is a paid run of your agent's model. Set **Concurrent sessions** to 1 to spend more
slowly. Raise **Session timeout** if long scene-writing sessions are stopped before they finish.

The tab also shows how many research runs the last 24 hours used, when the next one becomes
available, and when research last ran.

The poll interval is not on this page. Change it with `python3 onboard.py --step cron`.

## Agents

One card for each installed agent. Changes here apply as you make them.

| Setting | What it does |
|---|---|
| **Default agent** | The agent that builds script profiles and runs research unless **Research agent** on the Research tab names another. It also takes new videos when every weight is 0 |
| **weight** | The agent's share of new videos. With weights 3 and 1, three of every four new videos go to the first agent. 0 gives it none. A domain with an agent of its own gives all its videos to that agent ([Agents](12-agents.md#choose-which-agent-makes-a-video)) |
| **default model** | The model the agent uses unless a video names another |
| **effort** | How hard the agent thinks on each run: `low`, `medium`, `high`, `xhigh` or `max`. Higher levels cost more and take longer. The default is `high` |

You cannot add or remove a model here. See [Agents](12-agents.md#update-an-agent).

## Preferences

A text box of up to 6000 characters for standing instructions to the agent, such as:

```
Topics: favour Linux internals; skip crypto.
Scripts: calm tone, no jokes, UK spelling.
Visuals: prefer diagrams over stock-style photos.
```

The agent receives the text on every run and applies the parts that fit what it is doing. A
preference cannot make the agent skip one of your approvals. To give instructions for one domain
alone, write them in that domain's description on the **Topics** page
([Domain instructions](03-using-tubematic.md#domain-instructions)); where the two disagree, the
domain's description wins.

**Experimental formulas**, below the text box, lets Auto pick the
[script formulas](03-using-tubematic.md#the-formulas) marked experimental. It is off by default.
While it is off, an experimental formula is used only where you chose it yourself.

**Learn from watch figures** lets Auto prefer the formulas that hold your viewers in a domain,
read from your own published videos (see
[Learning from your own viewers](03-using-tubematic.md#learning-from-your-own-viewers)). It is on
by default and changes nothing until a domain has enough published videos with figures.

A script ends on its payoff. To have scripts end with a closing line, ask for one here:

```
Scripts: end with one line asking the viewer to follow.
```

The agent then adds one sentence after the payoff and words it for each video. The **Script** tab
can list that sentence under **Script warnings**, because the checks cannot tell that you asked
for it. You can approve the script as it is.

On a voice set to Eleven v4 the agent marks three to five lines of a script with voice tags such as
`[curious]`, which change how the voice says the line. To have fewer, or none, ask here:

```
Scripts: no voice tags.
```

The **Script** tab can then list a warning that the script has few voice tags, for the same reason.

Every run pays for this text in tokens, so keep it short.

## Costs

The dashboard records what each call to a paid service cost. This tab holds the prices it uses.

- Gemini, OpenAI and Codex calls are priced from the table on this tab.
- Claude Code and OpenCode report their own cost for each session.
- ElevenLabs is recorded in credits, and is not converted to dollars.
- A voice on your own speech server is recorded as **Own speech server** at $0.00.

Every dollar figure is the provider's API list price. It does not reflect a subscription, plan
credits or a discount, so use it to compare videos and models, and read your bill from the provider.

Prices update once a week from public price lists. A price you enter yourself is kept through every
update.

| Button | What it does |
|---|---|
| **Sync now** | Updates the prices now |
| **Override** | Opens a small form for your own price. **Set price** stores it |
| **Reset** | Removes your price and goes back to the synced one. **Undo** puts your price back |
| **Add price** | Opens the same form for a model that has calls and no price. Those calls are then counted in every total |

A call with no price is counted separately beside each total until you add a price.

## Auto Pilot

See [Auto Pilot](14-auto-pilot.md).

---

## Set on the command line

Some things cannot be changed on the dashboard. Run these from the install directory.

| To change | Run |
|---|---|
| The poll interval | `python3 onboard.py --step cron` |
| The GPU the built-in renderer uses | `python3 onboard.py --step gpu` |
| Whether other machines may render, and the address they use | `python3 onboard.py --step renderers` |
| The dashboard password | `python3 onboard.py --set-password` |
| An agent's models, scope or workspace | `python3 onboard.py --install-agent <agent>` |

The timezone comes from the machine Tubematic runs on.

How settings are stored, and the name of each one for the API, are in
[Settings internals](../developer/04-settings.md).
