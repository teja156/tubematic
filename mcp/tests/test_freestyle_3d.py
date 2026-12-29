"""Freestyle's Allow 3D switch (TMDEV-272): a Freestyle video is 2D unless a person turned the switch on, which needs
a renderer with a working GPU. 3D there is the agent's own scene, drawn with three.js through @remotion/three. It is
never a 3D style's world: the Cartoon 3D scene and its engine stay refused whatever the switch says.

What is held here: the import check on a Freestyle video's files (write_scene_file, validate_job), what get_video tells
the agent, what happens when the GPU goes away after the switch was turned on, and how a domain's default reaches a
new video.

Run from repo root: pytest mcp/tests/
"""
import json
from datetime import datetime, timezone

import pytest

import scene_source
import server
from builtin_gpu import store_builtin_probe
from tubematic_core import visual_styles as tvs

VID = "vid_1"
WORKING = {"configured": True, "ok": True}
FAILED = {"configured": True, "ok": False, "error": "WebGL fell back to SwiftShader"}
ANGLE = {"angle": "A bridge that sang before it fell.", "angle_kind": "incident", "angle_score": 7}

FLAT = 'import { AbsoluteFill } from "remotion";\nexport default () => <AbsoluteFill />;\n'
THREE = ('import { ThreeCanvas } from "@remotion/three";\nimport * as THREE from "three";\n'
         "export default () => <ThreeCanvas width={1080} height={1920} />;\n")
ENGINE = ('import { CartoonShort } from "../../../cartoon3d/CartoonShort";\n'
          "export default () => <CartoonShort />;\n")


@pytest.fixture
def db(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "DB_FILE", tmp_path / "test.db")
    monkeypatch.setattr(server, "JOBS_DIR", tmp_path / "jobs")
    monkeypatch.setattr(server, "SCENES_DIR", tmp_path / "scenes")
    monkeypatch.setattr(server, "_scene_claims", {})
    server._init_db()
    (tmp_path / "jobs" / VID).mkdir(parents=True)
    return tmp_path


def _video(*, allow=0, drawn=0, style="freestyle", pick="", status="VOICE_READY", vid=VID):
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    with server._conn() as con:
        con.execute("INSERT INTO videos (id, topic, status, visual_style, style_pick, allow_3d, drawn_in_3d, "
                    "created_at, updated_at) VALUES (?, 'a topic', ?, ?, ?, ?, ?, ?, ?)",
                    (vid, status, style, pick, allow, drawn, now, now))
    return vid


def _read(col, vid=VID, table="videos"):
    with server._conn() as con:
        return con.execute(f"SELECT {col} FROM {table} WHERE id = ?", (vid,)).fetchone()[0]


# ── reading a scene's imports ────────────────────────────────────────────────

@pytest.mark.parametrize("source", [
    'import { ThreeCanvas } from "@remotion/three";',
    "import * as THREE from 'three';",
    'import { OrbitControls } from "three/examples/jsm/controls/OrbitControls";',
    'import { useThree } from "@react-three/fiber";',
    'import { EffectComposer } from "postprocessing";',
    'const fiber = await import("@react-three/fiber");',
    'const THREE = require("three");',
    'export { Globe } from "three";',
    'import "three";',
    # the installed stage is a 3D canvas: a scene on it needs no library import of its own
    'import Stage3D, { KeyLight, cameraPath } from "../../installed/Stage3D";',
    'import Stage3D from "../../installed/Stage3D.tsx";',
    'import Stage3D from "../../../installed/Stage3D";',
])
def test_a_file_that_imports_a_3d_library_is_a_3d_scene(source):
    assert scene_source.uses_3d(source)
    assert "3D scene" in scene_source.three_d_errors("Main", source, "No.")[0]
    # with nothing to refuse it for, the same file is accepted
    assert scene_source.three_d_errors("Main", source, "") == []


