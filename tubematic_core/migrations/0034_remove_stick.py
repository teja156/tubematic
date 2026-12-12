"""0034 — remove the Stick Explainer style (TMDEV-264).

The style is removed: its pack is gone, so nothing unfinished may still name
it. Its drawing parts (StickFigure, StickScene, Entrances, PanelImage) stay,
because Auto's mixed scenes draw with them too. A Stick video was authored by
the scene system mixed scenes use, so a video already made in it is a valid
mixed-scenes video on the light canvas and loses nothing.

Data changes (archived videos and PUBLISHED, PARTIALLY_PUBLISHED and
TOPIC_REJECTED ones are left as they are: they are history):

- A domain whose default style is Stick gets 'auto'.
- A style_runner_up naming Stick is cleared: the dashboard's switch to it
  would be refused.
- A Stick video not yet voiced (TOPIC_PROPOSED, TOPIC_APPROVED, SCRIPT_READY,
  or a revision with no voice file) goes back to Auto the way 0032 sent its
  unvoiced videos back: its style pick, recorded renderer and canvas, formula
  pick and insert decision are cleared. One at SCRIPT_READY (or a revision with
  a script) returns to TOPIC_APPROVED so its agent picks a style and writes a
  new script; a topic revision with no script stays at REVISION_REQUESTED.
- Every other Stick video (voiced, rendered, scheduled, publishing or failed)
  keeps its script, voice, scenes and render and becomes a mixed-scenes video:
  visual_style 'auto', style_pick 'scenes', the light canvas recorded. Nothing
  is voiced again, so upgrade.py has nothing to refuse. Scheduled, publishing
  and failed videos are included because a cancelled schedule or a retried
  publish puts them back in progress. updated_at is left alone on these rows:
  the worker keys its notifications on status and updated_at, so a new value
  would announce a ready video a second time, and it orders the render queue.
- Each video changed gets a comment saying why.

The style id, statuses and SQL are written out here rather than imported: a
shipped migration must do the same thing forever.

One-way. 2.3.x refuses a newer schema, so a rollback means restoring the
automatic pre-migration backup.

*** THIS FILE HAS SHIPPED ONCE MERGED. DO NOT EDIT IT. ***
"""
import datetime

_STICK = "stick"
_HISTORY = ("PUBLISHED", "PARTIALLY_PUBLISHED", "TOPIC_REJECTED")
_UNVOICED = ("TOPIC_PROPOSED", "TOPIC_APPROVED", "SCRIPT_READY")
_REASON = ("Stick Explainer was removed in 2.4.0. This video was made in it and finishes as "
           "mixed scenes on the light canvas.")


def up(con):
    now = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    con.execute("UPDATE projects SET default_visual_style = 'auto' WHERE default_visual_style = ?", (_STICK,))

    # A database adopted from a very old install can lack a column a later
    # start-up adds; such a table holds no Stick video to move, so read '' there.
    cols = {row[1] for row in con.execute("PRAGMA table_info(videos)")}
    get = lambda name: name if name in cols else "''"  # noqa: E731
    history = ",".join("?" * len(_HISTORY))
    rows = con.execute(
        f"SELECT id, status, {get('voice_file_path')}, {get('script')}, {get('script_segments')} FROM videos "
        f"WHERE (visual_style = ? OR {get('style_pick')} = ?) AND status NOT IN ({history}) "
        "AND archived_at IS NULL ORDER BY created_at, id", (_STICK, _STICK) + _HISTORY).fetchall()
    for vid, status, voice, script, segments in rows:
        scripted = bool(script or segments)
        if status in _UNVOICED or (status == "REVISION_REQUESTED" and not (voice or "")):
            # A new style pick and a new script. A topic revision with no script
            # yet stays where it is so the person's request is still done.
            target = (status if status in ("TOPIC_PROPOSED", "TOPIC_APPROVED")
                      or (status == "REVISION_REQUESTED" and not scripted) else "TOPIC_APPROVED")
            cleared = "".join(f"{c} = '', " for c in (
                "style_pick", "style_runner_up", "style_reason", "resolved_renderer", "resolved_visual_style",
                "formula_pick", "formula_runner_up", "formula_reason", "formula_evidence",
                "insert_styles", "insert_reason") if c in cols)
            unstuck = "".join(f"{c} = {v}, " for c, v in (
                ("agent_no_progress_count", "0"), ("agent_stuck_at", "NULL")) if c in cols)
            moved = "status = ?, " + unstuck + "updated_at = ?" if target != status else "status = ?"
            con.execute(
                "UPDATE videos SET visual_style = 'auto', " + cleared + moved + " WHERE id = ?",
                (target, now, vid) if target != status else (target, vid))
            then = ("Auto picks its style when the topic is approved." if status == "TOPIC_PROPOSED"
                    else "The topic revision asked for is still to be done; Auto picks the style once the "
                         "revised topic is approved." if target == "REVISION_REQUESTED"
                    else "Its agent picks a style before the script." if status == "TOPIC_APPROVED"
                    else "Its agent picks a style and writes a new script; the old script is discarded.")
            what = f"Stick Explainer, this video's style, was removed, so its style is back on Auto. {then}"
        else:
            # style_pick is what makes it a mixed-scenes video; a table too old to have the column
            # (see above) has no pick to record, and Auto alone already means mixed scenes there.
            sets = [("visual_style", "'auto'")] + [(c, v) for c, v in (
                ("style_pick", "'scenes'"), ("style_runner_up", "''"), ("style_reason", "?"),
                ("resolved_visual_style", "'light'")) if c in cols]
            con.execute("UPDATE videos SET " + ", ".join(f"{c} = {v}" for c, v in sets) + " WHERE id = ?",
                        ((_REASON,) if "style_reason" in cols else ()) + (vid,))
            what = ("Stick Explainer, this video's style, was removed. This video keeps its script, voice "
                    "and scenes and finishes as a mixed-scenes video on the light canvas. If it is sent "
                    "back for a new script, Auto picks its style again.")
        con.execute(
            "INSERT INTO comments (video_id, author, content, created_at) VALUES (?, 'human', ?, ?)",
            (vid, f"Upgrade to 2.4.0: {what}", now))

    if "style_runner_up" in cols:
        con.execute("UPDATE videos SET style_runner_up = '' WHERE style_runner_up = ?", (_STICK,))
