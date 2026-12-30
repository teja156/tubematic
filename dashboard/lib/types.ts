export type VideoStatus =
  | "TOPIC_PROPOSED"
  | "TOPIC_APPROVED"
  | "TOPIC_REJECTED"
  | "SCRIPT_READY"
  | "VOICING"
  | "VOICE_READY"
  | "RENDER_QUEUED"
  | "RENDERING"
  | "VIDEO_READY"
  | "VIDEO_APPROVED"
  | "REVISION_REQUESTED"
  | "SCHEDULED"
  | "PUBLISHING"
  | "PUBLISHED"
  | "PARTIALLY_PUBLISHED"
  | "FAILED";

export type Strategy = "curriculum" | "trending" | "mining" | "manual";
export type ProjectStatus = "active" | "paused";
/** Which visual style a video is produced in: "freestyle" (no style: the agent
 *  draws the whole video) or the id of a style pack. The list is data (tubematic_core/style_packs/), served
 *  by GET /visual-styles, so this is a plain string. */
export type VisualStyle = string;

/** One row of GET /visual-styles. `available` and `unavailable_reason` are the
 *  API's answer when the list was fetched; pickers recompute availability from
 *  `needs` against the settings and GPU status each page loads fresh. */
export interface VisualStyleInfo {
  id: string;
  label: string;
  experimental: boolean;
  canvas: "dark" | "light" | null;
  needs: { openai_key: boolean; gpu: boolean };
  /** False for a style whose videos take no mascot (Cartoon 3D, Under the Hood); absent means true. */
  mascot?: boolean;
  available?: boolean;
  unavailable_reason?: string;
  /** The picker's group (TMDEV-226): "2d" or "3d"; null for Freestyle. Absent from an older API. */
  dimension?: "2d" | "3d" | null;
  /** Stem of /style-previews/<stem>.mp4 and .webp; null for Freestyle. */
  preview?: string | null;
  /** One line under the preview: what the style is for. */
  tagline?: string;
  /** What the style is: how a video of it is authored ("free", "template", "world") and how many
   *  kinds of topic it was built for ("narrow", "medium", "broad"), each with the label and the
   *  sentence the preview window shows. null for Freestyle and for an insert style; absent from an
   *  older API. */
  kind?: "free" | "template" | "world" | null;
  kind_label?: string;
  kind_note?: string;
  scope?: "narrow" | "medium" | "broad" | null;
  scope_label?: string;
  scope_note?: string;
  /** True for an installed external style package (TMDEV-252), drawn by code from outside the
   *  release. Absent from an older API means a built-in style. */
  external?: boolean;
  /** "insert" for a style used only as scenes inside another style: listed apart and never
   *  offered as a video's style. Absent (an API without inserts) means a main style. */
  role?: "main" | "insert";
  /** Whether a video in this main style may carry insert scenes, and the transition into
   *  and out of them. Absent on an insert style and from an API without inserts. */
  inserts?: { host: boolean; transition?: string };
}
/** Which renderer Freestyle settled on (videos.resolved_renderer): "" until the agent chose. */
export type ResolvedRenderer = "" | "dom" | "cartoon_3d";
export type CommentAuthor = "human" | "agent";
export type ScriptProfileStatus = "PENDING" | "GENERATING" | "READY" | "FAILED";
export type MascotStatus = "PENDING" | "BUILDING" | "IN_REVIEW" | "READY" | "FAILED";

export interface ScriptSegment {
  id: string;
  voice: string;
  visual: string;
  /** The formula beat this segment belongs to, when the writer labelled it. */
  beat?: string;
  /** A roster voice that speaks this segment instead of the video's voice
   *  (TMDEV-216). Absent means the video's voice. Dropped on write when equal
   *  to the video's voice, but a later change of the video's voice can make
   *  it equal, which reads the same as absent. */
  voice_id?: string;
  /** The insert style the script marked this segment for (TMDEV-224); absent on
   *  a segment drawn in the video's main style. */
  insert?: string;
}

/** One of the three openings the writer drafted for a script. `kept` marks
 *  the one the script uses; `note` says why another was dropped. */
export interface ScriptHook {
  type: string;
  text: string;
  kept: boolean;
  note?: string;
}

/** One finding of the advisory script checks. */
export interface ScriptWarning {
  id: string;
  message: string;
}

