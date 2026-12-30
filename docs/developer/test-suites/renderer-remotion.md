# `renderer/remotion` (vitest)

The suite covers the pure TypeScript helpers of the Remotion project's
[Cartoon 3D kit](../09-remotion-project.md#the-cartoon-3d-kit) and of the
[`BeanExplainer`](../09-remotion-project.md#beanexplainer),
[`UnderTheHood`](../09-remotion-project.md#underthehood),
[`CaseFileStory`](../09-remotion-project.md#casefilestory),
[`PaperDiorama`](../09-remotion-project.md#paperdiorama),
[`EditorialCollage`](../09-remotion-project.md#editorialcollage),
[`StorybookReveal`](../09-remotion-project.md#storybookreveal),
[`PuppetHistory`](../09-remotion-project.md#puppethistory) and
[`MidcenturyHowTo`](../09-remotion-project.md#midcenturyhowto) scenes. Each test file sits beside the code
it covers as `*.test.ts`. The tests run under Node 22 with no browser, canvas or render, because the
math and geometry classes of `three` work in Node without a DOM.

```bash
cd renderer/remotion
npm test                 # vitest run
npm test -- camera       # one file
```

`vitest` is a devDependency of the Remotion project because CI runs `tsc --noEmit` over this tree,
test files included, and a test file whose `vitest` import does not resolve fails that typecheck. CI
does not run `npm test`, so run the suite yourself after you change either module.

The soundtrack tools under `cartoon-tools/audio/` have a pytest suite of their own, described on
[`cartoon-audio.md`](cartoon-audio.md).

## External styles

### `webpack-override.test.ts`

Covers `webpack-override.mjs`, the bundler override of every bundle that compiles the whole project.

- The external scene context matches only the named style's files, and nothing when no style is
  named. An id outside the `ext_` namespace is refused before it reaches a regular expression.
- The override adds the `@tubematic/scene-api` alias and the context rule.
- An import of a removed style's folder resolves to an empty module. A video moved off that style keeps the prop
  files its agent drew, every file of a video is compiled, and one failed import would fail each later render.
- A real webpack compile with two packages, one of which does not parse: the broken package's own
  bundle fails, and a bundle for the other style or for no external style still builds.
- The generated-scene context matches the named video's scenes and the legacy flat files, treats a
  legacy id's dots and spaces as plain characters, and stays whole when no video is named. A real
  compile where another video's scene imports a missing package still builds this video's bundle.
- `remotion.config.ts` compiles to CommonJS and runs the way the Remotion CLI loads it.

Trap: the Remotion CLI compiles the config, and this module with it, to CommonJS, where
`import.meta` is empty. The other bundles load the module as ESM, so only this test and a real
`remotion render` see the difference.

Trap: the composition's `import()` of `./scenes/external/${src}.tsx` is a webpack context, which
compiles every matching file into every bundle. Without the context rule, one installed package that
fails to compile breaks every render on the install.

### `src/sceneApi/v1.test.ts`

Pins the names `src/sceneApi/v1.ts` exports, the scene API v1 that installed packages import as
`@tubematic/scene-api`.

Trap: an installed package compiles against these names. Removing or renaming one breaks packages
already installed, so a breaking change is a new `v2.ts` and a new `SCENE_API` in
`tubematic_core/external_styles.py`, never an edit to this list.

### `src/sceneApi/createStyleTemplate.test.ts`

Type-checks the `components/` of the `tubematic-create-style` skill's template package under this
project's `tsconfig.json`, with bare imports resolved as they are once a package is installed.

Trap: `validate_job`, which the authoring skills run before `submit_render`, type-checks the same
files, and the skill copies the template into every package it builds. A template error (an unused import under `noUnusedLocals`) passes the
install scan and then fails every video in the new style.

## Caption looks

### `src/scenes/installed/subtitleLooks.test.ts`

Covers the `tags`, `highlight` and `karaoke` looks of `Subtitles.tsx`
([Grouping words](../09-remotion-project.md#grouping-words)).

- A word's tag has the same tilt and torn edge on every frame and every render, and two words get
  different edges. The torn outline stays inside the tag's box.
- A tag pops from 0.6 past 1 and is back at 1 from its fourth frame, so a still tag costs nothing to
  repaint.
- The marker under an emphasis word starts at the word's first frame, wipes in over 8 frames and
  holds.
- A word keeps the text colour until its start frame, then turns to the accent for good: the
  default `#FFD221`, or the one the config names. The look has no pop and no dimming of the words
  still to come.

## Low-Poly Skit

The tests sit beside the kit in `src/cartoon3d/lowpoly/`. They run under node, with no browser: a
test that needs a canvas stands in a stub that accepts every call.

### `lowpoly/poses.test.ts`

Covers `poses.ts` and `cycles.ts`.

- A pose is applied by meaning (forward, out, bend), so the left and right arms mirror and a hand
  goes where its name says. Lying lays the figure on its back above the floor; sitting puts the feet
  on it. A pose leaves what it does not name at rest.
- A snap lands in the frames given with no anticipation, a track holds and then snaps on its key.
- A step lands every 11 frames, the legs swing in opposition, the jig alternates its lifts every
  5 frames, and a crowd's idles differ by seed.

Trap: the left shoulder's out is positive z and the right's is negative, and a swing forward is a
negative x rotation. A pose written the other way round passes its own look and breaks every mirror.

### `lowpoly/kit.test.ts`

Covers `figure.ts`, `faces.ts`, `crowd.ts`, `fx.ts` and `diorama.ts`.

- The figure stands one unit tall on the floor with about two dozen parts at most, and a seeded
  outfit is the same on every render.
- A face swap replaces the previous face, and every face merges into one geometry for the crowd.
- A crowd is a few dozen instanced meshes however many people it holds, hides the optional parts
  (hair variants, stubble) a member lacks, and members of different phase buckets are posed
  differently.
- A burst pops on its frame, holds and goes; debris falls and is gone after its life.

### `lowpoly/camera-moves.test.ts`

Covers `joltAt`, `jolted` and `whip` in `camera.ts`: a jolt starts on its hit frame, rings and is gone
after six frames, hits add, and the camera and its look point move together so the view does not
tilt. A whip holds before and lands after, and its blur peaks in the middle. The shared
`camera.test.ts` keeps covering the moves Cartoon 3D uses.

### `lowpoly/examples/dig/dig.test.ts`

Covers the worked example the skill points at: its shots tile the video with about one shot a second,
every set builds and poses on every frame of its shots, every camera is finite, and only the one
shot that says so is blurred. A skill example that stops running sends an agent into a copy of the
fault.

## Scene changes

### `src/sceneChanges.test.ts`

Covers `src/sceneChanges.ts` ([Scene changes](../09-remotion-project.md#scene-changes)).

- Scenes hard-cut unless one asks for a crossfade.
- The scene that leaves is kept for the whole of the next one's fade, a gap between them included.
- A crossfade is never longer than the next scene, and there is none out of the last scene or beside a
  `TextReveal` entry.

Trap: two scenes that each fade against the canvas pass through an empty frame at every cut, and a viewer sees
the video blink.

## Insert scenes

### `src/inserts/transitions.test.ts`

Covers `src/inserts/transitions.ts`, how an insert scene goes in and out over its main style
([Main styles and inserts](../10-scene-authoring.md#main-styles-and-inserts)).

- An unknown or missing transition reads as a cut.
- The way in runs over the frames before the insert's window and the way out over the frames after
  it, so the whole window is fully in; a cut shows the insert only during its window.
- The insert covers the frame only when fully in, so the main style is never hidden while it still
  shows. A dip veils the main in the canvas colour before the insert fades up; a push moves the main
  out as the insert comes in; a wipe uncovers the insert from the right.
- A glitch tears the insert in over 4 frames: the same frame always gives the same bands, a later frame
  never shows fewer bands than an earlier one, the main layer jolts the other way from the insert, and the
  insert covers the frame only at full progress (`glitchBands`).
- `activeInsert` finds the window a frame falls in.
- `heldFrame` is the way in plus the insert's `firstFrames`, never before the way in ends and never
  past the window: the frame `CompositionBuilder` freezes the scene on until then, so no insert opens
  on an empty board.

### `src/scenes/installed/codeScenes/codeScenes.test.ts`

Covers `codeScenes/contract.ts`, `tokens.ts` and `morph.ts`
([Code Scenes](../10-scene-authoring.md#code-scenes)).

- The languages, limits, timings and band equal `mcp/tests/fixtures/code_scenes_contract.json`, and
  the fixture's font sizes, typing frames and output panes come out the same as in
  `mcp/code_scenes.py`.
- The walkthrough limits (`WALKTHROUGH`) equal the fixture's `walkthrough` entry.
- The largest code the limits allow, a callout and a full output pane fit inside the band at 32 px
  or more.
- Every language colours without throwing, pieces keep their columns, and keywords take a colour of
  their own.
- The morph keeps unchanged pieces still, moves the pieces a new line pushes down, fades new pieces
  in and removed ones out.

### `src/scenes/installed/codeScenes/walkthrough.test.ts`

Covers `codeScenes/plan.ts`, which works out what a Code Walkthrough shows on each
frame ([Code Walkthrough](../10-scene-authoring.md#code-walkthrough)).

- The marker finds what the narration names on its word (a number said as a word, a short name said in full,
  a run of pieces, "line two"), never a common word on its own, and never code outside the step's lines.
- Wrapped lines keep every character, in order, inside the width, and a word too long to break brings the
  size down.
- A card carries on from a version of its snippet and cuts to any other. The camera opens on the whole
  snippet and brings the highlighted line fully into the window at the close size or more.
- An output pane that does not change stays where it is, and a new one drops in.
- On the skill's worked example something changes at least every four seconds.

### `src/scenes/installed/formatPacks/formatPacks.test.ts`

Covers `formatPacks/contract.ts` and `draw.ts` ([Format Packs](../10-scene-authoring.md#format-packs)).

- The formats, limits, timings, band and lists equal `mcp/tests/fixtures/format_packs_contract.json`;
  wrapping and thread heights come out as in `mcp/format_packs.py`, and the largest thread and the
  phone stay inside the band.
- Fiction-range phone numbers are told from real-looking ones the same way as the validator.
- Every change is listed in order with the insert's first frame first; rows ease on the card's
  curve, and marks are drawn as single paths.

The Code Scenes and Format Packs tests also pin the watermark's position and keep-out line
(`src/watermarkBox.ts`) to their fixtures, and check that the Code Scenes header and every Format
Packs top-row text end left of it, so a lifted insert never puts text under the mark.

### `src/scenes/installed/fitText.test.ts`

Covers `fitText.ts`, the width estimate that sizes a one-line text down to fit its box and counts a
wrapped text's lines ([Format Packs](../10-scene-authoring.md#format-packs)). Its widths, fitted
sizes and line counts equal `mcp/tests/fixtures/text_fit_contract.json`, which `mcp/text_fit.py`
runs too; wide letters count wider than narrow ones, the base size is kept when the text fits, a
long wide line shrinks until its estimate fits, and the size never goes under the minimum.

## The follow camera

### `src/scenes/installed/followCamera.test.ts`

Covers `followCamera.ts`, the camera Paper Diorama, Bean Explainer, Night Signal, Editorial Collage, Storybook Atlas and
Puppet History share ([`followCamera.ts`](../09-remotion-project.md#followcamerats)).

- A framing brings a small thing close, never shows past the stage's edge, is the whole stage when it would
  barely be closer, keeps a floor line above the captions, and moves other things out from under them.
- A plan opens on the whole stage or, when asked, on a close shot; it goes to each thing named with all of
  it on the frame, holds a framing before it leaves and still goes to what was named meanwhile, changes the
  shot size when the words stay on one thing, and gives the stage back when nothing new comes.
- The camera rests between moves and never jumps, and text the frame's edge would cut is hidden.

Trap: a camera that never rests repaints every piece on every frame, which costs the CPU renderer two and a
half times a still stage.

### `src/scenes/installed/stage3dCamera.test.ts`

Covers `stage3dCamera.ts`, the camera of a Freestyle video's 3D scenes
([`Stage3D`](../09-remotion-project.md#stage3d)).

- A move is at each key on that key's frame with the lens and roll filled in, and holds the first key before it
  and the last key after it.
- Between two keys it runs at one pace. It comes to a stop at a key marked `rest`, and passes a middle key
  without stopping or changing pace at once.
- A frame's camera is the same whatever frames were asked before. Keys out of order are refused.
- `screenPoint` puts the camera's target at the frame's centre, says how many pixels a world unit covers at a
  depth, marks a point behind the camera or off the frame as not visible, and lands where a three.js camera posed
  by `poseCamera` draws the point, with roll and looking straight down.
- `frameOn` puts the subject in the middle of the clear part of the frame and keeps the outline of a ball around
  it inside the edges and above the captions, at full size too. It sizes the ball by `fill`, looks along `from`
  reversed whatever its length, frames to another clear part, works as a key of a move and refuses numbers no camera
  can be made from.
- A sweep of 3000 framings from a fixed seed lands every subject where it should: every direction, straight up and
  down among them, lenses from 12 to 100 degrees and clear parts anywhere on the frame.

Trap: a camera that is turned to aim beside its subject changes its own upright as it turns. Looking down more
steeply than about 45 degrees the aim then misses, and straight down it cannot put the subject above the middle of
the frame at all. `frameOn` steps the camera sideways and never turns it. The handful of fixed cases passed with
the turning version; the sweep is what fails.

Trap: a label placed with its own projection drifts off its thing as the camera rolls or changes lens. The
label and the stage share one `poseCamera`.

### `src/scenes/installed/stage3dFocus.test.ts`

Covers `Stage3D.tsx::sharpZone`, which gives the stage's focus its sharp zone by rewriting one line of the
`postprocessing` library's shader.

- The line is found in the installed library, and the rewritten shader starts its blur a sharp zone away.
- A shader without that line is left as it is.

Trap: a library update that rewords the shader turns the sharp zone off without an error, and every subject
with depth goes soft at its near and far side. The first case fails then.

## Storybook Atlas

### `src/scenes/installed/storybookAtlas/storybookAtlas.test.ts`

Covers `contract.ts`, `stage.ts`, the glyphs, the plates' gauge and the prop library
([Storybook Atlas](../10-scene-authoring.md#storybook-atlas)).

- The constants, title wrapping and walks agree with the shared cases `mcp/tests/test_storybook_atlas.py`
  runs.
- The style pack lists the coats, backdrops, poses and knobs the renderer draws, and no others, and its
  `extra.props` equals the catalogue the library declares beside its drawings; its captions use the
  `label` background and the bundled serif.
- Every library prop has a box, a place, at least one act, a second state when it can `switch` or
  `cycle`, and a portal inside its box; the door and the porthole have portals. Every glyph the
  contract allows can be lettered, and a nine-letter word fits its plate.
- The camera goes to a prop as it arrives, takes its tag in, and is on the whole page under a plate and before
  a push. The plaque stays while a chapter opens.
- A `switch` shows the second drawing and stays there; a transform act runs for its length and stops;
  the gauge needle overshoots and settles on its value with no remainder; a plate opens, holds and closes; the
  example pushes out of its first chapter and wipes into its third; its events stay inside their
  chapters.

## Bean Explainer

### `src/scenes/installed/beanExplainer/beanExplainer.test.ts`

Covers `contract.ts`, `stage.ts`, the rig in `bean.tsx` and the prop library
([Bean Explainer](../10-scene-authoring.md#bean-explainer)).

- Labels wrap and prop, label and bean boxes are computed as in the shared cases
  `mcp/tests/test_bean_explainer.py` runs.
- Every prop the contract lists has a drawing and every pose a pose spec; every whole-prop act is
  back at rest when its play time ends.
- Inside a shot the stage only grows, and a cut empties it. The badge carousel plays at a list
  section change and holds that section's content until it ends. A pose swaps in two frames. A
  bean's marks clear at its next pose. A prop or label at frame 0 is at rest on the
  first frame, and a later one starts its entrance on its own frame.
- The camera looks at a prop as it comes in, a label with the prop beside it and the face that reacts, opens a
  section wide and cuts close in its later shots, and keeps the floor strip under the captions in every
  framing.
- The arm never reaches past its length, nothing squashes after the snap, a settled spring is
  1 with no remainder, and blinks are brief and rare.
- The prop kit serves a video's own prop (drawing, box, acts) like a library prop, and a library prop
  always wins over a custom prop of the same id.

Trap: a remainder matters for render time. A spring that only approaches its rest repaints its
layer on every frame, which on the CPU renderer cost more than drawing the bean.

## Under the Hood

### `src/scenes/installed/underTheHood/underTheHood.test.ts`

Covers `contract.ts`, `stage.ts` and the presenter's pose table
([Under the Hood](../10-scene-authoring.md#under-the-hood)).

- Points, the photograph's box, the push, chip and stat boxes, the stat's text, the leader's start
  and overlap are computed as in the shared cases `mcp/tests/test_under_the_hood.py` runs.
- Every pose the contract lists has a drawing. The presenter starts idle and swaps on a pose's frame
  with one dissolve frame; its mouth moves only while a word is spoken; it blinks for two frames.
- The plate on screen changes at its start; the push grows the scale and keeps a pinned point on its
  spot; a zoom-through rushes the outgoing plate into its `through` point, which holds still, and the
  new plate settles from 1.25x; a cut cross-fades over its fade frames.
- Counters tick in steps and settle on their value; a stat counts up to its value and stays there.

## Case File Story

### `src/scenes/installed/caseFileStory/caseFileStory.test.ts`

Covers `contract.ts`, `stage.ts` and the icon tables
([Case File Story](../10-scene-authoring.md#case-file-story)).

- The number format, the meter cells, the camera's scale and view, the fit of a one-line text, the
  bars' layout, the frames of a beat's parts and the quiet stretches are computed as in the shared cases
  `mcp/tests/test_case_file_story.py` runs.
- Every accent has a colour, and every icon has a drawing and a fill.
- The view of a still never reaches past its edge at any focus or scale. A shot pushes in, then
  cuts 1.5 times tighter on its punch frame and moves toward the punch point.
- The meter row shows the starting values, then a shot's new value dissolving in from its cut. It
  is hidden on a card, on a shot that hides it and on the choice. The large panel counts from the
  old value to the new one.
- The count grid and its counter finish together and the result lands on its frame; a count under
  forty shows that many icons, centred in the grid's box, with the counter level with the icons; each bar comes
  up on its own frame and the payoff line after the last.
- Each word of a term's definition lands on the frame the narration says it; a word the narration leaves out
  lands between its neighbours, and a definition the narration does not say is spread up to the stamp.
- The worked example starts at frame 0, shows a term card before its closing choice and has no
  stretch over the stillness limit.
- Under the `fill` caption look a word is grey until it is spoken, then the text colour, and a
  text colour the blend cannot parse switches on the word's frame without throwing.

## Paper Diorama

### `src/scenes/installed/paperDiorama/paperDiorama.test.ts`

Covers `contract.ts`, `stage.ts`, `paint.ts`, `critter.ts` and the shipped props
([Paper Diorama](../10-scene-authoring.md#paper-diorama)).

- The pop, a prop's box in a slot, the stage scale, the banner's font size and the critter's box are
  computed as in the shared cases `mcp/tests/test_paper_diorama.py` runs.
- An item is hidden before its frame, pops in, moves to another slot, swaps its prop and leaves on
  its events, and the critter changes its face on its event.
- The camera goes to a prop as it is named, with its label in the picture, and to the critter as its face
  changes; a hop is a small beat. A new room is shown whole and a room already seen opens close. The banner
  stays while a set opens. A long stamp on a side slot stays inside the frame.
- A torn reveal grows over its frames, and a ring is drawn partway when it is partly through.
- A rounded rectangle's outline stays inside its box with a rough edge of about a pixel.
- Every shipped prop uses the palette and keeps its pieces inside its box, the critter is drawn
  inside its own box in every expression, and every room has its picture.

## Editorial Collage

### `src/scenes/installed/editorialCollage/editorialCollage.test.ts`

Covers `contract.ts`, `stage.ts` and `paint.ts` ([Editorial Collage](../10-scene-authoring.md#editorial-collage)).

- The stepped motion, the station layout, the headline layout, a typed index line, a
  figure's text and a cleaned headline word are computed as in the shared cases
  `mcp/tests/test_editorial_collage.py` runs.
- Stations zig-zag down the desk, a column each side. The camera pushes in on a figure
  as it counts and on the headline when a word of it is marked, then glides for `TIMING.glide` frames from that
  framing to the whole of the next station without a jump.
- Pieces move on twelve steps a second, the string sags below the straight line between its pins, the
  pen ellipse is an unclosed stroke, and a figure counts up from zero over `TIMING.count` frames.
- Every hero kind, at every picture aspect, stays inside the station's zones.
- The renderer paints the "Illustration" and "Recreation" notes itself, which no data can switch
  off, and the contract has no field for a person's face.

## Storybook Reveal

### `src/scenes/installed/storybookReveal/storybookReveal.test.ts`

Covers `contract.ts` and `stage.ts` ([Storybook Reveal](../10-scene-authoring.md#storybook-reveal)).

- The title size, the picture's fit in the panel, the push and where the colour lands are computed as
  in the shared cases `mcp/tests/test_storybook_reveal.py` runs.
- The title wipes in (whole at once on the first page), the pencil wipes in (whole at frame 0 on a
  first page that opens on it), and the push holds until the colour has landed and never goes past it.
- A square still fills the panel's height, whole and centred, a tall one stays whole inside the panel,
  and the push keeps its focus point.
- The colour flood starts left of the panel and ends right of it even at its softest edge, runs from
  top to bottom with a ragged edge, and the page curl turns the old page away over `TIMING.curl`
  frames from the bottom-right corner.
- The scene's source holds no SVG filter, gradient or blur, which keeps its render cost low.

## Puppet History

### `src/scenes/installed/puppetHistory/puppetHistory.test.ts`

Covers `contract.ts`, `stage.ts`, the library and the map
([Puppet History](../10-scene-authoring.md#puppet-history)).

- The constants agree with the shared cases `mcp/tests/test_puppet_history.py` runs, and running
  `character-tools/sync-contract.mjs` leaves the fixture and the style pack unchanged, so a
  catalogue or limit changed without the sync fails here.
- The library draws every costume, set and prop the contract lists, and every set keeps its decor
  on stage and off the caption band.
- The stage opens with the first puppet in place at frame 0. A puppet slides in from the nearest
  edge and stops dead in its slot, a puppet in the right slot faces left, a swapped costume lasts
  into later beats, and a card line is struck out before the new value is scrawled. Beats change
  with a hard cut.
- Several stamps in one beat land side by side, none on another. The camera goes to a card's line as it is
  struck out, with the card's words clear of the captions at the top, and shows a map whole.
- A sign's centre is pulled in from the frame's edges for a wide sign in a side slot (`signX`, the
  cases `mcp/tests/test_puppet_history.py` runs).
- The map knows today's countries by `world-atlas`'s names and fits the focus countries by their
  largest landmass, so a far territory does not pull the map across an ocean.

## Mid-century How-To

### `src/scenes/installed/midcenturyHowTo/midcenturyHowTo.test.ts`

Covers `contract.ts`, `stage.ts`, the presenter's arm and the object library
([Mid-century How-To](../10-scene-authoring.md#mid-century-how-to)).

- The constants and the geometry (object, label, inset and presenter boxes, the arm's reach, a
  screen's lines, the blink) agree with the shared cases `mcp/tests/test_midcentury_howto.py` runs.
- Running `character-tools/sync-contract.mjs` leaves the fixture and the style pack unchanged, so a
  catalogue or limit changed without the sync fails here.
- The library draws every object the contract and the pack list, and each object's acts have
  distinct names.
- The `point` and `present` poses aim the glove at the object, and each pose's bitmap box holds its
  arm and glove.
- The worked example opens on the title card, walks the steps and ends on the summary, where the
  presenter stands on the right; a close-up shot has no presenter.
- A press lands on the row its act lights and uses the presenter's own hand within reach and the
  hose arm from the edge out of it; the hand pulls back before the press, holds, then returns. Each
  shot starts empty.

## Night Signal

### `src/scenes/installed/nightSignal/nightSignal.test.ts`

Covers `contract.ts`, `parts.ts` and `stage.ts`
([Night Signal](../10-scene-authoring.md#night-signal)).

- The constants, and events, still stretches, tears, an item's position, timecodes and text fits, are
  computed as in the shared cases `mcp/tests/test_night_signal.py` runs.
- The catalogues the pack carries are the ones the renderer draws, every library part draws, and
  every part stands on the ground inside the box a custom part is held to.
- The stage knows which scene is on screen, tears into a scene around its start and not at a hard
  cut, pushes in slowly and never past the camera's limit, pops an item in with an overshoot, walks it
  on its step and reddens the threat on its frame. A camera clock runs on through its minutes and hours.
- The camera goes to an item as it pops in and to a bubble with whoever it hangs over, closes on a rule's ring as
  it is struck with the words faded out whole, and never crops a card of text. A bubble hangs clear of the
  head under it.

## Flat Vector Science

### `src/scenes/installed/flatVector/flatVector.test.ts`

Covers `contract.ts`, `props.tsx` and `stage.ts`
([Flat Vector Science](../10-scene-authoring.md#flat-vector-science)).

- The constants, and events, still stretches, counters, steps and widths, are computed as in the
  shared cases `mcp/tests/test_flat_vector_science.py` runs.
- The pack lists what the renderer draws and nothing else; every backdrop has a look and every prop a group, a
  box and a drawing, and a prop's longest side is drawn at its size.
- The stage knows which shot is on screen and runs each transition at its own frames, opens a ladder
  on its first picture before the first rung's word, pops an item in with an overshoot and never stops
  drifting, and rolls a descent's depth from one layer to the next.

## Isometric Infographic

### `src/scenes/installed/isometric/isometric.test.ts`

Covers `contract.ts`, `kit.ts`, `stage.ts`, `story.ts`, `director.ts`, `pins.ts` and the ground floors in `draw.ts`
([Isometric Infographic](../10-scene-authoring.md#isometric-infographic)).

- The constants and the shared cases the validator runs
  (`mcp/tests/test_isometric_infographic.py`) agree (the footprint of a set of solids and the changes a viewer sees included), and the
  pack lists what the kit draws and nothing else.
- The projection is true isometric and shades three tones from one colour, a solid named with a palette
  colour shades too; the whole board is in view at zoom 1 and every prop's solids stand on its footprint.
- On a finished config with no camera move at all, the camera leaves the whole board within two seconds, is
  at each pin, landing, lift and cutaway as it happens at a size a phone shows, keeps each mover in the band
  along its route, never goes to a tree, never holds one picture for four seconds and ends on the whole
  board. No two frames in a row are further apart than a fast glide. This config stands for the videos that
  sat on one board from start to end.
- A config's own camera move is played at its frame and zoom with nothing of the director's close before or
  after it, takes the size that fits when it gives no zoom, and changes nothing when the camera is there.
- A lifted building is set down once the camera has gone on, and a mover stops at the walls of the place its
  route ends at and leaves when the same thing sets off on its next leg.
- The pin of the place the camera is on is shown whole, and at no frame does a visible label run past the
  frame, over the title or over another label.
- Every building that can be cut away has a ground floor to open and keeps something standing over it.
- A prop drops in from above with a squash, and one with no `enter` stays where it is.
- A pin, a route, a lift, a cutaway or an explode given frame 0 is finished on the first frame, and one
  given a later frame builds from nothing. The frame judge reads the opening frame beside the first
  sentence, so what the config places at frame 0 has to be visible on it.
- The board fades out at its band only once the camera has moved in, and the fade is shorter than
  the gap above the board at zoom 1, so a whole board is never faded; a tall building at its back and its
  shadow at the foot fit uncut. A close view runs on under the caption card, makes way for the legend and does
  not drift. A cloud stays near its place
  however long the video is, thins out as it nears a prop or a mover and is gone before it covers
  one. The frame judge fails a board cut at a straight line and a cloud over a building or a label.
- The pin layout leaves a lone pin and pins far apart at their default place, moves one of two close pins to
  the other side or up a lane (up a lane when `side` fixes the side or the other side would leave the
  frame), gives up a `side` that would run a label out of the frame, and gives the same answer every time
  it is asked.

## Cartoon 3D

### `src/cartoon3d/camera.test.ts`

Covers the camera grammar in `src/cartoon3d/camera.ts`, the functions a video's `camAt` is built
from.

- A glide is a symmetric, clamped smootherstep. A key glides in from its frame over `dur` frames, a
  cut lands at once with the default lens, and `keyEnd` returns the frame the current move finishes
  on.
- A kick starts on the first frame at or after its event, flips sign every frame and is gone after
  seven frames.
- `shotAt` finds the shot of a frame and holds the last shot past the end. A crossfade draws the
  previous shot under the next one, centred on the boundary between them.
- `lin` interpolates and clamps at both ends, and the lens table eases `cInf` in from the previous
  entry over `dur`.

Trap: an agent writes each video's shot plan against these timings, so a change to one of them moves
the camera in every Cartoon 3D video written afterwards.

### `src/cartoon3d/gate/sourceKey.test.ts`

Covers `gate/sourceKey.ts`, what the beat gate's verdict is keyed by.

- A built-in video's key material is the shape it had before external styles, so verdicts
  already recorded stay valid.
- The external packages a world video imports are found from its source.
- The key changes when a package the video imports changes, a binary asset included, and not when
  another package does.

Trap: without the package in the key, an updated package kept the judges' verdict on frames it no
longer draws.

### `src/cartoon3d/gate/beatVerdict.test.ts`

Covers `gate/beatVerdict.ts::beatGateStatus` and `describeStatus`, which turn the judges' recorded
answers into the [beat gate](../10-scene-authoring.md#cartoon-3d)'s verdict.

- Fewer than two judges give no verdict, and the status names the judge still owed.
- Two judges who agree on every beat pass or fail the video.
- A beat they split on goes to a third judge, and the majority decides it.
- A missing answer counts as "the picture does not show the sentence".

Trap: the verdict needs two judges because two judges can disagree about the same frame. The `need`
values are asserted word for word because `gate/beatGateCli.ts` prints them to tell the author which
judge to run next.

### `renderer/remotion/cartoon-tools/merged-public.test.ts`

Covers `renderer/remotion/cartoon-tools/merged-public.mjs::syncMergedPublic`, the directory the
[stills server](../11-rendering-and-review.md#the-stills-server) and its local fallback serve as
`/public/`.

- A video's files and the project's fonts and watermark come out of one directory. A folder is a link
  and a plain file is a copy.
- A video filed after the first sync is served by the next one, and a video that is gone is dropped.
- The jobs volume wins a name clash, and neither source directory is written to.

Trap: Remotion's static server answers 404 for a symlinked file, so the watermark must be a copy.
Without the fonts and the watermark a frame of a video fails on the image or draws its text in a
fallback font, which would make a preview misreport the text layout.

### `renderer/remotion/cartoon-tools/strip.test.ts`

Covers `renderer/remotion/cartoon-tools/strip.mjs::drawStrip`, which draws the pictures the
[stillness check](../11-rendering-and-review.md#the-stillness-check) measures, and `drawPlayed`, which draws one
frame as a render does, with Remotion stubbed.

- Every nth frame becomes a numbered picture, in time order, and the count is returned.
- A picture is written only as a new file, so a link planted under its name is never written through.
- A drawing that outlasts its budget is cancelled and says so.
- The frames named in `alone` are drawn a second time into `alone/`, each under the number of the strip's
  picture of that frame. A frame that is no picture of the strip or lies past the video's end is left out, and
  no folder is made when there is nothing to draw or the caller passes no `renderStill`.
- The frames the budget does not reach are left out and the strip's count stands.
- `drawPlayed` asks for the frame before and the frame, on one page, and answers the frame. Frame 0 is drawn
  alone.

Trap: the frames drawn alone must never fail the strip. The stillness check reads the strip for every video,
and a slow renderer would otherwise lose that measure to a check only 3D videos use.

### `renderer/remotion/cartoon-tools/out-path.test.ts`

Covers `renderer/remotion/cartoon-tools/out-path.mjs::outPathError`, `planRequest` and `stripError`, the checks the
[stills server](../11-rendering-and-review.md#the-stills-server) runs on every file a request would
write, before it bundles or opens a browser.

- The paths the Cartoon 3D tools write (`<video_id>/cartoon/stills/…`, `<video_id>/cartoon/beatgate/…`)
  pass, and an output directory under a video's `cartoon/` folder passes.
- The folder `preview_frames` writes (`<video_id>/preview/…`) passes by the same rules. Look-alikes
  (`previews/`, `Preview/`, a file named `preview.png`, a `preview` that is not under a video) and a
  non-PNG in it are refused, as is a `preview/` that is a symlink.
- A path elsewhere in `/jobs`, outside it, relative, or escaping with `..` is refused, as is a file that
  is not a PNG and a missing path.
- A path through any symlink is refused, a dangling one and one pointing back inside included,
  because a dangling link at the end of the path looks like a file not yet created. A folder not yet
  created passes.
- `planRequest` returns the exact frame and file pairs the server writes. Frames that are not a list
  of non-negative integers are refused, because a string iterates character by character and would
  skip the per-file check. A `/stills` prefix that climbs out of the folder is refused.
- A strip's folder is held to the same rule, and its rate, size and time budget must be sane numbers.
- A strip's `alone` is a list of at most 24 non-negative whole frame numbers, and anything else under that name is
  refused.

Trap: the renderer mounts `/jobs` read-write so the server can write stills, and its port takes
requests with no credential. This check is what keeps such a request from overwriting a video's
scene-config, timeline or audio.
