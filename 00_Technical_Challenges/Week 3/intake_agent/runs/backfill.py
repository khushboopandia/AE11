"""Backfill: turn legacy simulator text logs (runs 24 to 33) into run folders.

    uv run python -m intake_agent.runs.backfill simulations/*.log

Only logs listed in LEGACY_RUNS are backfilled (the run number, child and input come from the first-pass run log,
docs/first_pass_run_log.md); any other log is skipped with a message. Each log is parsed into the same plain snapshots
the live simulator builds (events.snapshot_from_values), and the same diff produces the events, so legacy and new runs
are comparable. The manifest is marked legacy, with only the fields that can be recovered.

How the log is read. Each turn is a block:
    ====...
    [turn N]
    caregiver: <text>
    (blank line)
    agent: <text, may span several lines>
    (blank line)
    --- state after turn N ---
    status: ...   gate: ...   current section: <wrapper id, not used>
    summary: ...
    context items:   "  - (type, source, turn N) phrase  [id X]"
    observations:    "  - item X: domains [...], chunks [...]"
    sections:        "  -> [status] #order kind (primary)  id X"   (-> marks the current section)
                     "       goal: / concerns under it: / known: / still needed: / asked (n/max): ..."
    flag: kind/level: reason
A field's value continues on the next lines until a line with a known prefix starts. The asked list is joined with
" | " and agent messages may contain line breaks, so questions are not split from it: a question logged at turn N is
always the agent's message from turn N-1, so each section's questions are rebuilt from the count n.
"""
import argparse
import ast
import re
import shutil
import sys
from pathlib import Path

from ..corpus import EMBEDDING_MODEL
from ..llm import CHAT_MODEL
from . import ROOT
from . import events as ev
from . import manifest as mf
from .transcript import write_transcript

# thread id -> (first-pass run number, child, input number). Run 31 (sim-6fe4cd23) is invalid: Amara's opening was
# run with Samir's record and persona. It is not listed, so it is never backfilled.
LEGACY_RUNS = {
    "sim-d3142905": (24, "corin", 1),
    "sim-b2e30a97": (25, "corin", 1),
    "sim-d24e1b9e": (26, "haeun", 2),
    "sim-57794704": (27, "antoni", 3),
    "sim-a2d21282": (28, "freya", 4),
    "sim-0ad43e8e": (29, "saba", 5),
    "sim-e54bd6f1": (30, "samir", 6),
    "sim-7bb8885c": (32, "amara", 7),
    "sim-ecc3488d": (33, "soraya", 8),
}
LEGACY_DATE = "2026-12-13"
LEGACY_MAX_TURNS = 50  # the command in the first-pass run log

TURN_SPLIT = re.compile(r"\n={78}\n\[turn (\d+)\]\n")
STATUS_LINE = re.compile(r"^status: (.*?)   gate: (.*?)   current section: (.*)$")
ITEM_LINE = re.compile(r"^  - \((\w+), (\w+), turn (\d+)\) (.*)  \[id (\w+)\]$", re.S)
OBS_LINE = re.compile(r"^  - item (\w+): domains (\[.*?\]), chunks (\[.*?\])$")
SECTION_LINE = re.compile(r"^  (->|  ) \[(.+?)\] #(-?\d+) (\w+)( \(primary\))?  id (\w+)$")
FIELD_LINE = re.compile(r"^       (goal|concerns under it|known|still needed|asked \((\d+)/(\d+)\)): ?(.*)$")
FLAG_LINE = re.compile(r"^flag: (\w+)/(\w+): (.*)$", re.S)
FIELD_KEYS = {"goal": "goal", "concerns under it": "concerns", "known": "already_known", "still needed": "still_needed"}


def split_turns(text: str) -> list[tuple[int, str, str, str]]:
    """[(turn, caregiver, agent, state text)] in order."""
    parts = TURN_SPLIT.split(text)
    out = []
    for i in range(1, len(parts), 2):
        turn, body = int(parts[i]), parts[i + 1]
        head, state = body.split(f"\n\n--- state after turn {turn} ---\n", 1)
        caregiver, agent = head.split("\n\nagent: ", 1)
        out.append((turn, caregiver.removeprefix("caregiver: "), agent, state))
    return out


