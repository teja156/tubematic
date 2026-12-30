#!/usr/bin/env python3
"""Check insert routing against the fixed topic set (TMDEV-224).

A video in a style a person chose may carry insert scenes (Code Scenes, Format
Packs); the tubematic-insert-routing skill decides which. This sends every topic
in tubematic_core/tests/fixtures/insert_routing_cases.json through the same
instructions the agent follows and the same insert_routing block get_video
returns (here with every insert style available), using the Claude Code CLI. The
video is in the case's own `style` (a person chose it). It scores the chosen
inserts against the topic's inserts_expect and writes a Markdown report. A
Freestyle video hosts no inserts, so no case runs on it.

It also holds the helpers the other evals share (ask, ask_openrouter,
parse_answer, verdict).

Run it by hand before and after an insert style or the skill changes, and
compare the reports. It needs no Tubematic install and no database; it needs
`claude` on PATH, logged in. It makes one short model call per topic (no
tools), on your Claude subscription or API key, whichever the CLI uses. With
--openrouter it calls that OpenRouter model instead, with the key in
OPENROUTER_API_KEY.

    python3 scripts/eval_insert_routing.py                  # sonnet, every topic
    python3 scripts/eval_insert_routing.py --model opus --only "DNS"
    python3 scripts/eval_insert_routing.py --openrouter deepseek/deepseek-v4.1-flash
    python3 scripts/eval_insert_routing.py --out /tmp/insert-report.md

Never run in CI: routing is a model's judgement, so the result varies from run
to run.
"""
import argparse
import datetime
import http.client
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

from tubematic_core import inserts as tinserts  # noqa: E402
from tubematic_core import visual_styles as tvs  # noqa: E402

INSERT_SKILL = REPO / "agent_files" / "skills" / "tubematic-insert-routing" / "SKILL.md"
CASES = REPO / "tubematic_core" / "tests" / "fixtures" / "insert_routing_cases.json"
DEFAULT_OUT_DIR = REPO / "docs_private" / "reports" / "insert-routing"
OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"
MAX_REPLY_TOKENS = 8192

INSERT_INSTRUCTION = """\
You are the Tubematic agent running the tubematic-insert-routing skill below for one video. Its
main style is already decided. You have no tools in this run. Do every step of the skill in your
head, then, instead of calling choose_inserts and add_comment, answer with ONLY one JSON object and
nothing else:

{"inserts": ["<insert style id>", ...], "reason": "<one sentence>", "beats": "<your beat list, one line>"}

The skill:

"""


def build_insert_prompt(case: dict, insert_candidates: list[dict]) -> str:
    """The insert step's question (TMDEV-224): the video as get_video returns
    it for a video in a style a person chose, with its insert_routing."""
    style = case["style"]
    host = tvs.hosts_inserts(style)
    best_for = list(((tvs.pack(style) or {}).get("routing") or {}).get("best_for") or [])
    video = {
        "video_id": "vid_eval",
        "status": "TOPIC_APPROVED",
        "visual_style": style,
        "title": case["title"],
        "topic": case["brief"],
        "comments": [],
        "idea": None,
        "idea_owed": False,
        "domain": {"name": case.get("domain", ""), "description": case.get("domain_description", "")},
        "insert_mode": "auto",
        "insert_styles": None,
        "insert_routing": {
            "decided": False, "mode": "auto", "styles": None, "reason": "",
            "host": host["host"], "transition": host.get("transition", ""),
            "unavailable_reason": "",
            "max_styles": tinserts.MAX_STYLES_PER_VIDEO,
            "limits": {"target_seconds": tinserts.TARGET_SECONDS, "max_seconds": tinserts.MAX_SECONDS,
                       "max_share": round(tinserts.MAX_SHARE, 3),
                       "min_main_gap_seconds": tinserts.MIN_MAIN_GAP_SECONDS},
            "candidates": insert_candidates,
            "main_best_for": best_for,
        },
    }
    return (f"get_video(\"vid_eval\") returned:\n\n```json\n{json.dumps(video, indent=2)}\n```\n\n"
            "Decide this video's inserts.")


def runnable(case: dict) -> bool:
    """Whether the case's own style is a pack that hosts inserts: the only
    videos the insert step runs on."""
    style = case.get("style", "")
    return tvs.pack(style) is not None and bool(tvs.hosts_inserts(style)["host"])


def insert_verdict(case: dict, chosen: list[str]) -> str:
    """"right" when the chosen insert styles are the expected ones (plus any
    in inserts_ok), "wrong" otherwise, "-" when the topic expects nothing in
    particular ("any", or no inserts_expect)."""
    expect = case.get("inserts_expect", "any")
    if expect == "any":
        return "-"
    allowed = set(expect) | set(case.get("inserts_ok", []))
    return "right" if set(expect) <= set(chosen) <= allowed else "wrong"