export interface Voice {
  name: string;
  voice_id: string;
  /** The model this voice speaks with (TMDEV-121): an ElevenLabs model, or any
   *  other name for a voice spoken by the user's own speech server, which is
   *  sent that name as the request's model. There is no install-wide model:
   *  the model, and so the markup a script may use, follows the voice. */
  model_id: string;
  /** ElevenLabs speed (TMDEV-216). Absent means 1.0; only models in
   *  NATIVE_SPEED_MODELS honour it natively; on any other model the recording is stretched to it. */
  speed?: number;
  /** What the voice suits, in a person's words (TMDEV-268). The agent picks a
   *  video's voice and each character's voice by it. Absent means none. */
  description?: string;
}

export interface VoiceInfo {
  /** The video's own voice, else the install default; kept when it has left
   *  the roster, so a removed voice still shows as its id. */
  voice_id: string;
  /** The roster name, or "" when the voice is no longer on the roster. */
  name: string;
  /** The model the latest voicing call used (model_voiced true), else the
   *  voice's current roster model — before voicing, or for a video voiced
   *  before usage was recorded. "" when neither is known. */
  model_id: string;
  model_voiced: boolean;
  /** True while nobody chose the voice and the agent will pick it with the
   *  script (TMDEV-268): voice_id and name are then only the install default. */
  agent_picks?: boolean;
  /** The other voices this video's segments name (TMDEV-216), in script
   *  order; name and model are "" for one no longer on the roster. */
  other_voices?: { voice_id: string; name: string; model_id: string }[];
  /** The voice's roster speed, which the Script Ready picker offers as "Voice default" (TMDEV-227). */
  roster_speed?: number;
  /** Before voicing, the speed the voicing will use (the video's own voice_speed, else
   *  roster_speed); once voiced, the speed the audio was made at, null for a video voiced
   *  before it was recorded. */
  speed?: number | null;
}

export interface Comment {
  id: number;
  video_id: string;
  author: CommentAuthor;
  content: string;
  created_at: string;
}

