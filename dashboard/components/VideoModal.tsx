"use client";

import { useEffect, useRef, useState } from "react";
import type { CSSProperties } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import type { Agent, GpuStatus, LogRecord, Mascot, LogsResponse, ScriptProfile, Video, VideoPublication, Voice } from "@/lib/types";
import { isScored, videoStreamUrl } from "@/lib/utils";
import { StatusBadge } from "@/components/StatusBadge";
import { ReviseDialog } from "@/components/ReviseDialog";
import { PublishDialog } from "@/components/PublishDialog";
import { PublicationFigures } from "@/components/PublicationFigures";
import { useTimeZone } from "@/components/TimeZoneProvider";
import { VoicePreviewButton } from "@/components/VoicePreviewButton";
import { AGENT_PICKS_LABEL, segmentVoiceConflict, shownVoice, speedLabel, topicVoicePayload, VIDEO_SPEED_OPTIONS, voiceConflict, voiceLabel, voiceMissing, voiceOpen } from "@/lib/voices";
import { LogList } from "@/components/LogList";
import { CostBreakdown } from "@/components/CostBreakdown";
import { formatDateTime, formatScheduled } from "@/lib/datetime";
import { canDelete, canMarkPublished, canRetryPublish, isAgentStuck, markPublished, patchVideo, retryAgent } from "@/lib/videoStatus";
import { platformLabel } from "@/lib/platforms";
import {
  AGENT_EFFORTS, type AgentPicks, agentChanged, agentLabel, agentOptions, agentPicksPayload,
  effectiveAgent, effortLabel, effortOptionLabel, initialEffort, isUsable, modelLabel,
  pickedAgent, resolvedModel, topicApprovalPayload,
} from "@/lib/agents";
import { routeLabel, styleLabel, videoStyleId, videoStyleLabel } from "@/lib/visualStyles";
import { StylePicker, StylePreviewButton } from "@/components/StylePicker";
import { MascotPicker } from "@/components/MascotPicker";
import { formatRenderDuration } from "@/lib/renderers";
import { approvalMascot, showMascotPicker, styleTakesMascot } from "@/lib/mascots";
import { useVisualStyles } from "@/components/VisualStylesProvider";
import { ScriptRecord } from "@/components/ScriptRecord";
import { formulaEvidenceLine, formulaLabel, formulaOptions, hasFormula, hasScriptRecord, videoFormulaLabel } from "@/lib/scriptFormulas";
import { useScriptFormulaNames } from "@/lib/useScriptFormulas";
import { TopicAngle } from "@/components/TopicAngle";
import { angleScoreLabel } from "@/lib/angles";
import { INSERT_MODE_OPTIONS, INSERTS_TITLE, insertMode, insertsLockedReason, insertsRowText, type InsertMode } from "@/lib/inserts";

interface VideoModalProps {
  video: Video | null;
  initialTab?: string;
  /** Open straight into the Request Revision dialog. Set by the Pipeline
   *  page's Revise buttons: that dialog is the only way a human comment is
   *  added, so a Revise click should land in it rather than one click short. */
  openRevise?: boolean;
  /** Agent choices already made on the Pipeline inbox row, handed over by its
   *  Revise button so they are not dropped on the way into the dialog. Seeds
   *  the pickers when the modal opens; absent means untouched. */
  initialPicks?: AgentPicks;
  // Optional: the Library page doesn't fetch the voice roster and renders this
  // modal without a picker — it only lists videos past both voice checkpoints.
  // PipelineClient and the Projects page (TMDEV-127) pass these.
  voices?: Voice[];
  defaultVoiceId?: string;
  /** READY script profiles only — a profile still building would be rejected
   *  by the PATCH, so offering it would present an invalid choice as valid. */
  scriptProfiles?: ScriptProfile[];
  /** Every agent row, uninstalled included — resolves the video's agent and
   *  the models and agents its pickers offer. undefined = not loaded (Archive
   *  omits it; the other pages until GET /agents answers): the read-only rows
   *  fall back to generic wording, the agent is shown rather than offered, and
   *  the picker says the list is not loaded rather than claiming no agent is
   *  installed. */
  agents?: Agent[];
  /** settings.publishing_enabled (TMDEV-83). False hides the publish
   *  affordance and makes VIDEO_APPROVED read as terminal. A UI filter only —
   *  PUBLISHING/PUBLISHED stay in VideoStatus and still render everywhere.
   *  Defaults false so a page that does not fetch settings (Library,
   *  Projects) simply does not offer publishing. */
  publishingEnabled?: boolean;
  /** False when no OpenAI key is stored: Illustrated is disabled in the style
   *  picker. Defaults true, unlike publishingEnabled — the API refuses the
   *  style without a key anyway, so the safe default is to let it say so. */
  illustratedAvailable?: boolean;
  /** GET /render/gpu, or null while unloaded: Cartoon 3D is disabled in the
   *  style picker unless the renderer's GPU is working. Null = available. */
  gpu?: GpuStatus | null;
  /** GET /mascots, for the TOPIC_PROPOSED Mascot picker. */
  mascots?: Mascot[];
  onClose: () => void;
  onAction: (videoId: string, action: string, video: Video, extra?: Record<string, unknown>) => void;
}

// Reduces a segment's voice text to the authored, on-screen word text, so
// authors see clean display text rather than markup. Mirrors
// _strip_non_spoken in mcp/server.py:
//   - <phoneme alphabet="..." ph="...">word</phoneme> -> the wrapped word
//   - <respell as="...">word</respell> -> the wrapped (authored) word, not
//     the "as" respelling — same "display keeps the authored word" contract
//     <phoneme> already has (TMDEV-26 follow-up)
//   - <ipa ph="...">word</ipa> -> the wrapped word, never the IPA (TMDEV-123)
//   - <break time="0.6s" /> and [pause] / [short pause] / [long pause] -> gone
function stripVoiceMarkup(text: string): string {
  return text
    .replace(/<phoneme\b[^>]*>([\s\S]*?)<\/phoneme>/gi, "$1")
    .replace(/<respell\b[^>]*>([\s\S]*?)<\/respell>/gi, "$1")
    .replace(/<ipa\b[^>]*>([\s\S]*?)<\/ipa>/gi, "$1")
    .replace(/<break\b[^>]*>/gi, " ")
    .replace(/\[\s*(?:short\s+|long\s+)?pause\s*\]/gi, " ")
    .replace(/\s{2,}/g, " ")
    .trim();
}

// The small mono caps a script segment's beat and insert mark are set in.
const SEGMENT_LABEL: CSSProperties = {
  fontFamily: "var(--mono)",
  fontSize: 9,
  textTransform: "uppercase",
  letterSpacing: "0.14em",
};

function MetaRow({ label, value }: { label: string; value: React.ReactNode }) {
  return (
    <div style={{ padding: "10px 0", borderBottom: "1px solid var(--border)" }}>
      <div
        style={{
          fontFamily: "var(--mono)",
          fontSize: 9,
          textTransform: "uppercase",
          letterSpacing: "0.14em",
          color: "var(--dim)",
          marginBottom: 4,
        }}
      >
        {label}
      </div>
      <div style={{ fontSize: 13, color: "var(--ink)", lineHeight: 1.4 }}>
        {value}
      </div>
    </div>
  );
}

// A caption above one action-block picker. A wrapping <label> so the caption
// is the control's accessible name too, not just text that happens to sit near
// it; readOnly values (the agent) have no control to name, so they get a div.
function PickerField({ label, readOnly, children }: {
  label: string;
  readOnly?: boolean;
  children: React.ReactNode;
}) {
  const Wrapper = readOnly ? "div" : "label";
  return (
    <Wrapper style={{ display: "block", flex: 1, minWidth: 0 }}>
      <span
        style={{
          display: "block",
          fontFamily: "var(--mono)",
          fontSize: 9,
          textTransform: "uppercase",
          letterSpacing: "0.14em",
          color: "var(--dim)",
          marginBottom: 4,
        }}
      >
        {label}
      </span>
      {children}
    </Wrapper>
  );
}

function ActionBtn({
  onClick,
  variant,
  children,
  fullWidth,
  disabled,
}: {
  onClick: () => void;
  variant: "primary" | "amber" | "ghost" | "danger";
  children: React.ReactNode;
  fullWidth?: boolean;
  disabled?: boolean;
}) {
  const styles: Record<string, string> = {
    primary:
      "bg-[#1de8a8]/10 hover:bg-[#1de8a8]/20 text-[#1de8a8] border border-[#1de8a8]/25 hover:border-[#1de8a8]/50",
    amber:
      "bg-amber-500/10 hover:bg-amber-500/20 text-amber-400 border border-amber-500/25 hover:border-amber-500/50",
    ghost:
      "bg-[#131325] hover:bg-[#1a1a2e] text-[#9a9ab8] hover:text-[#f0f0ff] border border-[#2a2a42]",
    danger:
      "bg-red-500/10 hover:bg-red-500/20 text-red-400 border border-red-500/25 hover:border-red-500/50",
  };
  return (
    <button
      onClick={onClick}
      disabled={disabled}
      className={`rounded px-4 py-2 text-sm font-medium transition-all duration-150 disabled:opacity-50 ${styles[variant]} ${fullWidth ? "w-full" : ""}`}
    >
      {children}
    </button>
  );
}