def _blocks(lines: list[str], starts) -> list[str]:
    """Group lines into entries: a line matching `starts` begins an entry, other lines continue the previous one."""
    entries: list[str] = []
    for line in lines:
        if starts(line) or not entries:
            entries.append(line)
        else:
            entries[-1] += "\n" + line
    return entries


def parse_state(state: str) -> dict:
    """One state block -> the raw parts of a snapshot (questions are filled in later)."""
    lines = [l for l in state.rstrip("\n").split("\n") if not l.startswith("[warning]")]
    status, gate, _ = STATUS_LINE.match(lines[0]).groups()
    i_items, i_obs, i_secs = lines.index("context items:"), lines.index("observations:"), lines.index("sections:")
    i_flags = next((k for k in range(i_secs, len(lines)) if FLAG_LINE.match(lines[k])), len(lines))

    items = []
    for entry in _blocks(lines[i_items + 1:i_obs], lambda l: l.startswith("  - (")):
        t, src, turn, phrase, cid = ITEM_LINE.match(entry).groups()
        items.append({"id": cid, "item_type": t, "text": phrase, "source": src})

    observations = []
    for line in lines[i_obs + 1:i_secs]:
        cid, domains, chunks = OBS_LINE.match(line).groups()
        observations.append({"context_item_id": cid, "domains": ast.literal_eval(domains), "chunk_ids": ast.literal_eval(chunks)})

    sections, current = [], None
    for line in lines[i_secs + 1:i_flags]:
        m = SECTION_LINE.match(line)
        if m:
            arrow, sstatus, order, kind, primary, sid = m.groups()
            sections.append({"section_id": sid, "kind": kind, "is_primary": bool(primary), "order": int(order),
                             "status": sstatus, "goal": "", "concerns": "", "already_known": "", "still_needed": "",
                             "n_questions": 0, "_field": None})
            current = sid if arrow == "->" else current
            continue
        f = FIELD_LINE.match(line)
        s = sections[-1]
        if f:
            name, n, _, value = f.groups()
            if n is not None:
                s["n_questions"], s["_field"] = int(n), None  # the asked list itself is not used (see module doc)
            else:
                key = FIELD_KEYS[name]
                s[key], s["_field"] = ("" if value == "(none)" else value), key
        elif s["_field"]:
            s[s["_field"]] += "\n" + line

    flags = []
    for entry in _blocks(lines[i_flags:], lambda l: bool(FLAG_LINE.match(l))):
        kind, level, reason = FLAG_LINE.match(entry).groups()
        flags.append({"kind": kind, "level": level, "reason": reason})
    return {"status": status, "gate_outcome": gate, "current": current, "items": items,
            "observations": observations, "sections": sections, "flags": flags}


def build_snapshots(turns: list[tuple[int, str, str, str]]) -> list[dict]:
    """Snapshots in the same shape as events.snapshot_from_values, one per turn."""
    agent_text = {t: a for t, _, a, _ in turns}
    questions: dict[str, list[dict]] = {}
    snapshots = []
    for turn, _, _, state in turns:
        p = parse_state(state)
        phrase = {c["text"] for c in p["items"]}
        sections = []
        for s in p["sections"]:
            qs = questions.setdefault(s["section_id"], [])
            while len(qs) < s["n_questions"]:  # one new question per turn: the agent's message of the turn before
                qs.append({"text": agent_text[turn - 1], "turn": turn - 1})
            concern_phrases = split_known(s["concerns"], phrase)
            sections.append({"section_id": s["section_id"], "kind": s["kind"], "is_primary": s["is_primary"],
                             "order": s["order"], "goal": s["goal"], "concern_phrases": concern_phrases,
                             "status": s["status"], "already_known": s["already_known"],
                             "still_needed": s["still_needed"], "questions": list(qs)})
        snapshots.append({"status": p["status"], "gate_outcome": p["gate_outcome"], "current_intake_id": p["current"],
                          "context_items": p["items"], "observations": p["observations"], "sections": sections,
                          "flags": p["flags"]})
    return snapshots