export interface Video {
  id: string;
  project_id: string | null;
  title: string | null;
  topic: string;
  strategy: Strategy;
  producibility_score: number;
  status: VideoStatus;
  script: string | null;
  script_segments?: ScriptSegment[] | null;
  /** Exact text sent to ElevenLabs (respell/lexicon applied); '' until voiced.
   *  Optional so existing object literals stay valid — nothing renders it yet. */
  tts_text?: string;
  /** Which installed agent runs this video, assigned at creation; null means
   *  the default agent. Optional for the same reason as tts_text above. */
  agent_id?: string | null;
  /** Per-video model for that agent; '' uses the agent's own default
   *  (models[0]). The API rejects a value outside the agent's model list.
   *  Optional for the same reason as tts_text above. */
  agent_model?: string;
  /** Per-video effort level for that agent; '' uses the agent's own effort.
   *  One of AGENT_EFFORTS (lib/agents.ts). Frozen after TOPIC_PROPOSED like
   *  agent_model. Optional for the same reason as tts_text above. */
  agent_effort?: string;
  /** Which script profile the script is written in; '' means the script-writing
   *  skill's own generic style. Optional for the same reason as tts_text. */
  script_profile_id?: string;
  /** The register chosen at the topic checkpoint, frozen after it. "freestyle"
   *  means no style: the agent draws the whole video. Optional for the same reason as tts_text:
   *  older object literals stay valid. */
  visual_style?: VisualStyle;
  /** The mascot chosen at the topic checkpoint, frozen after it; '' means none.
   *  Optional for the same reason as tts_text. */
  mascot_id?: string;
  /** What Freestyle settled on, written once by the agent at scene-config time.
   *  '' until it has. Meaningless unless visual_style is "freestyle". */
  resolved_visual_style?: string;
  resolved_renderer?: ResolvedRenderer;
  /** Set only on videos from before 3.0: "scenes" under Freestyle is a mixed-scenes
   *  video; a style id equal to visual_style is a video the old Auto picked a style for. */
  style_pick?: string;
  /** The video's idea under Freestyle: a JSON string {"opening","middle","payoff"}, '' when none. */
  idea?: string;
  /** What the frame judges decided for the video that was queued: "passed", "handed_over" (they
   *  failed it three times and it was rendered for a person to see), or '' for a video queued
   *  before the judges existed. */
  judge_verdict?: string;
  /** What the topic gives the video's opening: one sentence, its kind (an id
   *  from GET /angle-kinds) and how strong the agent scored it, 0-10 with 0 =
   *  unscored. '' and 0 when the topic has no angle: a person's own topic, or
   *  one filed before 2.2.0. A person edits the sentence and the kind at
   *  Topic Proposed only. Optional for the same reason as tts_text. */
  angle?: string;
  angle_kind?: string;
  angle_score?: number;
  /** What the agent recorded with the script: the formula it follows ('' =
   *  none on record, which every script written before 2.2.0 reads as), the
   *  type of the opening it uses, the three openings drafted, and the script
   *  checks' findings. The lists are [] when there is nothing.
   *  Optional for the same reason as tts_text. */
  formula_id?: string;
  hook_type?: string;
  hook_alternatives?: ScriptHook[] | null;
  script_warnings?: ScriptWarning[] | null;
  /** The formula decision made before the script. formula_choice: the
   *  formula a person chose for the video ('' = Auto), settable at the topic.
   *  formula_pick: the formula the script is written in ('' = not decided
   *  yet, which every video scripted before 2.2.0 also reads as); the
   *  person's choice when there is one, else Auto's. formula_runner_up: the
   *  one that came second, offered as a switch at Script Ready.
   *  formula_reason: one sentence on why. Optional for the same reason as
   *  tts_text. */
  formula_choice?: string;
  formula_pick?: string;
  formula_runner_up?: string;
  formula_reason?: string;
  /** What this install's watch figures said when the formula was picked:
   *  JSON written by the server, or '' when the pick was made without them
   *  (read by lib/scriptFormulas.ts::formulaEvidenceLine). Optional for the
   *  same reason as tts_text. */
  formula_evidence?: string;
  /** The video's last successful render (TMDEV-206): the renderer's id and
   *  its name at the time ('' = no render recorded, which every video
   *  rendered before 2.2.0 reads as), whether it rendered on the GPU (1/0),
   *  and the Remotion run in seconds as the renderer measured it (0 = not
   *  reported). Optional for the same reason as tts_text. */
  last_render_renderer_id?: string;
  last_render_renderer_name?: string;
  last_render_on_gpu?: number;
  last_render_seconds?: number;
  /** Scheduled agent sessions in a row that left this video at the status
   *  they found it at (TMDEV-129). Reset by any progress. Optional for the
   *  same reason as tts_text above. */
  agent_no_progress_count?: number;
  /** When the poller stopped dispatching this video after too many sessions
   *  without progress; null while it is not stuck. A human status change or
   *  Retry agent clears it. */
  agent_stuck_at?: string | null;
  voice_file_path: string | null;
  timeline_path: string | null;
  scene_config_path: string | null;
  video_path: string | null;
  /** When the video's files were deleted (manually or by retention) and the
   *  row archived; null/absent while live. GET /videos omits archived rows
   *  unless asked with ?archived=only. An archived row keeps its status. */
  archived_at?: string | null;
  /** When a scheduled post goes out, UTC ISO; '' when not scheduled. Only
   *  meaningful while status is SCHEDULED (TMDEV-133). */
  scheduled_at?: string;
  /** The IANA zone the schedule was picked in, for showing it back in that
   *  zone rather than the host's. */
  scheduled_timezone?: string;
  video_version: number;
  gemini_feedback: string | null;
  /** True when `gemini_feedback` above is only a preview. List endpoints clip
   *  it (the stored review is uncapped and every row ships in a list payload);
   *  `GET /videos/<id>` always returns it whole and sets this false. */
  gemini_feedback_truncated?: boolean;
  /** @deprecated Retired as a read path by TMDEV-83 — a video can be live on
   *  several platforms at once and one TEXT column cannot hold four URLs. The
   *  column and its writers are deliberately left in place (dropping it is a
   *  one-way ALTER, and removing update_video's kwarg would change an MCP
   *  signature). Read video_publications instead. */
  youtube_url: string | null;
  voice_id: string;
  /** The voice this video will be voiced with — its own voice_id, else the
   *  install default — or '' when neither is in the roster. Before the script
   *  exists the agent may still pick another (voice_info.agent_picks). */
  effective_voice_id?: string;
  /** Roster voices whose model cannot speak this video's script, keyed by
   *  voice_id, with the reason. Computed by the API with the same check that
   *  refuses such a voice with a 409, so a picker that disables these can
   *  never disagree with the server. Empty for an unscripted video. */
  voice_conflicts?: Record<string, string>;
  /** Per segment id, the roster voices that cannot speak that segment's
   *  markup, with the reason (TMDEV-216): what the Script tab's segment
   *  picker greys out. Only at SCRIPT_READY, on single-video responses. */
  segment_voice_conflicts?: Record<string, Record<string, string>>;
  /** The voice and model for the modal's read-only rows (TMDEV-147). Only on
   *  single-video responses (GET/PATCH /videos/<id>), never in a list. */
  voice_info?: VoiceInfo;
  /** The video's own voice speed (TMDEV-227), 0.9 to 1.25; null = each voice's roster speed. */
  voice_speed?: number | null;
  /** The Inserts setting chosen at the topic checkpoint and frozen after it
   *  (TMDEV-224): "auto" lets the agent add short insert scenes where they help,
   *  "none" forbids them. Optional for the same reason as tts_text. */
  insert_mode?: "auto" | "none";
  /** The insert styles the agent decided on, as the API stores them: '' while
   *  undecided, else a JSON list of style ids ("[]" = none). Read it through
   *  lib/inserts.ts::parseInsertStyles. */
  insert_styles?: string | string[];
  /** One sentence on that decision. */
  insert_reason?: string;
  /** Freestyle's Allow 3D switch (TMDEV-272), chosen at the topic and frozen after
   *  it: 1 lets the agent draw the video in 3D, 0 keeps it 2D. Read it through
   *  lib/allow3d.ts::allow3dOn. Absent from an older API. */
  allow_3d?: number | boolean;
  /** 1 once a 3D scene of a Freestyle video was accepted. Written by the MCP server. */
  drawn_in_3d?: number | boolean;
  /** What the scene config holds of inserts; null before one is written. Only
   *  on single-video responses. */
  insert_summary?: InsertSummary | null;
  created_at: string;
  updated_at: string;
  comments?: Comment[];
}