function MdContent({ children }: { children: string }) {
  return (
    <ReactMarkdown
      remarkPlugins={[remarkGfm]}
      components={{
        p: ({ children }) => (
          <p style={{ margin: "0 0 0.75em", lineHeight: 1.65, color: "var(--ink)", fontSize: 13 }}>
            {children}
          </p>
        ),
        strong: ({ children }) => (
          <strong style={{ color: "var(--ink)", fontWeight: 600 }}>{children}</strong>
        ),
        em: ({ children }) => (
          <em style={{ color: "var(--dim)", fontStyle: "italic" }}>{children}</em>
        ),
        code: ({ children, className }) => {
          const isBlock = className?.includes("language-");
          return isBlock ? (
            <code
              style={{
                display: "block",
                background: "var(--panel-2)",
                border: "1px solid var(--border-2)",
                padding: "10px 14px",
                fontFamily: "var(--mono)",
                fontSize: 12,
                color: "var(--green)",
                lineHeight: 1.6,
                overflowX: "auto",
                marginBottom: "0.75em",
              }}
            >
              {children}
            </code>
          ) : (
            <code
              style={{
                background: "var(--panel-2)",
                border: "1px solid var(--border-2)",
                padding: "1px 5px",
                fontFamily: "var(--mono)",
                fontSize: 11,
                color: "var(--green)",
              }}
            >
              {children}
            </code>
          );
        },
        pre: ({ children }) => (
          <pre style={{ margin: "0 0 0.75em", background: "none" }}>{children}</pre>
        ),
        ul: ({ children }) => (
          <ul style={{ margin: "0 0 0.75em", paddingLeft: 18, color: "var(--ink)", fontSize: 13 }}>
            {children}
          </ul>
        ),
        ol: ({ children }) => (
          <ol style={{ margin: "0 0 0.75em", paddingLeft: 18, color: "var(--ink)", fontSize: 13 }}>
            {children}
          </ol>
        ),
        li: ({ children }) => (
          <li style={{ marginBottom: 2, lineHeight: 1.55 }}>{children}</li>
        ),
        h1: ({ children }) => (
          <h1 style={{ fontSize: 15, fontWeight: 700, color: "var(--ink)", margin: "0 0 0.5em", borderBottom: "1px solid var(--border)", paddingBottom: 4 }}>
            {children}
          </h1>
        ),
        h2: ({ children }) => (
          <h2 style={{ fontSize: 13, fontWeight: 700, color: "var(--ink)", margin: "0.75em 0 0.4em", textTransform: "uppercase", letterSpacing: "0.06em", fontFamily: "var(--mono)" }}>
            {children}
          </h2>
        ),
        h3: ({ children }) => (
          <h3 style={{ fontSize: 12, fontWeight: 600, color: "var(--dim)", margin: "0.5em 0 0.3em" }}>
            {children}
          </h3>
        ),
        blockquote: ({ children }) => (
          <blockquote
            style={{
              borderLeft: "3px solid var(--amber)",
              paddingLeft: 12,
              margin: "0 0 0.75em",
              color: "var(--dim)",
              fontStyle: "italic",
            }}
          >
            {children}
          </blockquote>
        ),
        hr: () => (
          <hr style={{ border: "none", borderTop: "1px solid var(--border)", margin: "0.75em 0" }} />
        ),
        a: ({ children, href }) => (
          <a
            href={href}
            target="_blank"
            rel="noopener noreferrer"
            style={{ color: "var(--amber)", textDecoration: "underline", textDecorationColor: "rgba(245,166,35,0.4)" }}
          >
            {children}
          </a>
        ),
      }}
    >
      {children}
    </ReactMarkdown>
  );
}

// How much of the AI review the modal shows before "Read more". The review is
// stored and served uncapped (VQA-7 removed the must-fix limit, so a defective
// video can produce a long one), and a wall of markdown buries the rest of the
// panel.
const REVIEW_PREVIEW_CHARS = 700;

function isClipped(feedback: string | null | undefined): boolean {
  return (feedback?.length ?? 0) > REVIEW_PREVIEW_CHARS;
}

function clipReview(feedback: string | null | undefined): string {
  const text = feedback ?? "";
  if (!isClipped(text)) return text;
  // Cut at a paragraph break, not any newline. A single finding spans several
  // lines in _format_feedback's output ("- **type** @ time", an indented
  // description, then "Suggested fix:"), so cutting at "\n" can leave a bullet
  // with its body lopped off; "\n\n" matches the format's real boundaries.
  const slice = text.slice(0, REVIEW_PREVIEW_CHARS);
  const lastBreak = slice.lastIndexOf("\n\n");
  return (lastBreak > REVIEW_PREVIEW_CHARS / 2 ? slice.slice(0, lastBreak) : slice).trimEnd() + "\n\n…";
}

const reviewToggleStyle: CSSProperties = {
  marginTop: 8,
  fontFamily: "var(--mono)",
  fontSize: 10,
  letterSpacing: "0.08em",
  textTransform: "uppercase",
  padding: "5px 12px",
  border: "1px solid var(--border)",
  background: "var(--panel)",
  color: "var(--ink)",
  cursor: "pointer",
};