@pytest.mark.parametrize("source", [
    FLAT,
    'import { three } from "./three";',                     # a file of the video's own named "three"
    'import { noise3D } from "@remotion/noise";',
    'const label = "made from three parts";',
    '// import { ThreeCanvas } from "@remotion/three";',     # a comment imports nothing
    '/* import * as THREE from "three"; */ export default () => null;',
    'import { threeWords } from "threejs-not-a-real-package";',
    'import ImageFX from "../../installed/ImageFX";',
    'import Stage3D from "./Stage3D";',                       # a file of the video's own with the stage's name
    'import { Stage3DNotes } from "../../installed/Stage3DNotes";',
])
def test_an_ordinary_file_is_not_a_3d_scene(source):
    assert not scene_source.uses_3d(source)
    assert scene_source.three_d_errors("Main", source, "No.") == []


@pytest.mark.parametrize("path", ["../../../cartoon3d/CartoonShort", "../../../cartoon3d/lowpoly/LowPolyShort",
                                  "../../../cartoon3d/kit/toon", "src/cartoon3d"])
def test_a_3d_styles_engine_is_refused_whatever_the_switch_says(path):
    source = f'import {{ X }} from "{path}";'
    for refusal in ("", "No."):
        out = scene_source.three_d_errors("Main", source, refusal)
        assert len(out) == 1 and "Cartoon 3D engine" in out[0] and "Low-Poly Skit" in out[0]
    # the engine is not a 3D library: a file that imports only it does not mark the video as drawn in 3D
    assert not scene_source.uses_3d(source)


# ── how a 3D video frames its subject ────────────────────────────────────────

STAGE = 'import Stage3D, { cameraPath } from "../../installed/Stage3D";\n'


def test_a_3d_video_that_never_frames_a_subject_with_frameon_is_told():
    """A warning: a camera worked out some other way can be a good one, and the judges look either way."""
    by_hand = STAGE + "const move = cameraPath([{ at: 0, position: [0, 1, 9], target: [0, 1, 0] }]);"
    assert scene_source.framing_warnings([by_hand]) == [scene_source.FRAMING_WARNING]
    assert "frameOn({subject, radius, from})" in scene_source.FRAMING_WARNING
    assert "0.73 to 0.83" in scene_source.FRAMING_WARNING
    # one call anywhere in the video's files is enough: a shared file may hold the cameras
    kit = 'import { frameOn } from "../../installed/Stage3D";\nexport const wide = frameOn({ subject: [0, 1, 0], radius: 2, from: [1, 0, 1] });'
    assert scene_source.framing_warnings([by_hand, kit]) == []
    assert scene_source.framing_warnings([by_hand, "// frameOn({ subject })\nexport const x = 1;"]) == [scene_source.FRAMING_WARNING]
    assert scene_source.framing_warnings([by_hand.replace("cameraPath([", "cameraPath([{ at: 0, ...frameOn ({ subject: [0, 1, 0], radius: 1, from: [0, 0, 1] }) }, ")]) == []
    # a 2D video is told nothing, and neither is a video with no files
    assert scene_source.framing_warnings([FLAT]) == [] and scene_source.framing_warnings([]) == []


# ── what the agent is told ───────────────────────────────────────────────────

def test_get_video_says_3d_is_off_until_a_person_turns_it_on(db):
    store_builtin_probe(WORKING)
    got = server.get_video(_video())
    assert got["three_d"] == {"allowed": False, "switch": False, "drawn": False, "reason": tvs.ALLOW_3D_OFF}


def test_get_video_allows_3d_with_the_switch_on_and_a_working_gpu(db):
    store_builtin_probe(WORKING)
    assert server.get_video(_video(allow=1))["three_d"] == {"allowed": True, "switch": True, "drawn": False,
                                                            "reason": ""}


@pytest.mark.parametrize("probe", [None, FAILED, {"configured": False, "ok": False}])
def test_get_video_says_2d_when_the_gpu_has_gone_since_the_switch_was_turned_on(db, probe):
    store_builtin_probe(probe)
    three_d = server.get_video(_video(allow=1))["three_d"]
    assert three_d["allowed"] is False and three_d["switch"] is True and three_d["reason"] == tvs.ALLOW_3D_GPU_GONE


def test_get_video_has_no_3d_answer_for_a_video_that_is_not_freestyle(db):
    store_builtin_probe(WORKING)
    assert server.get_video(_video(style="night_signal"))["three_d"] is None
    assert server.get_video(_video(vid="vid_2", pick="scenes"))["three_d"] is None


