"""Per-video visual register — the freeze, the write-once resolution, and the
canvas key (TMDEV-101).

Three invariants are worth more than the rest of this file:

  * visual_style is frozen after TOPIC_PROPOSED, like script_profile_id and
    agent_model. It is read by the scripting skill before it writes a single
    visual brief, so changing it later invalidates every brief and means a
    rewrite, not a re-render.
  * resolved_visual_style is write-once. That, and nothing else, is what makes
    "a revision round renders at the register the video already uses" true —
    no code on the revision path knows this field exists.
  * write_scene_config rejects a canvas that contradicts the video's register,
    but never rejects an absent one. The asymmetry is deliberate; see the test
    that pins it.

Requires the mcp/ package deps (fastmcp, httpx) — see mcp/requirements.txt.
Run from repo root: pytest mcp/tests/
"""

from datetime import datetime, timezone

import json

import pytest

import server
from sample_angle import ANGLE
from builtin_gpu import store_builtin_probe
from tubematic_core import visual_styles as tvs


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


@pytest.fixture
def db(tmp_path, monkeypatch):
    # No OpenAI key unless a test stores one: _openai_key falls back to the
    # environment, and a developer shell exporting it would otherwise make
    # every "no key" test pass for the wrong reason.
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setattr(server, "DB_FILE", tmp_path / "test.db")
    monkeypatch.setattr(server, "JOBS_DIR", tmp_path / "jobs")
    server._init_db()
    return tmp_path / "test.db"


def _video(video_id="vid_1", status="TOPIC_PROPOSED", style="freestyle", resolved=""):
    with server._conn() as con:
        con.execute(
            "INSERT INTO videos (id, project_id, topic, status, visual_style, "
            "resolved_visual_style, created_at, updated_at) "
            "VALUES (?, NULL, 'a topic', ?, ?, ?, ?, ?)",
            (video_id, status, style, resolved, _now(), _now()),
        )
    return video_id


def _legacy_3d(video_id):
    """A video from before Freestyle with no style that settled on Cartoon 3D: the one kind a Cartoon 3D scene is still
    written to without the cartoon_3d style."""
    with server._conn() as con:
        con.execute("UPDATE videos SET resolved_renderer = 'cartoon_3d' WHERE id = ?", (video_id,))


def _project(pid="proj_1", default_style=""):
    with server._conn() as con:
        con.execute(
            "INSERT INTO projects (id, name, default_visual_style, created_at) "
            "VALUES (?, 'Domain', ?, ?)",
            (pid, default_style, _now()),
        )
    return pid


def _read(video_id, column):
    with server._conn() as con:
        return con.execute(
            f"SELECT {column} FROM videos WHERE id = ?", (video_id,)).fetchone()[0]


def _config(total_frames=300, **extra):
    return {
        "totalFrames": total_frames,
        "fps": 30,
        "scenes": [
            {"type": "generated", "src": "intro", "startFrame": 0,
             "durationInFrames": total_frames},
        ],
        "sfx": [],
        **extra,
    }


# ── the freeze ───────────────────────────────────────────────────────────────

def test_visual_style_is_settable_at_the_topic_checkpoint(db):
    _video("vid_a", status="TOPIC_PROPOSED")
    result = server.update_video("vid_a", visual_style="bean_explainer")
    assert "error" not in result
    assert _read("vid_a", "visual_style") == "bean_explainer"


def test_visual_style_is_frozen_after_the_topic_checkpoint(db):
    """The scripting skill reads it before writing any visual brief, so a
    later change would invalidate every brief the video already carries."""
    _video("vid_b", status="SCRIPT_READY", style="motion_graphics")
    result = server.update_video("vid_b", visual_style="bean_explainer")
    assert "TOPIC_PROPOSED" in result["error"]
    assert _read("vid_b", "visual_style") == "motion_graphics"


def test_an_unknown_visual_style_is_refused(db):
    _video("vid_c")
    result = server.update_video("vid_c", visual_style="watercolour")
    assert "Invalid visual_style" in result["error"]
    assert _read("vid_c", "visual_style") == "freestyle"


def test_illustrated_is_a_value(db):
    """generate_character can produce the assets, so the option is real."""
    server._set_setting("openai_api_key", "sk-test")
    _video("vid_d")
    assert "error" not in server.update_video("vid_d", visual_style="illustrated")


def test_illustrated_is_refused_without_an_openai_key(db):
    """The key used to be consulted only by generate_character — after voicing,
    on a video whose style was already frozen. The refusal belongs where the
    style is chosen, before any spend."""
    _video("vid_k")
    result = server.update_video("vid_k", visual_style="illustrated")
    assert result == {"error": server.ILLUSTRATED_NEEDS_OPENAI_KEY}
    assert _read("vid_k", "visual_style") == "freestyle"


