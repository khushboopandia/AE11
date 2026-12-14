"""events.jsonl: what happened in a run, one JSON line per event.

Events are found by comparing the agent's state after a turn with its state after the previous turn. The state is
first turned into a plain "snapshot" (dicts and lists only). The legacy-log backfill builds the same snapshots from
the old text logs, so live runs and old runs produce events in exactly the same way.

Event types, in the order they are written for a turn:
  turn             {type, turn, caregiver, agent, section_id}     section_id: the section the agent's reply is about (None = closing)
  context_items    {type, turn, items: [{id, item_type, text}]}    new items only
  observations     {type, turn, items: [{context_item_id, domains, chunk_ids}]}   new only (Grounding)
  gate             {type, turn, outcome, new_flags: [{kind, level, reason}]}
  section_created  {type, turn, section_id, kind, is_primary, order, goal, concern_phrases}
  question         {type, turn, section_id, text}                  turn = the turn the question was asked
  section_update   {type, turn, section_id, status, questions_asked, already_known, still_needed}   only when changed
  end              {type, turn, status}
"""
import json
from pathlib import Path
from typing import Optional

EMPTY_SNAPSHOT = {"status": None, "gate_outcome": None, "current_intake_id": None,
                  "context_items": [], "observations": [], "sections": [], "flags": []}


def snapshot_from_values(v: dict) -> dict:
    """The parts of the agent's state the events need, as plain data."""
    phrase = {c.id: c.caregiver_phrase for c in v.get("context_items", [])}
    # current_intake_id is the id of the Intake wrapper; events use the section's own id (the one the logs print).
    section_of = {i.id: i.intake_section.id for i in v.get("intakes", [])}
    return {
        "status": v.get("status"),
        "gate_outcome": v.get("gate_outcome"),
        "current_intake_id": section_of.get(v.get("current_intake_id")),
        "context_items": [{"id": c.id, "item_type": c.type, "text": c.caregiver_phrase, "source": c.source}
                          for c in v.get("context_items", [])],
        "observations": [{"context_item_id": o.context_item_id, "domains": list(o.possible_domains),
                          "chunk_ids": [e.chunk_id for e in o.evidence]} for o in v.get("observations", [])],
        "sections": [{
            "section_id": i.intake_section.id,
            "kind": i.intake_section.kind,
            "is_primary": i.intake_section.is_primary,
            "order": i.intake_section.order,
            "goal": i.intake_section.what_to_learn,
            "concern_phrases": [phrase.get(c, c) for c in i.intake_section.context_item_ids],
            "status": i.intake_section.intake_status,
            "already_known": i.intake_section.already_known,
            "still_needed": i.intake_section.still_needed,
            "questions": [{"text": q.question, "turn": q.turn} for q in i.q_n_as],
        } for i in v.get("intakes", [])],
        "flags": [{"kind": f.kind, "level": f.level, "reason": f.reason} for f in v.get("clinician_flags", [])],
    }


def diff_events(prev: dict, cur: dict, turn: int, caregiver: str, agent: str) -> list[dict]:
    """Events for one turn: what is new or changed in `cur` compared with `prev`."""
    events: list[dict] = [{"type": "turn", "turn": turn, "caregiver": caregiver, "agent": agent,
                           "section_id": cur["current_intake_id"]}]

    seen = {c["id"] for c in prev["context_items"]}
    new_items = [{k: c[k] for k in ("id", "item_type", "text")} for c in cur["context_items"] if c["id"] not in seen]
    if new_items:
        events.append({"type": "context_items", "turn": turn, "items": new_items})

    seen = {o["context_item_id"] for o in prev["observations"]}
    new_obs = [o for o in cur["observations"] if o["context_item_id"] not in seen]
    if new_obs:
        events.append({"type": "observations", "turn": turn, "items": new_obs})

    # clinician_flags only ever grows (append reducer), so the new flags are the ones past the old length.
    events.append({"type": "gate", "turn": turn, "outcome": cur["gate_outcome"], "new_flags": cur["flags"][len(prev["flags"]):]})

    before = {s["section_id"]: s for s in prev["sections"]}
    for s in cur["sections"]:
        old = before.get(s["section_id"])
        if old is None:
            events.append({"type": "section_created", "turn": turn,
                           **{k: s[k] for k in ("section_id", "kind", "is_primary", "order", "goal", "concern_phrases")}})
        for q in s["questions"][len(old["questions"]) if old else 0:]:
            events.append({"type": "question", "turn": q["turn"], "section_id": s["section_id"], "text": q["text"]})
        fields = ("status", "already_known", "still_needed")
        if old is None or any(s[f] != old[f] for f in fields) or len(s["questions"]) != len(old["questions"]):
            events.append({"type": "section_update", "turn": turn, "section_id": s["section_id"], "status": s["status"],
                           "questions_asked": len(s["questions"]), "already_known": s["already_known"],
                           "still_needed": s["still_needed"]})
    return events


def append_events(path: Path, events: list[dict]) -> None:
    """Append now, so a crash keeps what happened so far."""
    with Path(path).open("a", encoding="utf-8") as f:
        for e in events:
            f.write(json.dumps(e, ensure_ascii=False) + "\n")


def end_event(turn: int, status: Optional[str]) -> dict:
    return {"type": "end", "turn": turn, "status": status}


def read_events(path: Path) -> list[dict]:
    return [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines() if line.strip()]