@pytest.mark.parametrize("probe, available", [(WORKING, True), (FAILED, False), (None, False)])
def test_the_pipeline_status_says_whether_the_switch_can_be_turned_on(db, probe, available):
    store_builtin_probe(probe)
    status = server.get_pipeline_status()
    assert status["allow_3d_available"] is available
    assert status["visual_styles"][0]["allow_3d"]["available"] is available


# ── write_scene_file ─────────────────────────────────────────────────────────

def test_a_3d_scene_is_refused_while_the_switch_is_off(db):
    store_builtin_probe(WORKING)
    _video()
    out = server.write_scene_file(VID, "Main", THREE)
    assert "3D scene" in out["error"] and "@remotion/three" in out["error"] and tvs.ALLOW_3D_OFF in out["error"]
    assert not (server.SCENES_DIR / VID / "Main.tsx").exists()
    assert _read("drawn_in_3d") == 0
    # a 2D scene of the same video is written as ever
    assert server.write_scene_file(VID, "Main", FLAT).get("error") is None


def test_a_3d_scene_is_written_with_the_switch_on_and_marks_the_video(db):
    store_builtin_probe(WORKING)
    _video(allow=1)
    before = _read("updated_at")
    out = server.write_scene_file(VID, "Main", THREE)
    assert out.get("error") is None and out["src"] == f"{VID}/Main"
    assert (server.SCENES_DIR / VID / "Main.tsx").read_text() == THREE
    assert _read("drawn_in_3d") == 1
    # the mark is no status change: the worker must not read it as the video arriving again
    assert _read("updated_at") == before


def test_a_2d_scene_never_marks_the_video_even_with_the_switch_on(db):
    store_builtin_probe(WORKING)
    _video(allow=1)
    assert server.write_scene_file(VID, "Main", FLAT).get("error") is None
    assert _read("drawn_in_3d") == 0


def test_a_3d_module_of_the_video_is_checked_like_a_scene(db):
    """The 3D may sit in a helper the scene imports, so every file the video writes is read."""
    store_builtin_probe(WORKING)
    _video()
    assert "3D scene" in server.write_scene_file(VID, "globe.ts", 'import * as THREE from "three";')["error"]


@pytest.mark.parametrize("probe", [None, FAILED])
def test_a_video_not_drawn_yet_is_refused_3d_once_the_gpu_has_gone(db, probe):
    store_builtin_probe(probe)
    _video(allow=1)
    out = server.write_scene_file(VID, "Main", THREE)
    assert tvs.ALLOW_3D_GPU_GONE in out["error"] and _read("drawn_in_3d") == 0


@pytest.mark.parametrize("probe", [None, FAILED])
def test_a_video_already_drawn_in_3d_is_revised_in_3d_after_the_gpu_has_gone(db, probe):
    store_builtin_probe(probe)
    _video(allow=1, drawn=1)
    assert server.write_scene_file(VID, "Main", THREE).get("error") is None
    assert _read("drawn_in_3d") == 1


def test_the_record_follows_the_files_so_a_gone_gpu_does_not_keep_a_right_the_video_gave_up(db):
    """The right to 3D after the GPU has gone belongs to a video that has a 3D scene. Once its last 3D scene is
    rewritten in 2D, or deleted, it has none, and a new 3D scene is refused like on any video not drawn yet."""
    store_builtin_probe(WORKING)
    _video(allow=1)
    assert server.write_scene_file(VID, "Main", THREE).get("error") is None
    assert server.write_scene_file(VID, "Side", THREE).get("error") is None
    # one of two 3D scenes redrawn flat: the video still has one
    assert server.write_scene_file(VID, "Side", FLAT).get("error") is None
    assert _read("drawn_in_3d") == 1
    assert server.write_scene_file(VID, "Main", FLAT).get("error") is None
    assert _read("drawn_in_3d") == 0
    store_builtin_probe(FAILED)
    assert tvs.ALLOW_3D_GPU_GONE in server.write_scene_file(VID, "Extra", THREE)["error"]
    assert _read("drawn_in_3d") == 0


