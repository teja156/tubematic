"""0036 — Freestyle replaces Auto (TMDEV-270).

Auto picked a style pack for a video, or drew it itself. It is removed. Its
place is taken by Freestyle: no style, the agent draws the whole video for its
topic. A style pack applies only when a person chose it. The stored word for
"no style chosen" changes from 'auto' to 'freestyle', and a Freestyle video
keeps the pictures it is drawn from in a new column.

Schema: videos.idea, the JSON {"opening", "middle", "payoff"} a Freestyle
video's agent writes before the script ('' until then, and on every video that
has a style).

Data changes (updated_at is never touched: the worker keys its notifications
on status and updated_at, so a new value would announce a video a second time):

- videos.visual_style and projects.default_visual_style: 'auto' becomes
  'freestyle', on every row, finished and archived ones included. It is the
  same choice under its new name.
- The setting external_styles_in_auto is deleted: it listed the external styles
  Auto was allowed to pick.
- A video that was on Auto, has a script and no style pick was written with the
  mixed scene system. It is marked as that (style_pick 'scenes'), as 0034
  marked its videos, so it is still revised, drawn and labelled as mixed scenes
  and never taken for a Freestyle video. One whose renderer settled on
  Cartoon 3D is left as it is: that record already says what it is. One that
  waits at the topic (TOPIC_PROPOSED, TOPIC_APPROVED) is not marked either:
  its script is still to be written, as a Freestyle one. Text can be on such a
  row because 0035 and the earlier style removals send a scripted video back
  to TOPIC_APPROVED and keep its old script.
- A video Auto had picked a style for (style_pick names it) that has a script
  keeps that style to the end: its script was written for it. Nothing is lost
  and nothing is voiced again.
- An unfinished video Auto had picked anything for, with no script yet, becomes
  a Freestyle video: the pick, the renderer and canvas recorded with it, the
  insert decision and the formula picked for that style are cleared (a formula a
  person chose, formula_choice, stays), and it gets a comment saying so. Finished and
  archived ones are history and stay as they are.

The words, statuses and SQL are written out here rather than imported: a
shipped migration must do the same thing forever.

One-way. An older version refuses a newer schema, so a rollback means restoring
the automatic pre-migration backup.

*** THIS FILE HAS SHIPPED ONCE MERGED. DO NOT EDIT IT. ***
"""
import datetime

_FINISHED = ("PUBLISHED", "PARTIALLY_PUBLISHED", "SCHEDULED", "PUBLISHING", "TOPIC_REJECTED", "FAILED")
# What Auto's pick decided, for a video that has no script yet.
_PICKED = ("style_pick", "style_runner_up", "style_reason", "resolved_renderer", "resolved_visual_style",
           "insert_styles", "insert_reason",
           "formula_pick", "formula_runner_up", "formula_reason", "formula_evidence")
_COMMENT = ("Upgrade: Auto was replaced by Freestyle in 3.0. This video had no script yet, so the style Auto "
            "picked for it was dropped: its agent now draws the whole video for its topic, with no style. To have "
            "it in a style, choose that style at the topic.")


def up(con):
    now = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    # A database adopted from a very old install can lack a column a later
    # start-up adds; it is read as '' there and never written.
    cols = {row[1] for row in con.execute("PRAGMA table_info(videos)")}
    get = lambda name: name if name in cols else "''"  # noqa: E731
    if "idea" not in cols:
        con.execute("ALTER TABLE videos ADD COLUMN idea TEXT NOT NULL DEFAULT ''")

    con.execute("UPDATE projects SET default_visual_style = 'freestyle' WHERE default_visual_style = 'auto'")
    con.execute("DELETE FROM settings WHERE key = 'external_styles_in_auto'")

    finished = ",".join("?" * len(_FINISHED))
    rows = con.execute(
        f"SELECT id, visual_style, {get('style_pick')} FROM videos "
        f"WHERE COALESCE({get('style_pick')}, '') != '' AND COALESCE({get('script')}, '') = '' "
        f"AND COALESCE({get('script_segments')}, '') = '' "
        f"AND status NOT IN ({finished}) AND archived_at IS NULL ORDER BY created_at, id",
        _FINISHED).fetchall()
    for vid, style, pick in rows:
        # Auto's pick only: the pick is the video's style, or the mixed scene system under 'auto'.
        if not (style == pick or (style in ("auto", "", None) and pick == "scenes")):
            continue
        sets = ["visual_style = 'freestyle'"] + [f"{c} = ''" for c in _PICKED if c in cols]
        con.execute(f"UPDATE videos SET {', '.join(sets)} WHERE id = ?", (vid,))
        con.execute("INSERT INTO comments (video_id, author, content, created_at) VALUES (?, 'human', ?, ?)",
                    (vid, _COMMENT, now))

    con.execute("UPDATE videos SET visual_style = 'freestyle' WHERE visual_style = 'auto'")

    if "style_pick" in cols:
        con.execute(
            "UPDATE videos SET style_pick = 'scenes' "
            "WHERE COALESCE(NULLIF(visual_style, ''), 'freestyle') = 'freestyle' AND COALESCE(style_pick, '') = '' "
            f"AND (COALESCE({get('script')}, '') != '' OR COALESCE({get('script_segments')}, '') != '') "
            "AND status NOT IN ('TOPIC_PROPOSED', 'TOPIC_APPROVED') "
            f"AND COALESCE({get('resolved_renderer')}, '') != 'cartoon_3d'")
