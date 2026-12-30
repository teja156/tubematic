"use client";

import type { CSSProperties } from "react";
import type { GpuStatus } from "@/lib/types";
import { ALLOW_3D_TITLE, allow3dDisabled, allow3dGate, allow3dNote } from "@/lib/allow3d";

/**
 * Freestyle's Allow 3D switch (TMDEV-272), shown beside the style picker
 * wherever a style is chosen and only while that style is Freestyle (the
 * caller decides, with lib/allow3d.ts::allow3dApplies). It can be turned on
 * only while a renderer's GPU is working; one that is on can always be turned
 * off, and says so when the GPU has gone since.
 *
 * `compact` is the Quick Actions row's form: a checkbox and "3D" that sit on
 * the style field's caption line, so the row gets no wider. Its reason is in
 * the hover text alone, like the Inserts picker's lock.
 */
export function Allow3DSwitch({ testId, checked, gpu, onChange, caption, compact = false, style }: {
  testId: string;
  checked: boolean;
  gpu: Pick<GpuStatus, "status"> | null | undefined;
  onChange: (next: boolean) => void;
  /** A field caption above the switch, where the fields beside it have one (New Video). */
  caption?: string;
  compact?: boolean;
  style?: CSSProperties;
}) {
  const gate = allow3dGate(gpu);
  const disabled = allow3dDisabled(checked, gate);
  const note = allow3dNote(checked, gate);
  const title = note ? `${ALLOW_3D_TITLE} ${note}${/[.…]$/.test(note) ? "" : "."}` : ALLOW_3D_TITLE;
  const input = (
    <input
      type="checkbox"
      role="switch"
      data-testid={testId}
      aria-label="Allow 3D"
      aria-checked={checked}
      checked={checked}
      disabled={disabled}
      onChange={(e) => onChange(e.target.checked)}
      style={{ accentColor: "var(--cyan)", margin: 0 }}
    />
  );
  if (compact) {
    return (
      <label
        title={title}
        style={{
          display: "inline-flex", alignItems: "center", gap: 4, fontFamily: "var(--mono)", fontSize: 9,
          letterSpacing: "0.14em", lineHeight: 1, whiteSpace: "nowrap",
          color: note && checked ? "var(--amber)" : "var(--dim)", cursor: disabled ? "not-allowed" : "pointer",
          opacity: disabled ? 0.55 : 1, ...style,
        }}
      >
        {input}
        3D
      </label>
    );
  }
  return (
    <span style={{ display: "inline-flex", flexDirection: "column", gap: 4, minWidth: 0, ...style }}>
      {caption && (
        <span style={{ fontFamily: "var(--mono)", fontSize: 9, letterSpacing: "0.14em", textTransform: "uppercase",
                       color: "var(--dim)" }}>{caption}</span>
      )}
      <label
        title={title}
        style={{
          display: "inline-flex", alignItems: "center", gap: 6, fontFamily: "var(--mono)", fontSize: 11,
          whiteSpace: "nowrap", minHeight: 24,
          color: disabled ? "var(--mute)" : "var(--ink)", cursor: disabled ? "not-allowed" : "pointer",
        }}
      >
        {input}
        Allow 3D
      </label>
      {note && (
        <span data-testid={`${testId}-note`}
              style={{ fontFamily: "var(--mono)", fontSize: 10, lineHeight: 1.3, whiteSpace: "normal",
                       color: checked ? "var(--amber)" : "var(--mute)" }}>
          {note}
        </span>
      )}
    </span>
  );
}