def test_deleting_the_last_3d_scene_clears_the_record(db):
    store_builtin_probe(WORKING)
    _video(allow=1)
    server.write_scene_file(VID, "Main", THREE)
    server.write_scene_file(VID, "Flat", FLAT)
    before = _read("updated_at")
    assert server.delete_scene_file("Flat", VID).get("deleted") is True
    assert _read("drawn_in_3d") == 1
    assert server.delete_scene_file("Main", VID).get("deleted") is True
    assert _read("drawn_in_3d") == 0 and _read("updated_at") == before


@pytest.mark.parametrize("allow", [0, 1])
def test_the_cartoon_3d_engine_is_refused_in_a_freestyle_video_in_both_positions(db, allow):
    store_builtin_probe(WORKING)
    _video(allow=allow)
    out = server.write_scene_file(VID, "Main", ENGINE)
    assert "Cartoon 3D engine" in out["error"]
    assert not (server.SCENES_DIR / VID / "Main.tsx").exists()


@pytest.mark.parametrize("style, pick", [("night_signal", ""), ("cartoon_3d", ""), ("low_poly_skit", ""),
                                         ("freestyle", "scenes")])
def test_only_a_freestyle_video_is_checked(db, style, pick):
    """A style a person picked is drawn by that style's rules, a 3D style writes its world against the engine, and a
    mixed-scenes video from before 3.0 keeps what it could do."""
    store_builtin_probe(None)
    _video(style=style, pick=pick)
    assert server.write_scene_file(VID, "Main", THREE).get("error") is None
    assert server.write_scene_file(VID, "CartoonShort", ENGINE).get("error") is None
    assert _read("drawn_in_3d") == 0


# ── validate_job and submit_render ───────────────────────────────────────────

def _job(files: dict):
    job = server.JOBS_DIR / VID
    (job / "audio.mp3").write_bytes(b"x" * 60_000)
    (job / "timeline.json").write_text(json.dumps({"totalFrames": 900, "fps": 30, "audioDurationSeconds": 30,
                                                   "words": []}))
    (job / "scene-config.json").write_text(json.dumps({
        "totalFrames": 900, "fps": 30, "canvas": "dark", "sfx": [],
        "scenes": [{"type": "generated", "src": f"{VID}/Main", "startFrame": 0, "durationInFrames": 900}]}))
    folder = server.SCENES_DIR / VID
    folder.mkdir(parents=True, exist_ok=True)
    for name, source in files.items():
        (folder / name).write_text(source)
    with server._conn() as con:
        con.execute("UPDATE videos SET voice_file_path='a', timeline_path='b', scene_config_path='c'")


@pytest.fixture
def quiet(monkeypatch):
    monkeypatch.setattr(server, "_typecheck_video", lambda *a: "")
    monkeypatch.setattr(server, "_get_setting",
                        lambda key, default="": "false" if key == "text_layout_audit_enabled" else default)


@pytest.mark.parametrize("allow, drawn, probe, refused", [
    (0, 0, WORKING, tvs.ALLOW_3D_OFF),
    (1, 0, WORKING, ""),
    (1, 0, FAILED, tvs.ALLOW_3D_GPU_GONE),
    (1, 1, FAILED, ""),
])
def test_validate_job_reads_every_file_of_a_freestyle_video_for_3d(db, quiet, allow, drawn, probe, refused):
    store_builtin_probe(probe)
    _video(allow=allow, drawn=drawn)
    # the entry only passes on a second file, which is where the 3D is
    _job({"Main.tsx": 'export { default } from "./Globe"', "Globe.tsx": THREE})
    errors = server.validate_job(VID)["errors"]
    found = [e for e in errors if "3D scene" in e]
    assert bool(found) is bool(refused)
    if refused:
        assert "Globe" in found[0] and refused in found[0]


# ── what a still does not show, and captions over a place ────────────────────

COLUMNS = STAGE + """
export default function Hall() {
  const ref = useRef(null);
  useLayoutEffect(() => { place(ref.current); }, []);
  return <instancedMesh ref={ref} args={[new THREE.CylinderGeometry(0.24, 0.27, 9, 14), iron, 40]} castShadow />;
}"""


