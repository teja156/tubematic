# `dashboard/tests/unit`

The suite covers the Next.js dashboard's pages, components, route handlers and `lib/` helpers. It
runs under vitest with `@testing-library/react` and `@testing-library/jest-dom` in happy-dom, with
`TZ=UTC` set by `vitest.config.ts`. Every test mocks `fetch`, so the suite needs no browser, container or network.

```bash
cd dashboard
npm test                      # vitest run
npm run test:watch
npm test -- settings-page     # one file
```

[Dashboard internals](../15-dashboard.md) owns the behaviour these tests guard, and gives the full
reason behind each trap below. happy-dom does no layout, so widths, wrapping and breakpoints are
tested in [the end-to-end suite](dashboard-e2e.md).

Two rules recur across the entries:

- An untouched picker (one nobody has changed) does not send a value the page worked out
  ([What each approval sends](../15-dashboard.md#what-each-approval-sends)).
- A metric nobody reported renders as a dash, because "not reported" and "reported as zero" are
  different claims.

## Pages

### `pipeline-client.test.tsx`

Covers `components/PipelineClient.tsx`, the root of
[the pipeline board](../15-dashboard.md#the-pipeline-board).

- Loading and 5-second polling. A stale response that arrives after a newer one is dropped.
- The voice roster, the OpenAI-key state and the agents reach `ActionPane`.
- The **Nothing can render** banner shows when videos are queued and no renderer can take one,
  including when the only online renderer's credential has expired. It stays down when `/renderers`
  cannot be read.

### `library-page.test.tsx`

Covers `app/library/page.tsx`.

- Loading, polling, and a search over both the short title and the full topic.
- Delete and Request Revision from the video window reach the API, and a refused action is
  reported.
- `publishingEnabled` comes from `/settings` and is off until that answers and after a failed read.

Trap: the page filters statuses in the browser, so a status missing from its list does not appear.
One case guards `PARTIALLY_PUBLISHED`, which is listed under its own **Partially published** state.

Trap: the Library lists the videos that **Publish…**, **Retry publishing** and **Cancel schedule**
apply to, so the video window needs the publishing flag here.

### `projects-page.test.tsx`

Covers `app/projects/page.tsx`: the domain list, the videos of the selected domain, polling and
dates in the host timezone. The active or paused badge appears on a curriculum seed only, because
no other domain can be paused. The expired badge appears on any domain at its topic cap.

### `projects-page-action-extra.test.tsx`

Covers the Projects page's own action dispatcher ([Actions](../15-dashboard.md#actions)).

- The picks the video window passes as the action's `extra` argument travel in the same `PATCH` as
  the status change.
- The page hands the video window the voice roster and `publishingEnabled` from `/settings`.

Trap: a dispatcher that drops `extra` still renders the pickers and the request still succeeds, so
the picks are lost with no error. The API freezes them at approval, so they cannot be applied later.

### `projects-page-agent-picker.test.tsx`

Covers the Projects page with the real `VideoModal`, on the path where nobody touches the agent
picker. Approving a topic sends no `agent_id` and approving a script sends no agent field, before
and after `/agents` answers. A picked agent does reach the `PATCH`.

Trap: a test that always picks an agent cannot catch a page that submits a guessed agent as an
explicit value.

### `topics-page.test.tsx`

Covers `app/topics/page.tsx`, [the Topics page](../15-dashboard.md#the-topics-page).

- Mining sources: a refused save shows the API's message, and a successful save lists what the API
  stored. The Mining toggle is disabled while the API reports `mining_available: false`.
- The pause control appears on a curriculum seed only, labelled "Pause topic generation".
- A paused seed leaves the active list for a collapsed **Paused** group, and the group is absent when
  nothing is paused. **Delete** shows on a paused seed only. It asks first, naming the domain and its
  topic count, and **Cancel** sends nothing. A confirmed delete drops the row, and a refusal shows
  on the row and keeps it. Cases that read a paused row open the group first.
- A closed domain row renders no picker. It shows a chip for each default the domain sets, or
  "Install defaults for everything", and the topic count against the cap. **Edit domain** opens
  one row's panel and leaves the others closed.
- The default pickers in a row's panel and in the add form (visual style, voice, script profile,
  formula, mascot) are found by their captions. A default that has left the roster or the profile list stays
  visible as removed or unavailable.
- A save that cannot reach the API, or that the API refuses, is reported on the domain's line with
  no browser alert, and leaves the row as it was. The next save still goes out, as it does after a
  write that threw. A refused topic cap is put back in its field.
- Removing a mining URL saves at once and offers an **Undo** that puts that URL back and keeps a
  URL added since. A second mining change waits for the first to be answered.
- The agent picker offers Automatic and the live agents. The model is disabled under Automatic, and
  the blank effort names the agent's own level. Changing the agent sends `default_agent_model: ""`
  in the same save. An uninstalled agent and a dropped model stay selected, disabled, and are
  re-sent untouched by another edit.
- The mascot default offers "Use install default", "None" and each pickable mascot. Mascots are
  disabled with the reason unless the GPU is working, and while the GPU status has not loaded.
- The topic cap field saves on blur. An entry outside 25 to 750 stays in the field, the reason shows
  on the domain's line, and nothing is sent. EXPIRED shows on any domain at
  its cap, and an expired seed hides ACTIVE and keeps PAUSED.
- The add form's description keeps interior newlines and stops at 2000 code points.
- A domain's open row shows its description in a box that can be dragged taller, with the same
  agent note as the add form, and the summary line carries the full text on hover. The box saves on
  blur, trimmed, with every other field of the row, and sends nothing when the text is unchanged.
  An empty description is saved as empty. A refused save keeps the typed text in the box and shows
  the reason on the domain's line. A stored text longer than 2000 code points is shown whole and
  cannot grow, so typing into it never cuts it; once under the limit, the limit holds. At the limit,
  a letter typed into the middle is refused and a paste is cut to fit, so the end of the text is
  never pushed out; a paste over a selection that repeats the replaced text is cut where the caret
  says it went. A save that answers after the box was entered again leaves the newer typing in the
  box, and a blur then saves it. A newer save refused after an older one landed leaves the newer
  text in the box with the reason on the line. A draft whose save is refused after **Close**, or in
  the click that pauses the domain, is in the box again when the row reopens.
- The formula default offers Auto and every formula with experimental ones marked, a change
  re-sends every other field, another edit keeps it, a new domain is created with the one picked,
  and a stored formula the list does not know stays selected under its id.
- The Inserts default offers Auto and None in the Look group. A domain set to None shows an Inserts
  chip and one on Auto shows none, a change is saved, another edit re-sends the setting, and a new
  domain starts on Auto and is created with the one picked.
- The [Allow 3D](../15-dashboard.md#allow-3d) switch of a domain: a click saves it at once, the summary
  line names it only when it is on, it cannot be turned on while the GPU is not working (in the row and
  in the add form), one already on stays on and is sent again with another edit after the GPU has gone,
  picking a style hides it and saves it off, and a new domain is created with it. Every save body that
  the other cases pin holds `default_allow_3d`.

Trap: [`POST /projects`](../05-http-api.md#post-projects) replaces the whole row, so every edit
re-sends every field. A field left out is reset by that edit: an omitted `default_mascot_id` returns
the domain to the install default, an omitted `default_agent_id` returns it to Automatic, and an
omitted `topic_cap` resets the cap to 100. An omitted `default_insert_mode` resets the domain to Auto,
which is why every expected body in the file carries it.

The empty option of a domain's voice select reads **Install default voice** on a roster nobody
described and **Agent picks**, still with an empty value, once a voice has a description.

Trap: a second change made before the first is answered must carry the first, and must leave out
a first one that was refused. `saveDomain` queues the writes to one domain for that reason, a
pause included. Sent side by side, the second save sends the first change back blank and the pick
is lost with no error.

Trap: a row's pickers exist only while its panel is open, so every case that reads or changes one
calls `openDefaults` first. A lookup that runs before it fails on a missing element.

Trap: after a cap edit, the count and the expired state come from the row the API returns. The count
the page loaded can be stale, because research may have filed a topic in between.

### `new-video-page.test.tsx`

Covers the request body of [the New Video page](../15-dashboard.md#the-new-video-page).

- Untouched pickers send no `agent_id` and `""` for `agent_model` and `agent_effort`. A picked
  agent pins its default model.
- The voice picker's **Default** names the voice the API will give the video. It reads **Agent
  picks** when a voice is described and the Manual Videos domain has no voice, and still names that
  domain's voice when it has one.
- The blank agent, model and effort choices name the Manual Videos domain's agent, model and effort
  while that agent is live, and the request for them is unchanged. An uninstalled domain agent
  reads as Automatic. A picked agent shows its own effort level and never the domain's model. With
  no agent list, the blank agent choice reads **Domain default** without a name, and so does the
  blank model choice when the domain names a model.
- The formula picker offers Auto and every formula, and sends the one picked as `formula_choice`.
- The Inserts picker shows the Manual Videos domain's setting and sends no `insert_mode` while
  untouched, sends the one picked, and locks on None for a style that takes no inserts. A test that
  sets the Inserts picker picks a style that hosts them first.
- The style picker starts on Freestyle, and the request carries `freestyle` as `visual_style` and the
  word `auto` nowhere. Freestyle locks the Inserts picker on None with its own reason as the hover text.
- Submit is blocked with a title over 70 code points, and a refusal keeps the input.
- The optional angle: an empty field sends no angle, a sentence is sent with its kind, and a
  sentence with no kind or over 300 characters blocks Submit. The field is not offered while the
  kinds cannot be loaded, and the form still submits. The text box and the kind picker each have
  their own label.
- The [Allow 3D](../15-dashboard.md#allow-3d) switch shows under Freestyle and sends no `allow_3d` until
  it is changed. It shows the Manual Videos domain's default while a GPU works and off otherwise, cannot be
  turned on without a working GPU, and is hidden and not sent for a picked style.

### `script-profiles-page.test.tsx`

Covers `app/script-profiles/page.tsx`: the list with each status, the create form (a name and one
URL per line, both required), a `FAILED` profile's stored error and delete after a confirm.
Selecting a row fetches the full row, because the list omits the markdown.

### `mascots.test.tsx`

Covers `app/mascots/page.tsx`.

- The create form sends a name and description, or `surprise: true` alone for **Surprise me**.
- An `IN_REVIEW` mascot shows its draft and approved sheets through `/mascot-sheets/…`. **Approve**
  sends no body, and **Request changes** needs a comment.
- The review actions follow the status. A built-in offers **Ask for a variation** (`based_on`) in
  place of **Request changes**, and an archived mascot offers nothing.

Trap: **Archive** is disabled while another action on the mascot is in flight, and that action's
buttons are disabled during an archive, because the two requests race at the API.

### `profiles-nav.test.tsx`

Covers `components/ProfilesNav.tsx`, the sub-nav on the Script Profiles, Mascots and Styles pages:
every link renders and the current page is marked, the install screen under `/styles` included. The
pages share one top-bar tab, because another tab does not fit the bar's one-row layout.

### `external-styles.test.tsx`

Covers the Styles page (`app/styles/page.tsx`), the install screen
(`app/styles/install/[id]/page.tsx`) and `dashboard/lib/externalStyles.ts`.

- The warning depends on whether a person reviewed the package (gallery) or not, and the source is
  named for each kind. Only the curated gallery is named as Tubematic's; another gallery address is
  named with its address and "not reviewed".
- The install screen shows the warning, the scan's flags with file and line, the agent's audit, the
  guide and a file's text, and installs only with a password, which it sends in the confirm's body
  and clears afterwards. A wrong password keeps the person on the screen. A refused package offers no
  password field, and a gallery package is marked reviewed. An expired install says so. A package
  with the installed copy's fingerprint says it is identical to it; any other replacement names the
  version it replaces.
- The Styles page lists installed styles with the EXTERNAL and REVIEWED tags, an unavailable
  package's reason, its use by unfinished videos and the installs waiting for review. **Review** on a
  hand-copied package stages it and opens the install screen. No row has a per-style switch or an Auto
  line, since an installed style is used when a person picks it, and the rows carry no `in_auto`. **Install from repo URL** needs a commit or tag, and the gallery offers Install or
  Update from the installed version.

Trap: the confirm sends the password in its body because the API token the dashboard relays with is
one an agent can read; a page that confirmed without it would be refused.

### `settings-page.test.tsx`

Covers `app/settings/page.tsx`, [the settings page](../15-dashboard.md#the-settings-page).

- Every change saves itself and there is no Save button. A committed field sends only its own key,
  and a blur with nothing changed sends nothing. The pause switch applies at once.
- The field shows "Saving…" then "✓ Saved", and the page line says "All changes saved". A refusal
  shows the API's reason beside the field and keeps what was typed. An out-of-range number is never
  sent. A switch shows its new value at once and goes back when the API refuses it.
- Saves wait for the one before (a mutation that sends them side by side fails this), the browser
  asks before closing only while one is on its way, and switching tabs never asks.
- Enter followed by blur sends one save and keeps its outcome. A field typed back to its stored
  value while another save is on its way is still sent, and an answer to an older save does not
  overwrite what is being typed. A new id on the default voice moves the default with it, and a
  refused new voice keeps what was typed in the add row.
- A voice's description is saved, trimmed, when its box loses focus, and a blank one is left out of
  the roster. Another change to the voice keeps it, a new voice is added with the description
  typed under it, and the box takes at most 300 characters. Text that differs from the stored
  description only in spacing is not saved again.
- A text field typed back to its stored value clears its refusal, and a focus and blur does not
  send the refused value again, while Enter does. A refused agent weight can be sent again, and its
  refusal survives a change to the agent's effort.
- The Research tab's agent, model and effort pickers: the blank agent option names the default
  agent, uninstalled agents are not offered, and the model is locked until an agent is picked.
  Changing the agent sends the agent and a cleared model in one request, and a model or an effort
  sends only its own key. An uninstalled research agent stays selected but cannot be picked again.
- The Publishing confirmation reads Auto Pilot fresh, so its warning shows after Auto Pilot was
  turned on in the same visit.
- Turning Publishing on asks first, and Cancel saves nothing; turning it off does not ask.
  Removing a voice offers an **Undo** that puts that voice back and keeps a voice added since.
- The Preferences text saves a second after typing stops, at once on blur, and on a tab switch
  made before the second is up. A trailing space or line break stays in the box when the API
  answers with the text trimmed. An answer to an older save does not replace newer text, and typing
  back to text on its way keeps that save's outcome, a refusal included. An earlier save answering
  while newer text waits does not read as saved.
- Each field saves only its own key, with its bounds and units (timeouts shown in minutes and
  stored in seconds).
- An API key renders as the mask the server returned. Clearing the field posts an empty string.
- Voice: each roster row picks its own model, and a save carries the roster with no
  `elevenlabs_model_id` or `pronunciation_mode` key. A row's speed is saved with it and 1.00 is not
  sent. The speed works on `eleven_v4` too, its title saying the recording is stretched, and moving
  a voice to `eleven_v4` keeps its speed. A preview sends the row's model and speed.
- Own speech server, API Keys tab: the **Chatterbox server address** and **Chatterbox server key**
  rows sit right after ElevenLabs. The address is a plain text field that saves only its own key,
  trimmed, and a `400` from the API shows its reason beside the field and keeps what was typed. The
  key is a masked secret like the others: the mask round-trips as no change, and clearing it sends
  an empty string because the key is optional. The ElevenLabs note says the key is needed only for
  voices on ElevenLabs models, and the other keys' notes are unchanged. The address row carries the
  **Experimental** tag and its note opens with the word, because that row turns the feature on.
- Own speech server, Voice tab: a voice whose model is not an ElevenLabs one shows the **Own server
  (Chatterbox)** option selected, a model-name field and a voice-id placeholder naming the server.
  Choosing the option sets the model to `chatterbox`, and choosing an ElevenLabs model sets that
  model. The model name commits on blur and Enter, and a name that breaks the rule (empty, a
  leading symbol, a space, over 64 characters, an ElevenLabs model or one starting `eleven_`) is
  reset, sends nothing and shows the reason. The add row works the same way. A server voice's row
  carries the **Experimental** tag and an ElevenLabs row carries none, the add row shows it once
  the option is chosen, and the tab's intro and legend both say the path is experimental. The roster warns while
  a server voice is listed and no address is set, and not otherwise. A preview of `Emily.wav` sends
  its model and speed.
- Negative controls: an ElevenLabs row has the new option but no model-name field, an ElevenLabs
  placeholder and its old title, and an ElevenLabs-only roster never shows the missing-address
  warning.
- Agents: the default, default model and effort each `PATCH` at once, the weight on blur or Enter,
  and a weight outside 0 to 100 is never sent and counts as not saved on the page line. The tab
  issues no `DELETE`.
- The Rendering tab's default-mascot picker lists only pickable mascots and saves
  `default_mascot_id` alone. Mascots are disabled with the reason while the GPU is not working, and
  "No mascot" and a held value stay selectable. The same tab shows the Renderers panel.
- The Retention tab's backlog line is left out when `/retention/backlog` fails, and the field stays
  usable.
- The Preferences tab's **Experimental formulas** switch starts off and saves
  `auto_experimental_formulas` alone. **Learn from watch figures** shows the stored
  `learned_routing`, saves it alone on the click, and shows **✓ Saved** beside it.

Trap: the Discord webhook URL is the credential, because anyone who holds it can post to the
channel. Its input stays a masked field on the Notifications tab, off the API keys tab.

Trap: the effort select stays usable for an agent with an empty `models` list. The effort levels
come from the CLI, so a broken model list must not remove the effort control.

### `renderers-panel.test.tsx`

Covers `components/RenderersPanel.tsx` ([Renderers](../15-dashboard.md#renderers)).

- One card per renderer, the built-in one first, with its status chip, GPU verdict and the device
  Chromium got.
- Each button sends its request, and an API refusal shows on that renderer's card.
- A new name saves on Enter or blur and says so. Escape and **Cancel** drop it, whether **Cancel**
  is clicked or reached by Tab and pressed. Tabbing on past **Cancel** keeps the name.
- The panel polls every 3 seconds while a GPU test is outstanding and every 20 seconds otherwise.
- **Add renderer** shows the token and the host command once and forgets both on close.
- A response of the wrong shape is not drawn as a renderer list.

Trap: the host command in the dialog does not contain the token. The script asks for it, which keeps
the token out of the renderer machine's process list and shell history.

### `costs-panel.test.tsx`

Covers `components/CostsPanel.tsx`, the settings page's Costs tab. Each model names the source of
its rate or says it has none, the last successful sync and a failed sync are both shown, only a
manual rate offers **Reset**, and a reset offers an **Undo** that sets the same rates again.

Trap: a price is typed per million tokens and sent per token.

### `auto-pilot-panel.test.tsx`

Covers `components/AutoPilotPanel.tsx` and `lib/autoPilot.ts`
([Auto Pilot](../15-dashboard.md#auto-pilot)).

- The whole warning is always on screen.
- Every change saves itself. A change that widens what Auto Pilot acts on opens a confirmation
  that names how many videos are approved at once. Nothing is sent until it is confirmed, and
  Cancel puts the switch back.
- A refused change shows its reason and puts the panel back to what is stored.
- An edit made while an earlier save is on its way survives that save's answer.
- Enter followed by blur on the gap sends one save and keeps its outcome. Switching the gap's unit
  only changes how it reads, and a fraction of an hour is accepted.
- **Cancel** in the confirmation keeps a change still on its way on screen. A number typed back to
  its value clears its refusal. A gap being typed is not replaced when another save answers.
- Only accounts that are allowed and connected are offered.
- The gap shows in hours and is sent in minutes. At the in-progress limit the tab says why nothing
  new starts.

Trap: a response that is not a configuration (a proxy error, another suite's fetch mock) must not
render as "off, no domains", because the next change on that view would overwrite the real
configuration.

Trap: an account chosen earlier that is not offered any more stays visible and ticked. Hidden, it
could not be removed, and every save would send it again.

Trap: the periodic refresh changes only the in-progress count, so a number being typed survives it.

### `socials-page.test.tsx`

Covers `app/socials/page.tsx` ([Publishing surfaces](../15-dashboard.md#publishing-surfaces)).

- Accounts are grouped by platform, and the count reflects only the enabled ones.
- An allowlisted account that is gone upstream is flagged and can still be unticked, which is the
  one way to clean a stale entry out.
- Connect runs one at a time and falls back to a link when the browser blocks the tab.
- A tick says "✓ Saved" beside the account. A refused tick shows the reason there, leaves the box
  as it was and raises no page banner. The status sits outside the box's label.

Trap: saving sends account ids only. Display data is read live on every load, and a stored username
would be a second copy that goes stale.

Trap: the Connect tab opens inside the click, because a popup blocker allows `window.open` only
then. The URL cannot be fetched ahead, because its `state` is single-use.

### `analytics-page.test.tsx`

Covers `app/analytics/page.tsx`, the **Videos** tab.

- The totals count published videos, and each publication has its own row.
- Platform and account filters go to the API, from the menus and from a clicked graph bar.
- An unreported metric renders a dash and sorts below a real 0. The watch columns do the same, a
  share above 100% is shown as reported, and the legend says what a dash means.
- The Watch time tab's panel mounts when its tab opens.
- When the account-name lookup fails, the page shows the id with the platform and still filters.
- The table renders 50 rows and adds 50 when its end comes into view of the table's own scroll box.
  A browser with no `IntersectionObserver` gets every row.

Trap: the page arms its scroll observer in an effect that runs after the rows are in the document.
The lazy-row tests wait for a live observer (`liveObserver`) before they read or fire it. A test that
takes the observer as soon as a row is on screen fails now and then on a busy machine.

### `analytics-charts.test.tsx`

Covers `components/AnalyticsCharts.tsx`. Bars run highest first, scaled against the largest.
Clicking a bar sets the filter and clicking the selected bar clears it. A month where views fell
keeps its negative figure and draws no height.

Trap: an entry with nothing reported comes last as a dash with no bar. An empty bar would claim that
nobody watched.

### `watch-time-panel.test.tsx`

Covers `components/WatchTimePanel.tsx`, the Analytics page's **Watch time** tab.

- The first request names no account and the select shows the account the API answered for.
  Picking an account sends its id.
- Changing **Group by** redraws the table from the same response.
- The **Group by** list is the response's list of groupings, and a group whose `key` is the empty
  string ("Not recorded") gets a row like any other.
- A group under the response's `min_group` is tagged `TOO FEW` and still listed.
- A figure only some of a group's videos report shows how many, with `too few` under the
  threshold, and a figure none reports is a dash.
- An error answer, and an answer of another shape, show an error line.
- After a pick that fails, the table of the account shown before is gone, and it returns when that
  account is picked again.

Trap: a measure with `n` of 0 has a null median. Formatting it as a number would show 0, which says
that nobody watched.

### `spend-card.test.tsx`

Covers `components/SpendCard.tsx`, the Analytics page's **Spend** tab.

- Unpriced calls are called out beside the total. The ElevenLabs pool shows when the key can read
  it, labelled as the billing period, and recorded credits show otherwise.
- A backwards or half-empty custom range is flagged and not sent, and the previous range's figures
  are hidden.

Trap: a preset is sent by name, and the label shows the days the API returns. The card sends no
dates of the browser's own, because `TimeZoneProvider` is UTC until the host zone arrives
([Time](../15-dashboard.md#time)).

### `archive-page.test.tsx`

Covers `app/archive/page.tsx`. The page asks the API for archived videos only and lists them most
recently archived first. A deleted video keeps its publication links and its views summed across
platforms, which is how analytics outlive the files.

### `logs-page.test.tsx`

Covers `app/logs/page.tsx`. Records render in the order the API returned them, the service and
level options come from the response, the filters go on the query string and refresh is on demand
with no polling.

Trap: an API error shows as an error. Rendered as an empty list, it would read as "no logs".

## Components

### `action-pane.test.tsx`

Covers `components/ActionPane.tsx`, [Quick Actions](../15-dashboard.md#quick-actions), and the
pickers on its rows.

- Rows are grouped by status in pipeline order, and a pill hides its group. With every status
  filtered out the pane says no actions match and keeps the pills.
- [Voice](../15-dashboard.md#voice-picker): a voice in `voice_conflicts` is disabled with the
  reason, and a voice that left the roster is listed as itself, disabled.
- Script profile: a held profile that is not offered stays visible and can be cleared.
- [Agent, model and effort](../15-dashboard.md#agent-model-and-effort-pickers): a changed agent
  swaps in its own models, and all three are greyed while no agent can run the video. An untouched
  approval sends `""` for the effort.
- [Visual style](../15-dashboard.md#visual-style-picker): the picker starts on Freestyle, its first
  option, and an untouched approval sends `freestyle`. A Freestyle video shows the label Freestyle
  followed by the canvas once the agent chose one, and plain Freestyle before. A page that passes no key
  state leaves Illustrated enabled.
- [Mascot](../15-dashboard.md#mascot-picker): the picker is hidden when nothing can be picked.
  Mascots are disabled with the reason unless the GPU is working, and while the GPU status has not
  loaded. `mascot_id` travels with `approve-topic` only when the picker shows. Choosing Cartoon 3D
  or Under the Hood clears and locks the picker and sends an empty mascot.
- [Inserts](../15-dashboard.md#inserts): the picker starts on the video's setting, `approve-topic`
  carries `insert_mode` only when it was changed, and Cartoon 3D and Freestyle lock it on None with
  the reason as its hover text.
- **Agent picks**: on a roster with a described voice, a `TOPIC_PROPOSED` row with no voice
  starts on an **Agent picks** option with an empty value. Approving it untouched sends no voice.
  Picking a voice and then **Agent picks** again sends an empty `voice_id`. A row with its own
  voice, a roster nobody described and a `SCRIPT_READY` row never offer the option.
- A refused approval (`onAction` resolving `false`) brings the row back so the pick can be changed.
- A `TOPIC_PROPOSED` row shows the topic's angle on one line with the full sentence as its tooltip,
  and the angle's kind and score in the meta line. A topic with none reads **No angle**, an unscored
  angle shows a dash, and rows at later statuses show neither.
- Every picker is found by its caption (`getByLabelText`), which proves the caption is the control's
  accessible name.
- Past `TOPIC_PROPOSED` a row names the video's formula beside its profile, by its label once the
  names load. A list with no formula on any video shows none and makes no request for the names.
- The [Allow 3D](../15-dashboard.md#allow-3d) switch at Topic Proposed shows for a Freestyle video, on the
  style field's caption line, and hides once a style is picked. The style picker keeps its name. The approval carries `allow_3d` only when it was changed, never with a
  picked style, and never for a switch that was already on, also after the GPU has gone.

Trap: a picker's shown value is recomputed on every render. A value captured at mount shows one
voice and sends another when `/settings` answers late.

Trap: at `TOPIC_PROPOSED` an untouched approval sends no `voice_id`. Sending the shown voice pins
the install default over the voice the video got from its domain.

Trap: an untouched mascot picker re-sends a held, still-pickable mascot, even with the GPU not
usable. Stripping it would remove the mascot from a video nobody edited.

### `video-modal.test.tsx`

Covers `components/VideoModal.tsx`, [the video window](../15-dashboard.md#the-video-window).

- **Reject Topic** fires at once. **Request Revision** opens the dialog, posts the comment and then
  fires the revise action.
- The Script tab renders segmented and legacy flat scripts, and shows pronunciation and pause
  markup as the authored words. An audio tag is hidden, and other bracketed text stays visible.
- The Video tab plays `/stream/<project_id>/<id>.mp4` whatever `video_path` holds.
- The Actions block carries the same pickers as a Quick Actions row, under the same rules. The
  mascot cases cover its caption, the GPU gate, the `approve-topic` payload and the lock for Cartoon
  3D and Under the Hood.
- At `TOPIC_PROPOSED` the voice select starts on **Agent picks** when a voice is described and the
  video has none, with no **No voice set** entry beside it. At `SCRIPT_READY` it never offers it.
- While `voice_info.agent_picks` is true the read-only Voice row reads **Agent picks** and the
  model and speed rows are hidden.
- Once the pickers are gone, their values show read-only. The Voice and Voice model rows come from
  `voice_info` and are hidden while the voice picker is up.
- At Script Ready the **Voice speed** select shows the video's speed and names the voice's own as
  **Voice default**. **Approve Script** sends `voice_speed` only when it was changed, and `null`
  for the voice default. After voicing, Details shows the speed voiced, marked "(voice default)"
  when the video has none of its own.
- The frozen style row carries a preview eye for the style the video uses, and none for Freestyle.
- [Inserts](../15-dashboard.md#inserts): at the topic the picker starts on the video's setting, an
  untouched approval sends no `insert_mode`, and a style that takes no inserts locks it on None and
  gives the held choice back with another style. A Freestyle video locks it on None with Freestyle's
  reason as the hover text. Past the topic the Inserts row names the insert
  styles with the scene config's count and seconds and the reason under it, or None when a person
  turned inserts off. On the Script tab a segment marked `insert` shows an Insert mark with the
  style's name, or its id when the list lacks it, beside its beat.
- The Rendered by and Render time rows show the last render's renderer with GPU or CPU, fall back to
  the renderer id when no name was recorded, and are hidden on a video with no render recorded.
- A scheduled video says when it goes out, in the zone it was picked in. **Cancel schedule** calls
  the API after a confirm, and the window offers no Delete.
- The Publishing Results tab lists a published post's counts and watch figures, with "not reported"
  in words where the platform gave none. A post with no snapshot shows one line saying so, and a
  failed target shows no figures.
- The [Allow 3D](../15-dashboard.md#allow-3d) switch at the topic follows the same rules as on the
  Quick Actions row, and the choice held under a picked style comes back with Freestyle. After the topic,
  the **3D** row says allowed, allowed with no GPU working, or allowed with 3D scenes drawn, and a video
  in a picked style has no such row.

Trap: the component stays mounted between videos. A pick made for one video (agent, effort, voice)
must be forgotten when another opens, or the second video's approval writes it.

Trap: the picker label cases are scoped to the Actions block, because a read-only row elsewhere in
the window carries the same caption.

Trap: `publishingEnabled` defaults to off, so a page that does not fetch settings cannot publish.

### `video-modal-delete.test.tsx`

Covers the video window's Delete action: it is offered at the deletable statuses only, fires once
after a confirm and deletes nothing on cancel. An archived video shows the Archived badge.

### `video-modal-switch-formula.test.tsx`

Covers the video window's **Formula** picker, **Formula** and **Why this formula** rows and
**Switch to …** button, and `lib/scriptFormulas.ts`
([The formula](../15-dashboard.md#the-formula)).

- At `TOPIC_PROPOSED` the picker offers Auto and every formula with experimental ones marked,
  starts on the formula the video holds, and is absent after the topic.
- The approval carries `formula_choice` when the person changed it, `""` when they put the video
  back on Auto, and no `formula_choice` when they left the picker alone.
- After the topic the formula reads as the word Auto followed by its name for Auto's pick, and as
  its name alone for a person's choice.
  An approved topic with no pick reads "Auto (not yet chosen)", and a video scripted before
  formulas existed shows no formula row.
- A pick shows its reason and runner-up. The switch is offered only at `SCRIPT_READY` with a
  runner-up, posts to `/switch-formula` after a confirm, does nothing when the confirm is declined,
  and shows the server's refusal. The refusal is cleared when the window shows another video.
- `videoFormulaLabel` reads the pick ahead of the stored script's formula, and `formulaOptions`
  keeps a held formula the list does not know selectable.
- A pick whose `formula_evidence` is set shows its line under the reason, and one made without
  figures shows none.

Trap: the approval sends `formula_choice` only when it changed. Sent on every approval, a held
formula that the installed version dropped would be refused and block the approval.

### `formula-evidence.test.ts`

Covers `lib/scriptFormulas.ts::formulaEvidenceLine`, the **Why this formula** line on what the
install's watch figures said ([Learned routing](../08-scripting-and-voice.md#learned-routing)).

- An empty or unreadable record shows nothing.
- A pick that leaned on the figures names the formula and the videos and accounts behind it. A
  worse, even, mixed or thin standing each says the figures were read and how they came out.
- A trial pick says it is one. The formula's id stands in while the names have not loaded.

Trap: the record is the server's JSON. A record the page cannot read shows no line, because a
line made up from a broken record would tell the person a pick leaned on figures it never read.

### `video-modal-freestyle.test.tsx`

Covers the video window on a Freestyle video ([The idea](../15-dashboard.md#the-idea)).

- A Freestyle video that has an idea shows an Idea block with its opening, middle and payoff as
  three lines. No idea, an empty one, text that is not JSON and an idea with a line missing show no
  block.
- A video that still holds `style_pick`, `style_reason` and `style_runner_up` shows no reason, no
  runner-up and no **Switch to …** button, makes no `switch-style` request, and reads its style as the
  plain label. A Freestyle video marked `scenes` reads Mixed scenes.
- The Inserts row of a Freestyle video says it takes none.

Trap: a record written before 3.0 can carry a pick, a reason and a runner-up, and nothing serves the
switch route any more. Rendering them would offer a button that fails.

### `video-modal-domain.test.tsx`

Guards the **Domain** row in the video window's details
([The video window](../15-dashboard.md#the-video-window)). The video record carries only `project_id`, so
the modal looks the name up in the projects list.

- A curriculum video shows its domain's name.
- An unknown domain or a failed lookup shows the id, never a blank row.
- A video of another strategy, or with no domain, shows no row.

### `video-modal-script-record.test.tsx`

Covers `components/ScriptRecord.tsx` on the video window's Script tab and `lib/scriptFormulas.ts`
([The video window](../15-dashboard.md#the-video-window)).

- A script with a record shows its formula and opening type by their labels, the three openings
  with the one in use marked, and every warning.
- A script with no record shows the segments and nothing else, and makes no request for the names.
- The ids are shown when the names cannot be loaded, and for an id the list does not know.
- A segment shows its `beat` label only when it has one.
- At `SCRIPT_READY` each opening not in use has **Use this opening**, which posts its index to
  `/switch-opening` after a confirm, does nothing when the confirm is declined, and shows the
  server's refusal. Past `SCRIPT_READY` and on an archived video the block holds no control.

### `video-modal-topic-angle.test.tsx`

Covers `components/TopicAngle.tsx` on the video window's Topic tab and `lib/angles.ts`
([The video window](../15-dashboard.md#the-video-window)).

- A topic with an angle shows the sentence, the kind's label and the score, and a dash for an angle
  with no score. The details panel repeats the score.
- At `TOPIC_PROPOSED` the angle can be edited or added. Save sends the sentence and the kind in one
  `PATCH` and reads the video again. A sentence with no kind, or over 300 characters, cannot be
  saved. An emptied sentence is saved as no angle.
- A refused save shows the API's reason and keeps the draft. Cancel drops it.
- Past `TOPIC_PROPOSED`, and on an archived video, there is no Edit button. An approved video with
  no angle shows no block and makes no request for the kinds.
- The kind's id is shown, with its underscores opened, when the kinds cannot be loaded, and the
  editor then says why no kind can be chosen.
- The sentence is counted and sent as the API stores it: whitespace collapsed, in code points.
- **Approve Topic** is disabled while the editor is open and comes back on Cancel. The editor
  closes, and releases Approve, when the video leaves `TOPIC_PROPOSED` or the block goes away. A
  draft and the hold survive switching to another tab and back.
- A sentence with no kind says the kind is needed and marks the picker invalid; an over-long one
  marks the text box invalid.

### `video-modal-segment-voices.test.tsx`

Covers the Script tab's voice per segment
([Voice picker](../15-dashboard.md#voice-picker)).

- At `SCRIPT_READY`, with a second voice on the roster, each segment has a picker whose first option
  is the video's voice. A voice the API lists as unable to speak the segment is disabled with the
  reason as its title.
- A pick sends a `PATCH` holding only `segment_voices`, and a refusal shows its message.
- With one voice on the roster there is no picker. After `SCRIPT_READY` a segment's own voice is
  shown by name.

### `video-modal-retry-agent.test.tsx`

Covers **Retry agent**, `lib/videoStatus.ts::isAgentStuck` and the board card's STUCK tag. The
control is offered for a stuck video that is not archived, posts to `agent-retry` and refetches the
video.

Trap: a stuck video sits at an agent status, where the window otherwise shows no Actions block, so
the block's own condition must admit a stuck video.

### `video-modal-retry-publish.test.tsx`

Covers **Retry publishing** and `lib/videoStatus.ts::canRetryPublish`
([`POST /videos/<id>/publish/retry`](../14-publishing.md#post-videosidpublishretry)).

- The control is offered for a `FAILED` video that has publication rows. It is not offered for a
  failed render, an archived video or an install with publishing off.
- It refreshes in place when the server adopted a live post, and opens the Publish dialog when
  nothing was live.

### `video-modal-mark-published.test.tsx`

Covers **Mark as published**, `lib/videoStatus.ts::canMarkPublished` and the window's handling of
late responses ([A partial publish](../14-publishing.md#a-partial-publish)).

- The control is offered at `PARTIALLY_PUBLISHED` only, with publishing switched off too, because
  it is the only way out of that status.
- Confirming sends a `PATCH` guarded by `onlyIfCurrentStatus`.
- Only the newest response for the video on screen lands, and a failed refresh clears the rows.

Trap: confirming hands the video to retention, which dates from the first successful post, so a
partial publish older than `retention_days` loses its file on the next pass. The dialog carries a
download link, and Confirm stays disabled until the publication rows have loaded.

Trap: without the numbering of refreshes, a retry that finishes after the next video opened swaps
the window back to the old video.

### `publish-dialog.test.tsx`

Covers `components/PublishDialog.tsx`.

- The dialog offers only allowlisted, still-connected accounts and refuses to publish with no
  target or an empty title.
- It prefills the title and description the agent wrote, and opens on the video's own title when
  that call fails.
- Scheduling: the timezone defaults to the browser's, and nothing is sent until a date and a time
  are picked.

Trap: publishing cannot be undone. No account is ticked in advance, and on reopen the dialog drops
the previous video's selection, metadata and schedule.

Trap: the body carries the wall time and the zone, and the API converts
([Scheduling a post](../14-publishing.md#scheduling-a-post)). The dialog sends no UTC instant,
because the API owns daylight saving.

Needs: a zone named as the browser's CLDR list names it. The scheduling case uses `Asia/Calcutta`,
which the tz database calls `Asia/Kolkata`.

### `revise-dialog.test.tsx`

Covers `components/ReviseDialog.tsx`. The dialog sets an inline width narrower than the video
window beneath it and uses a shrinkable grid column, so a long title cannot widen it. **Send** stays
disabled until there is non-blank text.

### `cost-breakdown.test.tsx`

Covers `components/CostBreakdown.tsx`, the video window's cost card
([Components](../15-dashboard.md#components)). ElevenLabs shows as credits, unpriced calls are
counted and not shown as `$0`, and a video with no recorded usage says so. A line from the user's
own speech server is labelled **Own speech server** and reads as `$0.00`: it is free, so it is not
called unpriced and carries no credits. The ElevenLabs line keeps its label and its credits beside
it.

Trap: a shared agent session shows this video's share beside the whole session, and the total adds
the share. Adding whole sessions counts one session once for every video in its batch.

Trap: the Agent row case asserts one element per model name and its `nowrap`, because happy-dom
cannot see a wrapped line. A joined string breaks after a hyphen in the narrow sidebar.

### `kanban-board.test.tsx`

Covers `components/KanbanBoard.tsx` column placement. `PARTIALLY_PUBLISHED` has no column of its
own and is folded into Published through `extraStatuses`. A status with neither does not appear on
the board.

### `kanban-card.test.tsx`

Covers `components/KanbanCard.tsx` and `lib/utils.ts::scoreLabel`.

- The display name is the short title and falls back to the topic.
- An unscored video (score 0, which only the New Video page creates) reads as a dash.
- Only a `SCHEDULED` card shows a post time, in the zone it was picked in.
- A `PARTIALLY_PUBLISHED` card is tagged PARTIAL, because it shares the Published column.

### `summary-strip.test.tsx`

Covers `components/SummaryStrip.tsx`. In Pipeline sums the eight in-flight statuses, `SCHEDULED`
included, and leaves out the checkpoint statuses. Published counts `PARTIALLY_PUBLISHED` too.

### `mining-sources.test.tsx`

Covers `components/MiningSources.tsx` and `canonicalYouTubeUrl`, the panel's copy of the API's URL
rule ([Mining sources](../05-http-api.md#mining-sources)). The accepted forms come back as
`https://www.youtube.com/watch?v=<id>`, and **Add** does not add a second spelling of a listed
video.

Trap: the rule is copied so that the button lights only for what the API will store. The API still
validates.

### `voice-preview-button.test.tsx`

Covers `components/VoicePreviewButton.tsx`.

- A second click replays the cached sample without a fetch. One button shows play or pause and
  follows the audio's own events.
- A change of voice, model or speed fetches a new sample, and a slow response for a model that is
  not selected any more is dropped.
- A model is sent in a JSON body with its `Content-Type`, because the proxy refuses a body without
  one.
- A voice id with a dot (`Emily.wav`), a space or a slash reaches the proxy as one encoded path
  segment, so it cannot change the route. The proxy's own test (`proxy-route.test.ts`) pins that each
  segment stays one segment upstream: a voice id holding a slash, `?` or `#` would otherwise send
  the authenticated request to another route. A handler given a `.` or `..` segment answers
  `400`. A browser resolves such a segment before it sends the request, so the roster refuses a
  voice id of only dots when it is saved. Neither the button's label nor its title mentions credits
  or ElevenLabs, because a preview of a server voice costs nothing.

### `timezone-provider.test.tsx`

Covers `components/TimeZoneProvider.tsx` ([Time](../15-dashboard.md#time)). A valid IANA zone and
label are accepted. A missing field, a human label in the zone slot, a non-ok response and a
rejected fetch each degrade to UTC.

### `topbar-version.test.tsx`

Covers the top bar's [version badge](../15-dashboard.md#version). It shows the version the API
reports and renders nothing when the version is unavailable. It is polled, so it picks up a new
version after an upgrade and drops the version while the API is down.

Trap: a wrong version in a bug report is worse than none, so the badge has no fallback text.

Needs: the disk-usage figure fetches first, so the sequenced mocks answer `/storage` separately
(`besideDiskUsage`).

### `disk-usage.test.tsx`

Covers `components/DiskUsage.tsx` ([Disk usage](../15-dashboard.md#disk-usage)).

- The popup says "not measured yet" without a host snapshot and "unknown" for a figure Docker
  could not give.
- With two or more old images, the old-image line and both totals carry "≥".
- The component renders nothing on a `404`, another body shape or a network error, because a wrong
  figure misleads more than none.

### `update-banner.test.tsx`

Covers `components/UpdateBanner.tsx` ([Update check](../15-dashboard.md#update-check)).

- The banner names both versions and links the release and the upgrade guide with `noopener`. It
  renders nothing for no update, a failed request or a link that is not `https://`, and does not
  check on `/login`.
- ✕ hides that version for later page loads, and a newer version brings the banner back. When
  storage throws, the dismissal lasts for the page.

## Routes and helpers

### `save-status.test.tsx`

Covers `lib/saveStatus.tsx` and the action on `components/Toast.tsx`
([The settings page](../15-dashboard.md#the-settings-page)).

- A save shows saving, then saved, and the saved mark clears after three seconds. A refusal keeps
  its reason.
- Only the newest save for a field sets its outcome, so an older answer arriving last does not
  replace it. Clearing every status leaves a save still in flight alone.
- `SavesProvider` sums the states, asks before the browser tab closes only while something is
  saving, and drops a field's state when its component goes away, except a save still on its way,
  which stays counted until it is over.
- The write queue starts each write after the one before has answered, a failed one included.
- A toast's action runs once and closes the toast, and the toast stays long enough to be clicked.

Trap: a field unmounted mid-save must report itself gone, or the page would say "Saving…" and
block leaving for good.

### `proxy-route.test.ts`

Covers [`app/api/proxy/[...path]/route.ts`](../15-dashboard.md#dashboardappapiproxypathroutets),
the route every dashboard API call goes through.

- Without a valid session the answer is `401` and Flask is not called. Every upstream call carries
  the API token.
- Responses are not cached.
- A `POST` or `DELETE` whose `Sec-Fetch-Site` is not `same-origin` is a `403`, and a body that is
  not JSON is a `415`. A missing header, any `GET` and a bodiless `POST` pass.

Trap: a `401` from Flask becomes a `502` that names the fix. Relayed as a `401`, it sends the
browser to `/login` in a loop.

Trap: the query string must reach Flask. A dropped `?status=PUBLISHED` returns every video, which
looks like a fault in the page.

Trap: an empty form `POST` is a `415`, because a form always sends a `Content-Type`. The guard
exists because `SameSite=Strict` does not stop a page on another port or a sibling subdomain
([Cross-site request forgery](../15-dashboard.md#cross-site-request-forgery)).

### `stream-route.test.ts`

Covers [`app/stream/[...path]/route.ts`](../15-dashboard.md#dashboardappstreampathroutets), on a
real temporary directory tree with only the session mocked.

- Access: no session is a `401` before the filesystem is touched. A `..` escape, a symlink that
  leads outside the root, a directory, a FIFO and any extension other than `.mp4` and `.mp3` are
  each a `404`.
- A directory swapped for a symlink between `realpath` and `open` is a `404`, by the descriptor's
  `/proc/self/fd` path on Linux and by device and inode with `process.platform` set to `darwin`.
- The file handle is closed on an abort, a cancelled body and a `304`.
- The body is a stream. Single ranges, invalid ranges, `If-None-Match` and `If-Range` follow the
  route's rules.

Trap: the filesystem is real because the defects are filesystem behaviour (a symlink followed by
`open`, a FIFO that blocks it), which a mocked `fs` cannot show.

Trap: `O_NOFOLLOW` guards only the last path component, so the descriptor check is what refuses a
swapped directory. The swap runs inside a wrapped `open()` so that the race is deterministic.

Trap: an `ETag` built from size and mtime alone survives a same-size re-render with its mtime
restored, and the browser replays the old video.

Needs: `mkfifo` on the path, and a filesystem with symlinks.

### `mascot-sheets-route.test.ts`

Covers [`app/mascot-sheets/[...path]/route.ts`](../15-dashboard.md#dashboardappmascot-sheetspathroutets),
the authenticated image relay.

- No session is a `401`, and Flask is not asked.
- Only `<id>/versions/<n>/sheets/<turn|feels|act>` is served, and any other path is a `404` before
  Flask is asked. Ids follow the Python `MASCOT_ID_RE`, underscores included.
- Only `image/png` and `image/jpeg` are relayed. A `401` from Flask is a `502`, so the browser is
  not sent to `/login`.

### `external-style-preview-route.test.ts`

Covers [`app/external-style-previews/[...path]/route.ts`](../15-dashboard.md#dashboardappexternal-style-previewspathroutets),
the authenticated relay of an installed external style's preview.

- No session is a `401`, and Flask is not asked.
- Only `<ext id>/preview.mp4` and `<ext id>/preview.webp` are served. A built-in style's id, another
  file, a traversal and a path of the wrong length are a `404` before Flask is asked.
- The request carries the API token, the file passes through, a `404` from Flask stays a `404`, and a
  file of another type is a `502`.

### `auth-routes.test.ts`

Covers the login and logout routes ([Signing in](../15-dashboard.md#signing-in)), on the real
`next/server`.

- The password goes to Flask with the API token, and only a `200` sets the cookie. The backoff
  passes through as `429` with its `Retry-After`.
- Both routes refuse a request that is not `same-origin` with `403` and a non-JSON body with `415`.

Trap: Flask refusing the dashboard's token (`unauthorized`) is a `502`. Shown as a wrong password,
it would hide a broken install behind a login error.

### `middleware.test.ts`

Covers `middleware.ts`. A page load with no session cookie is redirected to `/login` with its path
and query in `next`, and a request with the cookie passes.

Trap: the middleware checks only that the cookie is present, and the proxy, stream and mascot-sheet
routes verify the signature. The matcher leaves out the API routes, `/stream`, `/mascot-sheets`,
Next's assets and `/login`, so that a `fetch()`, a `<video>` or an `<img>` gets a `401` from its
route and never the login page's HTML.

### `session.test.ts`

Covers `lib/session.ts` and `lib/sessionCookie.ts`.

- A forged, expired or `alg: none` token does not verify, and a missing `session_secret` fails
  closed.
- Rotating `session_secret` signs every browser out, which is how `--set-password` does it. Both
  secrets are read on every call, so a rotation needs no restart.
- `safeNext` keeps the post-login redirect same-site.

Trap: the cookie is `Secure` only when the browser came over HTTPS. Always `Secure`, it would make
sign-in over plain HTTP on a LAN impossible.

### `update-check-route.test.ts`

Covers `app/api/update-check/route.ts` ([Update check](../15-dashboard.md#update-check)).

- Without a session the answer is `401`, and neither the API nor GitHub is called.
- `develop`, an API that sends no `github_repo` and a malformed repository never reach GitHub. An
  unreachable API or GitHub answers "no update".

Trap: the installed version is read on every request while GitHub's list stays cached, so the banner
clears as soon as an upgrade lands.

### `update-check-lib.test.ts`

Covers `lib/updateCheck.ts`, the update check's decision layer.

- Only a newer stable release is offered. Versions compare by SemVer precedence, so an install on
  `2.1.0-rc.1` is offered `2.1.0`, and `develop` is offered nothing.
- `isRepo` accepts only a bare `owner/name`, because the value goes into a URL.
- GitHub's list is asked at most once in 2 hours, and a failure keeps the last good list and is
  retried after 15 minutes. The request carries a `User-Agent`, which GitHub requires.

Trap: the newest release is chosen by version. GitHub lists by creation date, so a later patch to an
older line comes first in the list.

Trap: a prerelease is recognised by its tag as well as by GitHub's flag, because a release can be
published without the flag.

### `domains-lib.test.ts`

Covers `lib/domains.ts`, the Topics page's helpers for a domain's defaults
([The Topics page](../15-dashboard.md#the-topics-page)).

- `domainChips` returns a chip for each default the domain sets and none for one it leaves blank.
  An effort with no agent reads as Automatic with that effort.
- `domainAgentOptions` offers Automatic (or the label the caller gives the blank option, as the
  research picker does) and the live agents. `domainModelOptions` names the model a
  blank choice resolves to.
- `domainDefaults` reads a missing `default_insert_mode` as Auto, and `domainChips` gives the
  Inserts setting a chip only when it is None.
- `domainDefaults` reads a missing `default_allow_3d` as off, and `domainChips` gives Allow 3D a chip
  only when it is on and the domain's style is none or Freestyle.

Trap: a stored value the lists do not offer keeps its chip and its option, labelled removed,
unavailable, uninstalled or not installed, and the option is disabled. Dropping it would show a
domain as using the install defaults while the API still holds the value.

### `allow3d.test.ts`

Covers `lib/allow3d.ts` ([Allow 3D](../15-dashboard.md#allow-3d)).

- `allow3dGate` opens only while a GPU is working and counts a status not loaded yet as closed.
  `allow3dOn` reads the API's 1 as on. `allow3dApplies` is true for Freestyle only, and for no style
  where the caller says a blank means Freestyle (a domain).
- `allow3dDisabled` and `allow3dNote`: an off switch is disabled with its reason while no GPU works. An on
  switch stays enabled and says videos are drawn in 2D until a GPU works.
- `allow3dPayload` sends the switch only when it was changed, and nothing with a picked style.
- `allow3dRowText` has no row for a video that is not Freestyle, and otherwise says off, allowed, allowed
  with no GPU, allowed and drawn in 2D, or allowed with 3D scenes.

Trap: a switch that is already on is never sent again. Sending it with every approval would have the
API refuse the approval of a video whose GPU has gone since.

### `allow-3d-switch.test.tsx`

Covers `components/Allow3DSwitch.tsx` ([Allow 3D](../15-dashboard.md#allow-3d)).

- It is a switch named Allow 3D that reports a click. Its compact form shows a checkbox and "3D" and keeps
  the reason in the hover text.
- It cannot be turned on while the GPU is not working or its status has not loaded, and says why.
- One that is on stays clickable after the GPU has gone, so a person can turn it off.

### `inserts.test.ts`

Covers `lib/inserts.ts` ([Inserts](../15-dashboard.md#inserts)).

- `styleHostsInserts` follows the pack's `inserts.host`: false for Freestyle through its own row, and
  for a stored `auto` read as Freestyle, true for no style, for a style the list lacks and before the
  list loads. `insertsLockedReason` names the style that locks the picker, and Freestyle's reason says
  the agent draws every scene itself.
- `parseInsertStyles` reads the stored JSON text, takes a list as it is, and reads text that is not
  a list as undecided.
- `insertsRowText` puts a person's None first, then a main style that takes none (Freestyle, and a
  Freestyle video that settled on Cartoon 3D), then Not decided yet for a mixed-scenes video at the topic, then the
  insert styles' names with the scene config's count and seconds. A mixed-scenes video can still
  host inserts, since it has no pack of its own.

Trap: `insert_styles` is `""` while the agent has not decided and `"[]"` once it decided on none.
Reading both as an empty list would show None on a video whose inserts are still to be chosen.

### `agents-lib.test.ts`

Covers `lib/agents.ts`, the rules `ActionPane` and `VideoModal` share
([Agent, model and effort pickers](../15-dashboard.md#agent-model-and-effort-pickers)).

- `agentOptions` offers only live agents and shows a video's own uninstalled agent disabled.
- A changed agent carries its own default model and never a model from the previous agent's list.

Trap: only `topicApprovalPayload` pins a model. On every other action `agentPicksPayload` sends
only what was touched, whether or not the agent list loaded, so a slow `GET /agents` cannot move a
video to another agent.

### `voices-lib.test.ts`

Covers `lib/voices.ts` ([Voice picker](../15-dashboard.md#voice-picker)). `topicVoicePayload`
carries a voice only when one was picked. `shownVoice` is the pick, else the video's own voice, else
the install default. `voiceMissing` detects a voice with no roster entry, so the picker can list it.
`voiceLabel` names a speed only when it is not 1.00, and `segmentVoiceConflict` reads the API's
per-segment conflicts.

`agentPicksVoice` is true for a roster with a second voice and a description. `voiceOpen` is true
for a `TOPIC_PROPOSED` video with no voice on such a roster, and `shownVoice` is then empty. A
video with its own voice, a video past the topic stage, a topic that kept an old script and a
roster nobody described all keep the voice they showed before, so a picker never reads **Agent
picks** over a voice that was chosen.

### `visual-styles.test.ts`

Covers `lib/visualStyles.ts` ([Visual-style picker](../15-dashboard.md#visual-style-picker)).

- `styleGroups` lists Freestyle, then the 2D, 3D and insert styles, each group in pack order, from the
  pack fields `dimension`, `role` and `needs.gpu`. A style whose pack needs an OpenAI key or a GPU,
  and every insert style, cannot be picked, with the reason. A style an older API sends without a
  dimension or role counts as a 2D main style. Low-Poly Skit, a 3D style with `needs.gpu` false, carries no GPU tag and can be picked with no GPU. `previewableRows` is the order the preview window
  steps through, and `previewUrls` names the served files, the relay route for an external style. An
  external style whose package the API reports broken cannot be picked and shows the API's reason.
- `videoStyleId` names the style a frozen video's preview plays: the pack it is in, or Cartoon 3D on
  a Freestyle video that settled on that renderer, and none for Freestyle, a mixed-scenes video or a
  stored `auto`.
- `styleLabel` names a pack by its label and falls back to Freestyle for nothing, with or without the
  list, and for a stored `auto` (also a literal "auto" in memory). A built-in style that a release
  removed reads as its name with "(removed)", with or without the list, because a published video
  keeps such a style. Any other value it does not know shows as itself. `normalizeStyle` reads `auto`
  as `freestyle`.
- `parseIdea` reads the three lines of a stored idea, drops other keys, and returns `null` for
  nothing, for text that is not JSON and for anything but an object of three non-blank lines.
- `illustratedAvailable` reads the masked `openai_api_key`, where `""` means unset, so the key
  never reaches the browser.
- `cartoon3dAvailable` is true only while the GPU probe says working, and `styleGroups` tells an
  untested GPU apart from a missing one.
- Before the list loads, a picker offers only the value it holds, and a label shows the raw id.
- `videoStyleLabel` reads a pack as its plain label, also where an earlier version picked it, a
  Freestyle video as Freestyle with its canvas once the agent chose one, and a mixed-scenes video as
  Mixed scenes with its canvas. A Freestyle video that settled on Cartoon 3D reads as Cartoon 3D.

`packStyles.ts` builds the style list from the real pack files in `tubematic_core/style_packs/`, and
`vitest.setup.ts` makes `useVisualStyles()` return it in every test, so no test holds its own copy
of the list. It carries each pack's `inserts` block (Freestyle's row as `public_list` serves it, first, with no
inserts) but no `role`: the
picker tests mark the insert styles themselves, from `INSERT_IDS`, the packs whose role is insert, so
a new insert pack lands in the Inserts group without a test edit.

Trap: settings and GPU status that have not loaded count as available, so the API gives the refusal
and a page that loads neither does not grey an option out wrongly.

### `style-picker.test.tsx`

Covers `components/StylePicker.tsx` ([Visual-style picker](../15-dashboard.md#visual-style-picker)).

- The button names the chosen style with its EXP and GPU tags. The list shows the 2D, 3D and insert
  groups, with the GPU tag only on a style that needs a GPU.
- A click picks a row and closes the list. An insert style, or one the install cannot make, is never
  picked, and its reason shows. A "No style" row, where the caller asks for one, picks `""`.
- Keyboard: arrows and Home move, typing jumps to a name, Enter picks.
- The eye opens the preview without picking: the muted loop and poster from `/style-previews/`, Prev
  and Next, and **Use this style**, which picks and closes. An insert or an unavailable style shows
  its preview, says why, and offers no **Use this style**.
- The preview lists the style's kind and scope with their sentences, and shows nothing for a style the API sends without them.
- An installed external style carries the EXTERNAL tag, and its preview plays from
  `/external-style-previews/`.
- The arrows step through styles, except while the player's own controls have focus.
- `StylePreviewButton` opens a frozen style's preview without a way to pick it, and renders nothing
  for a style with no preview.

`stylePickerHelpers.ts` drives the picker the way a person does (open the list, click a row) for
every page test that picks a style.

### `visual-styles-provider.test.tsx`

Covers `components/VisualStylesProvider.tsx`: it fetches `GET /visual-styles` once and shares the
list, and stays `null` when the API fails, so pickers fall back to the value they hold.

### `mascots-lib.test.ts`

Covers `lib/mascots.ts` ([Mascot picker](../15-dashboard.md#mascot-picker)).

- `mascotGate` is open only while the GPU is working.
- `mascotOptions` keeps a held mascot that is still pickable selectable. One that is not pickable
  shows as unavailable and is never read as None.
- `approvalMascot` sends no mascot for Cartoon 3D, or for a style the served list marks `mascot:
  false`; with the list not loaded it leaves the pick to the API.

Trap: the gate fails closed while the GPU status has not loaded, the opposite of the visual-style
rule. An untouched picker could otherwise send a mascot the API refuses.

### `renderers-lib.test.ts`

Covers `lib/renderers.ts`, the rules behind the Renderers panel and the board's banner
([Renderers](../15-dashboard.md#renderers)).

- `rendererStatus` lets the first thing that stops a renderer taking work win: disabled, then
  credential expired, then needs upgrade, then offline.
- The GPU verdict is read from the renderer's probe only.
- `nothingCanRender` is raised when a video is queued and no renderer is enabled, online, on this
  version and holding an unexpired credential. A busy renderer still counts.
- `formatRenderDuration` reads seconds, minutes and hours, and gives a dash for a time that was not
  reported.

Trap: `nothingCanRender` judges credential expiry by the same rule and the same `now` as the status
chip, so a card that says credential expired cannot keep the banner down.

### `video-status.test.ts`

Covers `lib/videoStatus.ts`: `canDelete`, `deleteVideo` and `patchVideo`. An archived video is
refused at any status, and `patchVideo` names a lost status race as a conflict and passes any other
refusal on in the API's words.

Trap: `DELETABLE_STATUSES` is asserted equal to the full allowed set, with no status missing or
extra, because the set is copied from the API
([Copied constants](../15-dashboard.md#copied-constants)).

### `video-modal-utils.test.ts`

Covers the two `/stream` URL builders in `lib/utils.ts`. `videoStreamUrl` builds a render's URL
from the video's own domain id and video id, each encoded as one path segment, under `default_proj`
when there is no domain (where the render gateway stores the file). `videoToStreamUrl` rewrites the
`/output_videos/…` path a voice preview comes back with.

Trap: `videoStreamUrl` never reads `video_path`. A row that names another video's file must not play
that file.

### `datetime.test.ts`

Covers `lib/datetime.ts` ([Time](../15-dashboard.md#time)).

- `formatDate`, `formatDateShort`, `formatDateTime` and `formatClock` use the zone they are given
  and return a dash for unparseable input.
- A timestamp stored with no zone designator is read as UTC.
- The scheduling helpers `formatScheduled`, `wallClock` and `addDays`.

Trap: the suite runs with `TZ=UTC` and asserts a non-UTC zone in the same file, which proves the
explicit `timeZone` argument does the work and no host default does.

### `palette-contrast.test.ts`

Covers the secondary text tokens in `app/globals.css`. The test parses the stylesheet and computes
WCAG contrast ratios.

- `--dim` and `--mute` each clear AA (4.5:1) on `--bg`, `--panel` and `--panel-2`.
- The order `ink > ink-2 > dim > mute` holds, so secondary text cannot be brightened until it
  competes with primary text.
- Every `--muted-foreground` declaration is `var(--dim)`, so the shadcn token cannot drift from the
  palette.

Trap: the secondary tokens are used at 10 and 11px, where contrast matters most.
