"""The insert routing eval's plumbing (TMDEV-224): what it sends and how it scores.
The model call itself is never made here; the eval is run by hand.
"""
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts"))
sys.path.insert(0, str(REPO))

import eval_insert_routing as ev  # noqa: E402
from tubematic_core import visual_styles as tvs  # noqa: E402

CASE = {"title": "How DNS finds a website", "brief": "Resolvers and caching.",
        "style": "bean_explainer", "inserts_expect": []}


def _video(case):
    inserts = tvs.insert_candidates(True, "working", case["style"])
    prompt = ev.build_insert_prompt(case, inserts)
    return json.loads(prompt.split("```json\n")[1].split("\n```")[0])


def test_the_prompt_carries_the_video_as_get_video_returns_it():
    video = _video(CASE)
    assert video["status"] == "TOPIC_APPROVED" and video["visual_style"] == "bean_explainer"
    assert video["title"] == CASE["title"] and video["topic"] == CASE["brief"]
    # get_video no longer returns style_routing; it returns the idea and the domain
    assert "style_routing" not in video
    assert video["idea_owed"] is False and set(video["domain"]) == {"name", "description"}
    routing = video["insert_routing"]
    assert routing["decided"] is False and routing["host"] is True and routing["transition"] == "wipe"
    assert [c["id"] for c in routing["candidates"]] == list(tvs.INSERT_STYLES)
    assert routing["main_best_for"] == tvs.pack("bean_explainer")["routing"]["best_for"]


def test_a_style_that_excludes_an_insert_does_not_offer_it():
    video = _video({**CASE, "style": "code_walkthrough"})
    assert "code_scenes" not in [c["id"] for c in video["insert_routing"]["candidates"]]


def test_runnable_cases_are_packs_that_host_inserts():
    assert ev.runnable(CASE)
    for style in ("free_drawing", "scenes", "auto", "freestyle", "no_such_style", ""):
        assert not ev.runnable({**CASE, "style": style})


def test_the_fixture_only_holds_runnable_cases():
    cases = json.loads(ev.CASES.read_text())["cases"]
    assert cases and all(ev.runnable(c) for c in cases)
    assert all({"title", "brief", "style"} <= set(c) for c in cases)


def test_the_answer_is_the_last_json_object_with_the_key():
    text = 'Thinking {"not": "it"} ... {"inserts": ["code_scenes"], "reason": "r"}'
    assert ev.parse_answer(text, "inserts")["inserts"] == ["code_scenes"]
    assert ev.parse_answer("no json here", "inserts") is None
    assert ev.parse_answer('{"formula": "x"}', "formula")["formula"] == "x"


def test_the_style_verdict_the_formula_eval_shares():
    case = {"expect": ["follow-the-flow"], "ok": ["scene-story"]}
    assert ev.verdict(case, "follow-the-flow") == "best"
    assert ev.verdict(case, "scene-story") == "ok"
    assert ev.verdict(case, "x") == "wrong"


def test_insert_verdicts():
    expect_flow = {**CASE, "inserts_expect": ["code_scenes"]}
    assert ev.insert_verdict(expect_flow, ["code_scenes"]) == "right"
    assert ev.insert_verdict(expect_flow, []) == "wrong"
    assert ev.insert_verdict(expect_flow, ["code_scenes", "format_packs"]) == "wrong"
    assert ev.insert_verdict({**expect_flow, "inserts_ok": ["format_packs"]},
                             ["code_scenes", "format_packs"]) == "right"
    assert ev.insert_verdict({**CASE, "inserts_expect": []}, []) == "right"
    assert ev.insert_verdict({**CASE, "inserts_expect": []}, ["format_packs"]) == "wrong"
    assert ev.insert_verdict({k: v for k, v in CASE.items() if k != "inserts_expect"},
                             ["format_packs"]) == "-"  # no expectation


