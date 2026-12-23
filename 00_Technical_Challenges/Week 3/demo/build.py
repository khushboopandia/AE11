"""Build chat-style demo pages from saved intake runs.

    uv run python demo/build.py 20261214-corin-in1-1          # one run -> demo/out/20261214-corin-in1-1.html
    uv run python demo/build.py 20261214-corin-in1-1 --open   # ... and open it in the browser
    uv run python demo/build.py --all                         # every non-legacy run, plus demo/out/index.html

Each page is one self-contained HTML file (no server, no network): open it in a browser, or send the file.
Add ?replay to the page URL to start empty (then Play, or → to step), or ?play to start playing at once.

Reads only runs/<run_id>/manifest.json and events.jsonl, and the child's first name, date of birth and grade
from data/records/<child>.json. Never changes the agent or the run files.
"""
import argparse
import json
import sys
import webbrowser
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RUNS_DIR = ROOT / "runs"
RECORDS_DIR = ROOT / "data" / "records"
HERE = Path(__file__).resolve().parent
OUT_DIR = HERE / "out"

STATUS = {  # end status -> (pill label, warning colour, closing line)
    "Completed": ("Intake completed", False, "The assistant finished the intake"),
    "Stopped": ("Paused for safety", True, "The assistant paused the intake for safety"),
    "MaxTurns": ("Turn limit reached", True, "The run hit its turn limit"),
    "Crashed": ("Run did not finish", True, "The run ended early"),
}


GRADES = {"pre_k": "Pre-K", "kindergarten": "Kindergarten", "not_in_school": "Not in school yet"}


def read_events(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def clean(text: str) -> str:
    # Some opening messages hold a literal backslash-n (typed into the input file); show it as a line break.
    return text.replace("\\n", "\n").strip()


def child_info(child: str, run_date: str) -> tuple[str, str]:
    """(first name, 'age 9 · Grade 3') from the pre-intake record, or the run's child id if there is none."""
    path = RECORDS_DIR / f"{child}.json"
    if not path.exists():
        return child.capitalize(), ""
    c = json.loads(path.read_text(encoding="utf-8")).get("child", {})
    name = c.get("first_name") or child.capitalize()
    parts = []
    try:
        born, on = date.fromisoformat(c["date_of_birth"]), date.fromisoformat(run_date)
        months = (on.year - born.year) * 12 + on.month - born.month - (on.day < born.day)
        parts.append(f"{months} months old" if months < 24 else f"age {months // 12}")
    except (KeyError, ValueError, TypeError):
        pass
    grade = c.get("grade_year") or ""
    if grade:
        parts.append(GRADES.get(grade) or grade.replace("_", " ").capitalize())
    return name, " · ".join(parts)


def run_data(run_id: str, with_index: bool) -> dict:
    d = RUNS_DIR / run_id
    if not (d / "events.jsonl").exists():
        sys.exit(f"no run found at runs/{run_id} (expected manifest.json and events.jsonl)")
    manifest = json.loads((d / "manifest.json").read_text(encoding="utf-8"))
    events = read_events(d / "events.jsonl")
    stop_turns = {e["turn"] for e in events if e["type"] == "gate" and e.get("outcome") == "stop"}
    messages = [{"turn": e["turn"], "caregiver": clean(e["caregiver"]), "agent": clean(e["agent"]),
                 "safety": e["turn"] in stop_turns}
                for e in events if e["type"] == "turn"]
    status = manifest.get("end_status") or "Crashed"
    label, warn, closing = STATUS.get(status, (status, True, f"Ended: {status}"))
    n = len(messages)
    name, detail = child_info(manifest["child"], manifest.get("date", ""))
    return {
        "run_id": run_id, "date": manifest.get("date", ""),
        "child_name": name, "child_initial": name[:1].upper(), "child_detail": detail,
        "turns": n, "status_label": label, "status_warn": warn,
        "end_text": f"{closing} after {n} turn{'s' if n != 1 else ''}.",
        "agent_model": manifest.get("agent_model", ""), "code_version": manifest.get("code_version", ""),
        "split": manifest.get("split", ""), "messages": messages,
        "index_link": "index.html" if with_index else "",
    }


def embed(data: dict) -> str:
    # Safe inside <script type="application/json">: no "</script>" or "<!--" can close or confuse the tag.
    return json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")


def write_page(data: dict) -> Path:
    template = (HERE / "template.html").read_text(encoding="utf-8")
    title = f"Intake conversation · {data['child_name']} ({data['run_id']})"
    html = template.replace("__TITLE__", title.replace("&", "&amp;").replace("<", "&lt;")).replace("__DATA__", embed(data))
    OUT_DIR.mkdir(exist_ok=True)
    out = OUT_DIR / f"{data['run_id']}.html"
    out.write_text(html, encoding="utf-8")
    return out


def write_index(pages: list[dict]) -> Path:
    template = (HERE / "index_template.html").read_text(encoding="utf-8")
    rows = [{k: p[k] for k in ("run_id", "date", "child_name", "child_initial", "child_detail", "turns",
                               "status_label", "status_warn", "split")} for p in pages]
    out = OUT_DIR / "index.html"
    out.write_text(template.replace("__DATA__", embed({"runs": rows})), encoding="utf-8")
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description="Build chat-style demo pages from saved intake runs.")
    parser.add_argument("run_ids", nargs="*", help="run ids, the folder names under runs/")
    parser.add_argument("--all", action="store_true", help="every non-legacy run, plus an index page")
    parser.add_argument("--open", action="store_true", help="open the (first) page in the browser")
    args = parser.parse_args()
    if args.all:
        run_ids = sorted(p.name for p in RUNS_DIR.iterdir()
                         if (p / "events.jsonl").exists()
                         and not json.loads((p / "manifest.json").read_text()).get("legacy", False))
    else:
        run_ids = args.run_ids
    if not run_ids:
        parser.error("give one or more run ids, or --all")
    pages = [run_data(r, with_index=args.all) for r in run_ids]
    outs = [write_page(p) for p in pages]
    for o in outs:
        print(f"wrote {o.relative_to(ROOT)}")
    first = outs[0]
    if args.all:
        first = write_index(pages)
        print(f"wrote {first.relative_to(ROOT)}")
    if args.open:
        webbrowser.open(first.as_uri())
    return 0


if __name__ == "__main__":
    sys.exit(main())