export interface InsertSummary {
  count: number;
  seconds: number;
  styles: string[];
}

export interface Project {
  id: string;
  name: string;
  description: string;
  is_curriculum_seed: number; // SQLite integer: 0 or 1
  status: ProjectStatus;
  created_at: string;
  /** Register this domain's CURRICULUM videos start in; '' means the domain
   *  has no preference. Deliberately not the same as "freestyle": Freestyle
   *  is a style a video can hold (no style, the agent draws it), this is the absence of a
   *  domain-level preference. Videos filed here by trending/mining/manual ignore it. */
  default_visual_style?: VisualStyle | "";
  /** The voice every new video filed into this domain starts with, whatever
   *  its sourcing mode; '' means the install default. Changing it never
   *  touches videos already filed. */
  default_voice_id?: string;
  /** The script profile this domain's CURRICULUM videos start with, like
   *  default_visual_style; '' means none. Changing it never touches videos
   *  already filed. */
  default_script_profile_id?: string;
  /** The mascot new videos here start with: '' = the install default,
   *  "none" = no mascot even if the install has a default. */
  default_mascot_id?: string;
  /** The agent every new video filed into this domain starts on, whatever its
   *  sourcing mode; '' means Automatic (the video is dealt an agent by
   *  weight). A video can still be moved at a checkpoint. */
  default_agent_id?: string;
  /** One of that agent's models; '' means the agent's own default. */
  default_agent_model?: string;
  /** One of AGENT_EFFORTS; '' means the agent's own level. Needs no agent. */
  default_agent_effort?: string;
  /** The script formula every new video filed into this domain is written
   *  in, whatever its sourcing mode; '' = Auto. Changing it never touches
   *  videos already filed. */
  default_formula_id?: string;
  /** The Inserts setting every new video filed into this domain starts with
   *  (TMDEV-224); absent from an older API, which reads as "auto". */
  default_insert_mode?: "auto" | "none";
  /** Freestyle's Allow 3D switch for the domain's new videos (TMDEV-272): 1 or 0.
   *  Absent from an older API, which reads as off. */
  default_allow_3d?: number | boolean;
  /** How many topics the domain may ever hold, 25–750 (100 by default). */
  topic_cap?: number;
  /** Every video ever filed into the domain, archived and rejected included —
   *  unlike the board's counts. Derived by the API, never stored. */
  topic_count?: number;
  /** topic_count has reached topic_cap: research files nothing more here
   *  (manual submissions still go through). Derived, never stored. */
  expired?: boolean;
}

export interface ScriptProfile {
  id: string;
  name: string;
  status: ScriptProfileStatus;
  source_urls: string[];
  error: string;
  attempt_count: number;
  /** Deleted-but-still-referenced. The list endpoint omits archived rows, so
   *  this is only ever true on a by-id fetch. */
  archived: boolean;
  created_at: string;
  updated_at: string;
  /** Only returned by GET /script-profiles/<id>; the list payload omits both,
   *  since the markdown is a whole style guide per row. */
  markdown?: string;
  corpus_summary?: string;
}

/** One sheet image URL per sheet, API-relative ("/mascots/..."); map with
 *  mascotSheetUrl before use as an <img src>. */
export type MascotSheets = Partial<Record<"turn" | "feels" | "act", string>>;

export interface MascotVersion {
  version: number;
  change_request: string;
  created_at: string;
  approved_at: string;
  has_code: boolean;
}

