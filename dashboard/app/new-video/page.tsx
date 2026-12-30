"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import type { Agent, GpuStatus, Project, ScriptProfile, Video, VisualStyle, Voice } from "@/lib/types";
import { SectionLabel } from "@/components/SectionLabel";
import { VoicePreviewButton } from "@/components/VoicePreviewButton";
import { AgentPickers, Field, resolvePickedModel, selectStyle } from "@/components/AgentPickers";
import { effortOptionLabel } from "@/lib/agents";
import { NO_DOMAIN_DEFAULTS, domainAgent, domainDefaults } from "@/lib/domains";
import { FREESTYLE, illustratedAvailable } from "@/lib/visualStyles";
import { StylePicker } from "@/components/StylePicker";
import { Allow3DSwitch } from "@/components/Allow3DSwitch";
import { allow3dApplies, allow3dGate } from "@/lib/allow3d";
import { AGENT_PICKS_LABEL, agentPicksVoice, voiceLabel } from "@/lib/voices";
import { ANGLE_MAX_CHARS, angleLength, cleanAngle, fetchAngleKinds, type AngleKind } from "@/lib/angles";
import { useVisualStyles } from "@/components/VisualStylesProvider";
import { formulaOptions } from "@/lib/scriptFormulas";
import { INSERT_MODE_OPTIONS, INSERTS_TITLE, insertMode, insertsLockedReason, type InsertMode } from "@/lib/inserts";
import { useScriptFormulaNames } from "@/lib/useScriptFormulas";

// The fixed domain every submission here is filed into. Keep in sync:
// renderer/api/pipeline.py MANUAL_PROJECT_ID.
const MANUAL_PROJECT_ID = "manual";

// Submitting a video by hand, without an agent harness (TMDEV-118). Every
// video made here goes into the one "Manual Videos" domain, unscored — there
// is no agent at submit time to match a domain or score the topic, and
// submitting it is itself the approval. See POST /videos/manual.

function apiFetch(path: string, init?: RequestInit) {
  return fetch(`/api/proxy${path}`, { cache: "no-store", ...init });
}

// Keep in sync: renderer/api/pipeline.py's VIDEO_TITLE_MAX_LEN.
const TITLE_MAX = 70;

const mono = { fontFamily: "var(--mono)" } as const;

const inputStyle = {
  ...mono, fontSize: 12, width: "100%", padding: "8px 10px",
  background: "var(--panel)", border: "1px solid var(--border-2)", color: "var(--ink)",
} as const;

