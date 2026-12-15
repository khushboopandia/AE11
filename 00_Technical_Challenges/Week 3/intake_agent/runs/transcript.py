"""transcript.md: a readable view of one run, generated from events.jsonl.

    uv run python -m intake_agent.runs.transcript <run_id> [<run_id> ...]
    uv run python -m intake_agent.runs.transcript --all

One block per turn, with the turn number as the anchor for citing evidence: the caregiver's message, one line per
event the agent's processing of it produced (concern sections created, sections closed, Gate flags), then the agent's
reply tagged with the section it was written for.
No state dumps, no chunk ids, and never any failure labels or codebook content: this file is read blind.

transcript_plain.md is written next to it: the conversation only (no events, no section tags), as the caregiver
saw it. Same turn numbers, so evidence cited from either file points to the same turn.
"""
import argparse
import json
import sys

from . import RUNS_DIR
from .events import read_events

GOAL_CHARS = 120


def section_labels(events: list[dict]) -> dict[str, str]:
    """Readable name per section id. Background: the goal's name ("Development"). Concern: numbered in order made."""
    labels, n = {}, 0
    for e in events:
        if e["type"] != "section_created":
            continue
        if e["kind"] == "background":
            labels[e["section_id"]] = e["goal"].split(":", 1)[0].strip()
        else:
            n += 1
            labels[e["section_id"]] = f"Concern {n}" + (" (primary)" if e["is_primary"] else "")
    return labels


def _short(text: str, n: int = GOAL_CHARS) -> str:
    text = " ".join(text.split())
    return text if len(text) <= n else text[: n - 1].rstrip() + "…"


def event_notes(turn_events: list[dict], labels: dict[str, str], closed: set[str]) -> list[str]:
    """One-line notes for a turn. `closed` collects sections already reported closed, so each closes once."""
    notes = []
    for e in turn_events:
        if e["type"] == "section_created" and e["kind"] == "concern":
            phrases = "; ".join(f'"{_short(p, 80)}"' for p in e["concern_phrases"])
            notes.append(f'section created: {labels[e["section_id"]]} "{_short(e["goal"])}"' + (f" from {phrases}" if phrases else ""))
        elif e["type"] == "section_update" and e["status"] == "Completed" and e["section_id"] not in closed:
            closed.add(e["section_id"])
            n = e["questions_asked"]
            notes.append(f'section closed: {labels.get(e["section_id"], e["section_id"])}, {n} question{"s" if n != 1 else ""}')
        elif e["type"] == "gate" and e["outcome"] != "clear":
            kinds = ", ".join(f'{f["kind"]}/{f["level"]}' for f in e["new_flags"])
            notes.append(f"gate: {e['outcome']}" + (f" ({kinds})" if kinds else ""))
    return notes


def render(manifest: dict, events: list[dict]) -> str:
    labels = section_labels(events)
    by_turn: dict[int, list[dict]] = {}
    for e in events:
        if e["type"] not in ("turn", "question", "end"):  # question events carry the turn asked, not the turn logged
            by_turn.setdefault(e["turn"], []).append(e)
    background = [labels[e["section_id"]] for e in events if e["type"] == "section_created" and e["kind"] == "background"]

    out = [f"# Transcript {manifest['run_id']}", "",
           f"- child: {manifest['child']}  |  input: {manifest.get('input_number')}  |  split: {manifest.get('split')}",
           f"- code: {manifest.get('code_version')}  |  agent model: {manifest.get('agent_model')}"
           + ("  |  legacy run (backfilled from a text log)" if manifest.get("legacy") else ""),
           f"- standard sections: {', '.join(background) if background else '(none)'}", ""]
    closed: set[str] = set()
    for e in events:
        if e["type"] == "turn":
            # Events sit between the caregiver's message and the agent's reply: the agent processed the message
            # (new items, sections, Gate) and then wrote its reply.
            tag = labels.get(e["section_id"], "closing") if e["section_id"] else "closing"
            out += [f"### Turn {e['turn']}", "", f"**Caregiver:** {e['caregiver']}", ""]
            notes = event_notes(by_turn.get(e["turn"], []), labels, closed)
            if notes:
                out += [f"[event] {n}  " for n in notes] + [""]
            out += [f"**Agent** [{tag}]: {e['agent']}", ""]
        elif e["type"] == "end":
            out += ["---", "", f"End: {e['status']} after {e['turn']} turns.", ""]
    return "\n".join(out)


def render_plain(manifest: dict, events: list[dict]) -> str:
    """The conversation only: caregiver and agent per turn, no events and no section tags."""
    out = [f"# Conversation {manifest['run_id']}", "", f"- child: {manifest['child']}", ""]
    for e in events:
        if e["type"] == "turn":
            out += [f"### Turn {e['turn']}", "", f"**Caregiver:** {e['caregiver']}", "", f"**Agent:** {e['agent']}", ""]
        elif e["type"] == "end":
            out += ["---", "", f"End: {e['status']} after {e['turn']} turns.", ""]
    return "\n".join(out)


def write_transcript(run_id: str) -> None:
    d = RUNS_DIR / run_id
    manifest = json.loads((d / "manifest.json").read_text())
    events = read_events(d / "events.jsonl")
    (d / "transcript.md").write_text(render(manifest, events), encoding="utf-8")
    (d / "transcript_plain.md").write_text(render_plain(manifest, events), encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate runs/<run_id>/transcript.md and transcript_plain.md from events.jsonl.")
    parser.add_argument("run_ids", nargs="*")
    parser.add_argument("--all", action="store_true", help="every run folder in runs/")
    args = parser.parse_args()
    run_ids = sorted(p.name for p in RUNS_DIR.glob("*") if (p / "events.jsonl").exists()) if args.all else args.run_ids
    if not run_ids:
        parser.error("give one or more run ids, or --all")
    for run_id in run_ids:
        write_transcript(run_id)
        print(f"wrote {RUNS_DIR.name}/{run_id}/transcript.md and transcript_plain.md")
    return 0


if __name__ == "__main__":
    sys.exit(main())