def split_known(joined: str, phrases: set[str]) -> list[str]:
    """Split 'a | b' into the recorded phrases it was joined from (a phrase may itself contain ' | ')."""
    if not joined:
        return []
    parts, out, buf = joined.split(" | "), [], ""
    for part in parts:
        buf = f"{buf} | {part}" if buf else part
        if buf in phrases:
            out.append(buf)
            buf = ""
    return out + ([buf] if buf else [])


def relative_persona_line(text: str) -> str:
    """The log's second line holds the absolute persona path; keep the log as it is except that path, made relative."""
    return re.sub(r"^Persona: .*?(data/personas/[^/\n]+)$", r"Persona: \1", text, count=1, flags=re.M)


def events_from_log(text: str) -> tuple[list[dict], str]:
    """All events for a legacy log, and the final intake status."""
    turns = split_turns(text)
    snapshots = build_snapshots(turns)
    prev, out = ev.EMPTY_SNAPSHOT, []
    for (turn, caregiver, agent, _), snap in zip(turns, snapshots):
        out += ev.diff_events(prev, snap, turn, caregiver, agent)
        prev = snap
    final = snapshots[-1]["status"] if snapshots else None
    return out + [ev.end_event(turns[-1][0] if turns else 0, final)], final


def backfill(log_path: Path) -> str | None:
    thread_id = log_path.stem
    if thread_id not in LEGACY_RUNS:
        print(f"skip {log_path.name}: not a listed legacy run")
        return None
    run_no, child, input_no = LEGACY_RUNS[thread_id]
    run_id = f"{LEGACY_DATE.replace('-', '')}-{child}-in{input_no}-{1 + sum(1 for t, r in LEGACY_RUNS.items() if r[1:] == (child, input_no) and r[0] < run_no)}"
    text = log_path.read_text(encoding="utf-8")
    events, final = events_from_log(text)
    turns = sum(e["type"] == "turn" for e in events)
    markers = len(re.findall(r"^\[turn \d+\]$", text, re.M))
    if turns != markers:
        raise ValueError(f"{log_path.name}: {turns} turns parsed but {markers} [turn N] markers in the log")

    d = mf.run_dir(run_id)
    if d.exists():
        shutil.rmtree(d)  # a rerun of the backfill replaces its own output
    persona = ROOT / "data" / "personas" / f"{child}.md"
    record = ROOT / "data" / "records" / f"{child}.json"
    m = mf.start_manifest(
        run_id=run_id, child=child, input_number=input_no, thread_id=thread_id, max_turns=LEGACY_MAX_TURNS,
        agent_model=CHAT_MODEL, caregiver_model=CHAT_MODEL, embedding_model=EMBEDDING_MODEL,
        persona_path=persona, record_path=record, split="unassigned", legacy=True,
        notes=(f"Legacy run {run_no} from the first-pass run log, backfilled from simulations/{log_path.name}. "
               f"Code: V1 before the v1-baseline tag existed (not verifiable). Models: the values in the code at "
               f"backfill time. Persona and record hashes are of the files at backfill time, not at run time."))
    m.update({"date": LEGACY_DATE, "code_version": "V1 (pre-tag, per first-pass run log)", "agent_matches_baseline": None,
              "end_status": final if final in ("Completed", "Stopped") else "MaxTurns", "turns": turns})
    mf.write_manifest(run_id, m)
    ev.append_events(d / "events.jsonl", events)
    (d / "raw.log").write_text(relative_persona_line(text), encoding="utf-8")
    write_transcript(run_id)
    print(f"{log_path.name} -> runs/{run_id}  ({turns} turns, {final})")
    return run_id


def main() -> int:
    parser = argparse.ArgumentParser(description="Backfill legacy simulator logs into runs/<run_id>/.")
    parser.add_argument("logs", nargs="+", type=Path)
    for path in parser.parse_args().logs:
        backfill(path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
