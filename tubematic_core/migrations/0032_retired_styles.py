"""0032 — retire System Flow, Terminal Doc and Whiteboard (TMDEV-262).

The three styles are removed: their packs, scenes and validators are gone, so
nothing may still name them. A video in one of them goes back to Auto; a video
that only used System Flow or Terminal Doc insert scenes loses those inserts.

Data changes (archived videos and finished ones, PUBLISHED,
PARTIALLY_PUBLISHED, SCHEDULED, PUBLISHING, TOPIC_REJECTED and FAILED, are left
as they are: they are history and are never drawn again):

- A domain whose default style is one of them gets 'auto'.
- A style_runner_up naming one of them is cleared: the dashboard's switch to it
  would be refused.
- A video whose style (visual_style or style_pick) is one of them goes back to
  Auto the way 0029 sent its unvoiced videos back: its style pick, recorded
  renderer and canvas, formula pick and insert decision are cleared. One at
  SCRIPT_READY (or a revision with a script) returns to TOPIC_APPROVED so its
  agent picks a style and writes a new script; a topic revision with no script
  stays at REVISION_REQUESTED.
- A video not yet voiced whose main style survives but which chose a removed
  insert keeps its script: the removed id leaves insert_styles and the
  segments marked with it lose the mark, so the main style draws them. One
  with no script yet has its insert decision cleared, to be made again.
- A voiced or rendered video (VOICING to VIDEO_APPROVED, or a revision with a
  voice file) that names a removed style or insert goes back to TOPIC_APPROVED
  for a new script, and its voice, timeline, scene-config and render are
  dropped from the row (the files stay on disk). Its next voicing is charged.
  upgrade.py refuses while such a video exists unless --force is given
  (voiced_videos() below is what it lists).
- Each video moved gets a comment saying why.

The style ids, statuses and SQL are written out here rather than imported: a
shipped migration must do the same thing forever.

One-way. 2.3.x refuses a newer schema, so a rollback means restoring the
automatic pre-migration backup.

*** THIS FILE HAS SHIPPED ONCE MERGED. DO NOT EDIT IT. ***
"""
import datetime
import json

_REMOVED = ("system_flow", "terminal_doc", "whiteboard")
_LABELS = {"system_flow": "System Flow", "terminal_doc": "Terminal Doc", "whiteboard": "Whiteboard"}
_FINISHED = ("PUBLISHED", "PARTIALLY_PUBLISHED", "SCHEDULED", "PUBLISHING", "TOPIC_REJECTED", "FAILED")
_UNVOICED = ("TOPIC_PROPOSED", "TOPIC_APPROVED", "SCRIPT_READY")


def _columns(con, table: str) -> set:
    return {row[1] for row in con.execute(f"PRAGMA table_info({table})")}


def _json(raw):
    try:
        return json.loads(raw) if raw else None
    except (TypeError, ValueError):
        return None


def _removed_inserts(insert_styles, segments) -> list:
    """The removed insert ids a video chose or its script marks, in order."""
    found = []
    chosen = _json(insert_styles)
    for sid in chosen if isinstance(chosen, list) else []:
        if sid in _REMOVED and sid not in found:
            found.append(sid)
    segs = _json(segments)
    for seg in segs if isinstance(segs, list) else []:
        mark = seg.get("insert") if isinstance(seg, dict) else None
        mark = mark.strip() if isinstance(mark, str) else ""
        if mark in _REMOVED and mark not in found:
            found.append(mark)
    return found


def _affected(con):
    """Every unfinished, unarchived video that names a removed style, as
    (row, removed main style or "", removed insert ids, voiced)."""
    cols = _columns(con, "videos")
    get = lambda name: name if name in cols else "''"  # noqa: E731
    finished = ",".join("?" * len(_FINISHED))
    rows = con.execute(
        f"SELECT id, topic, status, visual_style, {get('style_pick')} AS style_pick, "
        f"{get('insert_styles')} AS insert_styles, {get('script_segments')} AS script_segments, "
        f"{get('voice_file_path')} AS voice_file_path, "
        f"{get('script')} AS script FROM videos "
        f"WHERE status NOT IN ({finished}) AND archived_at IS NULL ORDER BY created_at, id",
        _FINISHED).fetchall()
    out = []
    for row in rows:
        vid, topic, status, style, pick, inserts, segments, voice, script = row
        main = style if style in _REMOVED else pick if pick in _REMOVED else ""
        removed = _removed_inserts(inserts, segments)
        if not main and not removed:
            continue
        voiced = status not in _UNVOICED and not (status == "REVISION_REQUESTED" and not (voice or ""))
        out.append(({"id": vid, "topic": topic, "status": status, "insert_styles": inserts,
                     "script_segments": segments, "scripted": bool(script or segments)},
                    main, removed, voiced))
    return out


def voiced_videos(con) -> list:
    """The videos this migration would send back for a new script and a paid
    re-voicing, as dicts (id, topic, status, styles), read-only. upgrade.py
    lists them and refuses unless --force."""
    return [{"id": row["id"], "topic": row["topic"], "status": row["status"],
             "styles": [_LABELS[s] for s in ([main] if main else []) + [s for s in removed if s != main]]}
            for row, main, removed, voiced in _affected(con) if voiced]