def parse_answer(text: str, key: str = "style") -> dict | None:
    """The last JSON object in the model's answer that holds `key`, or None.
    A treatment inside a style answer holds a style of its own (and an
    opening), so it is never taken for the answer."""
    decoder = json.JSONDecoder()
    found = None
    for m in re.finditer(r"\{", text):
        try:
            out, _ = decoder.raw_decode(text, m.start())
        except ValueError:
            continue
        if isinstance(out, dict) and key in out and (key != "style" or "opening" not in out):
            found = out
    return found


def ask(prompt: str, system: str, model: str, timeout: int,
        key: str = "style") -> tuple[dict | None, str]:
    with tempfile.TemporaryDirectory() as cwd:  # no project CLAUDE.md, no skills folder
        proc = subprocess.run(
            ["claude", "-p", "--output-format", "json", "--model", model, "--tools", "",
             "--strict-mcp-config", "--no-session-persistence", "--system-prompt", system,
             prompt],
            cwd=cwd, capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL)
    if proc.returncode != 0:
        return None, (proc.stderr or proc.stdout).strip()[-500:]
    try:
        result = json.loads(proc.stdout).get("result", "")
    except ValueError:
        result = proc.stdout
    answer = parse_answer(result, key)
    return answer, "" if answer else f"no JSON answer: {result[-300:]}"


def ask_openrouter(prompt: str, system: str, model: str, timeout: int,
                   key: str, answer_key: str = "style") -> tuple[dict | None, str, float]:
    """The same question through OpenRouter's chat completions. Returns the
    answer, an error and the call's cost in dollars (0 when not reported)."""
    # A cap on the reply: the answer is one short JSON object (with the model's
    # reasoning before it), and OpenRouter reserves credit for the model's
    # whole output window when none is given, refusing the call (402) on a
    # balance far larger than the reply costs.
    body = json.dumps({"model": model, "max_tokens": MAX_REPLY_TOKENS,
                       "messages": [{"role": "system", "content": system},
                                    {"role": "user", "content": prompt}]}).encode()
    req = urllib.request.Request(OPENROUTER_URL, data=body, method="POST", headers={
        "Authorization": f"Bearer {key}", "Content-Type": "application/json"})
    # OpenRouter keeps a slow request open by sending whitespace, so the socket
    # timeout alone never fires: the whole call gets one deadline.
    deadline = time.monotonic() + timeout
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            chunks = []
            while chunk := resp.read1(65536):  # read() would wait for the whole 64 KB
                chunks.append(chunk)
                if time.monotonic() > deadline:
                    try:  # the chunk that ran past the deadline may have completed the reply
                        json.loads(b"".join(chunks))
                        break
                    except ValueError:
                        return None, f"timed out after {timeout} s", 0.0
            data = json.loads(b"".join(chunks))
    except urllib.error.HTTPError as e:
        return None, f"HTTP {e.code}: {e.read().decode(errors='replace')[-300:]}", 0.0
    except (urllib.error.URLError, OSError, ValueError, http.client.HTTPException) as e:
        return None, f"request failed: {e!r}"[-300:], 0.0
    if not isinstance(data, dict):
        return None, f"no answer: {json.dumps(data)[-300:]}", 0.0
    try:
        cost = float((data.get("usage") or {}).get("cost") or 0)
    except (TypeError, ValueError):
        cost = 0.0
    try:
        result = data["choices"][0]["message"]["content"] or ""
    except (KeyError, IndexError, TypeError):
        return None, f"no answer: {json.dumps(data)[-300:]}", cost
    answer = parse_answer(result, answer_key)
    return answer, "" if answer else f"no JSON answer: {result[-300:]}", cost


def verdict(case: dict, style: str) -> str:
    if style == case["expect"][0]:
        return "best"
    if style in case["expect"] or style in case["ok"]:
        return "ok"
    return "wrong"


def verdict(case: dict, style: str) -> str:
    if style == case["expect"][0]:
        return "best"
    if style in case["expect"] or style in case["ok"]:
        return "ok"
    return "wrong"