export function VideoModal({ video: seed, initialTab, openRevise = false, initialPicks, voices = [], defaultVoiceId = "", scriptProfiles = [], agents, publishingEnabled = false, illustratedAvailable = true, gpu = null, mascots = [], onClose, onAction }: VideoModalProps) {
  const visualStyles = useVisualStyles();
  const { timeZone, label: tzLabel } = useTimeZone();
  const [video, setVideo] = useState<Video | null>(null);
  // Formula names for the picker at the topic and for the labels after it.
  // Not asked for on a video that has no formula anywhere: a script written
  // before formulas existed shows nothing extra and costs no request.
  const formulaNames = useScriptFormulaNames(
    !!video && (video.status === "TOPIC_PROPOSED" || hasFormula(video) || hasScriptRecord(video)));
  const [reviseOpen, setReviseOpen] = useState(false);
  // null = untouched, like the agent picks below; the shown voice is derived
  // (see lib/voices.ts), so it follows the roster even when that answers late.
  const [pickedVoice, setPickedVoice] = useState<string | null>(null);
  // The video's speed picked at Script Ready (TMDEV-227): undefined = untouched,
  // so the approval sends nothing and the agent's pick stands; null = the voice's
  // roster speed.
  const [pickedSpeed, setPickedSpeed] = useState<number | null | undefined>(undefined);
  // "" is a real choice, not an absence: it means the script-writing skill's
  // own generic style. So the picker shows whenever there is at least one
  // profile, and always carries the none option.
  const [selectedProfile, setSelectedProfile] = useState("");
  // The formula a person chooses for the video at the topic; "" = Auto. Sent
  // with the approval only when it differs from what the video holds, so a
  // held formula a later version dropped is never re-sent and refused.
  const [selectedFormula, setSelectedFormula] = useState("");
  // The video's Inserts setting chosen at the topic (TMDEV-224). Sent with the
  // approval only when it differs from what the video holds, like the formula.
  const [selectedInsertMode, setSelectedInsertMode] = useState<InsertMode>("auto");
  // Frozen after TOPIC_PROPOSED alongside the profile and the model.
  const [selectedStyle, setSelectedStyle] = useState<Video["visual_style"]>("auto");
  const [selectedMascot, setSelectedMascot] = useState("");
  // A dropdown of the video's own agent's models (the API rejects anything
  // else). null = untouched, so the shown value tracks initialModel() until
  // the human picks — including when the agent list arrives after first paint.
  const [pickedModel, setPickedModel] = useState<string | null>(null);
  // Same null-means-untouched trick as the model above, and never disabled:
  // the levels are fixed by the CLI rather than read off the agent's row, so
  // there is always a valid list to offer even on Projects and Library, which
  // never fetch /agents at all. What is NOT known without the agent is which
  // level blank resolves to, so untouched stays "" — see initialEffort.
  const [pickedEffort, setPickedEffort] = useState<string | null>(null);
  // Which agent does the next piece of work (TMDEV-110). null = untouched;
  // only a pick of a *different* agent is ever sent.
  const [pickedAgentId, setPickedAgentId] = useState<string | null>(null);
  // Resolved by id rather than looked up in the scriptProfiles prop: the
  // Library and Projects pages render this modal without that prop at all, and
  // GET /script-profiles/<id> also resolves an *archived* profile, which the
  // list endpoint deliberately omits. Falls back to the raw id so a deleted
  // profile shows something traceable instead of a blank row.
  const [profileName, setProfileName] = useState("");
  // A curriculum video's domain, by name. GET /videos/<id> carries only the id,
  // so it is looked up in the projects list; falls back to the id.
  // Keyed by id so a name is never shown for a different domain.
  const [domain, setDomain] = useState({ id: "", name: "" });
  const [reviewExpanded, setReviewExpanded] = useState(false);
  const [publishOpen, setPublishOpen] = useState(false);
  const [deleteOpen, setDeleteOpen] = useState(false);
  const [markOpen, setMarkOpen] = useState(false);
  const [marking, setMarking] = useState(false);
  const [markError, setMarkError] = useState("");
  const [retrying, setRetrying] = useState(false);
  const [retryError, setRetryError] = useState("");
  const [cancellingSchedule, setCancellingSchedule] = useState(false);
  const [cancelScheduleError, setCancelScheduleError] = useState("");
  const [switchingStyle, setSwitchingStyle] = useState(false);
  // The Topic tab's angle editor is open: Approve Topic waits until it is
  // saved or cancelled, since the approval does not carry the draft.
  const [angleEditorOpen, setAngleEditorOpen] = useState(false);
  const [switchStyleError, setSwitchStyleError] = useState("");
  const [switchingFormula, setSwitchingFormula] = useState(false);
  const [switchFormulaError, setSwitchFormulaError] = useState("");
  const [retryingAgent, setRetryingAgent] = useState(false);
  const [retryAgentError, setRetryAgentError] = useState("");
  const [segmentVoiceSaving, setSegmentVoiceSaving] = useState<string | null>(null);
  const [segmentVoiceError, setSegmentVoiceError] = useState("");
  // Where this video actually went (TMDEV-83). Replaces videos.youtube_url as
  // the read path — one TEXT column cannot hold four platform URLs.
  const [publications, setPublications] = useState<VideoPublication[]>([]);
  // Whether `publications` is this video's real list. Mark as published reads
  // it to say which accounts failed, so it waits for "ok" (TMDEV-191).
  const [publicationsState, setPublicationsState] = useState<"loading" | "ok" | "error">("loading");
  // The video on screen. This modal stays mounted between videos, so a
  // response — or an action's callback (publish, retry, cancel) that started a
  // refresh late — can belong to the video shown before; every refresh drops
  // one that does not match. Without it a late refreshVideo swapped the modal
  // back to the old video, and its publication rows could unlock the new
  // video's Mark as published (TMDEV-191).
  const shownVideoId = useRef<string | null>(null);
  // And of the requests for that video, only the newest of each kind may land:
  // the modal's first fetch answering after a retry's refresh would otherwise
  // restore the pre-retry snapshot. Numbers only grow, so this also covers a
  // video closed and reopened while its old requests were still out.
  const videoRequest = useRef(0);
  const publicationsRequest = useRef(0);
  const logsRequest = useRef(0);
  const [logs, setLogs] = useState<LogRecord[]>([]);

  const seedId = seed ? seed.id : null;

  function refreshVideo(id: string) {
    if (id !== shownVideoId.current) return;
    const request = ++videoRequest.current;
    fetch(`/api/proxy/videos/${id}`)
      .then((r) => r.json())
      .then((full: Video) => {
        if (request === videoRequest.current && id === shownVideoId.current) setVideo(full);
      })
      .catch(() => {});
  }

  function refreshLogs(id: string) {
    // No service filter: one video's trail spans the renderer that rendered it,
    // the MCP tools that voiced and staged it, and the API calls that moved it
    // between statuses.
    if (id !== shownVideoId.current) return;
    const request = ++logsRequest.current;
    const current = () => request === logsRequest.current && id === shownVideoId.current;
    fetch(`/api/proxy/logs?video_id=${encodeURIComponent(id)}&limit=200`)
      .then((r) => r.json())
      .then((data: Partial<LogsResponse>) => {
        if (current()) setLogs(Array.isArray(data.records) ? data.records : []);
      })
      .catch(() => { if (current()) setLogs([]); });
  }

  function refreshPublications(id: string) {
    if (id !== shownVideoId.current) return;
    const request = ++publicationsRequest.current;
    fetch(`/api/proxy/videos/${id}/publications`)
      .then((r) => {
        if (!r.ok) throw new Error(`HTTP ${r.status}`);
        return r.json();
      })
      .then((rows: VideoPublication[]) => {
        if (request !== publicationsRequest.current || id !== shownVideoId.current) return;
        if (!Array.isArray(rows)) throw new Error("not a list");
        setPublications(rows);
        setPublicationsState("ok");
      })
      .catch(() => {
        if (request !== publicationsRequest.current || id !== shownVideoId.current) return;
        // Cleared, not kept: after a retry, a cancel or a publish the old rows
        // describe a state that no longer exists.
        setPublications([]);
        setPublicationsState("error");
      });
  }

  useEffect(() => {
    shownVideoId.current = seed ? seed.id : null;
    if (!seed) { setVideo(null); return; }
    setVideo(seed);
    setPickedVoice(null);
    setPickedSpeed(undefined);
    setSegmentVoiceError("");
    setSelectedProfile(seed.script_profile_id ?? "");
    setSelectedFormula(seed.formula_choice ?? "");
    setSelectedInsertMode(insertMode(seed.insert_mode));
    setSwitchFormulaError("");
    setSelectedStyle(seed.visual_style ?? "auto");
    setSelectedMascot(seed.mascot_id ?? "");
    // Seeded from the inbox row's picks when its Revise opened this modal,
    // otherwise cleared: this modal stays mounted between videos, and a pick
    // left over from the last one would be sent for this one.
    setPickedAgentId(initialPicks?.agentId ?? null);
    setPickedModel(initialPicks?.model ?? null);
    setPickedEffort(initialPicks?.effort ?? null);
    setProfileName("");
    // Collapse again for a different video — otherwise opening a long review,
    // closing, and opening another shows the second one pre-expanded.
    setReviewExpanded(false);
    setPublishOpen(false);
    setRetryError("");
    setCancelScheduleError("");
    setSwitchStyleError("");
    setReviseOpen(openRevise);
    setPublications([]);
    setPublicationsState("loading");
    // Cleared before refetching, like publications above — otherwise opening a
    // second video briefly shows the first one's records.
    setLogs([]);
    refreshVideo(seed.id);
    refreshPublications(seed.id);
    refreshLogs(seed.id);
  }, [seedId]);

  const profileId = video?.script_profile_id ?? "";
  useEffect(() => {
    if (!profileId) { setProfileName(""); return; }
    let cancelled = false;
    fetch(`/api/proxy/script-profiles/${profileId}`)
      .then((r) => r.json())
      .then((p: ScriptProfile) => {
        if (cancelled) return;
        setProfileName(p?.name ? (p.archived ? `${p.name} (deleted)` : p.name) : profileId);
      })
      .catch(() => { if (!cancelled) setProfileName(profileId); });
    return () => { cancelled = true; };
  }, [profileId]);

  const domainId = video?.strategy === "curriculum" ? (video.project_id ?? "") : "";
  useEffect(() => {
    if (!domainId) return;
    let cancelled = false;
    fetch("/api/proxy/projects")
      .then((r) => r.json())
      .then((list: { id: string; name: string }[]) => {
        if (cancelled) return;
        const found = Array.isArray(list) ? list.find((p) => p.id === domainId) : undefined;
        setDomain({ id: domainId, name: found?.name || domainId });
      })
      .catch(() => { if (!cancelled) setDomain({ id: domainId, name: domainId }); });
    return () => { cancelled = true; };
  }, [domainId]);

  // Only a READY profile can actually be set on a video, but the full list is
  // passed so an already-selected one still resolves to a name below.
  const readyProfiles = scriptProfiles.filter((p) => p.status === "READY");
  // A curriculum video can arrive holding its domain's default profile, which
  // may have been deleted since (TMDEV-145). Shown by name (profileName marks a
  // deleted one) rather than reading as "No profile" while being sent; the
  // picker stays up even with no READY profile left, so it can be cleared.
  const staleProfile = selectedProfile !== "" && !readyProfiles.some((p) => p.id === selectedProfile);

  if (!video) return null;

  // undefined = the list was never fetched here, which is not the same as
  // "no agent installed".
  const agentsLoaded = agents !== undefined;
  const agentList = agents ?? [];
  const picks: AgentPicks = { agentId: pickedAgentId, model: pickedModel, effort: pickedEffort };
  // The agent the model list comes from — the picked one, else the video's.
  const agent = pickedAgent(video, agentList, pickedAgentId);
  // The video's own agent, for the read-only rows.
  const videoAgent = effectiveAgent(video, agentList);
  // Read before the isUsable guard: in its false branch `agent` narrows away.
  const agentArchived = !!agent?.archived_at;
  const agentUsable = isUsable(agent);
  const model = resolvedModel(video, agentList, picks);
  const effort = pickedEffort ?? initialEffort(video);
  const changed = agentChanged(video, agentList, pickedAgentId);
  const options = agentOptions(video, agentList);
  // The agent group reopens at every human checkpoint (TMDEV-110); between
  // them an agent or the renderer holds the video and it is read-only.
  const atCheckpoint = video.status === "TOPIC_PROPOSED" || video.status === "SCRIPT_READY"
    || video.status === "VIDEO_READY";

  const handleReviseSubmit = async (feedback: string) => {
    await fetch(`/api/proxy/videos/${video.id}/comments`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ author: "human", content: feedback }),
    });
    const action = video.status === "TOPIC_PROPOSED" ? "revise-topic"
      : video.status === "SCRIPT_READY" ? "revise-script"
      : video.status === "VIDEO_READY" ? "revise-video"
      : null;
    if (action) {
      // A revision is the next piece of agent work, so it goes to the picked
      // agent. An untouched picker keeps the exact three-argument call.
      const extra = agentPicksPayload(video, agentList, picks);
      if (Object.keys(extra).length > 0) onAction(video.id, action, video, extra);
      else onAction(video.id, action, video);
    }
    onClose();
  };

  const voice = shownVoice(pickedVoice, video, defaultVoiceId, voices);
  // Nobody picked a voice and the roster has descriptions: the agent picks it
  // with the script (TMDEV-268), unless a person picks one here.
  const agentVoice = voiceOpen(video, voices);
  // At TOPIC_PROPOSED (TMDEV-127) and SCRIPT_READY. The API lists no
  // voice_conflicts at TOPIC_PROPOSED — the script is written after approval,
  // for whichever voice is picked — so nothing is greyed out there.
  const voicePickers = voices.length > 0 && (
    <>
      <div className="flex items-end gap-2">
        <PickerField label="Voice">
          <select
            data-testid="video-modal-voice-select"
            value={voice}
            onChange={(e) => setPickedVoice(e.target.value)}
            className="w-full rounded border border-[#2a2a42] bg-[#131325] px-3 py-2 text-sm text-[#f0f0ff]"
          >
            {agentVoice && (
              <option value="" title="The agent picks the voice from the descriptions in Settings.">{AGENT_PICKS_LABEL}</option>
            )}
            {voiceMissing(voices, voice) && !(agentVoice && voice === "") && (
              <option value={voice} disabled>{voice ? `${voice} (not in roster)` : "No voice set"}</option>
            )}
            {/* A voice whose model cannot speak this script is
                shown but not pickable; the API would refuse it. */}
            {voices.map((v) => (
              <option key={v.voice_id} value={v.voice_id}
                      disabled={!!voiceConflict(video, v.voice_id)}
                      title={voiceConflict(video, v.voice_id) || undefined}>
                {voiceLabel(v)}{voiceConflict(video, v.voice_id) ? " — can't voice this script" : ""}
              </option>
            ))}
          </select>
        </PickerField>
        <VoicePreviewButton voiceId={voice} disabled={voiceMissing(voices, voice)} />
      </div>
      {voiceConflict(video, voice) && (
        <p data-testid="video-modal-voice-conflict" className="text-xs text-amber-400">
          This voice can&apos;t speak the script as written:{" "}
          {voiceConflict(video, voice)}
        </p>
      )}
    </>
  );

  // The speed the video will be voiced at, offered at Script Ready only. "Voice
  // default" follows the voice picked beside it.
  const speedShown = pickedSpeed !== undefined ? pickedSpeed : (video.voice_speed ?? null);
  const rosterSpeed = voices.find((v) => v.voice_id === voice)?.speed ?? 1;
  const speedPicker = (
    <PickerField label="Voice speed">
      <select
        data-testid="video-modal-speed-select"
        value={speedShown === null ? "" : speedShown.toFixed(2)}
        onChange={(e) => setPickedSpeed(e.target.value === "" ? null : Number(e.target.value))}
        title="How fast this video's voice speaks. The agent picks it with the script; change it before you approve."
        className="w-full rounded border border-[#2a2a42] bg-[#131325] px-3 py-2 text-sm text-[#f0f0ff]"
      >
        <option value="">{`Voice default (${speedLabel(rosterSpeed)})`}</option>
        {VIDEO_SPEED_OPTIONS.map((v) => (
          <option key={v} value={v.toFixed(2)}>{speedLabel(v)}</option>
        ))}
      </select>
    </PickerField>
  );

  const agentPickers = (
    <>
      <PickerField label="Agent" readOnly={options.length === 0}>
        {options.length === 0 ? (
          <div
            data-testid="video-modal-agent-name"
            style={{ fontFamily: "var(--mono)", fontSize: 11, color: "var(--ink-2)" }}
          >
            {agentLabel(video, videoAgent)}
          </div>
        ) : (
          <select
            data-testid="video-modal-agent-select"
            value={pickedAgentId ?? videoAgent?.id ?? video.agent_id ?? ""}
            onChange={(e) => { setPickedAgentId(e.target.value); setPickedModel(null); }}
            title="Agent that does this video's next piece of work"
            className="w-full rounded border border-[#2a2a42] bg-[#131325] px-3 py-2 text-sm text-[#f0f0ff]"
          >
            {options.map((o) => (
              <option key={o.id} value={o.id} disabled={o.disabled}>{o.label}</option>
            ))}
          </select>
        )}
      </PickerField>
      <PickerField label="Model">
        <select
          data-testid="video-modal-model-input"
          value={agentUsable ? model : ""}
          disabled={!agentUsable}
          onChange={(e) => setPickedModel(e.target.value)}
          title="Agent model for this video"
          className="w-full rounded border border-[#2a2a42] bg-[#131325] px-3 py-2 text-sm text-[#f0f0ff]"
        >
          {agentUsable
            ? agent.models.map((m, i) => (
                <option key={m} value={m}>{i === 0 ? `${m} (default)` : m}</option>
              ))
            : <option value="">—</option>}
        </select>
      </PickerField>
      <PickerField label="Effort">
        <select
          data-testid="video-modal-effort-input"
          value={effort}
          onChange={(e) => setPickedEffort(e.target.value)}
          title="Agent effort level for this video"
          className="w-full rounded border border-[#2a2a42] bg-[#131325] px-3 py-2 text-sm text-[#f0f0ff]"
        >
          <option value="">{effortOptionLabel(agent)}</option>
          {AGENT_EFFORTS.map((e) => (
            <option key={e} value={e}>{e}</option>
          ))}
        </select>
      </PickerField>
      {/* A model belongs to one agent's list, so a new agent starts on its own
          default — said at the moment of the change. */}
      {changed && pickedModel === null && agent && (
        <div
          data-testid="video-modal-agent-reset-note"
          style={{ fontFamily: "var(--mono)", fontSize: 10, color: "var(--amber)" }}
        >
          Model reset to {agent.name}&apos;s default
        </div>
      )}
      {!agentUsable && (
        <div
          data-testid="video-modal-model-hint"
          style={{ fontFamily: "var(--mono)", fontSize: 10, color: "var(--amber)" }}
        >
          {agentArchived
            ? "This video's agent is uninstalled — no model can be chosen."
            : !agentsLoaded
              ? video.status === "TOPIC_PROPOSED"
                ? "Agent list not loaded here — the agent's default model will be used."
                : "Agent list not loaded here — the agent and model stay as they are."
              : "This video's agent is not installed — no model can be chosen."}
        </div>
      )}
    </>
  );

  const leftTabs = (["topic", "script", "video", "publications", "comments", "logs"] as const)
    .filter((tab) => {
      if (tab === "script") return !!video.script;
      if (tab === "video") return !!video.video_path;
      // Only once the video has actually been published somewhere — an empty
      // tab on every unpublished video is pure noise.
      if (tab === "publications") return publications.length > 0;
      return true;
    });
  // Topic leads the tab strip because it reads first, but it must not steal the
  // default from a video that has a script or a render — those are what a human
  // opens the modal for. It becomes the default only before either exists, which
  // is exactly the TOPIC_PROPOSED checkpoint where the brief is the thing being
  // judged. (Previously that case landed on Comments, which showed nothing.)
  const defaultLeftTab = video.script ? "script" : video.video_path ? "video" : "topic";

  const commentCount = video.comments?.length ?? 0;
  // Live posts drive every "open it" affordance now. videos.youtube_url is
  // deliberately still on the row and still writable — it is retired as a read
  // path, not dropped.
  const livePosts = publications.filter((p) => p.status === "PUBLISHED" && p.post_url);
  // An archived video is frozen server-side (every PATCH 409s), so none of the
  // status actions are offered — only its live-post links survive.
  const archived = !!video.archived_at;
  // Exactly when {voicePickers} renders below; the read-only voice rows show
  // everywhere else, like the agent rows (TMDEV-147).
  const voicePickerShown = !archived && voices.length > 0
    && (video.status === "TOPIC_PROPOSED" || video.status === "SCRIPT_READY");
  const deletable = canDelete(video);
  const retryable = publishingEnabled && canRetryPublish(video, publications.length);
  const markable = canMarkPublished(video);
  const publishedCount = publications.filter((p) => p.status === "PUBLISHED").length;
  const stuck = isAgentStuck(video);

  // A segment's own voice (TMDEV-216): picked on the Script tab at Script
  // Ready when the roster has a second voice. One PATCH per change; the API
  // refuses a voice that cannot speak the segment's markup.
  const segmentPickerShown = !archived && video.status === "SCRIPT_READY" && voices.length >= 2;
  const videoVoiceId = video.effective_voice_id ?? "";
  const voiceName = (id: string) => voices.find((v) => v.voice_id === id)?.name ?? id;
  const handleSegmentVoice = async (segmentId: string, voiceId: string) => {
    if (segmentVoiceSaving) return;
    setSegmentVoiceSaving(segmentId);
    setSegmentVoiceError("");
    try {
      await patchVideo(video.id, { segment_voices: { [segmentId]: voiceId } });
      refreshVideo(video.id);
    } catch (e) {
      setSegmentVoiceError(e instanceof Error ? e.message : "Changing the segment's voice failed.");
    } finally {
      setSegmentVoiceSaving(null);
    }
  };

  // Retry agent (TMDEV-129): clears the stuck flag so the scheduled agent
  // picks the video up again on its next pass. The status is left alone.
  const handleRetryAgent = async () => {
    if (retryingAgent) return;
    setRetryingAgent(true);
    setRetryAgentError("");
    try {
      await retryAgent(video.id);
      refreshVideo(video.id);
    } catch (e) {
      setRetryAgentError(e instanceof Error ? e.message : "Retry agent failed.");
    } finally {
      setRetryingAgent(false);
    }
  };

  // Mark as published (TMDEV-191): the human has posted to the failed accounts
  // by hand. A plain guarded PATCH; a refusal stays in the dialog.
  const handleMarkPublished = async () => {
    if (marking) return;
    setMarking(true);
    setMarkError("");
    try {
      await markPublished(video.id);
      setMarkOpen(false);
      refreshVideo(video.id);
    } catch (e) {
      setMarkError(e instanceof Error ? e.message : "Mark as published failed.");
    } finally {
      setMarking(false);
    }
  };

  // Retry publishing (TMDEV-97). The server checks postforme first: a live post
  // is adopted and settles in place; only when nothing is live does the video
  // go back to VIDEO_APPROVED, and then the normal Publish dialog opens.
  const handleRetryPublish = async () => {
    if (retrying) return;
    setRetrying(true);
    setRetryError("");
    try {
      const res = await fetch(`/api/proxy/videos/${video.id}/publish/retry`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: "{}",
      });
      const body = await res.json().catch(() => ({}));
      if (!res.ok) {
        setRetryError(body.error ?? "Retry publishing failed.");
        return;
      }
      refreshVideo(video.id);
      refreshPublications(video.id);
      if (body.outcome === "republish") setPublishOpen(true);
    } catch {
      setRetryError("Retry publishing failed.");
    } finally {
      setRetrying(false);
    }
  };

  // Cancel schedule (TMDEV-133). postforme deletes the post first and the
  // video follows; there is no reschedule — cancel, then schedule again.
  const handleCancelSchedule = async () => {
    if (cancellingSchedule) return;
    if (!window.confirm("Cancel this scheduled post? Nothing will be posted, and the video goes back to Video Approved.")) return;
    setCancellingSchedule(true);
    setCancelScheduleError("");
    try {
      const res = await fetch(`/api/proxy/videos/${video.id}/schedule/cancel`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: "{}",
      });
      const body = await res.json().catch(() => ({}));
      if (!res.ok) {
        setCancelScheduleError(body.error ?? "Cancelling the schedule failed.");
      }
      refreshVideo(video.id);
      refreshPublications(video.id);
    } catch {
      setCancelScheduleError("Cancelling the schedule failed.");
    } finally {
      setCancellingSchedule(false);
    }
  };

  // Switch to Auto's runner-up (TMDEV-203). Auto picked the style before the
  // script; at Script Ready, before the script is approved, the runner-up can be
  // taken instead. The video goes back to its agent to rewrite the script.
  const runnerUp = video.style_runner_up ?? "";
  const switchable = !archived && video.status === "SCRIPT_READY"
    && (video.style_pick ?? "") !== "" && runnerUp !== "";
  const handleSwitchStyle = async () => {
    if (switchingStyle) return;
    const to = routeLabel(runnerUp, visualStyles);
    if (!window.confirm(`Switch this video to ${to}? The script is discarded and the agent rewrites it for ${to}.`)) return;
    setSwitchingStyle(true);
    setSwitchStyleError("");
    try {
      const res = await fetch(`/api/proxy/videos/${video.id}/switch-style`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: "{}",
      });
      const body = await res.json().catch(() => ({}));
      if (!res.ok) setSwitchStyleError(body.error ?? "Switching the style failed.");
      refreshVideo(video.id);
    } catch {
      setSwitchStyleError("Switching the style failed.");
    } finally {
      setSwitchingStyle(false);
    }
  };

  // Switch to the formula that came second. The formula is picked before the
  // script; at Script Ready, before the script is approved, the runner-up can
  // be taken instead. The video goes back to its agent to rewrite the script.
  const formulaRunnerUp = video.formula_runner_up ?? "";
  const formulaSwitchable = !archived && video.status === "SCRIPT_READY"
    && (video.formula_pick ?? "") !== "" && formulaRunnerUp !== "";
  const handleSwitchFormula = async () => {
    if (switchingFormula) return;
    const to = formulaLabel(formulaRunnerUp, formulaNames);
    if (!window.confirm(`Switch this video to ${to}? The script is discarded and the agent rewrites it in ${to}.`)) return;
    setSwitchingFormula(true);
    setSwitchFormulaError("");
    try {
      const res = await fetch(`/api/proxy/videos/${video.id}/switch-formula`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: "{}",
      });
      const body = await res.json().catch(() => ({}));
      // The modal stays mounted between videos: an answer for one that is no
      // longer on screen must not show under another video's button.
      if (!res.ok && shownVideoId.current === video.id) {
        setSwitchFormulaError(body.error ?? "Switching the formula failed.");
      }
      refreshVideo(video.id);
    } catch {
      if (shownVideoId.current === video.id) setSwitchFormulaError("Switching the formula failed.");
    } finally {
      setSwitchingFormula(false);
    }
  };
  // Have the script rewritten from another of its drafted openings. Resolves
  // to an error message, or "" when the video went back to its agent.
  const handleSwitchOpening = async (index: number): Promise<string> => {
    try {
      const res = await fetch(`/api/proxy/videos/${video.id}/switch-opening`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ index }),
      });
      const body = await res.json().catch(() => ({}));
      refreshVideo(video.id);
      return res.ok ? "" : (body.error ?? "Switching the opening failed.");
    } catch {
      return "Switching the opening failed.";
    }
  };

  return (
    <>
      <Dialog open={!!seed} onOpenChange={(v) => !v && onClose()}>
        <DialogContent
          data-testid="video-modal"
          className="flex flex-col overflow-hidden border-[#1e1e30] bg-[#0d0d1a] text-[#f0f0ff] p-0"
          style={{ width: "95vw", maxWidth: 1280, height: "88vh", maxHeight: "88vh" }}
        >
          {/* Header */}
          <DialogHeader
            style={{
              flexShrink: 0,
              padding: "18px 28px 14px",
              borderBottom: "1px solid var(--border)",
            }}
          >
            <DialogTitle
              style={{
                fontSize: 16,
                fontWeight: 600,
                color: "var(--ink)",
                lineHeight: 1.35,
                fontFamily: "var(--sans)",
                marginBottom: 8,
              }}
            >
              {video.title || video.topic}
            </DialogTitle>
            <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
              <StatusBadge status={video.status} />
              {video.archived_at && (
                <span
                  data-testid="archived-badge"
                  style={{
                    fontFamily: "var(--mono)",
                    fontSize: 9,
                    color: "var(--red)",
                    textTransform: "uppercase",
                    letterSpacing: "0.14em",
                  }}
                >
                  Archived {formatDateTime(video.archived_at, timeZone)} {tzLabel}
                </span>
              )}
              <span
                style={{
                  fontFamily: "var(--mono)",
                  fontSize: 9,
                  color: "var(--dim)",
                  textTransform: "uppercase",
                  letterSpacing: "0.14em",
                }}
              >
                v{video.video_version}
              </span>
              <span
                style={{
                  fontFamily: "var(--mono)",
                  fontSize: 9,
                  color: "var(--mute)",
                  textTransform: "uppercase",
                  letterSpacing: "0.14em",
                }}
              >
                {video.id}
              </span>
            </div>
          </DialogHeader>

          {/* Two-column body */}
          <div style={{ display: "flex", flex: 1, overflow: "hidden" }}>

            {/* ── LEFT: tabbed content ── */}
            <div
              style={{
                flex: 1,
                display: "flex",
                flexDirection: "column",
                overflow: "hidden",
                borderRight: "1px solid var(--border)",
              }}
            >
              <Tabs
                defaultValue={initialTab && leftTabs.includes(initialTab as typeof leftTabs[number]) ? initialTab : defaultLeftTab}
                className="flex flex-1 flex-col overflow-hidden"
              >
                <TabsList
                  style={{
                    flexShrink: 0,
                    background: "var(--bg)",
                    borderBottom: "1px solid var(--border)",
                    borderRadius: 0,
                    padding: "0 20px",
                    height: 40,
                    gap: 4,
                    justifyContent: "flex-start",
                  }}
                >
                  {leftTabs.map((tab) => {
                    const label =
                      tab === "comments" && commentCount > 0
                        ? `Comments (${commentCount})`
                        : tab === "publications"
                          ? "Publishing Results"
                          : tab.charAt(0).toUpperCase() + tab.slice(1);
                    return (
                      <TabsTrigger
                        key={tab}
                        value={tab}
                        className="rounded-none border-b-2 border-transparent px-3 h-10 text-xs font-medium
                                   text-[#9a9ab8] hover:text-[#f0f0ff] transition-colors
                                   data-[state=active]:border-amber-400 data-[state=active]:text-[#f0f0ff]
                                   data-[state=active]:bg-transparent"
                      >
                        {label}
                      </TabsTrigger>
                    );
                  })}
                </TabsList>

                {/* Topic — the full descriptive brief. The header shows only the
                    short display name, so this is where the whole text lives. */}
                {/* keepMounted: the angle editor lives in this panel, and a draft
                    must survive a look at another tab, or Approve would be
                    released with the typed angle thrown away. */}
                <TabsContent value="topic" keepMounted className="mt-0 flex-1 overflow-y-auto" style={{ padding: "24px 28px" }}>
                  {/* Keyed by the video: the window stays mounted between
                      videos, and an angle being typed must not follow it. */}
                  <TopicAngle
                    key={video.id}
                    video={video}
                    editable={!archived && video.status === "TOPIC_PROPOSED"}
                    onSaved={() => refreshVideo(video.id)}
                    onEditingChange={setAngleEditorOpen}
                  />
                  <p
                    data-testid="video-topic-body"
                    style={{
                      whiteSpace: "pre-wrap",
                      fontSize: 13,
                      lineHeight: 1.8,
                      color: "var(--ink)",
                      fontFamily: "var(--sans)",
                      margin: 0,
                    }}
                  >
                    {video.topic}
                  </p>
                </TabsContent>

                {/* Script */}
                {video.script && (
                  <TabsContent value="script" className="mt-0 flex-1 overflow-y-auto" style={{ padding: "24px 28px" }}>
                    <ScriptRecord
                      key={video.id}
                      video={video}
                      names={formulaNames}
                      onSwitchOpening={!archived && video.status === "SCRIPT_READY" ? handleSwitchOpening : undefined}
                    />
                    {segmentVoiceError && (
                      <div data-testid="segment-voice-error" role="alert"
                           style={{ fontFamily: "var(--mono)", fontSize: 11, color: "var(--red)", margin: "8px 0" }}>
                        {segmentVoiceError}
                      </div>
                    )}
                    {video.script_segments && video.script_segments.length > 0 ? (
                      <div style={{ display: "flex", flexDirection: "column", gap: 0 }}>
                        {video.script_segments.map((seg, i) => (
                          <div
                            key={seg.id}
                            data-testid={`script-segment-${seg.id}`}
                            style={{
                              padding: "16px 0",
                              borderBottom:
                                i < video.script_segments!.length - 1 ? "1px solid var(--border)" : "none",
                            }}
                          >
                            {seg.beat || seg.insert ? (
                              <div style={{ display: "flex", flexWrap: "wrap", gap: 10, marginBottom: 6, ...SEGMENT_LABEL }}>
                                {seg.beat ? (
                                  <div data-testid={`script-beat-${seg.id}`} style={{ color: "var(--dim)" }}>
                                    {seg.beat}
                                  </div>
                                ) : null}
                                {/* The script marked this segment to be shown as an
                                    insert scene in another style (TMDEV-224). */}
                                {seg.insert ? (
                                  <div data-testid={`script-insert-${seg.id}`} style={{ color: "var(--amber)" }}>
                                    Insert · {styleLabel(seg.insert, visualStyles)}
                                  </div>
                                ) : null}
                              </div>
                            ) : null}
                            {segmentPickerShown ? (
                              <select
                                data-testid={`segment-voice-${seg.id}`}
                                aria-label={`Voice for segment ${seg.id}`}
                                value={seg.voice_id && seg.voice_id !== videoVoiceId ? seg.voice_id : ""}
                                disabled={segmentVoiceSaving !== null}
                                onChange={(e) => handleSegmentVoice(seg.id, e.target.value)}
                                style={{ fontFamily: "var(--mono)", fontSize: 10, color: "var(--ink-2)", background: "transparent", border: "1px solid var(--border)", padding: "2px 6px", marginBottom: 6 }}
                              >
                                <option value=""
                                        disabled={!!seg.voice_id && seg.voice_id !== videoVoiceId
                                                  && !!segmentVoiceConflict(video, seg.id, videoVoiceId)}
                                        title={segmentVoiceConflict(video, seg.id, videoVoiceId) || undefined}>
                                  Video voice ({voiceName(videoVoiceId)})
                                </option>
                                {seg.voice_id && seg.voice_id !== videoVoiceId
                                  && !voices.some((v) => v.voice_id === seg.voice_id) && (
                                  <option value={seg.voice_id} disabled>{seg.voice_id} (not in roster)</option>
                                )}
                                {voices.filter((v) => v.voice_id !== videoVoiceId).map((v) => {
                                  const conflict = segmentVoiceConflict(video, seg.id, v.voice_id);
                                  return (
                                    <option key={v.voice_id} value={v.voice_id} disabled={!!conflict}
                                            title={conflict || undefined}>
                                      {voiceLabel(v)}{conflict ? " (can't speak this segment)" : ""}
                                    </option>
                                  );
                                })}
                              </select>
                            ) : seg.voice_id && seg.voice_id !== videoVoiceId ? (
                              <div
                                data-testid={`segment-voice-name-${seg.id}`}
                                style={{ fontFamily: "var(--mono)", fontSize: 10, color: "var(--dim)", marginBottom: 6 }}
                              >
                                Voice: {voiceName(seg.voice_id)}
                              </div>
                            ) : null}
                            <p
                              style={{
                                margin: "0 0 8px",
                                whiteSpace: "pre-wrap",
                                fontSize: 13,
                                lineHeight: 1.8,
                                color: "var(--ink)",
                                fontFamily: "var(--sans)",
                              }}
                            >
                              {stripVoiceMarkup(seg.voice)}
                            </p>
                            <div style={{ display: "flex", alignItems: "flex-start", gap: 10 }}>
                              <span
                                style={{
                                  flexShrink: 0,
                                  fontFamily: "var(--mono)",
                                  fontSize: 9,
                                  textTransform: "uppercase",
                                  letterSpacing: "0.14em",
                                  color: "var(--amber)",
                                  paddingTop: 2,
                                }}
                              >
                                Visual
                              </span>
                              <span
                                style={{
                                  fontSize: 12,
                                  lineHeight: 1.55,
                                  color: "var(--dim)",
                                  fontStyle: "italic",
                                }}
                              >
                                {seg.visual || "—"}
                              </span>
                            </div>
                          </div>
                        ))}
                      </div>
                    ) : (
                      <pre
                        style={{
                          whiteSpace: "pre-wrap",
                          fontSize: 13,
                          lineHeight: 1.8,
                          color: "var(--ink)",
                          fontFamily: "var(--sans)",
                          margin: 0,
                        }}
                      >
                        {video.script}
                      </pre>
                    )}
                  </TabsContent>
                )}

                {/* Video */}
                {video.video_path && (
                  <TabsContent value="video" className="mt-0 flex-1 overflow-y-auto" style={{ padding: "24px 28px" }}>
                    <video
                      src={videoStreamUrl(video)}
                      controls
                      style={{
                        width: "100%",
                        maxHeight: "calc(88vh - 180px)",
                        border: "1px solid var(--border)",
                        display: "block",
                      }}
                    />
                  </TabsContent>
                )}

                {/* Always present, unlike Publishing Results: a per-video log
                    is most useful exactly when nothing else on this video
                    worked, so gating it on success would hide it when needed. */}
                  <TabsContent value="logs" className="mt-0 flex-1 overflow-y-auto"
                               style={{ padding: "24px 28px" }}>
                    <LogList
                      records={logs}
                      testId="video-log-list"
                      emptyLabel={
                        "No log records for this video. Records only exist for work done since "
                        + "structured logging was deployed, so an older video will be empty."
                      }
                    />
                  </TabsContent>

                {/* Analytics — where this video went, and how it is doing.
                    Figures are worker-captured snapshots, never a live read. */}
                {publications.length > 0 && (
                  <TabsContent value="publications" className="mt-0 flex-1 overflow-y-auto"
                               style={{ padding: "24px 28px" }}>
                    {publications.map((pub) => (
                      <div
                        key={pub.id}
                        data-testid={`publication-${pub.id}`}
                        style={{
                          border: "1px solid var(--border)", background: "var(--panel)",
                          padding: "12px 14px", marginBottom: 10,
                        }}
                      >
                        <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
                          <span style={{ fontFamily: "var(--mono)", fontSize: 11,
                                         color: "var(--ink)" }}>
                            {pub.platform ? platformLabel(pub.platform) : "unknown"}
                          </span>
                          <span
                            style={{
                              fontFamily: "var(--mono)", fontSize: 9, letterSpacing: "0.12em",
                              color: pub.status === "PUBLISHED" ? "var(--green)"
                                   : pub.status === "FAILED" ? "var(--red)" : "var(--amber)",
                            }}
                          >
                            {/* A target of a scheduled post is not pending in
                                any sense a human would act on — it is waiting
                                for its time. */}
                            {pub.status === "PENDING" && video.status === "SCHEDULED"
                              ? "SCHEDULED" : pub.status}
                          </span>
                        </div>
                        {pub.post_url && (
                          /* The URL itself, not a "View post" label — it is the
                             thing you copy, paste and check, and seeing it also
                             confirms which account it actually landed on. */
                          <a
                            href={pub.post_url}
                            target="_blank"
                            rel="noreferrer"
                            data-testid={`publication-url-${pub.id}`}
                            style={{ fontFamily: "var(--mono)", fontSize: 10.5,
                                     color: "var(--blue)", marginTop: 8,
                                     display: "block", wordBreak: "break-all" }}
                          >
                            {pub.post_url}
                          </a>
                        )}
                        {pub.error && (
                          <p
                            data-testid={`publication-error-${pub.id}`}
                            style={{ fontFamily: "var(--mono)", fontSize: 10,
                                     color: "var(--amber)", marginTop: 8 }}
                          >
                            {pub.error}
                          </p>
                        )}
                        <PublicationFigures pub={pub} timeZone={timeZone} tzLabel={tzLabel} />
                      </div>
                    ))}
                    <p style={{ fontFamily: "var(--mono)", fontSize: 10, color: "var(--mute)",
                                marginTop: 14 }}>
                      Figures are each post&apos;s latest snapshot. The Analytics page compares
                      them across videos.
                    </p>
                  </TabsContent>
                )}

                {/* Comments */}
                <TabsContent
                  value="comments"
                  className="mt-0"
                  style={{ flex: 1, display: "flex", flexDirection: "column", overflow: "hidden" }}
                >
                  {/* Thread */}
                  <div style={{ flex: 1, overflowY: "auto", padding: "20px 28px" }}>
                    {(!video.comments || video.comments.length === 0) && (
                      <p style={{ fontSize: 13, color: "var(--dim)" }}>No comments yet.</p>
                    )}
                    {video.comments?.map((c) => (
                      <div
                        key={c.id}
                        style={{
                          display: "flex",
                          gap: 14,
                          marginBottom: 20,
                          padding: "14px 16px",
                          background: c.author === "human" ? "rgba(100,120,255,0.04)" : "rgba(245,166,35,0.04)",
                          border: `1px solid ${c.author === "human" ? "rgba(100,120,255,0.12)" : "rgba(245,166,35,0.12)"}`,
                        }}
                      >
                        {/* Avatar / label */}
                        <div style={{ flexShrink: 0, paddingTop: 2 }}>
                          <div
                            style={{
                              width: 28,
                              height: 28,
                              display: "flex",
                              alignItems: "center",
                              justifyContent: "center",
                              background: c.author === "human" ? "rgba(100,120,255,0.15)" : "rgba(245,166,35,0.15)",
                              border: `1px solid ${c.author === "human" ? "rgba(100,120,255,0.3)" : "rgba(245,166,35,0.3)"}`,
                              fontFamily: "var(--mono)",
                              fontSize: 9,
                              letterSpacing: "0.1em",
                              color: c.author === "human" ? "var(--blue)" : "var(--amber)",
                              textTransform: "uppercase",
                            }}
                          >
                            {c.author === "human" ? "YOU" : "AI"}
                          </div>
                        </div>

                        {/* Content */}
                        <div style={{ flex: 1, minWidth: 0 }}>
                          <div
                            style={{
                              fontFamily: "var(--mono)",
                              fontSize: 9,
                              textTransform: "uppercase",
                              letterSpacing: "0.12em",
                              color: c.author === "human" ? "var(--blue)" : "var(--amber)",
                              marginBottom: 6,
                            }}
                          >
                            {c.author === "human" ? "You" : "Agent"}
                          </div>
                          <div style={{ fontSize: 13 }}>
                            <MdContent>{c.content}</MdContent>
                          </div>
                        </div>
                      </div>
                    ))}
                  </div>

                  {/* Read-only by design: a human comment is only ever added
                      through Request Revision, which exists only at the three
                      checkpoints and moves the video to REVISION_REQUESTED in
                      the same step. A free-form box here let a note land at any
                      status with nothing acting on it. */}
                  <p
                    data-testid="comments-readonly-note"
                    style={{
                      flexShrink: 0,
                      margin: 0,
                      borderTop: "1px solid var(--border)",
                      padding: "12px 28px",
                      fontFamily: "var(--mono)",
                      fontSize: 10,
                      letterSpacing: "0.06em",
                      color: "var(--mute)",
                    }}
                  >
                    Comments are added by the agent, or by you through Request Revision.
                  </p>
                </TabsContent>
              </Tabs>
            </div>

            {/* ── RIGHT: sidebar ── */}
            <div
              style={{
                width: 300,
                flexShrink: 0,
                overflowY: "auto",
                display: "flex",
                flexDirection: "column",
                background: "var(--panel)",
              }}
            >
              {/* Actions */}
              {((!archived && (
                video.status === "TOPIC_PROPOSED" ||
                video.status === "SCRIPT_READY" ||
                video.status === "VIDEO_READY" ||
                ((video.status === "VIDEO_APPROVED" || video.status === "SCHEDULED") && publishingEnabled))) ||
                deletable || stuck) && (
                <div
                  data-testid="video-modal-actions"
                  style={{
                    padding: "18px 20px 14px",
                    borderBottom: "1px solid var(--border)",
                    display: "flex",
                    flexDirection: "column",
                    gap: 8,
                  }}
                >
                  <div
                    style={{
                      fontFamily: "var(--mono)",
                      fontSize: 9,
                      textTransform: "uppercase",
                      letterSpacing: "0.14em",
                      color: "var(--dim)",
                      marginBottom: 4,
                    }}
                  >
                    Actions
                  </div>
                  {stuck && (
                    <>
                      <p
                        data-testid="agent-stuck-banner"
                        className="font-mono text-[11px] text-amber-400"
                      >
                        The scheduled agent ran {video.agent_no_progress_count ?? 0} sessions in a
                        row without moving this video forward, so it has stopped picking it up.
                        The comments and poll.log say what the sessions did.
                      </p>
                      <ActionBtn
                        fullWidth
                        variant="primary"
                        disabled={retryingAgent}
                        onClick={handleRetryAgent}
                      >
                        {retryingAgent ? "Retrying…" : "Retry agent"}
                      </ActionBtn>
                      {retryAgentError && (
                        <p
                          data-testid="retry-agent-error"
                          className="font-mono text-[11px] text-amber-400"
                        >
                          {retryAgentError}
                        </p>
                      )}
                    </>
                  )}
                  {!archived && video.status === "TOPIC_PROPOSED" && (
                    <>
                      <PickerField label="Visual style">
                        <StylePicker
                          testId="video-modal-style-select"
                          styles={visualStyles}
                          canUseOpenAI={illustratedAvailable}
                          gpu={gpu}
                          value={selectedStyle ?? "auto"}
                          onChange={(next) => {
                            setSelectedStyle(next as Video["visual_style"]);
                            if (!styleTakesMascot(next, visualStyles)) setSelectedMascot("");
                          }}
                          title="Visual register for this video"
                          buttonStyle={{ width: "100%", borderColor: "#2a2a42", background: "#131325", color: "#f0f0ff",
                                         padding: "8px 12px", fontSize: 14 }}
                        />
                      </PickerField>
                      <PickerField label="Inserts">
                        {/* A style that takes no inserts shows None, locked; the
                            choice held underneath comes back with another style. */}
                        <select
                          data-testid="video-modal-inserts-select"
                          value={insertsLockedReason(selectedStyle, visualStyles) ? "none" : selectedInsertMode}
                          disabled={insertsLockedReason(selectedStyle, visualStyles) !== ""}
                          onChange={(e) => setSelectedInsertMode(insertMode(e.target.value))}
                          title={insertsLockedReason(selectedStyle, visualStyles) || INSERTS_TITLE}
                          className="w-full rounded border border-[#2a2a42] bg-[#131325] px-3 py-2 text-sm text-[#f0f0ff] disabled:opacity-50"
                        >
                          {INSERT_MODE_OPTIONS.map((o) => (
                            <option key={o.value} value={o.value}>{o.label}</option>
                          ))}
                        </select>
                      </PickerField>
                      {showMascotPicker(mascots, video.mascot_id ?? "") && (
                        <PickerField label="Mascot (experimental)">
                          <MascotPicker
                            testId="video-modal-mascot-select"
                            mascots={mascots}
                            gpu={gpu}
                            value={selectedMascot}
                            locked={!styleTakesMascot(selectedStyle, visualStyles)}
                            onChange={setSelectedMascot}
                            maxWidth={9999}
                            style={{ width: "100%", borderRadius: 4, padding: "8px 12px", fontSize: 14, fontFamily: "inherit", borderColor: "#2a2a42", background: "#131325", color: "#f0f0ff" }}
                          />
                        </PickerField>
                      )}
                      {(readyProfiles.length > 0 || selectedProfile !== "") && (
                        <PickerField label="Script profile">
                          <select
                            data-testid="video-modal-profile-select"
                            value={selectedProfile}
                            onChange={(e) => setSelectedProfile(e.target.value)}
                            className="w-full rounded border border-[#2a2a42] bg-[#131325] px-3 py-2 text-sm text-[#f0f0ff]"
                          >
                            <option value="">No profile (generic style)</option>
                            {staleProfile && (
                              <option value={selectedProfile}>{profileName || selectedProfile}</option>
                            )}
                            {readyProfiles.map((p) => (
                              <option key={p.id} value={p.id}>{p.name}</option>
                            ))}
                          </select>
                        </PickerField>
                      )}
                      <PickerField label="Formula">
                        <select
                          data-testid="video-modal-formula-select"
                          value={selectedFormula}
                          onChange={(e) => setSelectedFormula(e.target.value)}
                          title="The structure the script is written in. Auto picks one from the topic."
                          className="w-full rounded border border-[#2a2a42] bg-[#131325] px-3 py-2 text-sm text-[#f0f0ff]"
                        >
                          {formulaOptions(formulaNames, selectedFormula).map((o) => (
                            <option key={o.value} value={o.value}>{o.label}</option>
                          ))}
                        </select>
                      </PickerField>
                      {voicePickers}
                      {agentPickers}
                      {angleEditorOpen && (
                        <div data-testid="approve-waits-for-angle" style={{ fontSize: 12, color: "var(--dim)", lineHeight: 1.5 }}>
                          Save or cancel the angle on the Topic tab first.
                        </div>
                      )}
                      <ActionBtn fullWidth variant="primary" disabled={angleEditorOpen} onClick={() => { onAction(video.id, "approve-topic", video, { script_profile_id: selectedProfile, visual_style: selectedStyle, ...(selectedFormula !== (video.formula_choice ?? "") ? { formula_choice: selectedFormula } : {}), ...(selectedInsertMode !== insertMode(video.insert_mode) ? { insert_mode: selectedInsertMode } : {}), ...(showMascotPicker(mascots, video.mascot_id ?? "") ? { mascot_id: approvalMascot(selectedStyle, selectedMascot, visualStyles) } : {}), ...topicVoicePayload(pickedVoice), ...topicApprovalPayload(video, agentList, picks) }); onClose(); }}>
                        Approve Topic
                      </ActionBtn>
                      <ActionBtn fullWidth variant="danger" onClick={() => { onAction(video.id, "reject-topic", video); onClose(); }}>
                        Reject Topic
                      </ActionBtn>
                      <ActionBtn fullWidth variant="amber" onClick={() => setReviseOpen(true)}>
                        Request Revision
                      </ActionBtn>
                    </>
                  )}
                  {!archived && video.status === "SCRIPT_READY" && (
                    <>
                      {voicePickers}
                      {speedPicker}
                      {agentPickers}
                      <ActionBtn fullWidth variant="primary" onClick={() => { onAction(video.id, "approve-script", video, { voice_id: voice, ...(pickedSpeed !== undefined ? { voice_speed: pickedSpeed } : {}), ...agentPicksPayload(video, agentList, picks) }); onClose(); }}>
                        Approve Script
                      </ActionBtn>
                      <ActionBtn fullWidth variant="amber" onClick={() => setReviseOpen(true)}>
                        Request Revision
                      </ActionBtn>
                    </>
                  )}
                  {!archived && video.status === "VIDEO_READY" && (
                    <>
                      {/* Only Request Revision uses these — approving the
                          video hands no work to an agent. */}
                      {agentPickers}
                      <ActionBtn fullWidth variant="primary" onClick={() => { onAction(video.id, "approve-video", video); onClose(); }}>
                        Approve Video
                      </ActionBtn>
                      <ActionBtn fullWidth variant="amber" onClick={() => setReviseOpen(true)}>
                        Request Revision
                      </ActionBtn>
                    </>
                  )}
                  {!archived && video.status === "VIDEO_APPROVED" && publishingEnabled && (
                    <ActionBtn fullWidth variant="primary" onClick={() => setPublishOpen(true)}>
                      Publish…
                    </ActionBtn>
                  )}
                  {!archived && video.status === "SCHEDULED" && publishingEnabled && (
                    <>
                      <ActionBtn
                        fullWidth
                        variant="amber"
                        disabled={cancellingSchedule}
                        onClick={handleCancelSchedule}
                      >
                        {cancellingSchedule ? "Cancelling…" : "Cancel schedule"}
                      </ActionBtn>
                      {cancelScheduleError && (
                        <p
                          data-testid="cancel-schedule-error"
                          className="font-mono text-[11px] text-amber-400"
                        >
                          {cancelScheduleError}
                        </p>
                      )}
                    </>
                  )}
                  {retryable && (
                    <>
                      <ActionBtn
                        fullWidth
                        variant="primary"
                        disabled={retrying}
                        onClick={handleRetryPublish}
                      >
                        {retrying ? "Checking postforme…" : "Retry publishing"}
                      </ActionBtn>
                      {retryError && (
                        <p
                          data-testid="retry-publish-error"
                          className="font-mono text-[11px] text-amber-400"
                        >
                          {retryError}
                        </p>
                      )}
                    </>
                  )}
                  {markable && (
                    <ActionBtn fullWidth variant="primary" onClick={() => { setMarkError(""); setMarkOpen(true); }}>
                      Mark as published…
                    </ActionBtn>
                  )}
                  {deletable && (
                    <ActionBtn fullWidth variant="danger" onClick={() => setDeleteOpen(true)}>
                      Delete Video
                    </ActionBtn>
                  )}
                </div>
              )}

              {/* Scheduled for — shown wherever the modal opens, not only where
                  publishing controls are offered: when a post goes out is the
                  one thing a SCHEDULED video exists to say. */}
              {video.status === "SCHEDULED" && video.scheduled_at && (
                <div
                  data-testid="video-modal-scheduled-for"
                  style={{
                    padding: "18px 20px 14px",
                    borderBottom: "1px solid var(--border)",
                    display: "flex",
                    flexDirection: "column",
                    gap: 6,
                  }}
                >
                  <div
                    style={{
                      fontFamily: "var(--mono)",
                      fontSize: 9,
                      textTransform: "uppercase",
                      letterSpacing: "0.14em",
                      color: "var(--dim)",
                    }}
                  >
                    Scheduled for
                  </div>
                  <div style={{ fontFamily: "var(--mono)", fontSize: 12, color: "#38bdf8", lineHeight: 1.5 }}>
                    {formatScheduled(video.scheduled_at, video.scheduled_timezone || timeZone)}
                  </div>
                  {video.scheduled_timezone && video.scheduled_timezone !== timeZone && (
                    <div style={{ fontFamily: "var(--mono)", fontSize: 10.5, color: "var(--dim)" }}>
                      {formatDateTime(video.scheduled_at, timeZone)} {tzLabel}
                    </div>
                  )}
                </div>
              )}

              {/* Published to — one link per live post. Deliberately not under
                  Actions: opening a post changes nothing about the video, and on
                  an archived video it used to be the only thing under that
                  heading, which read as if it did something. */}
              {livePosts.length > 0 && (
                <div
                  data-testid="video-modal-published-to"
                  style={{
                    padding: "18px 20px 14px",
                    borderBottom: "1px solid var(--border)",
                    display: "flex",
                    flexDirection: "column",
                    gap: 8,
                  }}
                >
                  <div
                    style={{
                      fontFamily: "var(--mono)",
                      fontSize: 9,
                      textTransform: "uppercase",
                      letterSpacing: "0.14em",
                      color: "var(--dim)",
                      marginBottom: 4,
                    }}
                  >
                    Published to
                  </div>
                  {livePosts.map((pub) => (
                    <ActionBtn
                      key={pub.id}
                      fullWidth
                      variant="ghost"
                      onClick={() => window.open(pub.post_url, "_blank")}
                    >
                      {platformLabel(pub.platform)} →
                    </ActionBtn>
                  ))}
                </div>
              )}

              {/* Details */}
              <div style={{ padding: "14px 20px" }}>
                <MetaRow label="Strategy" value={<span style={{ textTransform: "capitalize" }}>{video.strategy}</span>} />
                {domainId && <MetaRow label="Domain" value={domain.id === domainId ? domain.name : domainId} />}
                <MetaRow
                  label="Producibility"
                  value={
                    <span>
                      <span style={{ fontFamily: "var(--mono)", fontSize: 15, color: "var(--amber)" }}>
                        {isScored(video.producibility_score) ? video.producibility_score : "—"}
                      </span>
                      {isScored(video.producibility_score) && (
                        <span style={{ color: "var(--dim)", fontSize: 12 }}> / 10</span>
                      )}
                    </span>
                  }
                />
                <MetaRow
                  label="Angle score"
                  value={
                    <span data-testid="angle-score-row" style={{ fontFamily: "var(--mono)", fontSize: 15, color: "var(--amber)" }}>
                      {angleScoreLabel(video.angle_score).split("/")[0]}
                      {(video.angle_score ?? 0) > 0 && (
                        <span style={{ fontFamily: "var(--sans)", color: "var(--dim)", fontSize: 12 }}> / 10</span>
                      )}
                    </span>
                  }
                />
                {video.status !== "TOPIC_PROPOSED" && (
                  <>
                    <MetaRow
                      label="Script profile"
                      value={video.script_profile_id
                        ? (profileName || video.script_profile_id)
                        : <span style={{ color: "var(--dim)" }}>None — generic style</span>}
                    />
                    {/* Left out for a video past its script that has no formula
                        anywhere: it was scripted before formulas existed, and
                        "not yet chosen" would be untrue of it. */}
                    {(hasFormula(video) || video.status === "TOPIC_APPROVED") && (
                      <MetaRow
                        label="Formula"
                        value={<span data-testid="video-formula">{videoFormulaLabel(video, formulaNames)}</span>}
                      />
                    )}
                    {(video.formula_pick ?? "") !== "" && (
                      <MetaRow
                        label="Why this formula"
                        value={
                          <span data-testid="formula-pick-reason">
                            {video.formula_reason || "—"}
                            {formulaEvidenceLine(video.formula_evidence, formulaNames) && (
                              <span
                                data-testid="formula-pick-evidence"
                                style={{ display: "block", color: "var(--dim)", marginTop: 4 }}
                              >
                                {formulaEvidenceLine(video.formula_evidence, formulaNames)}
                              </span>
                            )}
                            {formulaRunnerUp && (
                              <span style={{ display: "block", color: "var(--dim)", marginTop: 4 }}>
                                Runner-up: {formulaLabel(formulaRunnerUp, formulaNames)}
                              </span>
                            )}
                          </span>
                        }
                      />
                    )}
                    {formulaSwitchable && (
                      <div data-testid="switch-formula" style={{ padding: "10px 0", borderBottom: "1px solid var(--border)" }}>
                        <ActionBtn
                          fullWidth
                          variant="ghost"
                          disabled={switchingFormula}
                          onClick={handleSwitchFormula}
                        >
                          {switchingFormula ? "Switching…" : `Switch to ${formulaLabel(formulaRunnerUp, formulaNames)}`}
                        </ActionBtn>
                        {switchFormulaError && (
                          <p data-testid="switch-formula-error" className="font-mono text-[11px] text-amber-400">
                            {switchFormulaError}
                          </p>
                        )}
                      </div>
                    )}
                    {/* The agent group has live pickers at every checkpoint
                        of a non-archived video, so it is read-only here only
                        where no picker is shown. */}
                    {(archived || !atCheckpoint) && (
                      <>
                        <MetaRow label="Agent" value={agentLabel(video, videoAgent)} />
                        <MetaRow
                          label="Agent model"
                          value={video.agent_model
                            ? video.agent_model
                            : <span style={{ color: "var(--dim)" }}>{modelLabel(video, videoAgent)}</span>}
                        />
                        <MetaRow
                          label="Agent effort"
                          value={video.agent_effort
                            ? video.agent_effort
                            : <span style={{ color: "var(--dim)" }}>{effortLabel(video, videoAgent)}</span>}
                        />
                      </>
                    )}
                    <MetaRow label="Visual style" value={
                      <span style={{ display: "flex", alignItems: "center", gap: 8 }}>
                        <span>{videoStyleLabel(video, visualStyles)}</span>
                        <StylePreviewButton styleId={videoStyleId(video)} styles={visualStyles}
                                            testId="video-modal-style-preview" />
                      </span>
                    } />
                    {(video.judge_verdict ?? "") !== "" && (
                      <MetaRow
                        label="Frame judges"
                        value={
                          <span data-testid="judge-verdict"
                                style={video.judge_verdict === "handed_over" ? { color: "var(--amber)" } : undefined}>
                            {video.judge_verdict === "handed_over"
                              ? "Did not pass after 3 rounds. Rendered for you to check: the open findings are in the comments."
                              : "Passed"}
                          </span>
                        }
                      />
                    )}
                    {(video.style_pick ?? "") !== "" && (
                      <MetaRow
                        label="Why this style"
                        value={
                          <span data-testid="style-pick-reason">
                            {video.style_reason || "—"}
                            {runnerUp && (
                              <span style={{ display: "block", color: "var(--dim)", marginTop: 4 }}>
                                Runner-up: {routeLabel(runnerUp, visualStyles)}
                              </span>
                            )}
                          </span>
                        }
                      />
                    )}
                    <MetaRow
                      label="Inserts"
                      value={
                        <span data-testid="video-inserts">
                          {insertsRowText(video, visualStyles)}
                          {video.insert_reason && (
                            <span data-testid="video-inserts-reason" style={{ display: "block", color: "var(--dim)", marginTop: 4 }}>
                              {video.insert_reason}
                            </span>
                          )}
                        </span>
                      }
                    />
                    {switchable && (
                      <div data-testid="switch-style" style={{ padding: "10px 0", borderBottom: "1px solid var(--border)" }}>
                        <ActionBtn
                          fullWidth
                          variant="ghost"
                          disabled={switchingStyle}
                          onClick={handleSwitchStyle}
                        >
                          {switchingStyle ? "Switching…" : `Switch to ${routeLabel(runnerUp, visualStyles)}`}
                        </ActionBtn>
                        {switchStyleError && (
                          <p data-testid="switch-style-error" className="font-mono text-[11px] text-amber-400">
                            {switchStyleError}
                          </p>
                        )}
                      </div>
                    )}
                  </>
                )}
                {/* voice_info comes with the single-video fetch, not the list
                    row the modal opens on, so the rows appear once it lands. */}
                {!voicePickerShown && video.voice_info && (
                  <>
                    <MetaRow
                      label="Voice"
                      value={video.voice_info.agent_picks
                        ? <span data-testid="video-modal-voice-agent-picks">{AGENT_PICKS_LABEL} <span style={{ color: "var(--dim)" }}>(with the script)</span></span>
                        : video.voice_info.name
                        ? video.voice_info.name
                        : video.voice_info.voice_id
                          ? <span>{video.voice_info.voice_id} <span style={{ color: "var(--dim)" }}>(not in roster)</span></span>
                          : <span style={{ color: "var(--dim)" }}>None set</span>}
                    />
                    {!video.voice_info.agent_picks && <MetaRow
                      label="Voice model"
                      value={!video.voice_info.model_id
                        ? <span style={{ color: "var(--dim)" }}>—</span>
                        : video.voice_info.model_voiced
                          ? video.voice_info.model_id
                          : <span>{video.voice_info.model_id} <span style={{ color: "var(--dim)" }}>(current setting)</span></span>}
                    />}
                    {!video.voice_info.agent_picks && typeof video.voice_info.speed === "number" && (
                      <MetaRow
                        label="Voice speed"
                        value={
                          <span data-testid="video-modal-speed">
                            {speedLabel(video.voice_info.speed)}
                            {(video.voice_speed ?? null) === null && (
                              <span style={{ color: "var(--dim)" }}> (voice default)</span>
                            )}
                          </span>
                        }
                      />
                    )}
                    {video.voice_info.other_voices && video.voice_info.other_voices.length > 0 && (
                      <MetaRow
                        label="Other voices"
                        value={video.voice_info.other_voices
                          .map((o) => (o.name ? `${o.name} · ${o.model_id}` : `${o.voice_id} (not in roster)`))
                          .join(", ")}
                      />
                    )}
                  </>
                )}
                {/* The last successful render: '' on every video rendered
                    before the record existed, so the rows hide there. */}
                {video.last_render_renderer_id && (
                  <>
                    <MetaRow
                      label="Rendered by"
                      value={
                        <span data-testid="rendered-by">
                          {video.last_render_renderer_name || video.last_render_renderer_id}
                          <span style={{ color: "var(--dim)" }}>
                            {video.last_render_on_gpu ? " · GPU" : " · CPU"}
                          </span>
                        </span>
                      }
                    />
                    <MetaRow
                      label="Render time"
                      value={<span data-testid="render-time">{formatRenderDuration(video.last_render_seconds)}</span>}
                    />
                  </>
                )}
                <MetaRow label="Created" value={`${formatDateTime(video.created_at, timeZone)} ${tzLabel}`} />
                <MetaRow label="Updated" value={`${formatDateTime(video.updated_at, timeZone)} ${tzLabel}`} />
              </div>

              {/* Cost */}
              <CostBreakdown videoId={video.id} refreshKey={video.updated_at} />

              {/* AI Review Feedback */}
              {video.gemini_feedback && (
                <div
                  style={{
                    borderTop: "1px solid var(--border)",
                    padding: "14px 20px",
                  }}
                >
                  <div
                    style={{
                      fontFamily: "var(--mono)",
                      fontSize: 9,
                      textTransform: "uppercase",
                      letterSpacing: "0.14em",
                      color: "var(--dim)",
                      marginBottom: 8,
                    }}
                  >
                    AI Review Feedback
                  </div>
                  <div style={{ fontSize: 12 }}>
                    <MdContent>
                      {reviewExpanded
                        ? video.gemini_feedback
                        : clipReview(video.gemini_feedback)}
                    </MdContent>
                  </div>
                  {!reviewExpanded &&
                    (isClipped(video.gemini_feedback) || video.gemini_feedback_truncated) && (
                      <button
                        data-testid="review-read-more"
                        onClick={() => {
                          setReviewExpanded(true);
                          // Usually a no-op: the modal refetches the full record
                          // on open, so the whole review is already in hand. This
                          // only does work when the clipped seed row from a list
                          // payload is still in place because that refresh has
                          // not landed yet.
                          if (video.gemini_feedback_truncated) refreshVideo(video.id);
                        }}
                        style={reviewToggleStyle}
                      >
                        Read more
                      </button>
                    )}
                  {reviewExpanded && (
                    <button
                      data-testid="review-read-less"
                      onClick={() => setReviewExpanded(false)}
                      style={reviewToggleStyle}
                    >
                      Show less
                    </button>
                  )}
                </div>
              )}
            </div>
          </div>
          {/* Rendered inside this dialog's content so Base UI treats it as a
              nested child dialog, not a sibling. As a sibling it only worked
              when opened later from the sidebar button; opened together with
              the modal (openRevise, the Quick Actions Revise button) each modal
              marked the other aria-hidden, hiding both from assistive tech.
              It still portals to <body>, so the layout is unchanged. */}
          <ReviseDialog
            open={reviseOpen}
            title={video.title || video.topic}
            onClose={() => setReviseOpen(false)}
            onSubmit={handleReviseSubmit}
          />
        </DialogContent>
      </Dialog>

      {video && (
        <PublishDialog
          open={publishOpen}
          videoId={video.id}
          videoTitle={video.title || video.topic}
          onClose={() => setPublishOpen(false)}
          onPublished={() => {
            refreshVideo(video.id);
            refreshPublications(video.id);
          }}
        />
      )}

      {/* Mark as published (TMDEV-191). Download first: retention counts from
          the first successful post, not from this click, so a partial publish
          older than retention_days loses its mp4 on the worker's next pass. */}
      <Dialog open={markOpen} onOpenChange={(v) => !v && setMarkOpen(false)}>
        <DialogContent
          data-testid="mark-published-dialog"
          className="border-[#1e1e30] bg-[#0d0d1a] text-[#f0f0ff]"
          style={{ maxWidth: 460 }}
        >
          <DialogHeader>
            <DialogTitle style={{ fontSize: 15, fontWeight: 600 }}>Mark this video as published?</DialogTitle>
          </DialogHeader>
          {publicationsState === "ok" ? (
            <p style={{ fontSize: 13, lineHeight: 1.6, color: "var(--dim)", margin: 0 }}>
              It went out to {publishedCount} of {publications.length} account(s); Publishing
              Results has the error for each one that failed. Post it to those accounts by hand,
              then mark it published.
            </p>
          ) : publicationsState === "error" ? (
            <p data-testid="mark-published-pubs-error"
               style={{ fontSize: 13, lineHeight: 1.6, color: "var(--amber)", margin: 0 }}>
              Could not load this video&apos;s publishing results, so the accounts that failed
              cannot be shown. Close the video and open it again to retry.
            </p>
          ) : (
            <p style={{ fontSize: 13, lineHeight: 1.6, color: "var(--dim)", margin: 0 }}>
              Loading the publishing results…
            </p>
          )}
          <p data-testid="mark-published-warning"
             style={{ fontSize: 13, lineHeight: 1.6, color: "var(--amber)", margin: 0 }}>
            Download the video first. Once it is marked published, retention deletes the video
            file on its usual schedule, counted from when it first published — for an older
            publish that can be within a minute.
          </p>
          <a
            data-testid="mark-published-download"
            href={videoStreamUrl(video)}
            download={`${video.id}.mp4`}
            style={{ fontFamily: "var(--mono)", fontSize: 12, color: "var(--cyan)" }}
          >
            ↓ Download video
          </a>
          {markError && (
            <p data-testid="mark-published-error" className="font-mono text-[11px] text-amber-400">
              {markError}
            </p>
          )}
          <div style={{ display: "flex", gap: 8, justifyContent: "flex-end", marginTop: 8 }}>
            <ActionBtn variant="ghost" onClick={() => setMarkOpen(false)}>Cancel</ActionBtn>
            {/* Not before the results load: confirming hands the video to
                retention, and the human must first see which accounts failed. */}
            <ActionBtn variant="primary"
                       disabled={marking || publicationsState !== "ok" || publications.length === 0}
                       onClick={handleMarkPublished}>
              {marking ? "Marking…" : "Mark as published"}
            </ActionBtn>
          </div>
        </DialogContent>
      </Dialog>

      {/* One meaning of "delete" everywhere (TMDEV-84): the files go, the
          record stays, archived. Same operation as the retention sweep. */}
      <Dialog open={deleteOpen} onOpenChange={(v) => !v && setDeleteOpen(false)}>
        <DialogContent
          data-testid="delete-dialog"
          className="border-[#1e1e30] bg-[#0d0d1a] text-[#f0f0ff]"
          style={{ maxWidth: 440 }}
        >
          <DialogHeader>
            <DialogTitle style={{ fontSize: 15, fontWeight: 600 }}>Delete this video?</DialogTitle>
          </DialogHeader>
          <p style={{ fontSize: 13, lineHeight: 1.6, color: "var(--dim)", margin: 0 }}>
            The rendered video and its working files (audio, images, scene config) are
            deleted and cannot be recovered. The record — topic, script, comments,
            publication links and analytics — is kept in the Archive.
          </p>
          <div style={{ display: "flex", gap: 8, justifyContent: "flex-end", marginTop: 8 }}>
            <ActionBtn variant="ghost" onClick={() => setDeleteOpen(false)}>Cancel</ActionBtn>
            <ActionBtn
              variant="danger"
              onClick={() => { onAction(video.id, "delete", video); setDeleteOpen(false); onClose(); }}
            >
              Delete
            </ActionBtn>
          </div>
        </DialogContent>
      </Dialog>
    </>
  );
}