def test_the_report_counts_inserts_and_lists_wrong_ones():
    rows = [{"case": {**CASE, "inserts_expect": ["code_scenes"]}, "inserts": ["code_scenes"],
             "insert_verdict": "right"},
            {"case": {**CASE, "title": "T2"}, "inserts": ["format_packs"],
             "insert_verdict": "wrong", "beats": "b", "insert_reason": "r"},
            {"case": {**CASE, "title": "T3"}, "inserts": None, "insert_verdict": "error",
             "insert_reason": "timed out"}]
    report = ev.render_report(rows, "sonnet", "2026-12-26 12:00")
    assert "Inserts as expected: 1/2" in report and "Errors: 1" in report
    assert "## Wrong inserts" in report and "### T2" in report
    assert "Cost:" not in report
    assert "Cost: $0.0300" in ev.render_report(rows, "openrouter:m", "2026-12-26 12:00", 0.03)


def test_the_system_prompt_is_the_insert_routing_skill():
    assert ev.INSERT_SKILL.parent.name == "tubematic-insert-routing" and ev.INSERT_SKILL.is_file()
    assert not hasattr(ev, "SKILL") and not hasattr(ev, "build_prompt")


# ── --openrouter: the same question through OpenRouter (TMDEV-220) ───────────

class _Resp:
    def __init__(self, body):
        self._body = json.dumps(body).encode()

    def read1(self, n=-1):
        out, self._body = (self._body, b"") if n < 0 else (self._body[:n], self._body[n:])
        return out

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_openrouter_sends_the_skill_as_system_and_the_video_as_user(monkeypatch):
    sent = {}

    def fake_urlopen(req, timeout):
        sent["url"], sent["auth"], sent["timeout"] = req.full_url, req.get_header("Authorization"), timeout
        sent["body"] = json.loads(req.data)
        return _Resp({"choices": [{"message": {"content": 'ok {"inserts": ["code_scenes"]}'}}],
                      "usage": {"cost": 0.0012}})

    monkeypatch.setattr(ev.urllib.request, "urlopen", fake_urlopen)
    answer, err, cost = ev.ask_openrouter("the video", "the skill", "deepseek/deepseek-v4.1-flash", 60,
                                          "k-test", "inserts")
    assert answer["inserts"] == ["code_scenes"] and err == "" and cost == 0.0012
    assert sent["url"] == ev.OPENROUTER_URL and sent["auth"] == "Bearer k-test" and sent["timeout"] == 60
    assert sent["body"]["model"] == "deepseek/deepseek-v4.1-flash"
    assert sent["body"]["max_tokens"] == ev.MAX_REPLY_TOKENS
    assert sent["body"]["messages"] == [{"role": "system", "content": "the skill"},
                                        {"role": "user", "content": "the video"}]


def test_openrouter_reports_a_reply_with_no_answer_as_an_error(monkeypatch):
    monkeypatch.setattr(ev.urllib.request, "urlopen",
                        lambda req, timeout: _Resp({"choices": [{"message": {"content": "I cannot decide."}}]}))
    answer, err, cost = ev.ask_openrouter("v", "s", "m", 5, "k")
    assert answer is None and "no JSON answer" in err and cost == 0.0
    monkeypatch.setattr(ev.urllib.request, "urlopen", lambda req, timeout: _Resp({"error": {"message": "x"}}))
    answer, err, _ = ev.ask_openrouter("v", "s", "m", 5, "k")
    assert answer is None and err.startswith("no answer")


def test_openrouter_without_a_key_stops_before_any_call(monkeypatch, capsys):
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.setattr(ev.urllib.request, "urlopen", lambda *a, **k: (_ for _ in ()).throw(AssertionError))
    assert ev.main(["--openrouter", "deepseek/deepseek-v4.1-flash"]) == 2
    assert "OPENROUTER_API_KEY" in capsys.readouterr().err


