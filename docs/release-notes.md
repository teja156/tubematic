# Release Notes

What each version of Tubematic adds, changes and fixes, and what you have to do when you upgrade to
it. The newest version is first. The first section can describe a version that is still in
development and has no download yet.
[Releases](https://github.com/teja156/tubematic/releases) lists the published versions.

To move an install to a newer version, follow [Upgrading](user-guide/07-upgrading.md).

---

## v3.0.0

### Upgrade notes

1. Auto is removed and Freestyle takes its place. The upgrade moves everything that was set to Auto:
   - a video whose style was Auto is now a Freestyle video
   - a domain whose default style was Auto now has Freestyle as its default
   - a video Auto had already picked a style for keeps that style when it has a script, and is finished
     in it. One with no script yet becomes a Freestyle video and gets a comment saying so
   - a video Auto had left to mixed scenes is finished as mixed scenes and is labelled **Mixed scenes**
   - an API or MCP call that still sends `auto` as a visual style is accepted and stored as `freestyle`
   - nothing is voiced again, and published videos are not changed
2. Nothing picks a style for a video any more. A topic or a domain that should be made in a style needs
   that style chosen in the picker. A domain description that asks for a style by name does not select
   one: set the domain's default style.
3. A Freestyle video is drawn for its topic alone, which can take longer to render than a style's video, most of
   all without a GPU. Pick a style for the topic, or for the domain's curriculum topics, to keep a style's speed.
4. Process Cast, Comic Panels and Archive and Engraving are removed. When you upgrade:
   - a domain that used one of them as its default style now uses Freestyle
   - a video not yet voiced in one of them becomes a Freestyle video, and its agent writes a new script
   - the upgrade stops while a voiced or rendered video that is not finished uses one of them, and
     lists those videos. Publish or schedule each one, or delete it, then run the upgrade again. With
     `--force` they go back to **Topic Approved** for a new script, and ElevenLabs charges for
     voicing it again
   - published and scheduled videos are not changed
5. `--no-stop` is refused for this upgrade.
6. Close and reopen any agent session you had open, because the tools, the styles and the skills changed.
7. Going back to an older version needs the database backup the upgrade took. Follow the
   [rollback policy](https://docs.tubematic.ai/user-guide/upgrading#rollback-policy).
8. A video that is voiced but not in the render queue yet is judged again, with the new checks, even if it
   had passed. Its style's new rules may refuse it too. The agent is told what to change, and it costs no
   voice credits.
9. The setting that let Auto use an installed external style is gone, and so is the **Auto may pick it**
   checkbox on the **Styles** page. An external style is used when you pick it. A call that still sends
   `external_styles_in_auto` to the settings API is accepted and the key is ignored.
10. `POST /videos/<id>/switch-style` is removed. A client that calls it gets a 404.
11. A Freestyle video is drawn in 2D unless you turn on its **Allow 3D** switch, and the upgrade leaves the
    switch off on every video and domain. To let Freestyle videos be drawn in 3D, turn it on for a topic
    before you approve it, or under **Edit domain** for a domain's new videos. It needs a renderer with a
    working GPU.
12. Going back to 2.4.x: a script that uses the new voice tags is voiced there with each tag shown
    as a word in the captions. Before you go back, voice those videos, or request a revision on each
    one that is at **Script Ready** and ask for the tags to be removed.
13. If you use Auto Pilot with **Most videos in progress** set, check for Partially Published
    videos before you upgrade. They stop counting towards that limit (see Changed), so an install
    they were holding back starts voicing new scripts, which costs ElevenLabs credits, as soon as
    the upgrade finishes. To keep it waiting, pause the pipeline or lower the limit first.
14. Nothing changes for an install that voices with ElevenLabs. Chatterbox, which is
    experimental, is used only after you set a server address and add a voice for it.
15. Going back to 2.4.x after you add a voice on your own speech server: 2.4.x reads a voice list
    that holds such a voice as empty. Remove those voices before you go back, or add your voices
    again afterwards.
16. The backend image is about 100 MB larger. It carries a small English speech recogniser that
    times the captions of videos voiced by your own server.
17. A dialogue script now uses several of your voices without being asked. If your voice list has
    two or more voices, the agent gives each character in a dialogue its own voice. To keep a voice
    out of dialogues, say so in its description on **Settings → Voice** ("narration only"), or
    change a line's voice on the **Script** tab before you approve the script.
18. Going back to 2.4.x: a voice list in which any voice has a description reads as empty on 2.4.x,
    and videos then have no voice. Restore the database backup the upgrade took, as the
    [rollback policy](https://docs.tubematic.ai/user-guide/upgrading#rollback-policy) says, or
    clear every description before you go back. For the same reason, write descriptions only once
    the upgrade has finished: a service still running 2.4.x cannot read a voice list that has one.

### Added

- Freestyle. A Freestyle video has no visual style: the agent looks at none and is limited by none. It writes
  the three pictures a viewer should remember (the idea), then the script, then draws every scene for that
  topic alone. Freestyle is the first choice in the style picker and the default for a new topic. The script
  rules, the captions, the text and stillness checks and the frame judges apply as in any other video. See
  [Freestyle](https://docs.tubematic.ai/user-guide/visual-styles-and-mascots#freestyle).
- The idea of a Freestyle video is shown in its video window and in its comments.
- **Allow 3D**, a switch inside Freestyle. With it on, the agent films the whole video in 3D: it builds a
  place for the topic, lights it and moves a camera through it, with shadows, depth of field and glow. It draws
  everything itself, so the video takes the look of no 3D style. With it off, the video is 2D. You can turn it on only while a renderer's GPU test has passed, on the built-in renderer or a remote
  one. If the GPU stops working afterwards, a video not drawn yet is drawn in 2D, and a video that already
  has 3D scenes still renders, more slowly, on a renderer without a GPU. A 3D video is checked for more
  than a 2D one before it renders: captions that lie across the subject or are hard to read, a part of the frame
  left plain black, a large figure built from a few bare shapes or looking like a toy, a place that looks like
  a model on a table, and a frame that the playing video draws differently from its preview. API clients set it with `allow_3d`
  on a video and `default_allow_3d` on a domain. See
  [Allow 3D](https://docs.tubematic.ai/user-guide/visual-styles-and-mascots#allow-3d).
- The frame judges now check the video as a whole, after its frames. They answer whether the pictures,
  taken together, show what the narration is about, and, for a Freestyle video, whether each picture of
  its idea is on screen. A video that fails either goes back to the agent with what to change, like a
  frame that fails. After three failed rounds the video comes to you. The first check runs on every video
  the judges see. Cartoon 3D and Low-Poly Skit have their own check and are not included.
- Tubematic now checks that the picture keeps changing before it renders a video. One whose screen
  stays the same for over 4 seconds, or that shows nothing new in its first 3, goes back to the agent
  with the seconds and the words spoken then. It counts as a round of the frame judges, so after three
  the video comes to you. The check runs on your machine and costs nothing. Cartoon 3D and Low-Poly Skit
  are not included.
- Narration can change its delivery inside a video. On a voice set to Eleven v3 or Eleven v4, the
  agent may mark a line of the script with one of twelve ElevenLabs voice tags: `[curious]`,
  `[excited]`, `[surprised]`, `[serious]`, `[thoughtful]`, `[sarcastic]`, `[deadpan]`,
  `[emphasized]`, `[whispers]`, `[sighs]`, `[chuckles]` and `[laughs]`. The voice does not say the
  tag. It says the next sentence that way, or makes the sound. The tags do not appear in the
  captions or on the **Script** tab. All twelve change the delivery on Eleven v4, where the agent
  marks three to five lines of each script, and the **Script** tab lists a warning on a script with
  fewer than three. To have fewer tags or none, say so in **Settings → Preferences**
  ([Preferences](https://docs.tubematic.ai/user-guide/settings#preferences)). On Eleven v3 only
  `[whispers]` and the three sounds are heard, and the agent uses only those there. Other bracketed
  text in a script is still refused, so a stage direction is never read aloud.
  [Audio tags](https://docs.tubematic.ai/developer/scripting-and-voice#audio-tags-eleven_v3-eleven_v4)
  has the measurements behind the list.
- Voice your videos with Chatterbox (experimental), a free open source voice model, in place of
  ElevenLabs. Tubematic does not install Chatterbox. You run a Chatterbox server yourself and give
  Tubematic its address and, if it has one, its key. Any server that answers OpenAI's speech route
  works. It is experimental: its captions are timed less closely than with ElevenLabs, voicing is
  slow without a GPU, and nobody maintains Chatterbox itself. Onboarding lists the choice as
  `chatterbox (experimental)`, and **Settings** shows an **Experimental** tag beside the server
  address and beside each voice on your server.
  See [Voicing with Chatterbox](https://docs.tubematic.ai/user-guide/chatterbox).
- Onboarding asks which voice provider you use. ElevenLabs asks for the API key, as before.
  Chatterbox asks for the server's address, its key and the voice to start with, and checks that
  the server answers.
- **Settings → API Keys** has **Chatterbox server address** and **Chatterbox server key**. On
  **Settings → Voice**, a voice's model can be **Own server (Chatterbox)**. ElevenLabs voices and
  Chatterbox voices sit in one list, and a video can use both.
- A cloned Chatterbox voice works like any other voice of your server. You upload the reference
  clip to your server and add the voice in Tubematic by the clip's name there.
- A video voiced by your own server costs nothing for its voiceover. Its cost list shows an
  **Own speech server** line at $0.00.
- Captions and scene timing for those videos come from a speech recogniser inside Tubematic,
  because a speech server returns no word timings. It works for English narration. In another
  language the captions can run slightly ahead of or behind the voice.
- A server on the same machine as Tubematic is reached at `http://host.docker.internal:<port>`,
  on Linux too.
- A description for each voice. **Settings → Voice** has a box under every voice for what the
  voice suits, for example "Deep, slow male voice. Horror stories and true crime." It is optional
  and holds up to 300 characters. See
  [Descriptions](https://docs.tubematic.ai/user-guide/settings#descriptions).
- The agent picks a video's voice from the descriptions. When your list has at least two voices
  and one of them has a description, the agent chooses the voice of every video that nobody picked
  a voice for: the voice whose description fits the topic, or your default voice when none fits
  better. A voice you picked for a video, and a domain's own voice, are kept. Until you describe a
  voice, such a video uses your default voice, as before.
- **Agent picks** in the voice pickers. Where the agent will choose the voice, the picker on a
  proposed topic, the **Voice** choice on the New Video page and a domain's **Default voice** say
  so. Pick a voice there to choose it yourself.

### Changed

- A style is used only when you pick it, and then the whole video is made in it. Before, Auto could pick a
  style for a topic, and a video that followed that style's rules could show pictures that did not match
  its narration.
- A Freestyle video has no insert scenes. Before, a video with no style could carry Code Scenes or Format
  Packs inserts. A video in a style that takes inserts still can.
- New videos with no style are drawn freely. A video that was left to mixed scenes before the upgrade keeps
  that name and is finished the way it was started.
- Isometric Infographic videos move across their board. The camera goes to each place as it is
  named, follows the moving thing and draws back for the ending.
- Code Walkthrough videos move with the narration. The camera goes in to the lines being read at a
  size a phone can show, a marker follows what is named, and output drops out of the line that
  prints it.
- Paper Diorama, Bean Explainer, Editorial Collage, Night Signal, Storybook Atlas and Puppet History
  now move in on what the narrator is talking about.
- A Case File Story definition appears word by word as it is spoken.
- A Paper Diorama video changes rooms at least every 15 seconds.
- Scenes now cut straight to the next. A video rendered again loses the short fade between scenes.
- The agent cannot fill a quiet stretch with scenery or a camera move that goes nowhere in
  Isometric Infographic, and Code Walkthrough and Night Signal may hold still for 4 seconds, down from 5.
- A Partially Published video does not count towards Auto Pilot's **Most videos in progress**
  limit. Before, it held a place until you marked it Published, so a few such videos left unmarked
  could fill the limit and stop Auto Pilot from starting new videos. The video still waits for you
  to post it to the failed accounts and mark it Published.
  [The in-progress limit](https://docs.tubematic.ai/user-guide/auto-pilot#the-in-progress-limit)
  lists what counts.
- A dialogue is spoken by one voice per character. When a script is a dialogue, for example a skit
  between two characters, the agent gives each character its own voice from your list, chosen by
  description, and the character keeps it on every line. Before, the agent used at most one voice
  besides the video's, for a few short lines, so a skit was read by one narrator. It costs no
  extra credits, and at Script Ready you can still change the voice of any line. A script with one
  speaker keeps one voice. See
  [Read and approve scripts](https://docs.tubematic.ai/user-guide/using-tubematic#3-read-and-approve-scripts).

### Fixed

- Videos made of several scenes blinked through an empty frame at every scene change.
- A building cut away to show its inside in an Isometric Infographic video faded to a near-invisible
  ghost, and labels could run off the frame.
- Several stamps in one Puppet History scene landed on top of each other.
- A long Paper Diorama stamp was cut off at the frame edge.
- A script line with a square bracket that was never closed, such as `[Show Card` with no `]`, was
  accepted, and the voice could read the words after it aloud. Such a line is now refused when the
  agent writes the script.
- A published video in a style that a release had removed showed the style's internal id, such as
  `comic_panels` or `whiteboard`, as its visual style in the video window and in the watch-time
  table on **Analytics**. It now shows the style's name followed by "(removed)".

### Removed

- Auto, the style choice that picked a style for each topic. Freestyle replaces it.
- The runner-up style and the **Switch to** button for it at **Script Ready**. Changing a video's style is
  done at the topic, before it is approved. The formula's runner-up and its button are unchanged.
- The **Auto may pick it** checkbox for installed external styles.
- The Process Cast, Comic Panels and Archive and Engraving styles. Their videos stood still for too
  long.

## v2.4.0

### Upgrade notes

1. Close and reopen any agent session you had open (Claude Code, Codex or OpenCode) after you
   upgrade. The agent gets new commands, `/tubematic-create-style` and `/tubematic-install-style`, a
   new skill and new tools, and a session started before the upgrade does not have them.
2. Going back to 2.3.x after this upgrade needs the database backup the upgrade took: 2.3.x refuses
   to start on this version's database. Follow the
   [rollback policy](https://docs.tubematic.ai/user-guide/upgrading#rollback-policy). Videos in an
   external style cannot be finished on 2.3.x; switch them to another style first, or finish them
   before you go back.
3. Videos now get sound effects, and the setting is on after you upgrade. Every video you submit
   for rendering from then on has them, including revisions of older videos. To keep your videos as
   they were, turn off **Sound effects** on **Settings → Rendering** before your agent submits the
   next one.
4. Whiteboard, System Flow and Terminal Doc are removed. When you upgrade:
   - a domain that used one of them as its default style now uses Auto
   - a video not yet voiced in Whiteboard goes back to Auto, and its agent writes a new script for
     the style Auto picks
   - a video not yet voiced that used System Flow or Terminal Doc insert scenes keeps its script,
     and its main style draws those parts
   - published and scheduled videos are not changed

   The upgrade stops and lists any video that is already voiced or rendered and still uses one of
   them. Publish or schedule each one as it is, or delete it, then run the upgrade again. If you run
   it with `--force` instead, those videos go back to **Topic Approved** for a new script, and
   voicing it is charged by ElevenLabs again.
   [When it stops](https://docs.tubematic.ai/user-guide/upgrading#when-it-stops) lists this case.
5. Stick Explainer is removed. When you upgrade:
   - a domain that used it as its default style now uses Auto
   - a video not yet voiced in it goes back to Auto, and its agent writes a new script for the
     style Auto picks
   - a video already voiced or rendered in it keeps its script, voice and scenes and is finished
     as a mixed-scenes video. Nothing is voiced again, and the upgrade does not stop for it
   - published videos are not changed
6. Every video is now checked by frame judges before it renders, and a video that was waiting to be
   rendered when you upgraded is judged first. The judges are extra runs of your agent, so each
   video uses more of your agent's usage than before. There is nothing to set up.
7. Auto chooses styles differently, so a kind of topic that always got one style may now get
   another. To keep a style for a domain, set it as the domain's default style with **Edit domain**
   on the **Topics** page.

### Added

- Frame judges. Before a video is rendered, your agent draws up to 12 still frames of it and hands
  them to two fresh judges that know nothing else about the video. For each frame they say whether
  the picture shows what the narration is saying at that moment, and whether the frame is free of
  defects such as overlapping text, something cut off, an empty frame or a broken image. Both must
  agree, and a third settles a frame they disagree on. The agent fixes what they find and has the
  video judged again. After three failed rounds the video is rendered for you to check: its window
  shows **Frame judges: Did not pass**, the open findings are in its comments, and Auto Pilot does
  not approve it. Cartoon 3D and Low-Poly Skit keep the judges they already had.
  [Frame judges](https://docs.tubematic.ai/user-guide/visual-styles-and-mascots#frame-judges)
  describes them.
- Custom scenes. A style that fills one built-in scene, such as Case File Story or Night Signal,
  could only show what its own parts draw. The agent can now write up to two short scenes of its own
  inside such a video, in the style's colours and lettering, for a moment the style cannot draw. The
  style still opens and ends the video and shows its main point, and custom scenes follow the
  limits of insert scenes. Before the script of a video that can have them, the agent names the
  moment the style shows worst and what will show it, in a comment that starts with "Weakest beat".
  Setting a video's **Inserts** to **None** turns them off for that video.
  [Custom scenes](https://docs.tubematic.ai/user-guide/visual-styles-and-mascots#custom-scenes)
  describes them.
- The style preview now says what each style is: whether the agent writes every scene, fills one
  built-in scene or builds a 3D world, and whether the style suits most topics, a family of topics
  or one format only.
  [The styles](https://docs.tubematic.ai/user-guide/visual-styles-and-mascots#the-styles) lists
  both for every style.

- External visual styles. You can now install visual styles made outside Tubematic's releases: from
  the Tubematic gallery, from a zip file, or from a git repository at a commit or tag. Open
  **Profiles → Styles**. Each install opens a screen that shows where the package came from, a
  warning, Tubematic's checks, a scan of its code and guide, every file and the guide your agent
  will read, and installs only after you enter your dashboard password. An installed style appears in
  every style list with an **EXTERNAL** tag. Auto never picks one until you allow it on the Styles
  page. A package changed after you installed it stops being used until you review it again.
  [Visual Styles and Mascots](https://docs.tubematic.ai/user-guide/visual-styles-and-mascots#external-styles)
  describes it.
- The Tubematic style gallery, a reviewed collection of styles you install from the **Gallery** tab of
  **Profiles → Styles**. Styles are submitted to it by pull request and reviewed before they are
  published, and their install screen marks them **REVIEWED**. You can also browse it at
  https://gallery.tubematic.ai/.
- `/tubematic-create-style` in Claude Code and OpenCode makes a new visual style from YouTube or
  Instagram videos you name: it studies their look and motion, builds the style, has you install it,
  renders voiced samples through your install and writes a report. It tells you the cost and the risks
  of downloading first, and installs nothing on your machine.
  [Visual Styles and Mascots](https://docs.tubematic.ai/user-guide/visual-styles-and-mascots#making-your-own-style)
  describes it.
- `/tubematic-install-style` in Claude Code and OpenCode stages a style from a folder, a zip, a git
  repository or the gallery, reads its code, writes its opinion onto the install screen and gives you
  the link. Only you can install it there.
- Sound effects. Every video gets quiet sound effects under its narration: a soft sound at each
  change of scene and each insert scene, and a short chime on the last word. Night Signal, Paper
  Diorama and Format Packs also sound their own motion, such as a stamp landing, a message arriving
  or a tick appearing. Most effects sit under the voice, the strongest (a payoff hit, a stamp) about
  as loud as its stressed words, and the voice is never made quieter.
  The sounds are made on your machine from a built-in sound bank and cost nothing. Turn them off
  with **Sound effects** on **Settings → Rendering**. Cartoon 3D and Low-Poly Skit keep the
  soundtrack their agent writes.
  [Sound effects](https://docs.tubematic.ai/user-guide/visual-styles-and-mascots#sound-effects)
  describes them.
- An external style can name which of the built-in sounds its own motion makes, and
  `/tubematic-create-style` sets this up for the styles it builds. A style cannot carry sound files.
- Code Walkthrough, a new style for videos that read code on screen from start to finish. Each
  snippet sits on a code card that changes step by step as the narration explains it, with the lines
  being discussed highlighted, errors called out and the output shown below. Python, JavaScript and
  TypeScript output is checked by running the code. It is experimental, and its videos can use
  Format Packs insert scenes. Code Scenes stays an insert scene for a few lines of code inside
  another style.
  [The styles](https://docs.tubematic.ai/user-guide/visual-styles-and-mascots#the-styles) lists it.

### Changed

- Auto picks the style that makes the best video of a topic. Before, it matched the topic to a list
  of categories, added up points and fell back to mixed scenes when no style scored enough, with ties
  going to the style that used fewer images, and most topics ended up in the plainer general styles.
  The agent now leaves out only the styles that cannot make the video, sketches the opening, the
  strongest picture and the weakest moment of the video in each of the three or four most promising
  styles, and picks the best one. The cost in images is not counted. What it compared is written
  to the video's comments.
  [How Auto picks](https://docs.tubematic.ai/user-guide/visual-styles-and-mascots#how-auto-picks)
  describes it.
- You can now edit a domain's description after you create it. Press **Edit domain** on the
  domain's row on the **Topics** page (the button was called **Edit defaults**); the description
  box sits at the top and saves when you click away from it.
- The agent now follows a domain's description as standing instructions for every video in that
  domain: what to cover or leave out, the audience, the tone, a look or a structure to use. Where it
  disagrees with your **Preferences**, the domain's description wins. It cannot skip any of your
  approvals.
  [Domain instructions](https://docs.tubematic.ai/user-guide/using-tubematic#domain-instructions)
  describes it.
- Cartoon 3D and Low-Poly Skit soundtracks are quieter under the narration. Their sound effects
  could land as loud as the voice or louder, and the music could sit close to it. The agent now keeps
  effects well under the voice and the music lower, and fixes a soundtrack whose effects or music
  come out too loud before it submits the video.

### Fixed

- A Bean Explainer video could open on the character alone. A prop or label placed at the start of
  the video was still entering on the first frame, so the first frame did not show it. It is now in
  place from the first frame.
- An Isometric Infographic video could open on a board that named nothing, because its first label
  appeared seconds later, and the frame judges then held the video. The place the first sentence is
  about now carries its label from the first frame, and a route or a lifted building placed at the
  start of the video is already drawn there.
- The frame judges could fail a sound video because the frame they were shown caught a caption while
  it faded in. Frames are now taken after the caption has appeared.
- In an Isometric Infographic video, a board the camera had moved in on was cut off at a straight
  line under the number and above the captions, and in a long video the clouds drifted over
  buildings and labels. The board now fades softly into the background there, and the clouds stay at
  the edge of the board and clear of what is on it.

### Removed

- The Whiteboard style, and the System Flow and Terminal Doc insert scenes. Code Scenes and Format
  Packs are the insert scenes left. Topics they suited are routed to the other styles, such as
  Flat Vector Science and Under the Hood for how something works.
- The Stick Explainer style. Auto sends the topics it suited to the other styles. A mixed-scenes
  video can still draw a stick figure for a generic role such as "the user".
- The agent tools `preview_doodles` and `preview_terminal_moves`, which only those styles used.
- The `log` caption look, a terminal strip only Terminal Doc used.

## v2.3.1

### Upgrade notes

1. Close and reopen any agent session you had open (Claude Code, Codex or OpenCode) after you
   upgrade. A new skill writes Low-Poly Skit videos, and a session started before the upgrade does
   not have it.
2. To go back to 2.3.0 after upgrading, first change any video whose style is Low-Poly Skit to another style,
   or restore the database backup the upgrade took. 2.3.0 does not know the style and cannot render such a video.

### Added

- A new experimental visual style, **Low-Poly Skit**. Toy people made of flat-shaded shapes act out
  your script in small 3D dioramas, with a new shot about every second, a camera jolt on every footstep
  and hit, crowds of hundreds, and captions that turn yellow word by word as they are spoken. It suits a
  what-if told to "you" as a chain of consequences that grows with each step. It makes no images, has no
  mascot and takes no insert scenes. Unlike Cartoon 3D it does not need a GPU: it renders on any
  renderer, and a GPU only makes it faster.
  [Visual Styles and Mascots](https://docs.tubematic.ai/user-guide/visual-styles-and-mascots) describes it.

## v2.3.0

### Upgrade notes

1. Close and reopen any agent session you had open (Claude Code, Codex or OpenCode) after you
   upgrade. The skills that write scripts, handle revisions, pick a video's style and look at a finished scene changed, and a
   session started before the upgrade keeps the old ones.
2. To go back to 2.2.x after upgrading, restore the database backup the upgrade took. 2.2.x cannot
   read the new voice speed column, and it reads a voice list with a speed on an `eleven_v3` or
   `eleven_v4` voice as empty. Restoring the backup also returns the videos the upgrade sent back to
   Auto (point 5) to their 2.2.x state, and any script written for them since is lost.
3. Run this upgrade without `--no-stop`. `upgrade.py` refuses `--no-stop` for it, because old and new
   containers running side by side could pick System Flow or Terminal Doc again for the videos the
   upgrade moves.
4. A video whose scene was written before the upgrade and is not queued for rendering yet is not
   queued until its scene has been looked at (see Added). Its agent does this on its next run, and a
   session started before the upgrade is told what to do by the refusal it gets.
5. System Flow and Terminal Doc are now insert styles, never a style for a whole video (see Changed). On upgrade, a
   video in one of them that is not voiced yet (a topic waiting for approval, an approved topic, a
   script waiting at Script Ready, or a topic or script sent back for revision before it was voiced)
   goes back to Auto: its agent picks a new style and writes a new
   script, which costs one agent session and no voice credits. The script waiting at Script Ready is
   discarded, so approve it before you upgrade if you want to keep it as it is. A video already voiced
   finishes in its old style. A domain whose default style was System Flow or Terminal Doc now
   defaults to Auto. Each video that moved has a comment saying so.
6. If your voice list still has Teja, swap it in **Settings** >
   **Voice**, for example for Bill (`iiidtqDt9FBdT1vfBluA`). The upgrade keeps the voice list you have.
7. The upgrade starts one more container, `tubematic-sandbox`, and creates the folder
   `~/.tubematic-data/sandbox` for it. It uses the same image as the others, so nothing extra is
   downloaded. If you go back to 2.2.x afterwards, remove the leftover container with
   `docker rm -f tubematic-sandbox`.

### Added

- You can now choose the agent, model and effort level that topic research runs on, under
  **Settings → Research**. Videos, script profiles and mascots keep using their own agent, so
  research can run on a cheaper model or a lower effort. Left blank, research runs on the default
  agent as before, and if the agent you chose is uninstalled it falls back to the default agent.
  [Settings](https://docs.tubematic.ai/user-guide/settings#research) has the details.
- The video window's details now name the domain of a curriculum video.
- Every video is now checked by its own agent before it is queued for a render. The agent draws
  chosen frames of the finished scene (the opening, the way in and out of each insert, the turn and
  the payoff) with the captions, the mascot and the watermark as the render draws them, fixes what
  looks wrong, such as a label on the wrong side or overlapping text, and looks again. This applies to
  every visual style, and again to every revision, so fewer videos come back from review for a fault
  that was visible all along. A video whose current scene was never looked at is not queued, and a
  renderer that cannot draw the frames does not stop it. It costs no API credit. Each frame costs some
  processor time on the machine that runs Tubematic.
- Each video now has its own voice speed, from 0.90x to 1.25x. The agent picks it with the script:
  faster for a quick list, slower for a script dense with numbers or a calm story. You see it and
  can change it in the video's window before you approve the script, and the window shows the speed
  a video was voiced at.
  [Read and approve scripts](https://docs.tubematic.ai/user-guide/using-tubematic#3-read-and-approve-scripts)
  has the details.
- Asking for a finished voiceover to be faster or slower costs no ElevenLabs credits: the agent
  speeds up or slows down the recording it already has. A video voiced before 2.3.0 has no kept
  recording, so its first speed change is voiced again and charged.
- Every place you choose a visual style (a topic waiting for approval, New Video, a domain's
  defaults) now opens a list with a short preview of each style. The eye button on a style plays a
  few seconds of it, and you can step through the others and pick one from there. The list groups
  the styles into 2D and 3D, and marks a style that renders on a GPU only with **GPU**. Styles used
  only for a few seconds inside another style are listed apart and cannot be chosen for a whole
  video. After approval, the video's window plays the preview of its style.
  [Where you choose](https://docs.tubematic.ai/user-guide/visual-styles-and-mascots#where-you-choose)
  has the details.

- A new visual style, Paper Diorama (experimental): a playful explainer told in rooms of cut paper,
  with a taped banner for each beat, paper props that pop into place on the narrator's words, a small
  clay critter that reacts, stamps and red rings on the key words, and torn paper tags for captions.
  It makes no images and needs no OpenAI key. Auto picks it for a tech, product or safety idea told
  inside one familiar place.
  [Visual Styles and Mascots](https://docs.tubematic.ai/user-guide/visual-styles-and-mascots#the-styles)
  has the details.
- A new visual style, Editorial Collage (experimental): a real incident or company story laid out as
  an evidence desk, with clippings carrying the video's own headlines, grey halftone prints, cut-out
  stickers, typed index cards, big figures and a red string, as the camera glides across the desk.
  Real people are named in text and never shown as faces, and every grey print is marked
  "Illustration". It needs an OpenAI key and makes up to 10 pictures per video.
  [Visual Styles and Mascots](https://docs.tubematic.ai/user-guide/visual-styles-and-mascots#the-styles)
  has the details.
- A new visual style, Storybook Reveal (experimental): a fable or a moral story told as a picture
  book, each page a painted picture that appears as a pencil drawing and then floods with colour. The
  hero looks the same on every page. It needs an OpenAI key and makes up to 12 pages per video, plus
  one reference picture of the hero.
  [Visual Styles and Mascots](https://docs.tubematic.ai/user-guide/visual-styles-and-mascots#the-styles)
  has the details.
- A new visual style, Archive and Engraving (experimental): history told as a documentary page on
  parchment, with engraved plates, a title with one red word, red strike-throughs, stamps, routes on
  old charts and a timeline. People appear as name cards with their dates, never as faces, and every
  generated picture is marked "Illustration". It needs an OpenAI key and makes up to 10 pictures per
  video.
  [Visual Styles and Mascots](https://docs.tubematic.ai/user-guide/visual-styles-and-mascots#the-styles)
  has the details.
- Insert scenes: a video can carry a few short scenes, a few seconds each, in another look inside its
  style, where the narration reaches something that look shows best: a **System Flow** diagram for a
  request crossing a network, a **Terminal Doc** string for a password being hashed or a command
  being typed. The video's style keeps the opening, the answer and the ending, the captions stay on
  screen through an insert, and an insert follows the video's canvas, so on a white video it is drawn
  dark on paper, and it never opens on an empty board: its first element is already drawn as it
  comes in. The agent decides after it picks the style, and many videos get none.
  [Insert scenes](https://docs.tubematic.ai/user-guide/visual-styles-and-mascots#insert-scenes) has
  the details.
- Three new experimental styles, each with its own preview, that Auto can pick:
  **Flat Vector Science** (flat glowing creatures, cells and planets in the dark, showing how big,
  deep or far), **Isometric Infographic** (one thing's journey across a small isometric world, with
  routes, pins and a running count) and **Night Signal** (a calm warning in glowing pictograms on
  black, the danger in red). None of them needs a key or a GPU, and none takes a mascot.
  [The styles](https://docs.tubematic.ai/user-guide/visual-styles-and-mascots#the-styles) has the
  details.
- An **Inserts** setting (Auto or None) sits beside the style wherever you choose one: a topic waiting
  for approval, New Video, and a domain's defaults, which every new video in the domain starts with.
  The video's window shows the agent's decision and its reason in an **Inserts** row, and the Script
  tab marks the parts of the script an insert shows.
- Two more insert styles. **Code Scenes** puts a few lines of real code on an editor card: the lines
  being read light up, a bug gets a red squiggle and a message, the code changes into its fix, and
  a small pane shows what it prints. **Format Packs** shows a made-up message thread with a scam's
  tells circled, a short numbered list, a quiz with a locked answer, or a news strap with a changing
  number. Format Packs draws no real app or brand: a plain phone frame, phone numbers from the ranges
  set aside for fiction, and an EXAMPLE tag on every made-up thread or headline.
  [Insert scenes](https://docs.tubematic.ai/user-guide/visual-styles-and-mascots#insert-scenes) has
  the details.
- A new experimental style, **Puppet History**: "you are now a..." history told by round-headed
  cut-out puppets in costumes of the era, on flat illustrated sets, typed document cards where a
  stamp lands and a number is struck out, and flat maps of today's countries where regions fill in and
  arrows grow, with hard cuts between scenes. It suits history told to the viewer as "you" (a Roman
  legionary, a medieval peasant), why an event happened told with light humour, and an army's march
  or a trade route, and Auto can pick it. A real person appears only as the same puppet in a generic
  costume with a name plate, never a living person or a tragedy played for laughs. It needs no API
  key and no GPU, generates no images, and takes no mascot, because its whole cast is drawn
  characters and a mascot would be confused with them.
  [The styles](https://docs.tubematic.ai/user-guide/visual-styles-and-mascots#the-styles) has the
  details.
- A new experimental style, **Mid-century How-To**: a 1950s classroom-film cartoon in which a gloved
  presenter walks the viewer through a task in numbered steps, each on its own flat colour, pressing
  buttons on phones, keypads and other flat objects, with checks, circled numbers and a closing card
  that lists the steps. It suits a task the viewer can copy, such as turning on two-factor sign-in or
  backing up a phone, and Auto can pick it. It needs no API key and no GPU, generates no images, and
  takes no mascot, because its presenter has the stage.
  [The styles](https://docs.tubematic.ai/user-guide/visual-styles-and-mascots#the-styles) has the
  details.
- A new experimental style, **Process Cast**: little drawn characters with faces act out an invisible
  process at stations along one ground line. They carry and hand over task cards, split into copies
  and merge back, join their cubes into a bigger body and react, while the camera glides from
  station to station. It suits a process whose actors are things, such as bits adding up to a byte,
  cells and organs, the layers of a system or the stages of a build, and Auto can pick it. It needs
  no API key and no GPU, generates no images, and takes no mascot, because its whole cast is drawn
  characters and a mascot would be confused with them.
  [The styles](https://docs.tubematic.ai/user-guide/visual-styles-and-mascots#the-styles) has the
  details.
- A new experimental style, **Comic Panels**: the topic is told as a comic. A page of cream newsprint
  holds three or four panels that ink in one by one, with a hero, a villain and invented people, speech,
  thought and shout balloons, sound effects such as POW and CLANG, and speed lines, while the camera
  moves from panel to panel, punches in on a hit and pulls back to show the whole page at the end. It
  suits a fight told round by round, such as a password against a guessing attack or an antibiotic
  against a superbug, an arms race, or a short punchy story of an invented hero and villain, and Auto
  can pick it. It needs no API key and no GPU, generates no images, and takes no mascot, because its
  whole cast is drawn characters and a mascot would be confused with them.
  [The styles](https://docs.tubematic.ai/user-guide/visual-styles-and-mascots#the-styles) has the
  details.
- The agent can now run a short program, in Python, JavaScript or TypeScript, to get a real number,
  measure or crop a picture it made, or check what a snippet prints. The program runs in a new
  container, `tubematic-sandbox`, that has no network access, none of your API keys, no database and
  none of your other videos: it sees only the files of the one video it was given. The agent still
  has no shell and cannot write files. A program is stopped when it runs too long, uses too much
  memory or writes too much, and with the sandbox stopped the agent carries on without it.
  [Infrastructure](https://docs.tubematic.ai/developer/infrastructure#tubematic-sandbox) describes what
  the container can and cannot do.
- A Code Scenes insert's output pane is now checked by running its Python, JavaScript or TypeScript
  code. A pane that does not match what the code prints is sent back to the agent with the output
  the code gave, so the video does not show a made-up result. Code in other languages is still checked by
  the AI review only.
- The script checks on the Script tab now warn about three more habits that make a script sound
  machine-written: a staged contrast ("it's not X, it's Y"), a stock phrase such as "at its core" or
  "let that sink in", and a row of very short sentences ("No map. No plan. No way back."). The
  "here's the thing" check also catches "let's dive in" and "without further ado". Like the other
  script checks they are advice, and you can approve a script that has them.
  [Read and approve scripts](https://docs.tubematic.ai/user-guide/using-tubematic#3-read-and-approve-scripts)
  has the details.
- A curriculum domain can now be deleted. Paused domains are listed under a closed **Paused** group on
  the **Topics** page, each with a **Delete** button. Deleting asks you first, then removes the domain
  and every topic and video filed under it, with their rendered files, comments and publishing
  records. Your spending history stays. It is refused while a video in the domain is still being
  worked on. [Deleting a domain](https://docs.tubematic.ai/user-guide/using-tubematic#deleting-a-domain)
  has the details.

### Changed

- A new install's default voice is Bill on Eleven v4, with Adam second. The old default, Teja, is no
  longer in the ElevenLabs voice library.
- System Flow and Terminal Doc are insert styles now, used only inside another style's video. A whole
  video in one of them was plain, and Auto picked them for more than half of its picks. Neither can be
  chosen for a video or as a domain's default. Topics about how a system works now
  usually go to Stick Explainer, with the request's path as a System Flow insert.
- Motion Graphics is now called **Photo Explainer** and is for real, specific things the viewer came to
  see as full-frame pictures: products, buildings, artworks, machines, named people and places, and
  real events. A diagram in it is shown as a System Flow insert. Auto
  picks it less often, and when another style fits a topic just as well, Auto picks the other style.
  Videos that already have the style keep it under its new name.
- A voice's speed in **Settings → Voice** now works on `eleven_v3` and `eleven_v4` voices, which
  includes both voices a new install starts with. Before, the speed was greyed out at 1.00x on those
  models, because ElevenLabs ignores its own speed setting there. Tubematic now records them at
  their normal pace and speeds the recording up or slows it down, keeping the pitch. A voice
  without a speed sounds as it did before.
  [Voice](https://docs.tubematic.ai/user-guide/settings#voice) has the details.
- Scripts, and the publish title and description, are now written against a list of habits that make
  narration sound machine-written: staged contrasts, drumrolls of fragments, sayings that sound
  deep, triads written by habit, inflated claims and stock words. Before, only greetings, recaps,
  closing asks and em dashes were avoided. A contrast that corrects something the viewer believes
  stays, because that is the point of some formulas.

### Fixed

- In an Isometric Infographic video, the labels of two buildings that stand close together could be
  drawn on top of each other. The labels now sit on opposite sides or one above the other, and stay in
  place while the camera moves.
- Auto picked a text or diagram style, such as Terminal Doc or Whiteboard, for a real failure with
  a technical cause, such as a rocket destroyed by a software bug or a trading firm ruined by one
  server. The video showed numbers and boxes and never the rocket or the firm. Auto now picks a
  style that can show the real thing, usually Photo Explainer, and rules out any style that cannot
  show what the topic needs. A video whose style was already picked keeps it.
  [How Auto picks a style](https://docs.tubematic.ai/user-guide/visual-styles-and-mascots#what-auto-does)
  has the details.
- A script with a `[long pause]` (about three seconds of silence) made it impossible to finish a
  Paper Diorama video. The agent kept trying for about 40 minutes and stopped, and the only way out
  was to remove the pause and pay for the voice again. A silent pause is not counted as nothing
  happening, so the stage may hold through it. The same applies to Archive and Engraving,
  Editorial Collage and Storybook Reveal.
- Storybook Reveal pages showed an empty paper card, with only the title, for several seconds before
  the pencil drawing began. A page's pencil drawing now starts within a second of the page (a silent
  pause does not count against that second), and the example in the style's skill shows it.
- In a Code Scenes insert, the step label at the top right (such as "1/3 · the default") could be
  cut off under the watermark, and the same could happen to the EXAMPLE tag and the first line of
  a Format Packs insert. Their top rows now end to the left of the watermark.

## v2.2.0

2.2.0 adds seven visual styles: System Flow, which turns a video into a diagram that builds itself
while the narrator explains a system; Bean Explainer, a cartoon character that reacts to the
narration among everyday props; Whiteboard, which works an idea out on one big board, written
and drawn as the narrator speaks; Storybook Atlas, a picture book that tells the story of an
invention or an idea in chapters; Terminal Doc, a dark typographic documentary for codes, passwords
and computing; Under the Hood, close-up photographs of one object with labels pinned to its
parts; and Case File Story, a suspense story in painted pictures that puts the viewer inside a
scheme or a money dilemma. Auto now picks a video's style before its script is written. Scripts
are built on a formula picked for each topic before the script is written, and end on their
payoff. Research proposes a topic only when it has an angle: one sentence saying what the video
will open on.

### Upgrade notes

[Upgrading](https://docs.tubematic.ai/user-guide/upgrading) has the procedure. The points below
apply to this version.

After you upgrade:

1. Close and reopen any agent session you had open (Claude Code, Codex or OpenCode). The upgrade
   installs new skills for System Flow, Bean Explainer, Whiteboard, Storybook Atlas, Terminal Doc,
   Under the Hood, Case File Story, Auto's style choice and the choice of a script formula, and a
   session started before it does not have them. The script-writing skill is new too, and the
   topic-research skill now finds an angle for every topic it proposes.
2. Read your text in **Settings → Preferences**. A script now ends on its payoff unless that text
   asks for a closing line. A sentence there that asks for one, such as a line asking viewers to
   follow, still applies to every script, and the **Script** tab can list it under **Script
   warnings**. Remove the sentence to stop it. If you want a closing line and have no such
   sentence, add one: a script profile's sign-off does not put one there. See
   [Preferences](https://docs.tubematic.ai/user-guide/settings#preferences).
3. Reload any dashboard tab that was open during the upgrade. A **Topics** page loaded before it
   sets a domain's agent, model and effort back to **Automatic** when it saves another change to
   that domain.
4. If `upgrade.py` reported that an agent was not redeployed, run
   `python3 onboard.py --install-agent <agent>` for that agent. Until its skills are current, the
   curriculum and trending topics it proposes are refused for having no angle.

Topics that were proposed before you upgraded have no angle. You can approve them as before, and
the agent adds an angle when it picks the video up. To set one yourself, open the topic while it
waits at Topic Proposed and press **Add angle** on its **Topic** tab.

A video on Auto whose script was already written when you upgraded keeps working the way Auto did
before: it finishes as mixed scenes, on a dark or white canvas the agent chooses. A video on Auto
that is approved but not yet scripted gets a style picked before its script, like every video
approved after the upgrade.

A video whose script was already written when you upgraded has no formula, and its window shows no
**Formula** row. A video that is approved but not yet scripted gets a formula picked before its
script.

Learning from your watch figures is on after the upgrade. Your published videos from before it
have no formula on record, so they count only as each domain's baseline, and Auto picks as it
did until a domain has 20 videos of one formula with figures on one account. To pick from the
topic alone, switch off **Learn from watch figures** in **Settings → Preferences**.

If you upgrade from 2.1.0 or 2.1.1, `upgrade.py` can stop and list generated scenes it cannot read.
Those versions saved every new scene so that only the root user could read it. Make them readable,
then run `upgrade.py` again:

```bash
sudo find ~/.tubematic-data/scenes/generated -type f -perm 600 -exec chmod 664 {} +
```

If you go back to 2.1.x later:

- A video set to System Flow, Bean Explainer, Whiteboard, Storybook Atlas, Terminal Doc, Under the
  Hood or Case File Story cannot render on 2.1.x. Finish it, or switch it to another style while it waits at its topic,
  before you go back.
- A domain whose default style is System Flow, Bean Explainer, Whiteboard, Storybook Atlas, Terminal
  Doc, Under the Hood or Case File Story starts its new videos on Auto under 2.1.x.
- If any voice in **Settings → Voice** has a speed other than 1.00x, 2.1.x reads the whole voice
  list as empty and stops voicing. Set every speed back to 1.00x before you go back. A script that
  gives lines to a second voice is voiced entirely in the video's voice on 2.1.x, or refused before
  voicing when a line's pause or pronunciation markup does not suit that voice.

### Added

- The System Flow visual style. Each subject of the video is a diagram: components appear as line
  icons in boxes, dotted connectors draw between them, and points of light travel the connectors as
  the narration describes each step, with values such as an address or a status code shown beside
  them. It suits networking, protocols, system design, data pipelines and security flows. It needs no
  image generation and no GPU. Choose it for a topic, on the **New Video** page, or as a domain's
  default, or leave the topic on Auto. See
  [Visual Styles and Mascots](https://docs.tubematic.ai/user-guide/visual-styles-and-mascots#the-styles).
- The Bean Explainer visual style (experimental). A bald, big-headed cartoon character with a thick
  outline stands on one bright colour field and reacts to the narration pose by pose, while props
  from a library of everyday objects (a phone, a browser bar, coins, a clock, a pill, a lock and about
  35 more, and any the agent draws for the video in the same style), short handwritten labels,
  reaction marks and red crosses build up beside it. In a
  list video each item gets a header and a coloured badge, and a strip of badges slides between
  items. It suits habits, health, money, behaviour and "every X explained" lists, and needs no image
  generation and no GPU. Choose it for a topic, on the **New Video** page, or as a domain's default;
  Auto can pick it for a topic that fits. See
  [Visual Styles and Mascots](https://docs.tubematic.ai/user-guide/visual-styles-and-mascots#the-styles).
- The Whiteboard visual style. The video is one big white board: the camera rests on one part of it
  at a time, a floating marker writes and draws each step a moment after the narrator says it, in
  three inks, and the camera glides on to the next part as the narration moves on. The video ends by
  pulling back to the whole board with each part numbered. The drawings come from a library of
  simple doodles, and the agent draws its own in the same style when the library has none for an
  object the video needs. It suits step-by-step reasoning,
  formulas and money arithmetic built up line by line, and a chain of causes that ends in one
  picture. It needs no image generation and no GPU. Choose it for a topic, on the **New Video**
  page, or as a domain's default; Auto can pick it for a topic that fits. See
  [Visual Styles and Mascots](https://docs.tubematic.ai/user-guide/visual-styles-and-mascots#the-styles).
- The Storybook Atlas visual style (experimental). The video is a vintage picture book on hatched
  paper, told by a calm storyteller in three to five chapters. Each chapter opens with a plaque (a
  numeral, a title, a place or a date, a wax seal) over a hand-drawn room or landscape. A small mouse
  in a waistcoat walks beside the story without speaking, and the people of the story walk in as flat
  picture-book figures named by printed tags, never drawn as a likeness. Objects from a library of
  about 40 (a relay computer, a telegraph, a printing press, a lighthouse, and any the agent draws for
  the video in the same style) arrive on the narrator's words. Star lettering, a brass gauge or a
  swirl of ink dots that becomes a picture mark the high points, and chapters change by a push
  through a door or porthole or a hatched wipe. It suits the history of an invention, a discovery or
  an idea, and needs no image generation and no GPU. Choose it for a topic, on the **New Video**
  page, or as a domain's default; Auto can pick it for a topic that fits. See
  [Visual Styles and Mascots](https://docs.tubematic.ai/user-guide/visual-styles-and-mascots#the-styles).
- The Terminal Doc visual style. The text is the picture: sparse monospace capitals on a dark,
  mostly empty screen, where a password flies into a box marked HASH and comes out as a digest,
  letters lift and rearrange into a new word, numbers resolve out of flickering noise, guesses race
  until one matches, and thin brackets tie a claim to its quoted source. One word or number glows at
  a time. The captions are typed into a terminal log strip. For retro computing topics the agent can
  use an amber CRT look instead. When no built-in animation can show a step (a letter shift, two
  strings combined), the agent writes one for the video and checks it before the render. It suits
  ciphers and codes, passwords and hashes, encodings and famous unsolved codes, needs no image
  generation and no GPU, and Auto can pick it. See
  [Visual Styles and Mascots](https://docs.tubematic.ai/user-guide/visual-styles-and-mascots#the-styles).
- The Under the Hood visual style (experimental). A dark video that opens up one physical object:
  close-up photographs of its parts push in slowly while short capital labels point at each part,
  gold arcs show fields and flows, a fast zoom dives into a part and cuts to a closer
  photograph, numbers tick and charts draw, and a cartoon presenter in the bottom corner reacts to
  the narration. It suits how a device or a part works inside (a touchscreen, a battery, a lock, an
  SSD) and the numbers behind one object, such as a part's price. It needs an OpenAI key and uses up
  to 12 generated photographs per video; it needs no GPU. Its videos have no mascot: the presenter
  takes the mascot's place. Choose it for a topic, on the **New Video**
  page, or as a domain's default; Auto can pick it for a topic that fits. See
  [Visual Styles and Mascots](https://docs.tubematic.ai/user-guide/visual-styles-and-mascots#the-styles).
- The Case File Story visual style (experimental). A suspense story told to the viewer: "you" are
  inside a fraud, a scam, a heist or a money dilemma. Painted pictures fill the frame and push in
  slowly, cutting closer on a word that lands. The person in them is one blank-faced character who
  stands in for the viewer and stays the same in every picture. A row of meters near the top (cash,
  money banked, suspicion) changes as the plot moves. Cards between the pictures make the numbers
  physical: a grid of icons that fills as a counter climbs, bars appearing one by one under a
  dashed limit, and the name of what happened with its definition and a stamp. The video ends on a
  choice, with two buttons for the options the narrator asks about. The people in the story are
  invented, the laws, limits and terms are real, a scheme is explained the way a news report would and
  always ends found out or named as a crime, and there is no violence. It needs an OpenAI key and
  uses up to 16 generated pictures per video, plus one reference picture of the character; it needs
  no GPU. Its videos have no mascot. Choose it for a topic, on the **New Video** page, or as a
  domain's default; Auto can pick it for a topic that fits. See
  [Visual Styles and Mascots](https://docs.tubematic.ai/user-guide/visual-styles-and-mascots#the-styles).
- Captions can show the key word of a line in white on a red box. Bean Explainer videos use it.
- Captions can be a small printed label: an ivory plate hugging one short phrase, with a diamond each
  side. Storybook Atlas videos use it.
- Captions can build word by word, with the word being spoken in bold, the earlier words in grey and
  the key word in a blue selection box. Under the Hood videos use it.
- Captions can show a whole phrase at once, with the words still to come in grey and each word
  turning white as it is spoken. Case File Story videos use it.
- A **Why this style** row in a video's window, when Auto picked the style: the agent's reason and
  the style that came second. At Script Ready, **Switch to …** takes that second style instead; the
  agent writes a new script for it, which is voiced when you approve it. See
  [What Auto does](https://docs.tubematic.ai/user-guide/visual-styles-and-mascots#what-auto-does).
- Script formulas. Before it writes a script, the agent picks one of ten structures from the kind
  of topic it is: an outage is told as an incident, a process is followed step by step, a wrong
  belief is stated and then broken. It avoids the formula of the domain's previous two videos when
  another one fits, so a domain's videos do not all share one structure. The video's window shows
  the formula, and a **Why this formula** row gives the agent's reason and the runner-up. See
  [Script formulas](https://docs.tubematic.ai/user-guide/using-tubematic#script-formulas).
- You can choose the formula yourself: for one video with the **Formula** picker in its window at
  Topic Proposed or on the **New Video** page, and for every new video of a domain with the
  **Formula** picker under **Edit defaults** on its row on the **Topics** page. Left on **Auto**,
  the agent picks.
- **Switch to …** at Script Ready takes the runner-up formula, and the agent writes a new script
  in it. On a video whose formula you chose, the runner-up is the one Auto would have picked, or
  Auto's second choice when it agreed with you.
- Eight experimental formulas, among them a list that opens on what is at stake, a news take and a
  rise-and-fall story told from its end. Auto picks them only while **Experimental formulas** is on
  in **Settings → Preferences**, and you can choose one yourself at any time. See
  [The formulas](https://docs.tubematic.ai/user-guide/using-tubematic#the-formulas).
- Auto learns from your own viewers. Once a domain has enough published videos with analytics, Auto
  favours the formulas that hold viewers there, judged by the share of each video watched, among
  the formulas that fit the topic. Every fourth pick tries a formula the domain has too few videos
  of. The agent also keeps the opening type that holds the domain's viewers better when two of its
  drafts are equally strong. **Why this formula** says when a pick leaned on these figures, and
  **Learn from watch figures** in **Settings → Preferences** switches it off. See
  [Learning from your own viewers](https://docs.tubematic.ai/user-guide/using-tubematic#learning-from-your-own-viewers).
- The agent drafts three different openings for a script and uses one. The **Script** tab lists
  all three, and **Use this opening** at Script Ready has the script rewritten from another one.
- **Script warnings** on the **Script** tab: automatic checks on a script's words, such as an
  ending that asks for a follow, a recap at the end, a first sentence that repeats the title, an
  opening like the domain's recent ones, or a length outside the formula's range. They are advice
  and do not stop you approving. See
  [Read and approve scripts](https://docs.tubematic.ai/user-guide/using-tubematic#3-read-and-approve-scripts).
- Topic angles. Every topic that research proposes carries an angle: one sentence saying what the
  video's opening will use (a contradiction, a failure, a wrong belief, an incident), with its kind
  and a score from 0 to 10. The angle shows under the topic's title in **Quick Actions** and on the
  **Topic** tab of the video window, where you can edit it until you approve the topic. The script
  writer starts from the formula that suits the angle's kind and builds its openings on the angle.
  See [The angle](https://docs.tubematic.ai/user-guide/using-tubematic#the-angle).
- An optional **Angle** field on the **New Video** page. Leave it empty and the agent finds an angle
  in your topic before it writes the script. A topic of your own is not refused for having none.
- **Rendered by** and **Render time** rows in a video's window: which renderer made the video, on
  its GPU or its CPU, and how long the render took. They describe the last successful render. Videos
  rendered before this version show neither. See
  [Remote Renderers](https://docs.tubematic.ai/user-guide/remote-renderers).
- Watch figures in **Analytics**. The **Videos** tab shows, for each post, the average length of a
  view (**Watched**), that length as a share of the video (**% watched**) and the share of views in
  which the viewer kept watching (**Stayed**), and can sort by each. A video's window shows the
  same figures per post, with reach and saves. The figures come from readings Tubematic already
  stored, so posts published before the upgrade show them too. Each platform reports its own set:
  TikTok reports none, and a figure a platform did not report shows as a dash. Instagram's
  **% watched** needs the video's length, which Tubematic stores from this version on, so it shows
  for videos whose files still exist when you upgrade and for every video published afterwards.
  See [Watch figures](https://docs.tubematic.ai/user-guide/publishing#watch-figures).
- A **Watch time** tab in **Analytics**. It groups one account's posts by visual style, script
  profile, domain, script length, script formula or opening, and shows the three watch figures for
  each group, with the number of videos behind them. A group with fewer than 20 videos is marked as
  too small to read. A video whose script was written before the upgrade has no formula or opening
  on record and is grouped under **Not recorded**. See
  [Comparing groups of videos](https://docs.tubematic.ai/user-guide/publishing#comparing-groups-of-videos).
- A domain can have its own agent, model and effort. Every new video in the domain then starts on
  that agent, whichever research mode found the topic, and the shares on **Settings → Agents** apply
  to the domains left on **Automatic**. You can still change the agent on each video at a
  checkpoint. Set it under **Edit defaults** on the domain's row on the **Topics** page, or in
  **Add Domain**. On the **New Video** page, **Automatic** uses the Manual Videos domain's agent
  when it has one. See
  [Choose which agent makes a video](https://docs.tubematic.ai/user-guide/agents#choose-which-agent-makes-a-video).
- A speed for each voice, from 0.70x to 1.20x, in **Settings → Voice**, heard in the voice's
  preview. It works on `eleven_multilingual_v2`, `eleven_flash_v2_5`, `eleven_turbo_v2_5`,
  `eleven_flash_v2` and `eleven_turbo_v2`. `eleven_v3` and `eleven_v4` ignore speed, so it stays at
  1.00x on those voices, including the two a new install starts with. Every voice starts at 1.00x,
  so nothing sounds different until you change it. See
  [Voice](https://docs.tubematic.ai/user-guide/settings#voice).
- A second voice in one video. The agent can give some lines of a script to another voice from your
  list, for example a viewer's objection spoken aloud, and at Script Ready you can pick the voice of
  each line on the **Script** tab. It needs at least two voices in **Settings → Voice**, and costs no
  extra credits. See
  [Read and approve scripts](https://docs.tubematic.ai/user-guide/using-tubematic#3-read-and-approve-scripts).

### Changed

- Auto picks the style when the agent picks up an approved topic, before it writes the script, and
  can pick any style this install can make: Motion Graphics, Stick Explainer, Illustrated, System
  Flow, Bean Explainer, Whiteboard, Terminal Doc, Storybook Atlas, Under the Hood, Case File Story,
  Cartoon 3D and every style added later. The script is then written for that style. Before, Auto
  decided after the voice was made, could only choose between a dark canvas, a white canvas and
  Cartoon 3D, and never chose a named style. Auto keeps that mixed approach when a topic needs both
  full-frame pictures of real things and figures acting out its steps, which no single style has,
  or when no style clearly fits. A video's card and window show the picked style after the word Auto.
- A topic sent back for revision returns to Auto if Auto had picked its style, so the agent picks
  again for the revised topic.
- Scripts follow the formula picked for the topic. Before, every script had the same five parts
  (hook, context, core content, takeaway, call to action) and aimed at about 235 words. A script
  now ends on its payoff with no recap and no closing line, and its length follows its formula,
  from under a minute to the three-minute limit. Scripts already written are not changed.
- A script profile sets how a script sounds, and the formula sets its structure. Before, a
  profile could also set the order of a script's parts and its sign-off. The agent now uses a
  profile's signature phrases in some scripts and no single one in every script.
- The agent builds a video's first frame around the subject of its first sentence, already moving,
  and avoids title cards and empty first frames. It changes the picture where the script turns or
  asks its question again, and gives the answer the video's strongest picture. Each style does this its own way, and Case File
  Story still ends on its choice and Whiteboard on its recap. Whiteboard and System Flow videos now
  show their first drawing or component on the very first frame. Before a render, the agent is
  warned about a first frame or a turn its pictures miss.
- **Script warnings** also flag a publish title that copies a short first sentence, as well as a
  first sentence that repeats the title, and a segment labelled with a beat its formula does not
  have.
- A domain's row on the **Topics** page is one line: its name, the defaults it has set, its topic
  and video counts, its status and the pause button. **Edit defaults** opens the visual style,
  mascot, voice, script profile and topic cap under the row. Before, those pickers sat on the row
  itself.
- Every setting on the dashboard saves as you change it. Before, most **Settings** tabs kept your
  changes until you pressed a **SAVE** button at the bottom of the tab, and leaving the page threw
  them away without asking, while other pages saved at once. Now a switch or a list saves on
  click and a number or text field when you press Enter or click elsewhere, with **Saving…** and
  **✓ Saved** beside it, or the reason a value was not saved. A line at the top of **Settings**
  says whether every change is saved. Turning **Publishing** on now asks you to confirm.
  Removing a voice, a mining source or a price you entered offers **Undo** for a few seconds. On
  the **Topics** page a change that is refused shows on the domain's row instead of in a browser
  alert, and the **Socials** page shows beside each account that its tick was saved.
- Research files a topic only when it has an angle and scores 5 or more twice: for how well the
  pipeline can show it, and for how strong its angle is. Before, only the first score counted. A
  research run can therefore file fewer topics than its limit. The agent ends each run with a
  summary that names every subject it left out and why, which the **Logs** page shows.
- Mining asks for an angle with each idea and files the ideas that are strongest on both scores
  first. Before, it ranked ideas by the topic score alone.
- `/tubematic-submit-new-job` finds the angle of the topic you give it and files it with the video.
- The Discord message for new topics shows each topic's angle and angle score.
- The agent writes for a synthetic voice: sentences of 6 to 14 words, numbers and symbols written the
  way they are said ("two hundred milliseconds", "control z"), and a pause every three or four
  sentences, before the payoff and never in the middle of an explanation.

### Fixed

- A video that Auto had made Cartoon 3D, sent back to its topic and then given another style, still
  rendered as Cartoon 3D, or failed when no GPU was working.
- Scenes the agent wrote were saved so that only the root user could read them, and `upgrade.py`
  then refused to upgrade. Its message now says why and prints the command that fixes them.
- Cartoon 3D videos stopped before their render: every preview frame failed with
  `EROFS: read-only file system`, the agent could not pass the beat gate, and the video was
  flagged stuck. If you edited `docker-compose.yml` by hand to work around it, you do not need the
  edit any more. A release-tarball upgrade replaces the file. On a source install, run
  `git checkout -- docker-compose.yml` before you check out the new version, or Git refuses the
  checkout.

---

## v2.1.1

2.1.1 fixes a fault that could use up a machine's memory and freeze it while agents prepared
videos.

### Upgrade notes

After you upgrade:

1. Upgrade each remote renderer, as after every upgrade of main. Until you do, it shows
   **needs upgrade** and gets no work. On each renderer machine, run:

   ```bash
   python3 tubematic_remote_renderer.py upgrade
   ```

   [Remote Renderers](https://docs.tubematic.ai/user-guide/remote-renderers#upgrading) has the
   details.

### Fixed

- The machine running Tubematic could run out of memory and stop responding, so that only a hard
  reboot brought it back. It happened while agents prepared several videos at once, and more often
  the more videos the install had made. Checking a video's scenes before a render now takes a few
  seconds and a few hundred megabytes, the check runs for one video at a time, and a check that runs
  out of time now stops everything it started.
- A render that timed out inside the browser, which happens on a machine short of memory, sent the
  video back to the agent to change scenes that were fine. The first such timeout now re-queues the
  render as it is, without counting it against **Max render retries**. A second one is handled like
  any other failed render.
- The built-in renderer held several hundred megabytes of memory while idle, on installs that never
  make a Cartoon 3D video. It now starts its preview-stills helper only when Cartoon 3D asks for a
  still, and lets the memory go after ten minutes without one.

---

## v2.1.0

2.1.0 adds rendering on an NVIDIA GPU, renderers on other machines, the Cartoon 3D visual style and
mascots. It also tells you when a post reached only some of your accounts. GPU rendering, remote
renderers, Cartoon 3D, mascots and the new alerts are off until you turn them on.

### Upgrade notes

[Upgrading](https://docs.tubematic.ai/user-guide/upgrading) has the procedure. The points below
apply to this version.

Before you upgrade:

1. Plan to run the upgrade without `--no-stop`. `python3 upgrade.py --no-stop` is refused for this
   upgrade, because the 2.0.x renderer would keep publishing beside the new worker container.
   Later upgrades accept the flag again.

   ```bash
   python3 upgrade.py
   ```

After you upgrade:

1. Restart every agent session you have open (Claude Code, Codex or OpenCode). The upgrade installs
   two new skills and registers the tool server again, with new tools. A session that was open
   keeps the old ones until you restart it.
2. If your renders take longer than 40 minutes, raise **Render timeout** on
   **Settings → Rendering** (`render_timeout_secs`). A new install starts at 180 minutes. An
   upgraded install keeps the value it has stored, which is 40 minutes unless you changed it.
3. To render on a GPU, install the NVIDIA driver and the NVIDIA Container Toolkit, then pick the
   GPU. See [GPU Rendering](https://docs.tubematic.ai/user-guide/gpu-rendering).

   ```bash
   python3 onboard.py --step gpu
   ```
4. To let other machines render, turn remote renderers on, then add each machine. See
   [Remote Renderers](https://docs.tubematic.ai/user-guide/remote-renderers).

   ```bash
   python3 onboard.py --step renderers
   ```
5. To receive the two new Discord alerts, switch on **A publish partly fails** and
   **A video fails** on **Settings → Notifications**. Both are off after the upgrade.

What the upgrade changes on your machine:

- It adds a fifth container, `tubematic-worker`, which starts with the others. Publishing, Auto
  Pilot, notifications and AI review log there: `python3 scripts/service.py logs tubematic-worker`.
  Rendering stays in the log of `tubematic-renderer`.
- It creates three files in `~/.tubematic-data/secrets/`: `builtin_renderer_token`,
  `render_tls_key` and `render_tls_cert`. Do not delete the key and the certificate. Every remote
  renderer trusts that certificate, and a new one cuts them all off.
  `python3 onboard.py --rotate-tokens` now replaces four tokens and leaves those two files alone.
- Once it has succeeded, it removes the 2.0.x Docker images and any older Tubematic images, and
  reports the space freed. If another container on the machine runs from an old Tubematic image,
  Docker keeps that image and the upgrade warns.
- A video that reached only some of its accounts before the upgrade stays Published. To find one,
  open a Published video's **Publishing Results** tab and look for a failed account.
- If you upgrade with `--force` while a video is rendering, the video goes back in the queue. That
  counts as one of its render retries.

To go back to 2.0.x, follow the
[rollback policy](https://docs.tubematic.ai/user-guide/upgrading#rollback-policy). Three steps are
specific to this version:

1. On each remote renderer machine, run `python3 tubematic_remote_renderer.py remove`. 2.0.x has no
   port for a remote renderer to connect to.
2. After you stop Tubematic, run `docker rm -f tubematic-worker`. 2.0.x does not know that
   container and would leave it running.
3. Restore the database backup that the upgrade took. 2.0.x refuses a newer database. Mascots you
   made since the upgrade are lost with the restore.

The new files in `~/.tubematic-data/secrets/` and a GPU choice can stay. 2.0.x ignores both and
renders on the CPU. When 2.0.x starts, a release install downloads its images again and a source
install rebuilds them.

### Added

#### GPU rendering

- Videos can render on an NVIDIA GPU. With the NVIDIA driver and the NVIDIA Container Toolkit
  installed, the new `gpu` onboarding step lists the machine's NVIDIA GPUs and gives the one you
  pick to the renderer. On a GeForce GTX 1650, an ordinary scene rendered about three times faster
  than on the CPU and a 3D scene about six times faster, with the same picture. Rendering on the
  CPU stays the default. Intel and AMD GPUs are not supported. See
  [GPU Rendering](https://docs.tubematic.ai/user-guide/gpu-rendering).
- The renderer tests the GPU before it uses it. When it starts, and when you press **Test GPU** on
  **Settings → Rendering**, it renders a test frame and reads which graphics device Chromium got. A
  video renders on the GPU only when that device is the GPU you chose. **Settings → Rendering**
  shows the GPU, whether the test passed, and the reason when it did not.
- A GPU that stops working slows ordinary videos down and does not fail them: they render on the
  CPU. Cartoon 3D and mascot videos render on a GPU only. Such a video fails, with a comment that
  says why, when no renderer has a working GPU, when the renderer with the working GPU stays
  unavailable for 30 minutes, or when the GPU stops working during the render. Create the video
  again once the GPU works.
- With a GPU chosen, start the containers with `python3 scripts/service.py start`. A bare
  `docker compose up` does not read the GPU choice and recreates the renderer without the GPU.
  Rendering then continues on the CPU, and `python3 scripts/service.py status` warns about it.
- `python3 upgrade.py` refuses to start while the chosen GPU or the NVIDIA Container Toolkit is
  missing. Run `python3 onboard.py --step gpu` to pick again or to go back to the CPU. Your choice
  is stored in `~/.tubematic-data/compose.gpu.json`, so upgrades keep it.

#### Cartoon 3D (experimental)

- Cartoon 3D is a new visual style: inked cartoon characters in a painted 3D world, with a camera
  that moves through it and a soundtrack of music and sound effects under the voice. The agent
  builds the set for the story and checks each shot against the narration before the video renders.
  Choose it when you approve a topic, or leave the style on **Auto** and let the agent choose it
  for a story that a place carries. See
  [Visual Styles and Mascots](https://docs.tubematic.ai/user-guide/visual-styles-and-mascots).
- Cartoon 3D needs a renderer with a working GPU. Until a GPU test passes, the style is greyed out
  on the dashboard and the API refuses it.
- Credits: the Cartoon 3D kit descends from
  [mromidev/claude-animated-shorts](https://github.com/mromidev/claude-animated-shorts) (MIT
  License, Copyright (c) 2026 Mr omi). The runner, cast, lights, world, toon shader, camera
  grammar and soundtrack engine are adapted from it, and each ported file names its origin in its
  header. That project's reference frames and sheets are not included.

#### Mascots (experimental)

- A mascot is a small watercolour-style character that walks on and off the screen and reacts to
  the narration: it looks surprised, has an idea, hops, glances at something. It does not narrate
  and does not lip-sync. Mascots are off by default, work with every visual style except Cartoon
  3D, and need a renderer with a working GPU. Until a GPU test passes, the mascot pickers are
  greyed out and the API refuses a new choice.
- Tubi, the Tubematic mascot, is built in: a small retro terminal whose screen is its face. You can
  pick Tubi without setting anything up. You cannot edit Tubi, and you can ask for a variation of
  it.
- A new **Mascots** page under **Profiles** makes your own. Describe a character or press
  **Surprise me**, and an agent draws it and renders three sheets for you to review: a turnaround,
  its ten emotions and a strip of poses. Approve it, or request changes with a comment. You can
  choose the agent, model and effort that draw it. While a changed version is drawn, videos keep
  the last approved version, and a video whose scenes are written stays on the version it was
  written for.
- Three places set a video's mascot: **Default mascot (experimental)** on **Settings → Rendering**,
  a default on each domain's row on the **Topics** page, and a picker on a topic that waits for
  approval. Each overrides the one before it. A domain can opt out with *None*. The choice is fixed
  once you approve the topic.
- Credits: the mascot engine descends from
  [JohnHeibel/ClaudeAnimationBase](https://github.com/JohnHeibel/ClaudeAnimationBase) (MIT License)
  and ships [p5.js](https://p5js.org/) (LGPL-2.1) and
  [p5.brush](https://github.com/acamposuribe/p5.brush) (MIT License), with their licenses beside
  them in the source. None of ClaudeAnimationBase's characters are included.

#### Remote renderers

- Other machines can render your videos. Turn remote renderers on once on the main install (the
  machine with the dashboard and the database) with `python3 onboard.py --step renderers`. Then add
  any number of other Linux machines that run Docker. Each renders one video at a time, beside the
  built-in renderer, and Tubematic gives each video to the renderer that would finish it first. See
  [Remote Renderers](https://docs.tubematic.ai/user-guide/remote-renderers).
- A Cartoon 3D or mascot video goes only to a renderer whose GPU test passed, so a GPU in another
  machine is enough for those two features.
- A remote renderer holds no database, no video library and none of your API keys. It downloads one
  video's files, renders it, uploads the result and deletes its copy. It connects over HTTPS and
  trusts only the certificate of your main install.
- `tubematic_remote_renderer.py` sets up a renderer on another machine and later upgrades or
  removes it. Every release has it as a download of its own, listed in `CHECKSUMS.txt`, and the
  release tarball has it in `scripts/`.
- **Settings → Rendering** has a **Renderers** panel. It lists every renderer, the built-in one
  first, with its status (online, busy, offline, disabled, needs upgrade or credential expired),
  its CPUs, memory and GPUs, its GPU test result and its last error. You can disable, rename and
  remove renderers and test each one's GPU.
- **Add renderer** on that panel gives you a one-time token, valid for one hour, and the command to
  run on the new machine. The script asks for the token, so the token stays out of that machine's
  process list and shell history. `--token-stdin` reads it from a pipe for a scripted install.
- The **Pipeline** page shows a **NOTHING CAN RENDER** banner, with a link to
  **Settings → Rendering**, when videos wait to render and no renderer can take them.
- Remote renderers connect to port 4443 on the main install by default. The port opens only when
  you run the `renderers` step, and it then listens on every network interface. Docker's published
  ports are not restricted by `ufw`, so allow the port through your network firewall
  [from your renderer machines only](https://docs.tubematic.ai/user-guide/remote-renderers#allow-the-port-through-your-firewall-from-your-renderers-only).
- After each upgrade of the main install, run `python3 tubematic_remote_renderer.py upgrade` on
  each renderer machine. Until you do, that renderer shows **needs upgrade** and takes no work.
- A remote renderer's credential lasts 30 days and renews itself while the renderer is online. A
  renderer that stays offline until the credential runs out shows **credential expired**. Remove it
  and add it again with a new token.

#### Publishing

- **Mark as published…** finishes a video that went out on only some of its accounts, which now
  stops at Partially Published (see Changed). The dialog says how many accounts the video reached and has a
  **Download video** link, so that you can post the video to the failed accounts yourself before
  you confirm. See
  [When a publish partly fails](https://docs.tubematic.ai/user-guide/publishing#when-a-publish-partly-fails).
- **Settings → Notifications** has two new Discord alerts. **A publish partly fails** names each
  account that failed with its error and links the posts that went out. **A video fails** says why
  a video became Failed, and offers **Retry publishing** when the failure happened while
  publishing.

#### Disk space

- The dashboard's top bar shows how much disk space Tubematic uses. Click the figure for a
  breakdown: finished videos, job files, backups, logs and the rest of your data, then the Docker
  images in use, old images, the containers' scratch space and the install folder. Your machine
  measures the Docker and install figures about once an hour and right after an upgrade, and the
  popup says how long ago. See
  [The disk figure](https://docs.tubematic.ai/user-guide/dashboard#the-disk-figure).
- `upgrade.py` removes the previous version's Docker images once the upgrade has succeeded. An
  upgrade that needs attention keeps them, and the next successful upgrade removes them.

### Changed

- A publish that fails on some accounts stops at the new status Partially Published. In 2.0.0 such
  a video showed as Published when one account succeeded, and nothing said that other accounts
  still needed the video. A Partially Published video sits in the Published column of the Pipeline
  board with a **PARTIAL** tag, has its own state in the Library, and waits for you. Tubematic
  keeps its video file until you mark it published, and an Auto Pilot video keeps its place in the
  in-progress limit until then.
- Publishing, Auto Pilot, notifications and AI review continue while a video renders. In 2.0.0
  they shared one loop with rendering, so during a render a scheduled post went out late, Auto
  Pilot approved nothing and Discord messages were held back. They now run in a container of their
  own, `tubematic-worker`, and `tubematic-renderer` only renders. An AI review also does not hold
  up the next render.
- A renderer that stops responding has its render put back in the queue after five minutes. A
  render interrupted by a restart of the renderer goes back in the queue at once, as in 2.0.0.
- A new install's **Render timeout** is 180 minutes. In 2.0.0 it was 40. An upgraded install keeps
  its stored value (see Upgrade notes).
- The documentation is reorganised. The quickstart and the user guide are shorter and use the
  dashboard's labels. Agents, visual styles and mascots, Auto Pilot and the command-line reference
  each have a page of their own. Uninstalling one agent is under Agents, the wizard's steps and
  flags are in the Command Reference, and Auto Pilot has left the Publishing page.

### Fixed

- A render that stops making progress is stopped after 10 minutes and tried again. In 2.0.0 a hung
  render ran until the render timeout, 40 minutes by default. The wait is the new
  **Render stall timeout** on **Settings → Rendering** (`render_stall_timeout_secs`, 600 seconds
  by default), and a change to it needs no restart. A long render that is still advancing is left
  alone.
- The renderer's container grew with every video it rendered, because it kept each video's audio,
  images and scene files until the container was recreated. It now deletes them when the render
  ends.

---

## v2.0.0

Tubematic 2.0.0 is the first public release.

Tubematic is a self-hosted pipeline that turns a topic into a finished YouTube Short. It researches
topics, writes a script, voices it, generates images, animates the scenes in code, renders an mp4
and can post it. It stops for your approval three times: at the topic, at the script and at the
finished video.

An AI coding agent does the writing: Claude Code, Codex or OpenCode. Every scene is a React
component that the agent writes for that one video, rendered with
[Remotion](https://remotion.dev). A video is 1080×1920 at 30 frames a second, with a synthesised
voiceover, word-timed captions, generated images and animated diagrams.

The source, the releases and the container images are public at
[github.com/teja156/tubematic](https://github.com/teja156/tubematic), under the Apache License 2.0.
The documentation is at [docs.tubematic.ai](https://docs.tubematic.ai/).

### What it does

#### Topics

- Topics arrive in four ways. Three are research modes that the agent runs on a schedule:
  curriculum (topics from the domains you describe), trending (GitHub Trending, Hacker News,
  Lobsters and Dev.to) and mining (subjects from YouTube videos you list, which needs a Gemini
  key). The fourth is your own: the **New Video** page, or `/tubematic-submit-new-job` in an agent
  session. See
  [Where topics come from](https://docs.tubematic.ai/user-guide/using-tubematic#where-topics-come-from).
- You limit how many topics arrive: a cap on waiting proposals, a cap on research runs a day, a
  pause on each domain, and a topic cap on each domain (25 to 750, 100 by default). A domain that
  reaches its cap shows **EXPIRED** and gets no more researched topics until you raise the cap.
- Research checks a domain's whole history, deleted and rejected topics included, before it
  proposes a topic.

#### Scripts and voice

- The agent writes each script, and you read it before it is voiced. Voicing spends ElevenLabs
  credits, so the script is the approval that guards the spend.
- A script profile teaches the agent the style of YouTube videos you choose. Pick a profile on a
  topic, or make it a domain's default. Building one needs a youtube-transcript.io key. See
  [Script profiles](https://docs.tubematic.ai/user-guide/using-tubematic#script-profiles).
- The voice list holds up to 10 ElevenLabs voices, each with its own model, and you can play a
  sample of each. A new install comes with two voices: Teja on Eleven v4, the default, and Adam on
  Eleven v3. A domain can have its own default voice. See
  [Settings](https://docs.tubematic.ai/user-guide/settings#voice).
- The agent writes pronunciation and pause markup for the model of the video's voice. Eleven v3
  and Eleven v4 take IPA pronunciations and `[pause]` tags.

#### Scenes and rendering

- Four visual styles: **Auto**, **Motion Graphics**, **Stick Explainer** and **Illustrated**. You
  choose one when you approve a topic, and a domain can set the style its curriculum topics arrive
  with.
- OpenAI draws every scene image, with `gpt-image-2.5-flare` by default or
  `gpt-image-2.5-sunburst`. Scene images come in three shapes: 9:16, 1:1 and 16:9.
- Rendering runs in a container of its own. Every video has captions timed to the words, and a
  small Tubematic mark that you can turn off.
- AI review (experimental, off by default) has Gemini watch the rendered video and sends it back
  to the agent with what it found. It needs a Gemini key.

#### The dashboard

- The dashboard is where you run Tubematic: the Pipeline board with the decisions that wait for
  you, New Video, Library, Archive, Topics, Projects, Script Profiles, Socials, Analytics, Logs and
  Settings. See [The Dashboard](https://docs.tubematic.ai/user-guide/dashboard).
- At each approval you approve or request a revision with a comment, and the agent reworks the
  script or the video. You can also reject a topic.
- The dashboard records what each video cost, by service. Dollar figures are API list prices, and
  ElevenLabs is recorded in credits.
- Settings apply without a restart. They include a preferences text that the agent receives on
  every run, and Discord messages when topics are proposed, a script is ready or a video is ready.
- Retention deletes a published video's files after 7 days by default, and can delete failed and
  rejected videos' files too.
- A banner tells you when a newer stable release is out, with links to its release notes and the
  upgrade guide.

#### Publishing

- You can post an approved video to YouTube, Instagram, TikTok and Facebook through
  [postforme.dev](https://postforme.dev), now or at a time you choose. Publishing is off by
  default. See [Publishing](https://docs.tubematic.ai/user-guide/publishing).
- **Connect** buttons on the **Socials** page open each platform's consent page. Accounts
  connected this way grant the analytics permission, and the **Analytics** page then shows each
  post's views, likes, comments and shares.
- Auto Pilot runs the domains you select with nobody approving: it approves each topic, script and
  video, then posts the video to the accounts you chose. It is off by default. See
  [Auto Pilot](https://docs.tubematic.ai/user-guide/auto-pilot).

#### Agents

- Tubematic drives Claude Code, Codex and OpenCode v2. You can install several side by side, give
  each a share of new videos, and choose the agent, model and effort for one video at an approval.
  See [Agents](https://docs.tubematic.ai/user-guide/agents).
- A scheduled job starts the agent when there is work, every 30 minutes by default. You do not
  have to open an agent session.
- The agent install denies Claude Code and OpenCode access to Tubematic's data directory with
  their own file tools. The agent works through Tubematic's tool server.
- The `tubematic-troubleshooting` skill walks through a problem with you and drafts a bug report.
  It runs only when you ask for it by name, and it posts nothing.

#### Security

- The dashboard asks for a password, and a sign-in lasts seven days. There is one password for the
  install. Set or change it with `python3 onboard.py --set-password`. After five wrong passwords
  in a row, the login makes you wait.
- The API (port 4000) and the tool server (port 4100) require a token on every request apart from
  their `/health` probes. Onboarding creates the tokens in `~/.tubematic-data/secrets/`, and every
  part of Tubematic sends the right one. `python3 onboard.py --rotate-tokens` replaces them.
- Your API keys are stored in the database on your machine, and the logs remove them.
- [Remote Access](https://docs.tubematic.ai/user-guide/remote-access) shows three ways to use the
  dashboard from another machine: Twingate, and HTTPS with Caddy or nginx.

#### Installing and maintaining

- Install from a release, which pulls ready-built public images with no registry login, or build
  from source. If you run Kasm Workspaces, you can
  [install Tubematic as a workspace](https://docs.tubematic.ai/user-guide/installing#installing-in-kasm-workspaces).
- `python3 upgrade.py` moves an install to a newer version. The new version backs up the database
  before it changes it. See [Upgrading](https://docs.tubematic.ai/user-guide/upgrading).
- `python3 scripts/collect_diagnostics.py` writes a redacted report for a bug report. It removes
  your stored keys and tokens, anything shaped like a credential, emails, IP addresses and your
  host and user names. It leaves out your topics, scripts and comments unless you pass
  `--include-content`. See
  [Reporting a bug](https://docs.tubematic.ai/user-guide/troubleshooting#reporting-a-bug).

### What you need

- A Linux machine with 2 CPU cores, 4 GB of memory and about 15 GB of free disk.
- Docker Engine 29 or newer with the Compose plugin, usable without `sudo`.
- Python 3.11 or newer with its `venv` module.
- Node.js 22.20 or newer, which the agent install uses to add a skill for writing scenes.
- One agent CLI, installed and logged in: Claude Code, Codex or OpenCode v2.
- An ElevenLabs API key and an OpenAI API key. The OpenAI key's project needs billing enabled and
  access to the image model you pick.
- Optional keys: Gemini for mining and AI review, youtube-transcript.io for script profiles, and
  postforme.dev for publishing.

Tubematic is free. Each video spends ElevenLabs credits, OpenAI image calls and your agent's model
usage.

### Install

```bash
curl -LO https://github.com/teja156/tubematic/releases/download/v2.0.0/tubematic-v2.0.0.tar.gz
curl -LO https://github.com/teja156/tubematic/releases/download/v2.0.0/CHECKSUMS.txt
sha256sum -c CHECKSUMS.txt --ignore-missing
tar xzf tubematic-v2.0.0.tar.gz
cd tubematic-v2.0.0
python3 onboard.py
python3 onboard.py --install-agent claude    # or: codex, opencode
```

The [Quickstart](https://docs.tubematic.ai/quickstart) takes you from here to a first video.
[Installing](https://docs.tubematic.ai/user-guide/installing) covers each step.

### Known limitations

- Linux is the only supported host.
- Codex has no way to deny a path, so a Codex agent can read `~/.tubematic-data`, which holds the
  database with your API keys and the service tokens.
- If the AI review itself fails, the video reaches your approval as if it had passed.
- The dashboard asks GitHub's public releases API for new releases at most once every two hours
  while a page is open. It sends nothing about your install, and no setting turns the check off.
- The dashboard serves plain HTTP. If you open it from another machine without HTTPS or a private
  network in front, the password crosses the network readable.
- You cannot reset the password in the browser. Set it on the host with
  `python3 onboard.py --set-password`.
- A Tubematic session in Kasm Workspaces runs on UTC, so the times it shows are in UTC.
- A `[pause]` straight after the end of a sentence adds very little silence on Eleven v4. Scripts
  use `[long pause]` for a pause that has to be heard.

### Licences

Tubematic is under the Apache License 2.0. Rendering uses Remotion, which has its own licence: a
for-profit company with more than three employees needs a
[Remotion company licence](https://github.com/remotion-dev/remotion/blob/main/LICENSE.md) to run
Tubematic.
