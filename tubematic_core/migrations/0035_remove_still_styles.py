"""0035 — remove Process Cast, Comic Panels and Archive and Engraving (TMDEV-265).

The three styles are removed: their packs, scenes and validators are gone, so
nothing unfinished may still name them.

Data changes (archived videos and finished ones, PUBLISHED,
PARTIALLY_PUBLISHED, SCHEDULED, PUBLISHING, TOPIC_REJECTED and FAILED, are left
as they are, as in 0032: their render is made and is never drawn again):

- A domain whose default style is one of them gets 'auto'.
- A style_runner_up naming one of them is cleared: the dashboard's switch to it
  would be refused.
- A video whose style (visual_style or style_pick) is one of them goes back to
  Auto the way 0032 and 0034 sent theirs back: its style pick, recorded
  renderer and canvas, formula pick and insert decision are cleared. One with a
  script returns to TOPIC_APPROVED so its agent writes a new script; a topic
  revision with no script stays at REVISION_REQUESTED. The old script text
  stays on the row, as in 0032 and 0034. 0036, which ships with this migration,
  renames 'auto' and leaves a video waiting at the topic unmarked, so it is a
  Freestyle video.
- A voiced or rendered one (VOICING to VIDEO_APPROVED, or a revision with a
  voice file) goes back too, because the code that draws it is gone. Its voice,
  timeline, scene-config and render are dropped from the row (the files stay on
  disk), and its next voicing is charged. upgrade.py refuses while such a video
  exists unless --force is given (voiced_videos() below is what it lists).
- Each video changed gets a comment saying why. updated_at and the stuck
  counter change only with the status: the worker keys its notifications on
  status and updated_at, so a row that stays put is not announced again.

The style ids, statuses and SQL are written out here rather than imported: a
shipped migration must do the same thing forever.

One-way. An older version refuses a newer schema, so a rollback means restoring
the automatic pre-migration backup.

*** THIS FILE HAS SHIPPED ONCE MERGED. DO NOT EDIT IT. ***
"""
import datetime

_LABELS = {"process_cast": "Process Cast", "comic_panels": "Comic Panels",
           "archive_engraving": "Archive and Engraving"}
_REMOVED = tuple(_LABELS)
_FINISHED = ("PUBLISHED", "PARTIALLY_PUBLISHED", "SCHEDULED", "PUBLISHING", "TOPIC_REJECTED", "FAILED")
_UNVOICED = ("TOPIC_PROPOSED", "TOPIC_APPROVED", "SCRIPT_READY")

# What the pick and the script decided, and what voicing and rendering wrote.
_CHOICES = ("style_pick", "style_runner_up", "style_reason", "resolved_renderer", "resolved_visual_style",
            "formula_pick", "formula_runner_up", "formula_reason", "formula_evidence",
            "insert_styles", "insert_reason")
_PRODUCED = ("voice_file_path", "timeline_path", "scene_config_path", "video_path", "tts_text",
             "gemini_feedback", "renderer_id", "render_claim_id", "render_lease_until",
             "render_started_at", "render_uploaded_at", "judge_verdict")


def _columns(con) -> set:
    return {row[1] for row in con.execute("PRAGMA table_info(videos)")}


def _affected(con) -> list:
    """Every unfinished, unarchived video in a removed style, read-only. A
    database adopted from a very old install can lack a column a later start-up
    adds; it is read as '' there."""
    cols = _columns(con)
    get = lambda name: name if name in cols else "''"  # noqa: E731
    finished = ",".join("?" * len(_FINISHED))
    rows = con.execute(
        f"SELECT id, topic, status, visual_style, {get('style_pick')}, {get('voice_file_path')}, "
        f"{get('script')}, {get('script_segments')} FROM videos "
        f"WHERE status NOT IN ({finished}) AND archived_at IS NULL ORDER BY created_at, id",
        _FINISHED).fetchall()
    out = []
    for vid, topic, status, style, pick, voice, script, segments in rows:
        removed = style if style in _REMOVED else pick if pick in _REMOVED else ""
        if removed:
            out.append({"id": vid, "topic": topic, "status": status, "style": removed,
                        "scripted": bool(script or segments),
                        "voiced": status not in _UNVOICED
                        and not (status == "REVISION_REQUESTED" and not (voice or ""))})
    return out


def voiced_videos(con) -> list:
    """The videos this migration would send back for a new script and a paid
    re-voicing, as dicts (id, topic, status, styles), read-only. upgrade.py
    lists them and refuses unless --force."""
    return [{"id": v["id"], "topic": v["topic"], "status": v["status"], "styles": [_LABELS[v["style"]]]}
            for v in _affected(con) if v["voiced"]]


def up(con):
    now = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    marks = ",".join("?" * len(_REMOVED))
    cols = _columns(con)

    con.execute(f"UPDATE projects SET default_visual_style = 'auto' "
                f"WHERE default_visual_style IN ({marks})", _REMOVED)

    for v in _affected(con):
        status = v["status"]
        # A topic revision with no script yet stays where it is, so what the
        # person asked for is still done.
        stays = status in ("TOPIC_PROPOSED", "TOPIC_APPROVED") or (
            status == "REVISION_REQUESTED" and not v["voiced"] and not v["scripted"])
        cleared = [c for c in _CHOICES + (_PRODUCED if v["voiced"] else ()) if c in cols]
        sets = ["visual_style = 'auto'"] + [f"{c} = ''" for c in cleared]
        args = []
        if v["voiced"] and "voiced_speed" in cols:
            sets.append("voiced_speed = NULL")
        if not stays:
            sets += ["status = 'TOPIC_APPROVED'", "updated_at = ?"]
            args.append(now)
            sets += [f"{c} = {value}" for c, value in (("agent_no_progress_count", "0"),
                                                       ("agent_stuck_at", "NULL")) if c in cols]
        con.execute(f"UPDATE videos SET {', '.join(sets)} WHERE id = ?", args + [v["id"]])
        then = ("Its agent writes a new script, and voicing it is charged again; the old voice and "
                "render are no longer used." if v["voiced"]
                else "Choose another style at the topic if you want one." if status == "TOPIC_PROPOSED"
                else "Its agent draws it with no style." if status == "TOPIC_APPROVED"
                else "The topic revision asked for is still to be done; choose another style at the "
                     "topic if you want one." if stays
                else "Its agent writes a new script for it with no style; the old script is discarded.")
        con.execute(
            "INSERT INTO comments (video_id, author, content, created_at) VALUES (?, 'human', ?, ?)",
            (v["id"], f"Upgrade: {_LABELS[v['style']]}, this video's style, was removed, so the video has "
                      f"no style now. {then}", now))

    if "style_runner_up" in cols:
        con.execute(f"UPDATE videos SET style_runner_up = '' WHERE style_runner_up IN ({marks})", _REMOVED)