/** GET /mascots (list) and GET /mascots/<id> (adds versions and change_request). */
export interface Mascot {
  id: string;
  name: string;
  description: string;
  based_on: string;
  status: MascotStatus;
  approved_version: number;
  agent_id: string;
  agent_model: string;
  agent_effort: string;
  attempt_count: number;
  error: string;
  created_at: string;
  updated_at: string;
  builtin: boolean;
  archived: boolean;
  /** Approved and not archived: the only mascots a picker may offer. */
  pickable: boolean;
  draft_version: number | null;
  sheets: { approved: MascotSheets | null; draft: MascotSheets | null };
  versions?: MascotVersion[];
  change_request?: string;
}

export type Stats = Partial<Record<VideoStatus, number>>;

export interface Settings {
  pipeline_paused: boolean;
  gemini_review_enabled: boolean;
  /** Render crash/timeout retry cap. Since VQA-7 this covers renders only —
   *  the AI review loop has its own ai_review_max_loops. */
  max_render_retries: number;
  ai_review_model: string;
  ai_review_fps: number;
  ai_review_max_loops: number;
  max_curriculum_per_run: number;
  max_trending_per_run: number;
  max_mining_per_run: number;
  research_pending_cap: number;
  max_research_runs_per_day: number;
  trending_sources: string[];
  elevenlabs_voices: Voice[];
  elevenlabs_voice_id: string;
  /** Scene images. OpenAI is the only image provider. */
  image_model: string;
  /** The Illustrated style's transparent cut-outs, from the same OpenAI
   *  image catalog as image_model. */
  character_model: string;
  render_timeout_secs: number;
  /** Kill a render whose progress counter has not moved for this long
   *  (TMDEV-179). Seconds, shown in minutes like render_timeout_secs. */
  render_stall_timeout_secs: number;
  /** Burn the "Made with tubematic.ai" mark into every render. Human-only:
   *  nothing in scene-config.json can switch it. */
  watermark_enabled: boolean;
  /** Mix sound effects under the narration when a video is submitted for
   *  rendering. On by default. Optional: an older API does not send it. */
  sound_effects_enabled?: boolean;
  /** Whether Auto may pick a script formula marked experimental. Off by
   *  default. Optional: an older API does not send it. */
  auto_experimental_formulas?: boolean;
  /** Whether formula routing reads this install's own watch figures. On by
   *  default. Optional: an older API does not send it. */
  learned_routing?: boolean;
  /** The mascot new videos start with unless their domain says otherwise;
   *  '' = none. Optional: an older API does not send it. */
  default_mascot_id?: string;
  /** The agent, model and effort the topic-research session runs on; ''
   *  everywhere = the default agent, its first model and its own effort.
   *  Optional: an older API does not send them. */
  research_agent_id?: string;
  research_agent_model?: string;
  research_agent_effort?: string;
  /** Pipeline sessions the cron supervisor runs at once (TMDEV-129); research
   *  and script profiles run beside them, outside this cap. 1..10. */
  max_concurrent_agent_sessions: number;
  /** How long one agent session may run before its process group is killed.
   *  Stored in seconds like render_timeout_secs, shown in minutes. */
  agent_session_timeout_secs: number;
  log_retention_days: number;
  /** Days after publishing before a PUBLISHED video's files are deleted and
   *  its row archived. 0 disables the sweep. */
  retention_days: number;
  /** Days after a FAILED or TOPIC_REJECTED video last changed before its files
   *  are deleted and its row archived (TMDEV-134). 0, the default, is off. */
  unpublished_retention_days: number;
  /** API keys (TMDEV-73). The server stores these raw and returns only a mask
   *  ("••••••••4f2a"), or "" when nothing is stored — a real key never reaches
   *  the browser. POSTing the mask back unchanged is a no-op, so the page can
   *  round-trip these fields safely; POSTing "" clears the key. */
  elevenlabs_api_key: string;
  /** The address of the user's own speech server (an OpenAI-style
   *  /v1/audio/speech, e.g. Chatterbox), "" when none. Plain text, not a secret. */
  speech_api_url: string;
  /** That server's Bearer key: a secret like elevenlabs_api_key, masked by the
   *  API, and optional since most such servers have no key. */
  speech_api_key: string;
  gemini_api_key: string;
  openai_api_key: string;
  youtube_transcript_api_key: string;
  postforme_api_key: string;
  /** Publishing to social platforms via postforme.dev (TMDEV-83). Off means
   *  VIDEO_APPROVED reads as terminal and every publishing affordance is
   *  hidden — a UI filter only; PUBLISHING/PUBLISHED stay in VideoStatus. */
  publishing_enabled: boolean;
  /** Discord notifications (TMDEV-5). The webhook URL is a credential — anyone
   *  holding it can post to that channel — so the server masks it exactly like
   *  the API keys above, and the same round-trip rules apply. Off in two
   *  independent ways: no URL, and no trigger enabled. */
  discord_webhook_url: string;
  notify_topic_proposed: boolean;
  notify_script_ready: boolean;
  notify_video_ready: boolean;
  notify_partially_published: boolean;
  notify_failed: boolean;
  /** Where the dashboard is reachable from wherever Discord is read, e.g.
   *  "http://192.168.1.20:3000". Blank means notifications carry no links —
   *  the container cannot know what hostname a human reaches it by. */
  dashboard_base_url: string;
  /** The operator's standing preferences for every video, as free text
   *  (TMDEV-117). Handed to the agent on every run, which applies only the
   *  parts that fit the stage it is in. "" means none. */
  user_preferences: string;
  /** Auto Pilot (TMDEV-139). Edited on its own tab through /autopilot, never
   *  through the settings form: the project list saves with it as one document. */
  auto_pilot_enabled: boolean;
  /** Minimum minutes between two posts on one account under Auto Pilot. */
  auto_pilot_gap_mins: number;
  /** Most videos in progress before Auto Pilot stops starting new ones; 0 means no limit. */
  auto_pilot_max_in_flight: number;
}