def test_a_key_from_the_environment_counts(db, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-env")
    _video("vid_e")
    assert "error" not in server.update_video("vid_e", visual_style="illustrated")


def test_the_other_styles_need_no_key(db):
    _video("vid_n")
    for style in ("freestyle", "motion_graphics", "bean_explainer"):
        assert "error" not in server.update_video("vid_n", visual_style=style), style


def test_illustrated_does_not_fix_a_canvas(db):
    """It fixes only that characters are generated illustrated assets. The
    drawing style and the canvas are both the agent's, chosen from the topic —
    a playful explainer and a serious documentary want different grounds, and
    forcing one would be the coupling this design already removed once.

    So the settled-yet test is membership in CANVAS_BY_STYLE, never equality
    with "freestyle": "illustrated" is the second style that has to resolve one.
    """
    assert "illustrated" not in server.CANVAS_BY_STYLE
    assert server.effective_canvas("illustrated", "") == ""
    assert server.effective_canvas("illustrated", "dark") == "dark"
    assert server.effective_canvas("illustrated", "light") == "light"


def test_a_canvas_fixing_style_has_nothing_to_resolve(db):
    """The mirror of the test above: styles that DO fix a canvas must
    still refuse a resolution, or a forced choice could be overwritten."""
    _video("vid_d2", status="VOICE_READY", style="motion_graphics")
    assert "nothing to resolve" in server.update_video(
        "vid_d2", resolved_visual_style="dark")["error"]


def test_illustrated_may_record_its_canvas(db):
    _video("vid_d3", status="VOICE_READY", style="illustrated")
    assert "error" not in server.update_video("vid_d3", resolved_visual_style="dark")
    assert _read("vid_d3", "resolved_visual_style") == "dark"


def test_only_freestyle_and_illustrated_may_generate_characters(db):
    """The narrower of the two permissions. A style such as Bean Explainer draws
    its own figures — that IS the difference between it and the illustrated
    option, so letting it reach for generated art would erase the human's
    choice."""
    assert server.characters_allowed("freestyle") is True
    assert server.characters_allowed("illustrated") is True
    assert server.characters_allowed("bean_explainer") is False
    assert server.characters_allowed("motion_graphics") is False


def test_freezing_visual_style_does_not_freeze_other_fields(db):
    """The freeze must stay scoped: a video past the checkpoint still takes
    a script, feedback — everything the pipeline writes downstream."""
    _video("vid_e", status="VOICE_READY")
    result = server.update_video("vid_e", gemini_feedback="looks fine")
    assert "error" not in result


# ── the write-once resolution ────────────────────────────────────────────────

def test_freestyle_can_record_what_it_resolved(db):
    _video("vid_f", status="VOICE_READY", style="freestyle")
    result = server.update_video("vid_f", resolved_visual_style="light")
    assert "error" not in result
    assert _read("vid_f", "resolved_visual_style") == "light"


def test_recording_a_resolution_is_not_blocked_by_the_status_freeze(db):
    """It is written at scene-config time, long past TOPIC_PROPOSED — a status
    freeze here would make the field unwritable in practice."""
    _video("vid_g", status="REVISION_REQUESTED", style="freestyle")
    assert "error" not in server.update_video("vid_g", resolved_visual_style="dark")


def test_a_recorded_resolution_cannot_be_changed(db):
    """The regression that makes a video look broken rather than different:
    re-rolling the register mid-video mixes two registers' assets in one
    render. A revision round must reuse what is already recorded."""
    _video("vid_h", status="REVISION_REQUESTED", style="freestyle", resolved="light")
    result = server.update_video("vid_h", resolved_visual_style="dark")
    assert "written once" in result["error"]
    assert _read("vid_h", "resolved_visual_style") == "light"


def test_rewriting_the_same_resolution_is_allowed(db):
    """A retried call is not an error — only a *change* is."""
    _video("vid_i", status="VOICE_READY", style="freestyle", resolved="light")
    assert "error" not in server.update_video("vid_i", resolved_visual_style="light")


def test_a_forced_style_has_nothing_to_resolve(db):
    _video("vid_j", status="VOICE_READY", style="motion_graphics")
    result = server.update_video("vid_j", resolved_visual_style="dark")
    assert "nothing to resolve" in result["error"]


def test_freestyle_is_not_a_resolution(db):
    """resolved_visual_style records which concrete register was chosen, so
    'freestyle', 'auto' and '' are not values it can hold."""
    _video("vid_k", style="freestyle")
    for bad in ("auto", "freestyle"):
        assert "Invalid resolved_visual_style" in server.update_video(
            "vid_k", resolved_visual_style=bad)["error"]
    assert "Invalid resolved_visual_style" in server.update_video(
        "vid_k", resolved_visual_style="")["error"]
    # A register name is not a canvas — the column holds the canvas, and only
    # the canvas, because that is the one thing "freestyle" must fix for the life
    # of the video.
    assert "Invalid resolved_visual_style" in server.update_video(
        "vid_k", resolved_visual_style="bean_explainer")["error"]


def test_effective_canvas_prefers_the_forced_choice(db):
    """A video switched off Freestyle is not held to an older automatic decision."""
    assert server.effective_canvas("bean_explainer", "dark") == "light"
    assert server.effective_canvas("motion_graphics", "light") == "dark"
    assert server.effective_canvas("freestyle", "light") == "light"
    assert server.effective_canvas("freestyle", "") == ""


def test_only_a_forced_motion_graphics_excludes_figures(db):
    """Freestyle permits everything — that is the whole point of it. A dark canvas
    reached via Freestyle may still carry figures, drawn as white line art."""
    assert server.figures_allowed("freestyle") is True
    assert server.figures_allowed("bean_explainer") is True
    assert server.figures_allowed("motion_graphics") is False


# ── the project default ──────────────────────────────────────────────────────

def test_a_curriculum_video_inherits_its_domains_default(db):
    _project("proj_seed", default_style="bean_explainer")
    result = server.create_video("proj_seed", "A topic", "curriculum", 7, **ANGLE)
    assert result["visual_style"] == "bean_explainer"
    assert _read(result["video_id"], "visual_style") == "bean_explainer"


def test_a_trending_video_in_the_same_domain_does_not_inherit(db):
    """The register reads as a series identity, and curriculum is the one
    strategy that produces a series. A one-off filed into the same domain
    starts at Freestyle like any other."""
    _project("proj_seed2", default_style="bean_explainer")
    result = server.create_video("proj_seed2", "A topic", "trending", 7, **ANGLE)
    assert result["visual_style"] == "freestyle"


def test_a_domain_with_no_default_leaves_curriculum_videos_on_freestyle(db):
    _project("proj_plain", default_style="")
    result = server.create_video("proj_plain", "A topic", "curriculum", 7, **ANGLE)
    assert result["visual_style"] == "freestyle"


def test_a_corrupt_stored_default_falls_back_to_freestyle(db):
    """A hand-edited or downgraded row must not be able to make create_video
    write a style nothing understands."""
    _project("proj_bad", default_style="watercolour")
    result = server.create_video("proj_bad", "A topic", "curriculum", 7, **ANGLE)
    assert result["visual_style"] == "freestyle"


def test_upsert_project_stores_a_default(db):
    row = server.upsert_project("proj_x", "Domain", default_visual_style="motion_graphics")
    assert row["default_visual_style"] == "motion_graphics"


def test_upsert_project_refuses_an_unknown_default(db):
    result = server.upsert_project("proj_y", "Domain", default_visual_style="doodle")
    assert "Invalid default_visual_style" in result["error"]


# ── upsert_project preserves what a partial call leaves out ──────────────────
#
# Its own documented callers are partial: one command converts an existing
# domain into a curriculum seed and names only that; another files a video into
# a domain and names only its slug. A full-replace upsert therefore silently
# blanked whatever those calls did not mention — which is how a domain's
# visual register could be reset by an unrelated command.

def test_omitting_the_style_keeps_the_stored_one(db):
    server.upsert_project("proj_keep", "Domain", default_visual_style="bean_explainer")
    row = server.upsert_project("proj_keep", "Domain", is_curriculum_seed=True)
    assert row["default_visual_style"] == "bean_explainer"
    assert row["is_curriculum_seed"] == 1


def test_omitting_the_description_and_seed_keeps_them(db):
    """The wider case: the file-a-video command passes only id and name."""
    server.upsert_project("proj_p", "Domain", description="A real description",
                          is_curriculum_seed=True, status="paused")
    row = server.upsert_project("proj_p", "Domain")
    assert row["description"] == "A real description"
    assert row["is_curriculum_seed"] == 1
    assert row["status"] == "paused"


def test_an_empty_string_still_clears_a_default(db):
    """Preserving on omission must not remove the ability to clear a value."""
    server.upsert_project("proj_c", "Domain", default_visual_style="bean_explainer")
    row = server.upsert_project("proj_c", "Domain", default_visual_style="")
    assert row["default_visual_style"] == ""


def test_a_new_project_still_gets_the_creation_defaults(db):
    """Omission means 'leave alone' only for a row that exists; a fresh one
    must still land on the documented defaults rather than on NULL."""
    row = server.upsert_project("proj_new", "Domain")
    assert row["description"] == ""
    assert row["is_curriculum_seed"] == 0
    assert row["status"] == "active"
    assert row["default_visual_style"] == ""


def test_a_supplied_value_still_overwrites(db):
    server._set_setting("openai_api_key", "sk-test")
    server.upsert_project("proj_o", "Domain", default_visual_style="bean_explainer",
                          is_curriculum_seed=True, status="paused")
    row = server.upsert_project("proj_o", "Renamed", default_visual_style="illustrated",
                                status="active")
    assert row["name"] == "Renamed"
    assert row["default_visual_style"] == "illustrated"
    assert row["status"] == "active"


def test_an_illustrated_project_default_is_refused_without_a_key(db):
    result = server.upsert_project("proj_k", "Domain", default_visual_style="illustrated")
    assert result == {"error": server.ILLUSTRATED_NEEDS_OPENAI_KEY}
    with server._conn() as con:
        assert con.execute("SELECT 1 FROM projects WHERE id = 'proj_k'").fetchone() is None


def test_resending_a_kept_illustrated_default_is_not_refused(db):
    """A default set while a key existed is left alone, and re-sending it with
    another change must still work — refusing it would block every edit to the
    domain once the key is removed. Seeding never rewrites it; the dashboard's
    approval is where a video that inherits it is caught."""
    _project("proj_r", default_style="illustrated")
    row = server.upsert_project("proj_r", "Renamed", default_visual_style="illustrated")
    assert row["name"] == "Renamed"
    assert row["default_visual_style"] == "illustrated"


# ── the canvas key ───────────────────────────────────────────────────────────

def test_a_canvas_contradicting_the_style_is_refused(db):
    """One video, one canvas. Alternating white and dark scenes flashes, so
    this is rejected rather than reconciled."""
    _video("vid_l", status="VOICE_READY", style="motion_graphics")
    result = server.write_scene_config("vid_l", _config(canvas="light"))
    assert "cannot mix canvases" in result["error"]
    assert not (server.JOBS_DIR / "vid_l" / "scene-config.json").exists()


def test_an_unknown_canvas_is_refused(db):
    _video("vid_m", status="VOICE_READY")
    assert "config.canvas must be one of" in server.write_scene_config(
        "vid_m", _config(canvas="beige"))["error"]


def test_an_absent_canvas_is_filled_in_from_the_style(db):
    """Absence is never an error, on purpose.

    An agent running a skill from before this feature omits the key on every
    video. Requiring it would break write_scene_config pipeline-wide the moment
    the backend is rebuilt ahead of the skill push — the whole pipeline failing
    validation at once, rather than one video looking wrong.
    """
    _video("vid_n", status="VOICE_READY", style="motion_graphics")
    result = server.write_scene_config("vid_n", _config())
    assert result["canvas"] == "dark"
    import json
    written = json.loads((server.JOBS_DIR / "vid_n" / "scene-config.json").read_text())
    assert written["canvas"] == "dark"


def test_a_matching_canvas_is_accepted(db):
    _video("vid_o", status="VOICE_READY", style="motion_graphics")
    assert server.write_scene_config("vid_o", _config(canvas="dark"))["canvas"] == "dark"


def test_the_canvas_records_what_freestyle_resolved_to(db):
    """The backstop for "Freestyle must resolve once and record it": if the agent
    picked a canvas but never called update_video, the canvas IS the choice."""
    _video("vid_p", status="VOICE_READY", style="freestyle")
    result = server.write_scene_config("vid_p", _config(canvas="light"))
    assert result["canvas"] == "light"
    assert _read("vid_p", "resolved_visual_style") == "light"


def test_the_backstop_never_overwrites_an_explicit_resolution(db):
    """Write-once holds here too — otherwise a revision's second config write
    could quietly move the video to the other register."""
    _video("vid_q", status="REVISION_REQUESTED", style="freestyle", resolved="light")
    result = server.write_scene_config("vid_q", _config())
    assert result["canvas"] == "light"
    assert _read("vid_q", "resolved_visual_style") == "light"


def test_a_revision_cannot_flip_the_canvas_after_freestyle_resolved(db):
    _video("vid_r", status="REVISION_REQUESTED", style="freestyle", resolved="light")
    result = server.write_scene_config("vid_r", _config(canvas="dark"))
    assert "cannot mix canvases" in result["error"]


def test_a_legacy_video_still_writes_a_dark_canvas(db):
    """0002 backfills existing rows to motion_graphics, so this is what every
    video that predates the feature does."""
    _video("vid_s", status="VOICE_READY", style="motion_graphics")
    assert server.write_scene_config("vid_s", _config())["canvas"] == "dark"


# ── Cartoon 3D needs a working GPU (TMDEV-179) ───────────────────────────────

def _probe(db, **probe):
    store_builtin_probe(probe)


def test_cartoon_3d_is_a_value_while_the_gpu_works(db):
    _probe(db, configured=True, ok=True)
    _video("vid_c3")
    assert "error" not in server.update_video("vid_c3", visual_style="cartoon_3d")
    assert _read("vid_c3", "visual_style") == "cartoon_3d"


def test_cartoon_3d_is_refused_without_a_working_gpu_with_the_state_named(db):
    """Policy, not impossibility: software WebGL renders the style, at about
    an hour a Short. The refusal names what to do, and tells an untested GPU
    apart from a missing one, since their fixes differ."""
    _video("vid_c4")
    assert server.update_video("vid_c4", visual_style="cartoon_3d") == {"error": server.CARTOON3D_GPU_UNKNOWN}
    _probe(db, configured=False, ok=False)
    assert server.update_video("vid_c4", visual_style="cartoon_3d") == {"error": server.CARTOON3D_NEEDS_GPU}
    _probe(db, configured=True, ok=False, error="Chromium is rendering on another device")
    assert server.update_video("vid_c4", visual_style="cartoon_3d") == {"error": server.CARTOON3D_NEEDS_GPU}
    assert _read("vid_c4", "visual_style") == "freestyle"
    assert "onboard.py --step gpu" in server.CARTOON3D_NEEDS_GPU and "Test GPU" in server.CARTOON3D_GPU_UNKNOWN


def test_the_gpu_flag_is_reported_where_the_key_flag_is(db):
    _video("vid_c5")
    assert server.get_video("vid_c5")["cartoon_3d_available"] is False
    assert server.get_pipeline_status()["cartoon_3d_available"] is False
    _probe(db, configured=True, ok=True)
    assert server.get_video("vid_c5")["cartoon_3d_available"] is True
    assert server.get_pipeline_status()["cartoon_3d_available"] is True


def test_the_gate_reads_every_renderer_not_a_settings_row(db):
    """The status is the renderers table's aggregate (the same one the API's
    gates read): a GPU on an enrolled remote renderer unlocks the style while
    the built-in one has none, and the retired single-renderer row
    gpu_probe_result counts for nothing."""
    server._set_setting("gpu_probe_result", json.dumps({"configured": True, "ok": True}))
    _video("vid_c6")
    assert server.update_video("vid_c6", visual_style="cartoon_3d") == {"error": server.CARTOON3D_GPU_UNKNOWN}
    _probe(db, configured=False, ok=False)
    with server._conn() as con:
        con.execute("INSERT INTO renderers (id, name, gpu_probe, gpu_verified, created_at) "
                    "VALUES ('r_aaaaaaaaaaaa', 'Studio PC', ?, 1, '2026-01-01T00:00:00Z')",
                    (json.dumps({"configured": True, "ok": True}),))
    assert server.get_video("vid_c6")["cartoon_3d_available"] is True
    assert "error" not in server.update_video("vid_c6", visual_style="cartoon_3d")


def test_a_project_default_of_cartoon_3d_is_refused_only_on_change(db):
    _probe(db, configured=True, ok=True)
    assert "error" not in server.upsert_project("dom3d", "Worlds", default_visual_style="cartoon_3d")
    _probe(db, configured=True, ok=False)
    # the stored default is re-sent by every row edit: not refused
    assert "error" not in server.upsert_project("dom3d", "Worlds renamed", default_visual_style="cartoon_3d")
    assert server.upsert_project("dom3d2", "New", default_visual_style="cartoon_3d") == {"error": server.CARTOON3D_NEEDS_GPU}


# ── resolved_renderer: what a video with no style settled on, written once ───────────────────

def _cartoon_config(vid, total_frames=300, beats=None):
    """A Cartoon 3D config (TMDEV-185): the video's own generated CartoonShort
    scene spanning the video, its props carrying the beats."""
    beats = beats if beats is not None else [{"start": 0, "end": total_frames - 1, "shot": "wide"}]
    return {
        "totalFrames": total_frames, "fps": 30, "canvas": "dark",
        "scenes": [{"type": "generated", "src": f"{vid}/CartoonShort", "startFrame": 0,
                    "durationInFrames": total_frames, "props": {"cartoon3d": {"beats": beats}}}],
        "sfx": [],
    }


def test_a_cartoon_scene_must_agree_with_the_video_renderer(db):
    """The worker reads the scene, the AI review and revisions read the
    renderer: the two cannot disagree (Codex review of TMDEV-179)."""
    _probe(db, configured=True, ok=True)
    # a DOM style never takes a Cartoon 3D scene (motion_graphics: a dark canvas, so the canvas check stays quiet)
    _video("vid_c1", style="motion_graphics")
    assert "needs visual_style 'cartoon_3d'" in server.write_scene_config("vid_c1", _cartoon_config("vid_c1"))["error"]
    # a Freestyle video never takes one, whatever it resolved to: a 3D world is a style a person chooses
    _video("vid_c2")
    server.update_video("vid_c2", resolved_renderer="dom")
    assert "cartoon_3d" in server.write_scene_config("vid_c2", _cartoon_config("vid_c2"))["error"]
    # a cartoon video never takes DOM scenes
    _video("vid_c3", style="cartoon_3d")
    assert "single Cartoon 3D scene" in server.write_scene_config("vid_c3", _config())["error"]
    _video("vid_c4")
    _legacy_3d("vid_c4")
    assert "single Cartoon 3D scene" in server.write_scene_config("vid_c4", _config())["error"]
    # the matching cases write
    assert "error" not in server.write_scene_config("vid_c3", _cartoon_config("vid_c3"))
    assert "error" not in server.write_scene_config("vid_c4", _cartoon_config("vid_c4"))


def test_a_low_poly_skit_video_shares_the_3d_scene_and_needs_no_gpu(db):
    """Low-Poly Skit renders the same generated world as Cartoon 3D (one scene with beats) but its pack
    needs no GPU: no probe has run, and the style is chosen and its scene written all the same (TMDEV-250)."""
    _video("vid_lp1", style="low_poly_skit")
    # it takes the 3D scene...
    assert "error" not in server.write_scene_config("vid_lp1", _cartoon_config("vid_lp1"))
    # ...and never DOM scenes
    _video("vid_lp2", style="low_poly_skit")
    err = server.write_scene_config("vid_lp2", _config())["error"]
    assert "3D world" in err and "'low_poly_skit'" in err
    # a DOM style names the 3D styles in its refusal
    _video("vid_lp3", style="motion_graphics")
    err = server.write_scene_config("vid_lp3", _cartoon_config("vid_lp3"))["error"]
    assert "cartoon_3d" in err and "low_poly_skit" in err
    # choosing the style on an existing video needs no GPU either
    _video("vid_lp4")
    assert "error" not in server.update_video("vid_lp4", visual_style="low_poly_skit")


def test_a_cartoon_scene_is_refused_on_a_freestyle_video_and_the_message_names_the_style(db):
    """A 3D world is a style a person chooses: the agent of a Freestyle video is told which, and the refusal records
    nothing, so the video can still take DOM scenes."""
    _probe(db, configured=True, ok=True)
    _video("vid_c5")
    err = server.write_scene_config("vid_c5", _cartoon_config("vid_c5"))["error"]
    assert "cartoon_3d" in err and "Freestyle" in err
    assert _read("vid_c5", "resolved_renderer") == ""
    assert _read("vid_c5", "scene_config_path") in ("", None)
    assert "error" not in server.write_scene_config("vid_c5", _config())


def test_a_legacy_video_that_settled_on_cartoon_3d_still_takes_a_cartoon_scene(db):
    _probe(db, configured=True, ok=True)
    _video("vid_c6a")
    _legacy_3d("vid_c6a")
    assert "error" not in server.write_scene_config("vid_c6a", _cartoon_config("vid_c6a"))
    assert _read("vid_c6a", "resolved_renderer") == "cartoon_3d"


def test_a_dom_config_resolves_an_unresolved_freestyle_video_to_dom(db):
    """Otherwise a later Cartoon 3D config could resolve it to cartoon_3d and
    throw away the DOM scenes already authored."""
    _probe(db, configured=True, ok=True)
    _video("vid_c7")
    assert "error" not in server.write_scene_config("vid_c7", _config())
    assert _read("vid_c7", "resolved_renderer") == "dom"
    assert "cartoon_3d" in server.write_scene_config("vid_c7", _cartoon_config("vid_c7"))["error"]
    assert "error" not in server.write_scene_config("vid_c7", _config())   # more DOM scenes: fine


def test_a_refused_config_never_resolves_the_renderer(db, monkeypatch):
    """The scene-work guard runs after the renderer check: a caller another
    session's claim turns away must not freeze the renderer on the way out."""
    _probe(db, configured=True, ok=True)
    _video("vid_c8")
    monkeypatch.setattr(server, "_guard_scene_work", lambda vid: {"error": "scene_work_claimed"})
    assert server.write_scene_config("vid_c8", _config()) == {"error": "scene_work_claimed"}
    assert _read("vid_c8", "resolved_renderer") == ""


def test_a_row_resolved_under_the_check_refuses_a_contradicting_config(db, monkeypatch):
    """The resolution is a compare-and-set: a row that changed between the
    check and the write (another process) is never overwritten, and a config
    that now contradicts it is not written."""
    _probe(db, configured=True, ok=True)
    _video("vid_c10")
    real_guard = server._guard_scene_work

    def guard_then_resolve_elsewhere(vid):
        server._update_fields(vid, resolved_renderer="cartoon_3d")   # as if another process got there first
        return real_guard(vid)
    monkeypatch.setattr(server, "_guard_scene_work", guard_then_resolve_elsewhere)
    result = server.write_scene_config("vid_c10", _config())
    assert "resolved to the 'cartoon_3d' renderer while this config was being checked" in result["error"]
    assert "DOM scene-config cannot follow" in result["error"]
    assert _read("vid_c10", "resolved_renderer") == "cartoon_3d"
    assert _read("vid_c10", "scene_config_path") in ("", None)


def test_a_failed_write_leaves_the_renderer_unresolved(db, monkeypatch):
    """The resolution is recorded for a config that landed, never for one that
    did not: a write that fails after the compare-and-set is compensated."""
    _probe(db, configured=True, ok=True)
    _video("vid_c11")

    real_replace = server.os.replace

    def refuse(src, dst):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(server.os, "replace", refuse)
    result = server.write_scene_config("vid_c11", _config())
    assert "could not be written" in result["error"]
    assert _read("vid_c11", "resolved_renderer") == ""
    assert _read("vid_c11", "scene_config_path") in ("", None)
    job_dir = server.tjobs.job_dir(server.JOBS_DIR, "vid_c11")
    assert not (job_dir / "scene-config.json").exists() and not list(job_dir.glob("*.tmp"))
    monkeypatch.setattr(server.os, "replace", real_replace)
    assert "error" not in server.write_scene_config("vid_c11", _config())   # the retry may still pick DOM
    assert _read("vid_c11", "resolved_renderer") == "dom"


def test_a_commit_that_fails_after_the_rename_puts_the_previous_config_back(db, monkeypatch):
    """The file and the row never disagree: a commit failing after the rename
    restores the previous config (or removes a first one) and reports it."""
    import sqlite3
    _probe(db, configured=True, ok=True)
    _video("vid_c12", style="cartoon_3d")
    assert "error" not in server.write_scene_config("vid_c12", _cartoon_config("vid_c12", total_frames=300))
    path = server.tjobs.job_file(server.JOBS_DIR, "vid_c12", "scene-config.json")
    before = path.read_bytes()
    from contextlib import contextmanager
    real_conn, real_replace, renamed = server._conn, server.os.replace, []

    def replace_noting(src, dst):
        real_replace(src, dst)
        renamed.append(dst)

    class CommitFailsAfterRename:
        """A connection whose commit fails once the rename has landed inside its transaction."""
        def __init__(self, con): self._con = con
        def __getattr__(self, name): return getattr(self._con, name)
        def commit(self):
            if renamed:
                raise sqlite3.OperationalError("disk I/O error")
            return self._con.commit()

    @contextmanager
    def conn_whose_commit_fails_after_a_rename():
        with real_conn() as con:
            yield CommitFailsAfterRename(con)
    monkeypatch.setattr(server.os, "replace", replace_noting)
    monkeypatch.setattr(server, "_conn", conn_whose_commit_fails_after_a_rename)
    result = server.write_scene_config("vid_c12", _cartoon_config("vid_c12", total_frames=300, beats=[
        {"start": 0, "end": 149, "shot": "a", "cast": []}, {"start": 150, "end": 299, "shot": "b", "cast": []}]))
    monkeypatch.setattr(server, "_conn", real_conn)
    monkeypatch.setattr(server.os, "replace", real_replace)
    assert "could not be written" in result["error"] and "disk I/O error" in result["error"]
    assert path.read_bytes() == before
    assert not list(path.parent.glob("*.tmp"))


def test_the_cartoon_scene_spans_the_whole_video(db):
    _probe(db, configured=True, ok=True)
    _video("vid_c9", style="cartoon_3d")
    late = _cartoon_config("vid_c9"); late["scenes"][0]["startFrame"] = 10
    assert "must start at frame 0" in server.write_scene_config("vid_c9", late)["error"]
    short = _cartoon_config("vid_c9"); short["scenes"][0]["durationInFrames"] = 200
    assert "must span the whole video" in server.write_scene_config("vid_c9", short)["error"]
    absent = _cartoon_config("vid_c9"); del absent["scenes"][0]["durationInFrames"]
    assert "must span the whole video" in server.write_scene_config("vid_c9", absent)["error"]


def test_a_cartoon_video_is_one_scene_whose_beats_tile_it(db):
    _probe(db, configured=True, ok=True)
    _video("vid_c6", style="cartoon_3d")
    two = _cartoon_config("vid_c6"); two["scenes"].append(dict(two["scenes"][0]))
    assert "exactly one generated scene" in server.write_scene_config("vid_c6", two)["error"]
    gap = _cartoon_config("vid_c6", beats=[{"start": 0, "end": 99, "shot": "a"}, {"start": 101, "end": 299, "shot": "b"}])
    assert "frame 100 is the first not yet covered" in server.write_scene_config("vid_c6", gap)["error"]
    short = _cartoon_config("vid_c6", beats=[{"start": 0, "end": 250, "shot": "a"}])
    assert "must end at frame 299" in server.write_scene_config("vid_c6", short)["error"]
    late = _cartoon_config("vid_c6", beats=[{"start": 5, "end": 299, "shot": "a"}])
    assert "starts at frame 5" in server.write_scene_config("vid_c6", late)["error"]
    assert "error" not in server.write_scene_config("vid_c6", _cartoon_config("vid_c6", beats=[
        {"start": 0, "end": 99, "shot": "a"}, {"start": 100, "end": 299, "shot": "b"}]))


def test_resolved_renderer_is_written_once_for_a_video_with_no_style(db):
    _probe(db, configured=True, ok=True)
    _video("vid_r1")
    with server._conn() as con:   # an old video that an earlier version took to the Cartoon 3D renderer
        con.execute("UPDATE videos SET resolved_renderer = 'cartoon_3d' WHERE id = 'vid_r1'")
    assert "error" not in server.update_video("vid_r1", resolved_renderer="cartoon_3d")   # the same again is fine
    result = server.update_video("vid_r1", resolved_renderer="dom")
    assert "written once" in result["error"]
    assert _read("vid_r1", "resolved_renderer") == "cartoon_3d"
    assert "Invalid resolved_renderer" in server.update_video("vid_r1", resolved_renderer="css")["error"]


def test_a_video_with_no_style_cannot_settle_on_cartoon_3d(db):
    """A 3D world is a style a person chooses: neither a Freestyle video (with or without its idea) nor a
    mixed-scenes one becomes one through resolved_renderer."""
    _probe(db, configured=True, ok=True)
    _video("vid_r7")
    assert "cartoon_3d style" in server.update_video("vid_r7", resolved_renderer="cartoon_3d")["error"]
    assert _read("vid_r7", "resolved_renderer") == ""
    _video("vid_r5")
    with server._conn() as con:
        con.execute("UPDATE videos SET idea = ? WHERE id = 'vid_r5'", (json.dumps({"opening": "a", "middle": "b", "payoff": "c"}),))
    assert "cartoon_3d style" in server.update_video("vid_r5", resolved_renderer="cartoon_3d")["error"]
    _video("vid_r6")
    with server._conn() as con:
        con.execute("UPDATE videos SET style_pick = 'scenes' WHERE id = 'vid_r6'")
    assert "cartoon_3d style" in server.update_video("vid_r6", resolved_renderer="cartoon_3d")["error"]


def test_resolved_renderer_needs_the_gpu_too_and_only_a_video_with_no_style_resolves(db):
    _video("vid_r2")
    assert server.update_video("vid_r2", resolved_renderer="cartoon_3d") == {"error": server.CARTOON3D_GPU_UNKNOWN}
    _video("vid_r3", style="motion_graphics")
    assert "nothing to resolve" in server.update_video("vid_r3", resolved_renderer="dom")["error"]
    _video("vid_r4")
    assert "error" not in server.update_video("vid_r4", resolved_renderer="dom")
    assert server.get_video("vid_r4")["resolved_renderer"] == "dom"


def test_the_mcp_server_uses_the_shared_style_rules():
    """Style packs (TMDEV-196): the MCP server imports the style list and its
    gates from tubematic_core.visual_styles instead of carrying a copy, so the
    agent and the dashboard cannot disagree about what a style allows."""
    for name in ("VISUAL_STYLES", "CANVAS_BY_STYLE", "RENDERERS", "effective_canvas", "figures_allowed",
                 "line_art_allowed", "characters_allowed", "cartoon_3d_gpu_error", "gpu_probe_status",
                 "ILLUSTRATED_NEEDS_OPENAI_KEY", "CARTOON3D_NEEDS_GPU", "CARTOON3D_GPU_UNKNOWN"):
        assert getattr(server, name) is getattr(tvs, name), name


def test_get_video_names_the_skill_that_authors_the_style(db):
    vid = _video()
    assert server.get_video(vid)["style"]["authoring_skill"] == "tubematic-freestyle"
    with server._conn() as con:
        con.execute("UPDATE videos SET style_pick = 'scenes' WHERE id = ?", (vid,))
    assert server.get_video(vid)["style"]["authoring_skill"] == "tubematic-scene-config"
    assert server.update_video(vid, visual_style="bean_explainer").get("error") is None
    style = server.get_video(vid)["style"]
    assert style["authoring_skill"] == "tubematic-bean-explainer"
    assert style["canvas"] == "light" and style["allows"]["line_art"] is False


def test_get_video_names_the_flat_vector_science_skill(db):
    vid = _video()
    assert server.update_video(vid, visual_style="flat_vector_science").get("error") is None
    style = server.get_video(vid)["style"]
    assert style["authoring_skill"] == "tubematic-flat-vector-science"
    assert style["canvas"] == "dark" and style["allows"]["figures"] is False


def test_the_pipeline_status_lists_every_style(db):
    rows = server.get_pipeline_status()["visual_styles"]
    assert [r["id"] for r in rows] == list(server.VISUAL_STYLES)


# ── what a style says it can hold ────────────────────────────────────────────

def test_the_agent_view_says_what_each_style_is():
    views = {sid: tvs.agent_view(sid) for sid in ("case_file_story", "motion_graphics", "cartoon_3d")}
    assert (views["case_file_story"]["kind"], views["case_file_story"]["scope"]) == ("template", "narrow")
    assert views["case_file_story"]["custom_scene"]
    assert views["motion_graphics"]["kind"] == "free" and views["motion_graphics"]["custom_scene"] is None
    assert views["cartoon_3d"]["kind"] == "world"
    free = tvs.agent_view("freestyle")
    assert (free["kind"], free["scope"], free["custom_scene"]) == ("free", "broad", None)


def test_a_template_style_says_how_much_it_holds():
    for sid, p in tvs.PACKS.items():
        assert isinstance(p.get("routing", {}).get("holds", ""), str), sid
        if tvs.style_kind(p) == "template" and p.get("role") == "main":
            assert p["routing"]["holds"], f"{sid}: a template says how much it can put on screen"


HOLDS = {   # the numbers a pack's routing.holds states, and where its validator keeps them
    "bean_explainer": [("bean_explainer", "maxElementsPerShot", "at most {} props")],
    "case_file_story": [("case_file_story", "maxImages", "at most {} in the video"), ("case_file_story", "maxMeters", "2 or {} number meters"),
                        ("case_file_story", "maxBars", "at most {} bars")],
    "editorial_collage": [("editorial_collage", "maxImages", "at most {} pictures")],
    "flat_vector_science": [("flat_vector_science", "maxItems", "at most {} things")],
    "isometric_infographic": [("isometric_infographic", "maxBoards", "1 to {} boards"), ("isometric_infographic", "maxProps", "at most {} props"),
                              ("isometric_infographic", "maxRoutes", "{} routes"), ("isometric_infographic", "maxMovers", "{} moving things"),
                              ("isometric_infographic", "maxPins", "{} pins")],
    "midcentury_howto": [("midcentury_howto", "maxElementsPerShot", "at most {} objects"), ("midcentury_howto", "maxSteps", "2 to {} numbered steps")],
    "night_signal": [("night_signal", "maxItems", "at most {} pictograms")],
    "paper_diorama": [("paper_diorama", "maxItemsPerSet", "at most {} paper props")],
    "puppet_history": [("puppet_history", "maxCast", "{} in the whole video"), ("puppet_history", "maxArrows", "at most {} arrows")],
    "storybook_atlas": [("storybook_atlas", "onStage", "at most {} people"), ("storybook_atlas", "propsOnStage", "{} props")],
    "storybook_reveal": [("storybook_reveal", "maxImages", "at most {} in the video")],
    "under_the_hood": [("under_the_hood", "maxImages", "at most {} in the video"), ("under_the_hood", "maxElementsPerPlate", "at most {} callouts")],
}


@pytest.mark.parametrize("style", sorted(HOLDS))
def test_what_a_style_holds_is_what_its_validator_allows(style):
    """A person reads these numbers when choosing a style, so a limit changed in a validator changes the pack's sentence too."""
    import importlib
    said = tvs.pack(style)["routing"]["holds"]
    for module, key, phrase in HOLDS[style]:
        assert phrase.format(importlib.import_module(module).LIMITS[key]) in said, (key, said)


# ── _check_cartoon_renderer on a row ─────────────────────────────────────────

def test_check_cartoon_renderer_refuses_a_freestyle_row_and_names_the_style():
    scenes = [{"type": "generated", "src": "vid_1/CartoonShort", "props": {"cartoon3d": {"beats": []}}}]
    row = {"visual_style": "freestyle", "resolved_renderer": "", "mascot_id": "", "style_pick": ""}
    err, resolve = server._check_cartoon_renderer(row, scenes)
    assert "cartoon_3d" in err and "Freestyle" in err and resolve == ""
    # a row from before Freestyle that settled on Cartoon 3D still takes it, and a 3D style takes it
    assert server._check_cartoon_renderer(dict(row, resolved_renderer="cartoon_3d"), scenes) == ("", "")
    assert server._check_cartoon_renderer(dict(row, visual_style="cartoon_3d"), scenes) == ("", "")
    # and its DOM scenes settle a video with no style on "dom"
    assert server._check_cartoon_renderer(row, [{"type": "generated", "src": "intro"}]) == ("", "dom")