def test_an_object_built_anew_inside_args_is_told():
    """The cause of a hall that lost its columns in the finished video: the mesh was made again on every frame."""
    told = scene_source.rebuilt("Hall", COLUMNS)
    assert len(told) == 1 and told[0].startswith("Scene 'Hall' builds an object with `new` inside `args`")
    assert "which no still shows" in told[0] and "useMemo" in told[0]
    assert scene_source.rebuilt("Hall", COLUMNS.replace("args={[new", "args = { [ new")) == told
    # built once and passed, numbers in args, and a `new` elsewhere on the line are all fine
    once = COLUMNS.replace("args={[new THREE.CylinderGeometry(0.24, 0.27, 9, 14), iron, 40]}", "args={[shaft, iron, 40]}")
    assert scene_source.rebuilt("Hall", once) == []
    assert scene_source.rebuilt("A", "<boxGeometry args={[1, 2, 1]} /> ; const v = useMemo(() => new THREE.Vector3(), []);") == []
    assert scene_source.rebuilt("A", "// <mesh args={[new THREE.BoxGeometry()]} />\nexport default () => null;") == []


def test_a_3d_video_whose_captions_have_neither_plate_nor_outline_is_told():
    """White captions with a soft shadow could not be read over a bright patterned surface in a finished video."""
    for weak in ("shadow", "none"):
        told = scene_source.caption_warnings([STAGE], {"subtitles": {"background": weak}})
        assert len(told) == 1 and f'subtitles.background "{weak}"' in told[0]
        assert '"outline"' in told[0] and '"pill"' in told[0] and "0.73 to 0.83" in told[0]
    for fine in ({"subtitles": {"background": "outline"}}, {"subtitles": {"background": "pill"}}, {"subtitles": {}}, {},
                 {"subtitles": {"background": "shadow", "enabled": False}}, {"subtitles": "x"}, None):
        assert scene_source.caption_warnings([STAGE], fine) == []
    # a 2D video draws its own calm ground and is told nothing
    assert scene_source.caption_warnings([FLAT], {"subtitles": {"background": "shadow"}}) == []


def test_validate_job_warns_of_a_rebuilt_object_and_of_weak_captions_in_a_3d_video(db, quiet):
    store_builtin_probe(WORKING)
    _video(allow=1)
    _job({"Main.tsx": COLUMNS})
    job = server.JOBS_DIR / VID / "scene-config.json"
    config = json.loads(job.read_text())
    job.write_text(json.dumps({**config, "subtitles": {"maxWords": 4, "background": "shadow"}}))
    out = server.validate_job(VID)
    assert any("inside `args`" in w for w in out["warnings"]) and any('subtitles.background "shadow"' in w for w in out["warnings"])
    assert not any("inside `args`" in e or "subtitles.background" in e for e in out["errors"])
    job.write_text(json.dumps({**config, "subtitles": {"maxWords": 4, "background": "outline"}}))
    assert not any("subtitles.background" in w for w in server.validate_job(VID)["warnings"])


def test_preview_frames_draws_a_3d_video_as_it_plays_and_a_2d_one_alone(db, monkeypatch):
    seen = []

    def preview(jobs_dir, video_id, remotion_dir, frames, *, watermark, mascot_code, played=False):
        seen.append(played)
        return []
    monkeypatch.setattr(server.frame_preview, "preview", preview)
    store_builtin_probe(WORKING)
    _video(allow=1)
    _job({"Main.tsx": STAGE + "export default () => null;"})
    server.preview_frames(VID, [0])
    _job({"Main.tsx": FLAT})
    server.preview_frames(VID, [0])
    assert seen == [True, False]


def test_validate_job_warns_a_3d_video_whose_cameras_are_all_placed_by_hand(db, quiet):
    store_builtin_probe(WORKING)
    _video(allow=1)
    by_hand = STAGE + "export default () => null;"
    _job({"Main.tsx": by_hand})
    out = server.validate_job(VID)
    assert scene_source.FRAMING_WARNING in out["warnings"] and scene_source.FRAMING_WARNING not in out["errors"]
    # a camera framed in a shared file is enough, and a 2D video is told nothing
    _job({"Main.tsx": by_hand, "Cameras.tsx": 'import { frameOn } from "../../installed/Stage3D";\n'
                                             'export const wide = frameOn({ subject: [0, 1, 0], radius: 2, from: [1, 0, 1] });'})
    assert scene_source.FRAMING_WARNING not in server.validate_job(VID)["warnings"]
    (server.SCENES_DIR / VID / "Cameras.tsx").unlink()
    _job({"Main.tsx": FLAT})
    assert scene_source.FRAMING_WARNING not in server.validate_job(VID)["warnings"]