/** One (video, account) publish target (TMDEV-83). Replaces videos.youtube_url
 *  as the read path: one TEXT column cannot hold four platform URLs. */
export interface VideoPublication {
  id: string;
  video_id: string;
  platform: string;
  social_account_id: string;
  /** PENDING until postforme reports a result for this target, then PUBLISHED
   *  or FAILED. A video is PUBLISHED if ANY of its targets succeeded. */
  status: "PENDING" | "PUBLISHED" | "FAILED";
  post_url: string;
  error: string;
  published_at: string;
  created_at: string;
  updated_at: string;
  // The post's latest snapshot (TMDEV-212). Optional: an API from before it
  // answers without them, and a post nobody has read yet has them all null.
  views?: number | null;
  likes?: number | null;
  comments?: number | null;
  shares?: number | null;
  fetched_at?: string | null;
  avg_watch_secs?: number | null;
  watched_pct?: number | null;
  stayed_pct?: number | null;
  engaged_views?: number | null;
  reach?: number | null;
  saves?: number | null;
}

/** A group's figure for one measure: the median of the `n` videos that report
 *  it. `median` is null when none does. */
export interface WatchMeasure {
  median: number | null;
  n: number;
}

export interface WatchGroup {
  key: string;
  label: string;
  /** Every post in the group, whether or not it reports anything. */
  videos: number;
  avg_watch_secs: WatchMeasure;
  watched_pct: WatchMeasure;
  stayed_pct: WatchMeasure;
}

/** GET /analytics/watch-time: one account's watch figures, grouped each way. */
export interface WatchTime {
  accounts: { id: string; platform: string; videos: number }[];
  social_account_id: string;
  platform: string;
  videos: number;
  /** A group with fewer videos than this is too small to read. */
  min_group: number;
  dimensions: { id: string; label: string; groups: WatchGroup[] }[];
}

/** One metrics snapshot for one publication. A time series, not latest-only —
 *  history cannot be backfilled. Nulls mean "not reported", never zero. */
export interface VideoMetric {
  id: number;
  publication_id: string;
  fetched_at: string;
  views: number | null;
  likes: number | null;
  comments: number | null;
  shares: number | null;
}

/** A postforme account as the dashboard sees it — an allowlisted projection.
 *  postforme's own payload carries the channel's live OAuth tokens; the API
 *  strips them before this crosses the proxy. */
export interface SocialAccount {
  id: string;
  platform: string;
  username: string;
  profile_photo_url: string;
  status: string;
  /** Whether Tubematic may post to it. The stored list is an allowlist, not a
   *  mirror of what is connected to postforme. */
  allowed: boolean;
  /** False when it is allowlisted but no longer connected upstream. */
  available: boolean;
  /** False when postforme *rejects* a read of this account's feed. `feeds` is
   *  granted separately from posting at connect time, so an account can publish
   *  fine and yield no metrics at all — but true here does NOT prove analytics
   *  work: Instagram answers such a read with 200 and empty metrics rather than
   *  rejecting, so a feeds-less account reads as true. See pipeline.py
   *  `_feeds_available`. null = not checked (only allowlisted accounts are
   *  probed). */
  analytics?: boolean | null;
}

