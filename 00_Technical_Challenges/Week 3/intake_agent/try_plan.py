"""Run the pipeline up to the Planner on one statement and print the plan. Real model and real corpus search.

    uv run python -m intake_agent.try_plan example_child "He can't sit still in class and has no friends."
    uv run python -m intake_agent.try_plan example_child --file statement.txt

Needs OPENAI_API_KEY, data/records/<child_id>.json and data/symptom_category_corpus_v0_1.txt.
Runs: entry (load record) -> extractor -> grounding -> planner. Skips the guardrails, gate and interviewer.
"""
import argparse
from pathlib import Path

from dotenv import load_dotenv
from langchain_core.messages import HumanMessage

from .entry import entry_node
from .extractor import extractor_node
from .grounding import grounding_node
from .planner import planner_node
from .state import AgentState, merge_by_id
from .summary import summary_node


def apply(state: AgentState, update: dict) -> AgentState:
    """Apply a node's partial update the way the graph's reducers would."""
    data = state.model_dump()
    for key, value in update.items():
        if key in ("context_items", "observations", "intakes"):
            data[key] = merge_by_id(getattr(state, key), value)
            data[key] = [x.model_dump() if hasattr(x, "model_dump") else x for x in data[key]]
        elif key == "clinician_flags":
            data[key] = data[key] + [v.model_dump() for v in value]
        elif key == "record":
            data[key] = value.model_dump()
        else:
            data[key] = value
    return AgentState.model_validate(data)


def main():
    load_dotenv(Path(__file__).resolve().parent.parent / ".env")
    ap = argparse.ArgumentParser()
    ap.add_argument("child_id")
    ap.add_argument("text", nargs="?")
    ap.add_argument("--file")
    args = ap.parse_args()
    text = Path(args.file).read_text() if args.file else args.text
    state = AgentState(messages=[HumanMessage(content=text)], child_id=args.child_id)
    for node in (entry_node, extractor_node, summary_node, grounding_node, planner_node):
        state = apply(state, node(state))

    print(f"child age: {state.record.child_age_years()} years   status: {state.status}\n")
    print("SUMMARY\n  " + state.caregiver_input_summary + "\n")
    print("CAREGIVER ITEMS")
    for c in state.context_items:
        if c.source == "caregiver":
            print(f"  {c.type:9} {c.caregiver_phrase!r}")
    print("\nOBSERVATIONS")
    by_id = {c.id: c for c in state.context_items}
    for o in state.observations:
        print(f"  {by_id[o.context_item_id].caregiver_phrase!r}: domains={o.possible_domains} chunks={[e.chunk_id for e in o.evidence]}")
    print("\nPLAN")
    for i in state.intakes:
        s = i.intake_section
        print(f"  [{s.intake_status}] #{s.order} {s.kind}{' (primary)' if s.is_primary else ''}: {s.what_to_learn}")
        if s.already_known:
            print("      known: " + s.already_known.replace("\n", "\n             "))
        if s.still_needed:
            print(f"      still needed: {s.still_needed}")
    print(f"\nNEXT: section={state.current_intake_id}")


if __name__ == "__main__":
    main()