def render_report(rows: list[dict], model: str, started: str, cost: float = 0.0) -> str:
    n = len(rows)
    failed = sum(r["insert_verdict"] == "error" for r in rows)
    scored = [r for r in rows if r["insert_verdict"] in ("right", "wrong")]
    right = sum(r["insert_verdict"] == "right" for r in scored)
    lines = [
        "# Insert routing eval",
        "",
        f"- Run: {started}, model `{model}`, {n} topics",
        f"- Insert styles: {', '.join(tvs.INSERT_STYLES)}",
        f"- Inserts as expected: {right}/{len(scored)} ({right * 100 // max(len(scored), 1)}%)",
        f"- Errors: {failed}",
        *([f"- Cost: ${cost:.4f}"] if cost else []),
        "",
        "| Topic | Style | Inserts expected | Inserts | Verdict | Reason |",
        "|---|---|---|---|---|---|",
    ]
    for r in rows:
        c = r["case"]
        reason = (r.get("insert_reason") or "").replace("|", "/").replace("\n", " ")
        expect = c.get("inserts_expect", "any")
        expect = "any" if expect == "any" else (", ".join(expect) or "none")
        chosen = r.get("inserts")
        chosen = "-" if chosen is None else (", ".join(chosen) or "none")
        lines.append(f"| {c['title']} | {c['style']} | {expect} | {chosen} | {r['insert_verdict']} | {reason} |")
    wrong = [r for r in rows if r["insert_verdict"] == "wrong"]
    if wrong:
        lines += ["", "## Wrong inserts", ""]
        for r in wrong:
            lines += [f"### {r['case']['title']}", "",
                      f"- Style {r['case']['style']}; expected inserts "
                      f"{r['case'].get('inserts_expect')}, chose {r.get('inserts')}",
                      f"- Beats: {r.get('beats', '')}",
                      f"- Reason: {r.get('insert_reason', '')}", ""]
    return "\n".join(lines) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--model", default="sonnet", help="model alias or id for the claude CLI (default: sonnet)")
    ap.add_argument("--openrouter", default="", metavar="MODEL",
                    help="route with this OpenRouter model id instead of the claude CLI "
                         "(key in OPENROUTER_API_KEY)")
    ap.add_argument("--only", default="", help="only topics whose title contains this text")
    ap.add_argument("--jobs", type=int, default=3, help="topics routed at once (default: 3)")
    ap.add_argument("--timeout", type=int, default=300, help="seconds per topic (default: 300)")
    ap.add_argument("--out", default="", help=f"report path (default: {DEFAULT_OUT_DIR}/<time>-<model>.md)")
    args = ap.parse_args(argv)

    key = ""
    if args.openrouter:
        key = os.environ.get("OPENROUTER_API_KEY", "").strip()
        if not key:
            print("OPENROUTER_API_KEY is not set.", file=sys.stderr)
            return 2
    elif not shutil.which("claude"):
        print("claude is not on PATH: install Claude Code and log in first.", file=sys.stderr)
        return 2
    model = f"openrouter:{args.openrouter}" if args.openrouter else args.model
    cases = [c for c in json.loads(CASES.read_text())["cases"] if args.only in c["title"] and runnable(c)]
    if not cases:
        print(f"No runnable topic title contains {args.only!r}.", file=sys.stderr)
        return 2
    insert_system = INSERT_INSTRUCTION + INSERT_SKILL.read_text()
    started = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")

    def run(case):
        # the insert styles this style hosts, every one available
        prompt = build_insert_prompt(case, tvs.insert_candidates(True, "working", case["style"]))
        cost = 0.0
        try:
            if args.openrouter:
                answer, err, cost = ask_openrouter(prompt, insert_system, args.openrouter, args.timeout,
                                                   key, answer_key="inserts")
            else:
                answer, err = ask(prompt, insert_system, args.model, args.timeout, key="inserts")
        except subprocess.TimeoutExpired:
            answer, err = None, f"timed out after {args.timeout} s"
        if not answer or not isinstance(answer.get("inserts"), list):
            row = {"case": case, "inserts": None, "insert_reason": err or "no inserts list",
                   "insert_verdict": "error", "cost": cost}
        else:
            chosen = [str(i).strip() for i in answer["inserts"]]
            row = {"case": case, "inserts": chosen, "insert_reason": str(answer.get("reason", "")),
                   "beats": str(answer.get("beats", "")), "insert_verdict": insert_verdict(case, chosen),
                   "cost": cost}
        print(f"  {row['insert_verdict']:5}  {case['title']}  ({case['style']}) -> {row['inserts']}", flush=True)
        return row

    print(f"Routing inserts for {len(cases)} topics with {model}...", flush=True)
    with ThreadPoolExecutor(max_workers=max(1, args.jobs)) as pool:
        rows = list(pool.map(run, cases))

    report = render_report(rows, model, started, sum(r.get("cost", 0.0) for r in rows))
    slug = re.sub(r"[^A-Za-z0-9._-]+", "-", model)
    out = pathlib.Path(args.out) if args.out else (
        DEFAULT_OUT_DIR / f"{datetime.datetime.now():%Y%m%d-%H%M}-{slug}.md")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(report)
    print("\n" + "\n".join(line for line in report.splitlines()[2:7] if line.startswith("- ")))
    print(f"\nReport: {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