export interface PipelineStatus {
  paused: boolean;
  workable_count: number;
  proposed_count: number;
  video_counts: Stats;
  last_research_at: string | null;
  active_strategies: Strategy[];
  research_pending_cap: number;
  research_runs_today: number;
  max_research_runs_per_day: number;
  research_window_resets_at: string | null;
  pending_script_profiles: number;
  timezone: string | null;
  timezone_label: string;
  /** The installed Tubematic version, e.g. "1.0.1". Optional: an API predating
   * TMDEV-100 does not send it, and the top bar renders nothing in that case
   * rather than guessing. */
  version?: string;
  /** This project's GitHub repo, `owner/name`, from tubematic_core.version.GITHUB_REPO.
   * The update check (TMDEV-114) reads it here so the dashboard never spells it. */
  github_repo?: string;
}

export interface PatchVideoBody {
  status?: VideoStatus;
  title?: string;
  script?: string;
  video_version?: number;
  youtube_url?: string;
  gemini_feedback?: string;
  voice_id?: string;
  script_profile_id?: string;
  agent_model?: string;
  agent_effort?: string;
  visual_style?: VisualStyle;
  /** Per segment id, a roster voice_id or "" for the video's voice
   *  (TMDEV-216). Sent on its own, only at SCRIPT_READY. */
  segment_voices?: Record<string, string>;
  onlyIfCurrentStatus?: VideoStatus;
}

/** An installed agent CLI (e.g. Claude Code), from GET /agents. Rows are
 *  written only by the host-side installer, which validates `models` against
 *  the real binary — so the dashboard can pick the default agent, the weight,
 *  which listed model is the default and the effort level, but never add or
 *  remove models. `models[0]` is this agent's default model. */
export interface Agent {
  id: string;
  name: string;
  binary: string;
  run_path: string;
  install_scope: string;
  models: string[];
  /** This agent's default effort level, one of AGENT_EFFORTS (lib/agents.ts).
   *  Unlike `models`, editable here: the levels are fixed by the CLI rather
   *  than discovered per install, so there is nothing to validate against. */
  effort: string;
  is_default: boolean;
  /** Relative share of new videos assigned to this agent. */
  weight: number;
  verified_at: string;
  /** Set once the agent is uninstalled on the host; such rows are still
   *  listed and read-only. */
  archived_at: string | null;
  created_at: string;
  updated_at: string;
}

/** One structured log record from GET /logs (TMDEV-86).
 *
 * `ts` is UTC (written with a trailing Z) — the whole app stores UTC and
 * formats in the host's zone at display time. The context fields are optional
 * because a record only carries the ones its writer had. */
export interface LogRecord {
  ts: string;
  service: string;
  level: string;
  message: string;
  video_id?: string;
  profile_id?: string;
  request_id?: string;
  [key: string]: unknown;
}

export interface LogsResponse {
  records: LogRecord[];
  count: number;
  limit: number;
  /** Echoed by the API so the filter lists are not a second copy of the
   * server's allowlist that could drift from it. */
  services: string[];
  levels: string[];
}

// ── Costs (TMDEV-107) — GET /videos/<id>/costs, /usage/summary, /prices ──────
// Every dollar figure is an API list price; ElevenLabs is plan credits.

export interface CostLine {
  service: string;
  model: string;
  operation: string;
  calls: number;
  /** null when none of the calls were priced. */
  cost_usd: number | null;
  credits: number;
  unpriced_calls: number;
  estimated: boolean;
}

export interface AgentSessionCost {
  session_id: string;
  created_at: string;
  /** The video's status when the session started — what it was working on. */
  stage: string | null;
  operation: string;
  batch_size: number;
  models: string[];
  total_usd: number;
  share_usd: number;
  unpriced: boolean;
  estimated: boolean;
}

export interface VideoCosts {
  has_usage: boolean;
  lines: CostLine[];
  agent: {
    models: string[];
    share_usd: number;
    session_total_usd: number;
    shared: boolean;
    estimated: boolean;
    sessions: AgentSessionCost[];
  } | null;
  total_usd: number;
  credits: number;
  unpriced_calls: number;
}

export interface SpendSummary {
  since: string;
  /** Exclusive end of the window; null when open-ended. */
  until: string | null;
  /** Echoed only for a from/to request: the inclusive days and the zone they were cut in. */
  from?: string;
  to?: string;
  timezone?: string;
  total_usd: number;
  videos: number;
  research: number;
  agent_other: number;
  other: number;
  video_count: number;
  unpriced_calls: number;
  voice_credits: number;
  preview_credits: number;
  estimated: boolean;
  elevenlabs_pool: { tier: string | null; used: number; limit: number;
                     resets_at_unix: number | null } | null;
}