export default function NewVideoPage() {
  const visualStyles = useVisualStyles();
  // undefined until /agents answers, and left so if it never does.
  const [agents, setAgents] = useState<Agent[] | undefined>(undefined);
  const [agentsFailed, setAgentsFailed] = useState(false);
  const [voices, setVoices] = useState<Voice[]>([]);
  const [installVoiceId, setInstallVoiceId] = useState("");
  // The manual domain's own default voice, which the API seeds a submission
  // with when no voice is picked (TMDEV-121). "" until the domain has one —
  // it only exists after the first manual video.
  const [manualVoiceId, setManualVoiceId] = useState("");
  // The manual domain's other defaults; the agent, model and effort among them
  // are what Automatic means on this page.
  const [manualDefaults, setManualDefaults] = useState(NO_DOMAIN_DEFAULTS);
  const [canIllustrate, setCanIllustrate] = useState(true);
  const [gpu, setGpu] = useState<GpuStatus | null>(null);
  const [profiles, setProfiles] = useState<ScriptProfile[]>([]);

  const [title, setTitle] = useState("");
  const [topic, setTopic] = useState("");
  // Optional: what the opening will use. Left empty, the agent finds an angle
  // when it picks the video up. null kinds = the list has not loaded, and the
  // field is not offered: a sentence cannot be saved without its kind.
  const [angle, setAngle] = useState("");
  const [angleKind, setAngleKind] = useState("");
  const [angleKinds, setAngleKinds] = useState<AngleKind[] | null>(null);
  // "" is Automatic: no agent_id is sent and the API deals one by weight.
  const [agentId, setAgentId] = useState("");
  // null = untouched, the idiom every per-video picker uses.
  const [model, setModel] = useState<string | null>(null);
  const [effort, setEffort] = useState("");
  const [profileId, setProfileId] = useState("");
  // "" is Auto: a formula is picked for the video from its topic.
  const [formula, setFormula] = useState("");
  const formulaNames = useScriptFormulaNames(true);
  const [style, setStyle] = useState<VisualStyle>(FREESTYLE);
  // The Inserts setting (TMDEV-224). null = untouched: nothing is sent and the
  // API starts the video on the manual domain's default, which is what shows.
  const [insertModePick, setInsertModePick] = useState<InsertMode | null>(null);
  // Freestyle's Allow 3D switch (TMDEV-272). null = untouched: nothing is sent and
  // the API starts the video on the manual domain's default, which it takes only
  // while a GPU works, so that is what shows.
  const [allow3dPick, setAllow3dPick] = useState<boolean | null>(null);
  const [voiceId, setVoiceId] = useState("");
  const [approve, setApprove] = useState(true);

  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");
  const [created, setCreated] = useState<Pick<Video, "id" | "title" | "status"> | null>(null);

  // One-shot, not polled — the same reasoning as PipelineClient: these change
  // on other pages, and a stale list only lasts until the next page load.
  useEffect(() => {
    fetchAngleKinds().then(setAngleKinds);
    apiFetch("/agents")
      .then((r) => r.json())
      .then((data: Agent[]) => {
        if (Array.isArray(data)) setAgents(data);
        else setAgentsFailed(true);
      })
      .catch(() => setAgentsFailed(true));
    apiFetch("/settings")
      .then((r) => r.json())
      .then((s) => {
        setVoices(s.elevenlabs_voices ?? []);
        setInstallVoiceId(s.elevenlabs_voice_id ?? "");
        setCanIllustrate(illustratedAvailable(s));
      })
      .catch(() => {});
    apiFetch("/render/gpu")
      .then((r) => (r.ok ? r.json() : null))
      .then((g) => setGpu(g && typeof g.status === "string" ? (g as GpuStatus) : null))
      .catch(() => {});
    apiFetch("/projects")
      .then((r) => r.json())
      .then((rows: Project[]) => {
        const manual = Array.isArray(rows) ? rows.find((p) => p.id === MANUAL_PROJECT_ID) : undefined;
        setManualVoiceId(manual?.default_voice_id ?? "");
        if (manual) setManualDefaults(domainDefaults(manual));
      })
      .catch(() => {});
    apiFetch("/script-profiles")
      .then((r) => r.json())
      .then((data: ScriptProfile[]) => setProfiles(Array.isArray(data) ? data : []))
      .catch(() => {});
  }, []);

  const liveAgents = (agents ?? []).filter((a) => !a.archived_at);
  const picked = liveAgents.find((a) => a.id === agentId) ?? null;
  // Under Automatic the agent is not known until the API deals it, so the
  // model stays "" (its default). A picked agent's model is pinned, as
  // approving a topic pins it, so the row records which model made the video.
  const resolvedModel = resolvePickedModel(picked, model);
  // What Automatic resolves to here: the manual domain's agent while it is
  // live, with its model while the agent still offers it, and the domain's
  // effort. The API seeds a submission the same way (POST /videos/manual), and
  // deals by weight when the domain names no live agent. Picking an agent on
  // this page takes none of the three from the domain.
  const domainLive = domainAgent(agents, manualDefaults.default_agent_id);
  const domainModel = domainLive?.models.includes(manualDefaults.default_agent_model)
    ? manualDefaults.default_agent_model : "";
  // While the agent list has not loaded (or failed), whether the domain's
  // agent is live is unknown, so the agent and model choices only say that
  // the domain has one.
  const unlisted = agents === undefined && manualDefaults.default_agent_id !== "";
  const automatic = {
    agent: domainLive ? `Domain default (${domainLive.name})`
      : unlisted ? "Domain default" : "Automatic (dealt by weight)",
    model: domainModel ? `${domainModel} (domain default)`
      : unlisted && manualDefaults.default_agent_model ? "Domain default" : "Agent default",
    effort: manualDefaults.default_agent_effort
      ? `${manualDefaults.default_agent_effort} (domain default)` : effortOptionLabel(domainLive),
  };
  const readyProfiles = profiles.filter((p) => p.status === "READY");
  const insertsLocked = insertsLockedReason(style, visualStyles);
  // What "Default" resolves to: the manual domain's voice while it is still in
  // the roster (the API skips a stale one the same way), else the install's.
  // With no manual-domain voice and descriptions in the roster, no voice is
  // the default: the agent picks one with the script (TMDEV-268).
  const manualVoiceLive = voices.some((v) => v.voice_id === manualVoiceId);
  const agentVoice = !manualVoiceLive && agentPicksVoice(voices);
  const defaultVoiceId = manualVoiceLive ? manualVoiceId : agentVoice ? "" : installVoiceId;
  const defaultVoiceName = voices.find((v) => v.voice_id === defaultVoiceId)?.name;

  // Code points, not UTF-16 units: the API counts with Python's len(), so an
  // emoji is one character there and two in .length — which would disable
  // submit for a title the API accepts.
  const titleLen = Array.from(title.trim()).length;
  const angleText = cleanAngle(angle);
  const angleLen = angleLength(angle);
  // No sentence is fine. A sentence needs its kind and has to fit.
  const angleOk = angleText === "" || (angleKind !== "" && angleLen <= ANGLE_MAX_CHARS);
  const canSubmit = titleLen > 0 && titleLen <= TITLE_MAX && topic.trim() !== "" && angleOk && !submitting;

  async function submit() {
    if (!canSubmit) return;
    setSubmitting(true);
    setError("");
    setCreated(null);
    const body: Record<string, unknown> = {
      title: title.trim(),
      topic: topic.trim(),
      approve,
      ...(agentId ? { agent_id: agentId } : {}),
      agent_model: resolvedModel,
      agent_effort: effort,
      script_profile_id: profileId,
      formula_choice: formula,
      visual_style: style,
      ...(insertModePick !== null ? { insert_mode: insertModePick } : {}),
      ...(allow3dPick !== null && allow3dApplies(style) ? { allow_3d: allow3dPick } : {}),
      voice_id: voiceId,
      ...(angleText ? { angle: angleText, angle_kind: angleKind } : {}),
    };
    try {
      const r = await apiFetch("/videos/manual", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      const data = await r.json().catch(() => ({}));
      if (!r.ok) {
        setError(data?.error ?? "Could not submit the video.");
        return;
      }
      setCreated({ id: data.id, title: data.title, status: data.status });
      // The pickers are kept: someone submitting several videos in a row
      // usually wants the same agent and style for each.
      setTitle("");
      setTopic("");
      setAngle("");
      setAngleKind("");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not submit the video.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <>
      <SectionLabel label="New Video" />

      <div style={{ maxWidth: 820, display: "flex", flexDirection: "column", gap: 16 }}>
        <div style={{ ...mono, fontSize: 11, color: "var(--dim)", lineHeight: 1.6 }}>
          Submit a video yourself. It is filed under the <b>Manual Videos</b> domain and is not
          scored — you asked for it, so it needs no rubric to get in.
        </div>

        <Field label="Title" note={`${titleLen}/${TITLE_MAX} — the short name shown on cards`}>
          <input
            data-testid="new-video-title"
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            placeholder="How DNS resolves a name"
            style={{ ...inputStyle, borderColor: titleLen > TITLE_MAX ? "var(--red)" : "var(--border-2)" }}
          />
        </Field>

        <Field label="Topic" note="The full brief the agent writes the script from">
          <textarea
            data-testid="new-video-topic"
            value={topic}
            onChange={(e) => setTopic(e.target.value)}
            rows={6}
            placeholder="What the video is about, and anything it must cover"
            style={{ ...inputStyle, resize: "vertical", lineHeight: 1.5 }}
          />
        </Field>

        {/* Two fields, each with its own label: one label around both controls
            would give the text box a name that includes every kind. */}
        {angleKinds && (
          <>
            <Field
              label="Angle (optional)"
              note={`${angleLen}/${ANGLE_MAX_CHARS} — one sentence saying what the opening will use. Leave it empty and the agent finds one.`}
            >
              <textarea
                data-testid="new-video-angle"
                value={angle}
                onChange={(e) => setAngle(e.target.value)}
                aria-invalid={angleLen > ANGLE_MAX_CHARS}
                rows={2}
                placeholder="The backup reported success for a year while it copied an empty folder"
                style={{ ...inputStyle, resize: "vertical", lineHeight: 1.5, borderColor: angleLen > ANGLE_MAX_CHARS ? "var(--red)" : "var(--border-2)" }}
              />
            </Field>
            <Field label="Angle kind" note="Needed once an angle is written">
              <select
                data-testid="new-video-angle-kind"
                value={angleKind}
                onChange={(e) => setAngleKind(e.target.value)}
                disabled={angleText === ""}
                aria-invalid={angleText !== "" && angleKind === ""}
                style={{ ...inputStyle, borderColor: angleText !== "" && angleKind === "" ? "var(--red)" : "var(--border-2)" }}
              >
                <option value="">{angleText === "" ? "Choose once the angle is written" : "Choose the angle's kind"}</option>
                {angleKinds.map((k) => (
                  <option key={k.id} value={k.id}>{k.label}</option>
                ))}
              </select>
            </Field>
          </>
        )}

        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))", gap: 14 }}>
          <AgentPickers
            agents={agents}
            agentsFailed={agentsFailed}
            agentId={agentId}
            model={model}
            effort={effort}
            onAgent={(id) => { setAgentId(id); setModel(null); }}
            onModel={setModel}
            onEffort={setEffort}
            testIdPrefix="new-video"
            automatic={automatic}
          />

          <Field label="Script profile">
            <select
              data-testid="new-video-profile"
              value={profileId}
              onChange={(e) => setProfileId(e.target.value)}
              style={selectStyle}
            >
              <option value="">No profile (generic style)</option>
              {readyProfiles.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
            </select>
          </Field>

          <Field label="Formula">
            <select
              data-testid="new-video-formula"
              value={formula}
              onChange={(e) => setFormula(e.target.value)}
              title="The structure the script is written in. Auto picks one from the topic."
              style={selectStyle}
            >
              {formulaOptions(formulaNames, formula).map((o) => (
                <option key={o.value} value={o.value}>{o.label}</option>
              ))}
            </select>
          </Field>

          <Field label="Visual style">
            <StylePicker
              testId="new-video-style"
              styles={visualStyles}
              canUseOpenAI={canIllustrate}
              gpu={gpu}
              value={style}
              onChange={(next) => setStyle(next as VisualStyle)}
              buttonStyle={{ ...selectStyle, display: "flex" }}
            />
          </Field>

          {/* Only inside Freestyle. */}
          {allow3dApplies(style) && (
            <Allow3DSwitch
              testId="new-video-allow-3d"
              caption="3D"
              checked={allow3dPick ?? (manualDefaults.default_allow_3d && allow3dGate(gpu) === "ok")}
              gpu={gpu}
              onChange={setAllow3dPick}
            />
          )}

          <Field label="Inserts">
            {/* A style that takes no inserts shows None, locked. */}
            <select
              data-testid="new-video-inserts-select"
              value={insertsLocked ? "none" : (insertModePick ?? manualDefaults.default_insert_mode)}
              disabled={insertsLocked !== ""}
              onChange={(e) => setInsertModePick(insertMode(e.target.value))}
              title={insertsLocked || INSERTS_TITLE}
              style={{ ...selectStyle, ...(insertsLocked ? { opacity: 0.5 } : {}) }}
            >
              {INSERT_MODE_OPTIONS.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
            </select>
          </Field>

          <div style={{ display: "flex", gap: 6, alignItems: "flex-end" }}>
            <div style={{ flex: 1, minWidth: 0 }}>
              <Field label="Voice">
                <select
                  data-testid="new-video-voice"
                  value={voiceId}
                  onChange={(e) => setVoiceId(e.target.value)}
                  style={selectStyle}
                >
                  <option value="">{agentVoice ? AGENT_PICKS_LABEL : defaultVoiceName ? `Default (${defaultVoiceName})` : "Default"}</option>
                  {voices.map((v) => <option key={v.voice_id} value={v.voice_id}>{voiceLabel(v)}</option>)}
                </select>
              </Field>
            </div>
            <VoicePreviewButton voiceId={voiceId || defaultVoiceId} disabled={!(voiceId || defaultVoiceId)} />
          </div>
        </div>

        <label style={{ ...mono, fontSize: 12, color: "var(--ink)", display: "flex", gap: 8, alignItems: "flex-start", cursor: "pointer" }}>
          <input
            type="checkbox"
            data-testid="new-video-approve"
            checked={approve}
            onChange={(e) => setApprove(e.target.checked)}
            style={{ marginTop: 2 }}
          />
          <span>
            Automatically approve topic
            <span style={{ display: "block", fontSize: 10, color: "var(--mute)", marginTop: 2 }}>
              {approve
                ? "Lands at TOPIC_APPROVED — the agent starts scripting on its next poll."
                : "Lands at TOPIC_PROPOSED — approve it on the Pipeline page first."}
            </span>
          </span>
        </label>

        {error && (
          <div data-testid="new-video-error" style={{ ...mono, fontSize: 11, color: "var(--red)" }}>
            {error}
          </div>
        )}
        {created && (
          <div data-testid="new-video-success" style={{ ...mono, fontSize: 11, color: "var(--green)" }}>
            Submitted “{created.title}” at {created.status}.{" "}
            <Link href="/" style={{ color: "var(--amber)" }}>Open the Pipeline →</Link>
          </div>
        )}

        <button
          data-testid="new-video-submit"
          onClick={submit}
          disabled={!canSubmit}
          style={{
            ...mono, fontSize: 11, padding: "9px 14px", alignSelf: "flex-start",
            cursor: canSubmit ? "pointer" : "not-allowed",
            background: "transparent", border: "1px solid var(--amber)", color: "var(--amber)",
            textTransform: "uppercase", letterSpacing: "0.1em",
            opacity: canSubmit ? 1 : 0.5,
          }}
        >
          {submitting ? "Submitting…" : "Submit video"}
        </button>
      </div>
    </>
  );
}