def test_main_runs_each_runnable_case_through_the_stubbed_model(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(ev.shutil, "which", lambda name: "/usr/bin/claude")
    asked = []

    def fake_ask(prompt, system, model, timeout, key="style"):
        asked.append((key, system))
        return {"inserts": [], "reason": "r", "beats": "b"}, ""

    monkeypatch.setattr(ev, "ask", fake_ask)
    out = tmp_path / "r.md"
    assert ev.main(["--only", "DNS", "--jobs", "1", "--out", str(out)]) == 0
    assert asked and all(k == "inserts" and s.startswith(ev.INSERT_INSTRUCTION) for k, s in asked)
    assert out.read_text().startswith("# Insert routing eval")
    assert ev.main(["--only", "no topic has this title"]) == 2


def test_the_old_style_flags_are_gone():
    import pytest
    with pytest.raises(SystemExit):
        ev.main(["--no-inserts"])


def _serve(handler_body):
    """A one-shot HTTP server on loopback; returns its URL."""
    import http.server
    import threading

    class H(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            self.rfile.read(int(self.headers["Content-Length"]))
            handler_body(self)

        def log_message(self, *a):
            pass

    srv = http.server.HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.handle_request, daemon=True).start()
    return f"http://127.0.0.1:{srv.server_port}/", srv


def test_openrouter_gives_up_on_a_reply_that_trickles_past_the_deadline(monkeypatch):
    import time

    def trickle(h):
        h.send_response(200)
        h.send_header("Content-Type", "application/json")
        h.end_headers()
        for _ in range(40):
            try:
                h.wfile.write(b" ")
                h.wfile.flush()
            except OSError:
                return
            time.sleep(0.1)

    url, srv = _serve(trickle)
    monkeypatch.setattr(ev, "OPENROUTER_URL", url)
    started = time.monotonic()
    answer, err, _ = ev.ask_openrouter("v", "s", "m", 1, "k")
    srv.server_close()
    assert answer is None and err == "timed out after 1 s"
    assert time.monotonic() - started < 2.5


def test_openrouter_reads_a_reply_that_arrives_in_pieces(monkeypatch):
    import time
    body = json.dumps({"choices": [{"message": {"content": '{"style": "motion_graphics"}'}}]}).encode()

    def slow(h):
        h.send_response(200)
        h.send_header("Content-Length", str(len(body) + 3))
        h.end_headers()
        h.wfile.write(b"   ")
        h.wfile.flush()
        time.sleep(0.2)
        h.wfile.write(body)

    url, srv = _serve(slow)
    monkeypatch.setattr(ev, "OPENROUTER_URL", url)
    answer, err, _ = ev.ask_openrouter("v", "s", "m", 5, "k")
    srv.server_close()
    assert answer["style"] == "motion_graphics" and err == ""


def test_openrouter_survives_odd_bodies(monkeypatch):
    monkeypatch.setattr(ev.urllib.request, "urlopen", lambda req, timeout: _Resp(["not", "an", "object"]))
    assert ev.ask_openrouter("v", "s", "m", 5, "k")[0] is None
    monkeypatch.setattr(ev.urllib.request, "urlopen", lambda req, timeout: _Resp(
        {"choices": [{"message": {"content": '{"style": "motion_graphics"}'}}], "usage": {"cost": "n/a"}}))
    answer, _, cost = ev.ask_openrouter("v", "s", "m", 5, "k")
    assert answer["style"] == "motion_graphics" and cost == 0.0


def test_openrouter_keeps_a_reply_completed_just_past_the_deadline(monkeypatch):
    clock = iter([0.0, 10.0])
    monkeypatch.setattr(ev.time, "monotonic", lambda: next(clock))
    body = {"choices": [{"message": {"content": '{"style": "motion_graphics"}'}}], "usage": {"cost": 0.001}}
    monkeypatch.setattr(ev.urllib.request, "urlopen", lambda req, timeout: _Resp(body))
    answer, err, cost = ev.ask_openrouter("v", "s", "m", 5, "k")
    assert answer["style"] == "motion_graphics" and err == "" and cost == 0.001