export interface ModelPrice {
  service: string;
  model: string;
  /** "manual" | "openrouter" | "litellm" | "built-in", or null when unpriced. */
  source: string | null;
  /** USD per token (per credit never — ElevenLabs is not priced). */
  rates: Record<string, number>;
  tiered: boolean;
  effective_from: string | null;
}

export interface PriceTable {
  models: ModelPrice[];
  unpriced: { service: string; model: string; calls: number }[];
  unit_kinds: string[];
  last_sync_attempt_at: string | null;
  last_sync_ok_at: string | null;
  last_sync_error: string | null;
}

/** One host NVIDIA GPU as onboarding listed it (TMDEV-178). */
export interface HostGpu {
  index: number;
  uuid: string;
  name: string;
  memory_mib: number | null;
  driver: string;
}

/** The worker's last GPU probe: Chromium's WebGL renderer string, judged
 *  against the configured GPU. Written only by the renderer. */
export interface GpuProbe {
  at: string;
  reason: string;
  configured: boolean;
  gpu: { uuid: string; name: string } | null;
  host_gpus: HostGpu[];
  renderer: string;
  vendor: string;
  ok: boolean;
  error: string;
  secs: number | null;
  smi: { name?: string; driver?: string; memory_mib?: number | null; error?: string } | null;
}

/** GET /render/gpu. `status` is "unknown" until the worker's first probe. */
export interface GpuStatus {
  status: "unknown" | "not_configured" | "working" | "not_usable";
  rendering_on: "gpu" | "cpu";
  configured: boolean;
  gpu: { uuid: string; name: string } | null;
  host_gpus: HostGpu[];
  probe: GpuProbe | null;
  requested_at: string | null;
  pending: boolean;
  waiting_for_render: boolean;
}

/** One GPU a renderer reported, from nvidia-smi on its machine. */
export interface RendererGpuDevice {
  name: string;
  uuid: string;
  memory_mb: number | null;
}

/** What a renderer's machine has, as the renderer last reported it. Empty
 *  until it has connected once. */
export interface RendererCompute {
  cpus?: number | null;
  memory_bytes?: number | null;
  gpus?: RendererGpuDevice[];
}

/** The renderer's last GPU probe, summarised: Chromium's WebGL renderer
 *  string and whether it named the configured GPU. */
export interface RendererGpuProbe {
  ok: boolean;
  configured?: boolean;
  error: string;
  renderer: string;
  name: string;
  at: string;
}

/** One entry of GET /renderers. Removed renderers are never listed. */
export interface Renderer {
  id: string;
  name: string;
  builtin: boolean;
  enabled: boolean;
  online: boolean;
  state: "idle" | "rendering";
  needs_upgrade: boolean;
  gpu_verified: boolean;
  last_heartbeat_at: string | null;
  current_video_id: string | null;
  current_video_title: string | null;
  last_error: string | null;
  credential_expires_at: string | null;
  version: string | null;
  gpu_probed: boolean;
  gpu_configured: boolean;
  gpu_error: string;
  compute: RendererCompute | null;
  gpu: RendererGpuProbe | null;
  probe_pending: boolean;
  /** The machine's host name, as the renderer reported it. */
  host?: string;
}

/** GET /renderers. `remote_enabled` is false until
 *  `onboard.py --step renderers` has published the render gateway's port. */
export interface RenderersList {
  remote_enabled: boolean;
  gateway_address: string;
  renderers: Renderer[];
}

/** POST /renderers/enrollments (201). The token is shown once, never again. */
export interface RendererEnrollment {
  token: string;
  expires_at: string;
  command: string;
}

/** GET /retention/backlog (TMDEV-134): the non-archived FAILED and
 *  TOPIC_REJECTED videos unpublished_retention_days would sweep, and the disk
 *  their mp4s and job dirs hold. Answered whether or not the key is on. */
export interface RetentionBacklog {
  failed: { count: number; bytes: number };
  rejected: { count: number; bytes: number };
}

/** GET /storage (TMDEV-192): disk Tubematic uses. `data` is measured by the API
 * itself; `host` is the host's snapshot of what no container can see (images,
 * container layers, the install folder), null until the host first writes it.
 * A host figure is null when Docker could not be read. */
export interface StorageUsage {
  data: {
    measured_at: string;
    items: { key: string; bytes: number }[];
    total_bytes: number;
  };
  host: {
    measured_at: string;
    images: { current_bytes: number; old_bytes: number; old_count: number } | null;
    containers_bytes: number | null;
    build_cache_bytes: number | null;
    install_bytes: number | null;
  } | null;
  total_bytes: number;
}
