"""External styles through the HTTP API (TMDEV-252): an installed package is a
style a person can choose for a video or a domain, a broken one is refused, and
the removed Auto opt-in setting is dropped without an error.

Run from repo root: pytest renderer/api/tests/
"""
import json
import os
import sqlite3

import pytest

os.environ.setdefault("TUBEMATIC_DB", ":memory:")

import pipeline
from pipeline import create_pipeline_blueprint
from tubematic_core import external_styles as ext
from tubematic_core import visual_styles as tvs


def _package(root, sid, ok=True):
    d = root / sid
    (d / "guide").mkdir(parents=True)
    (d / "components").mkdir()
    p = json.loads((tvs.PACKS_DIR / "night_signal.json").read_text())
    p.pop("custom_scene", None)   # custom scenes ride the insert layer, which an external style does not host
    p.pop("extra", None)
    p.pop("sound", None)  # its event paths start at nightSignal, not this package's props key
    p.update(id=sid, label=f"Test {sid}", order=9000, inserts={"host": False},
             authoring_skill=ext.AUTHORING_SKILL, preview=sid,
             external={"version": "1", "author": "a", "source": "s", "licence": "MIT",
                       "scene_api": ext.SCENE_API, "props_key": "testStyle"})
    p["messages"] = dict(p["messages"], inserts="No inserts.")
    (d / "style.json").write_text(json.dumps(p))
    for name, body in (("schema.json", "{}"), ("guide/guide.md", "#"), ("guide/example-config.json", "{}"),
                       ("components/Main.tsx", "export default () => null;"),
                       ("preview.mp4", "x"), ("preview.webp", "x")):
        (d / name).write_text(body)
    if ok:
        ext.write_manifest(d)
        ext.approve(root, sid)


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    styles = tmp_path / "styles"
    styles.mkdir()
    _package(styles, "ext_good")
    _package(styles, "ext_broken", ok=False)
    monkeypatch.setattr(ext, "STYLES_DIR", styles)
    db = str(tmp_path / "test.db")
    os.environ["TUBEMATIC_DB"] = db
    pipeline._init_db(db)
    from flask import Flask
    app = Flask(__name__)
    app.register_blueprint(create_pipeline_blueprint())
    app.config["TESTING"] = True
    with app.test_client() as c:
        yield c


def _video(client, **extra):
    body = {"topic": "a topic", "strategy": "manual", "producibility_score": 7, **extra}
    return json.loads(client.post("/videos", json=body).data)["id"]


def test_an_installed_style_can_be_chosen_for_a_video(client):
    vid = _video(client)
    assert client.patch(f"/videos/{vid}", json={"visual_style": "ext_good"}).status_code == 200
    assert client.get(f"/videos/{vid}").get_json()["visual_style"] == "ext_good"


def test_a_broken_package_cannot_be_chosen(client):
    """Refused with the package's reason, never a list of built-in ids that
    leaves a person wondering why an installed style is invalid (found in the
    TMDEV-252 live test)."""
    vid = _video(client)
    refusals = [
        client.patch(f"/videos/{vid}", json={"visual_style": "ext_broken"}),
        client.post("/videos", json={"topic": "t", "strategy": "manual", "producibility_score": 7,
                                     "visual_style": "ext_broken"}),
        client.post("/videos/manual", json={"title": "t", "topic": "t", "visual_style": "ext_broken"}),
    ]
    for r in refusals:
        err = r.get_json()["error"]
        assert r.status_code == 400 and "ext_broken" in err and "MANIFEST.json" in err, err
        assert "Must be one of" not in err, err
    r = client.post("/videos/manual", json={"title": "t", "topic": "t", "visual_style": "ext_absent"})
    assert r.status_code == 400 and "not installed" in r.get_json()["error"]


def test_an_installed_style_can_be_a_domain_default_and_seeds_curriculum(client):
    r = client.post("/projects", json={"id": "d1", "name": "D", "default_visual_style": "ext_good"})
    assert r.status_code == 201
    vid = _video(client, project_id="d1", strategy="curriculum")
    assert client.get(f"/videos/{vid}").get_json()["visual_style"] == "ext_good"
    r = client.post("/projects", json={"id": "d2", "name": "D", "default_visual_style": "ext_broken"})
    assert r.status_code == 400


def test_the_style_list_carries_installed_styles(client):
    by_id = {r["id"]: r for r in client.get("/visual-styles").get_json()["styles"]}
    assert by_id["ext_good"]["external"] and by_id["ext_good"]["available"]
    assert not by_id["ext_broken"]["available"]


def test_the_removed_auto_opt_in_is_dropped_and_stores_nothing(client):
    """A caller written before Freestyle may still send external_styles_in_auto: it
    gets a 200, a valid key beside it is saved, and nothing is stored for the dropped one."""
    r = client.post("/settings", json={"external_styles_in_auto": ["ext_good"]})
    assert r.status_code == 200, r.get_json()
    r = client.post("/settings", json={"external_styles_in_auto": ["ext_good"], "pipeline_paused": True})
    assert r.status_code == 200, r.get_json()
    body = client.get("/settings").get_json()
    assert body["pipeline_paused"] is True and "external_styles_in_auto" not in body
    con = sqlite3.connect(os.environ["TUBEMATIC_DB"])
    assert con.execute("SELECT COUNT(*) FROM settings WHERE key = 'external_styles_in_auto'").fetchone()[0] == 0
    con.close()


@pytest.mark.parametrize("ext_name, mimetype", [("mp4", "video/mp4"), ("webp", "image/webp")])
def test_an_installed_styles_preview_is_served(client, ext_name, mimetype):
    resp = client.get(f"/visual-styles/ext_good/preview.{ext_name}")
    assert resp.status_code == 200 and resp.mimetype == mimetype and resp.data == b"x"


@pytest.mark.parametrize("path", ["/visual-styles/ext_broken/preview.mp4", "/visual-styles/ext_absent/preview.mp4",
                                  "/visual-styles/night_signal/preview.mp4", "/visual-styles/ext_good/preview.gif",
                                  "/visual-styles/ext_good/style.json", "/visual-styles/..%2Fsecrets/preview.mp4"])
def test_nothing_else_is_served_as_a_preview(client, path):
    assert client.get(path).status_code == 404