def _strip_marks(segments):
    segs = _json(segments)
    if not isinstance(segs, list):
        return segments
    changed = False
    for seg in segs:
        if isinstance(seg, dict) and isinstance(seg.get("insert"), str) and seg["insert"].strip() in _REMOVED:
            del seg["insert"]
            changed = True
    return json.dumps(segs) if changed else segments


def _filter_inserts(insert_styles):
    chosen = _json(insert_styles)
    if not isinstance(chosen, list):
        return insert_styles
    return json.dumps([s for s in chosen if s not in _REMOVED])


def up(con):
    now = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    marks = ",".join("?" * len(_REMOVED))
    cols = _columns(con, "videos")

    con.execute(f"UPDATE projects SET default_visual_style = 'auto' "
                f"WHERE default_visual_style IN ({marks})", _REMOVED)

    # Every column a fresh script, voicing and render write again. The files
    # they point at stay on disk.
    dropped = [c for c in ("voice_file_path", "timeline_path", "scene_config_path", "video_path",
                           "tts_text", "gemini_feedback", "renderer_id", "render_claim_id",
                           "render_lease_until", "render_started_at", "render_uploaded_at") if c in cols]
    nulled = [c for c in ("voiced_speed",) if c in cols]
    clear_voice = "".join(f"{c} = '', " for c in dropped) + "".join(f"{c} = NULL, " for c in nulled)
    clear_style = ("visual_style = 'auto', style_pick = '', style_runner_up = '', style_reason = '', "
                   "resolved_renderer = '', resolved_visual_style = '', ")
    clear_formula = "formula_pick = '', formula_runner_up = '', formula_reason = '', formula_evidence = '', "
    moved = "agent_no_progress_count = 0, agent_stuck_at = NULL, updated_at = ?"

    set_segments = "script_segments = ?, " if "script_segments" in cols else ""
    for row, main, removed, voiced in _affected(con):
        vid, status = row["id"], row["status"]
        segments = _strip_marks(row["script_segments"])
        seg_arg = (segments,) if set_segments else ()
        others = [s for s in removed if s != main]
        if main or voiced:
            # A new script: back to Topic Approved, or a topic revision with no
            # script yet stays where it is so the person's request is still done.
            target = (status if status == "REVISION_REQUESTED" and not row["scripted"] and not voiced
                      else status if status in ("TOPIC_PROPOSED", "TOPIC_APPROVED") else "TOPIC_APPROVED")
            con.execute(
                "UPDATE videos SET " + (clear_style if main else "") + clear_formula
                + (clear_voice if voiced else "") + "insert_styles = '', insert_reason = '', "
                + set_segments + "status = ?, " + moved + " WHERE id = ?", seg_arg + (target, now, vid))
            what = (f"{_LABELS[main]}, this video's style, was removed, so its style is back on Auto."
                    if main else f"{' and '.join(_LABELS[s] for s in others)} insert scenes were removed, "
                                 "and this video's script used them.")
            if main and others:
                what += f" Its {' and '.join(_LABELS[s] for s in others)} inserts went too."
            then = ("Its agent writes a new script, and voicing it is charged again; the old voice "
                    "and render are no longer used." if voiced
                    else "Auto picks its style when the topic is approved." if status == "TOPIC_PROPOSED"
                    else "The topic revision asked for is still to be done; Auto picks the style once the "
                         "revised topic is approved." if target == "REVISION_REQUESTED"
                    else "Its agent picks a style before the script." if status == "TOPIC_APPROVED"
                    else "Its agent picks a style and writes a new script; the old script is discarded.")
        elif not row["scripted"]:
            # No script yet: the insert decision is made again from what is left.
            con.execute("UPDATE videos SET insert_styles = '', insert_reason = '', " + moved + " WHERE id = ?",
                        (now, vid))
            what = f"{' and '.join(_LABELS[s] for s in removed)} insert scenes were removed."
            then = "Its agent decides its inserts again from the insert styles that are left."
        else:
            # Not voiced and the main style survives: keep the script, drop the
            # removed inserts, and let the main style draw the marked segments.
            con.execute("UPDATE videos SET insert_styles = ?, " + set_segments + moved + " WHERE id = ?",
                        (_filter_inserts(row["insert_styles"]),) + seg_arg + (now, vid))
            what = f"{' and '.join(_LABELS[s] for s in removed)} insert scenes were removed."
            then = ("The script keeps the segments that were marked for them, and its main style draws them."
                    if segments != row["script_segments"] else "Its script used none of them.")
        con.execute(
            "INSERT INTO comments (video_id, author, content, created_at) VALUES (?, 'human', ?, ?)",
            (vid, f"Upgrade to 2.4.0: {what} {then}", now))

    con.execute(f"UPDATE videos SET style_runner_up = '' WHERE style_runner_up IN ({marks})", _REMOVED)