def test_validate_job_refuses_the_engine_on_a_freestyle_video_with_the_switch_on(db, quiet):
    store_builtin_probe(WORKING)
    _video(allow=1)
    _job({"Main.tsx": ENGINE})
    assert any("Cartoon 3D engine" in e for e in server.validate_job(VID)["errors"])


def test_validate_job_does_not_read_a_picked_styles_video_for_3d(db, quiet):
    store_builtin_probe(None)
    _video(style="night_signal")
    _job({"Main.tsx": THREE})
    assert not any("3D scene" in e for e in server.validate_job(VID)["errors"])


@pytest.mark.parametrize("files, drawn", [({"Main.tsx": THREE}, 1), ({"Main.tsx": FLAT}, 0),
                                          ({"Main.tsx": FLAT, "globe.ts": 'import "three";'}, 1), ({}, 0)])
def test_the_queue_records_what_the_video_is_drawn_in_now(db, files, drawn):
    """submit_render writes this over the mark write_scene_file left, so a video whose 3D scenes were all rewritten
    in 2D is not held for a GPU renderer."""
    _video(allow=1, drawn=1)
    _job(files)
    assert server._freestyle_3d_now(VID) == drawn


def test_a_picked_styles_video_is_never_recorded_as_drawn_in_3d(db):
    _video(style="low_poly_skit")
    _job({"Main.tsx": THREE})
    assert server._freestyle_3d_now(VID) == 0


def test_submit_render_writes_the_record_with_the_judges_verdict(db, looked, monkeypatch):
    monkeypatch.setattr(server, "_cartoon_block", lambda video_id: None)
    monkeypatch.setattr(server, "_mascot_block", lambda video_id: None)
    monkeypatch.setattr(server, "_external_block", lambda video_id: None)
    _video(allow=1, drawn=1)
    _job({"Main.tsx": FLAT})
    assert server.submit_render(VID)["status"] == "queued"
    assert _read("drawn_in_3d") == 0 and _read("status") == "RENDER_QUEUED"


# ── the Cartoon 3D world stays a style ───────────────────────────────────────

@pytest.mark.parametrize("allow", [0, 1])
def test_the_switch_never_opens_the_cartoon_3d_world(db, allow):
    """resolved_renderer cartoon_3d is the Cartoon 3D style's world, with that style's look. Allow 3D is the agent's
    own drawing, so the refusal holds with the switch on, and the message says where 3D does go."""
    store_builtin_probe(WORKING)
    _video(allow=allow)
    assert "cartoon_3d style" in server.update_video(VID, resolved_renderer="cartoon_3d")["error"]
    row = {"visual_style": "freestyle", "resolved_renderer": "", "mascot_id": ""}
    err, _ = server._check_cartoon_renderer(row, [{"props": {"cartoon3d": {"beats": []}}}])
    assert "the installed Stage3D" in err and "three_d.allowed" in err


# ── the domain's default and a new video ─────────────────────────────────────

def test_turning_the_domains_switch_on_needs_a_working_gpu(db):
    store_builtin_probe(None)
    assert server.upsert_project("dom", "Domain", default_allow_3d=True)["error"] == tvs.ALLOW_3D_GPU_UNKNOWN
    store_builtin_probe(FAILED)
    assert server.upsert_project("dom", "Domain", default_allow_3d=True)["error"] == tvs.ALLOW_3D_NEEDS_GPU
    store_builtin_probe(WORKING)
    assert server.upsert_project("dom", "Domain", default_allow_3d=True)["default_allow_3d"] == 1


def test_a_domain_with_a_picked_style_cannot_hold_the_switch(db):
    store_builtin_probe(WORKING)
    out = server.upsert_project("dom", "Domain", default_visual_style="night_signal", default_allow_3d=True)
    assert tvs.ALLOW_3D_FREESTYLE_ONLY in out["error"]
    # "" (no style) and "freestyle" both mean the domain's videos are Freestyle
    assert server.upsert_project("dom", "Domain", default_visual_style="", default_allow_3d=True)["default_allow_3d"] == 1
    assert server.upsert_project("dom2", "Domain", default_visual_style="freestyle",
                                 default_allow_3d=True)["default_allow_3d"] == 1


def test_a_stored_switch_survives_other_edits_after_the_gpu_has_gone(db):
    store_builtin_probe(WORKING)
    server.upsert_project("dom", "Domain", default_allow_3d=True)
    store_builtin_probe(FAILED)
    # an edit that names nothing about 3D, and one that sends the stored value again
    assert server.upsert_project("dom", "Renamed")["default_allow_3d"] == 1
    assert server.upsert_project("dom", "Renamed", default_allow_3d=True)["default_allow_3d"] == 1
    # turning it off is always allowed, and turning it back on is not
    assert server.upsert_project("dom", "Renamed", default_allow_3d=False)["default_allow_3d"] == 0
    assert "error" in server.upsert_project("dom", "Renamed", default_allow_3d=True)


def test_picking_a_style_for_the_domain_turns_its_switch_off(db):
    store_builtin_probe(WORKING)
    server.upsert_project("dom", "Domain", default_allow_3d=True)
    assert server.upsert_project("dom", "Domain", default_visual_style="night_signal")["default_allow_3d"] == 0


def test_the_domain_switch_is_a_boolean(db):
    store_builtin_probe(WORKING)
    assert "default_allow_3d must be true or false" in server.upsert_project("dom", "Domain", default_allow_3d=2)["error"]


@pytest.mark.parametrize("strategy", ["curriculum", "trending", "mining", "manual"])
def test_a_new_freestyle_video_takes_the_domains_switch_while_a_gpu_works(db, strategy):
    store_builtin_probe(WORKING)
    server.upsert_project("dom", "Domain", is_curriculum_seed=True, default_allow_3d=True)
    made = server.create_video("dom", "A topic", strategy, 7, **ANGLE)
    assert made["allow_3d"] is True and _read("allow_3d", made["video_id"]) == 1


def test_a_new_video_starts_2d_when_the_gpu_has_gone_and_is_not_refused(db):
    store_builtin_probe(WORKING)
    server.upsert_project("dom", "Domain", default_allow_3d=True)
    store_builtin_probe(FAILED)
    made = server.create_video("dom", "A topic", "trending", 7, **ANGLE)
    assert "error" not in made and made["allow_3d"] is False and _read("allow_3d", made["video_id"]) == 0


def test_a_new_video_of_a_domain_without_the_switch_starts_2d(db):
    store_builtin_probe(WORKING)
    server.upsert_project("dom", "Domain")
    made = server.create_video("dom", "A topic", "trending", 7, **ANGLE)
    assert made["allow_3d"] is False


# ── a picked style takes the switch off ──────────────────────────────────────

def test_a_style_set_on_a_video_turns_its_switch_off(db):
    store_builtin_probe(WORKING)
    _video(allow=1, status="TOPIC_PROPOSED")
    assert "error" not in server.update_video(VID, visual_style="night_signal")
    assert _read("allow_3d") == 0


def test_freestyle_sent_again_keeps_the_switch(db):
    store_builtin_probe(WORKING)
    _video(allow=1, status="TOPIC_PROPOSED")
    assert "error" not in server.update_video(VID, visual_style="auto")
    assert _read("allow_3d") == 1


def test_the_switch_is_a_topic_choice_like_the_style():
    assert "allow_3d" in server.TOPIC_ONLY_FIELDS


def test_the_agent_has_no_tool_parameter_for_a_videos_switch():
    """A person turns it on in the dashboard. update_video takes no allow_3d, so an agent cannot open 3D for a video
    to make it easier to draw."""
    import inspect
    assert "allow_3d" not in inspect.signature(server.update_video).parameters
    assert "allow_3d" not in inspect.signature(server.create_video).parameters
