"""Run several simulated intakes one after another (the local Qdrant store allows only one process at a time).

    uv run python -m intake_agent.runs.batch --split dev --notes "blind reading set"            # all 8 cases, once each
    uv run python -m intake_agent.runs.batch --cases corin soraya --repeat 2 --split dev

Each case pairs a caregiver input with its own child's record and persona, so an opening is never run with
another child's files (the mistake behind first-pass run 31). A run that crashes is reported and the batch goes on.
"""
import argparse
import os
import sys

from ..graph import build_agent_graph
from ..simulate import load_input, simulate

# child -> caregiver input number (data/caregiver_inputs/inputs.json)
CASES = {"corin": 1, "haeun": 2, "antoni": 3, "freya": 4, "saba": 5, "samir": 6, "amara": 7, "soraya": 8}


def main() -> int:
    parser = argparse.ArgumentParser(description="Simulate several cases in a row.")
    parser.add_argument("--cases", nargs="+", choices=list(CASES), default=list(CASES), help="default: all eight")
    parser.add_argument("--repeat", type=int, default=1, help="runs per case")
    parser.add_argument("--max-turns", type=int, default=50)
    parser.add_argument("--split", choices=["dev", "heldout", "unassigned"], required=True)
    parser.add_argument("--notes", default="")
    args = parser.parse_args()

    if not os.environ.get("OPENAI_API_KEY"):
        print("No OPENAI_API_KEY found.", file=sys.stderr)
        return 2
    os.makedirs("state_db", exist_ok=True)
    graph = build_agent_graph()
    failed = []
    for child in args.cases:
        for k in range(args.repeat):
            print(f"\n{'#' * 78}\n# {child} (input {CASES[child]}), run {k + 1} of {args.repeat}\n{'#' * 78}")
            try:
                simulate(graph, child, load_input(CASES[child]), args.max_turns, debug=False,
                         input_number=CASES[child], split=args.split, notes=args.notes)
            except Exception as e:  # recorded as Crashed in the run's manifest; keep going with the next case
                print(f"!! {child} run {k + 1} crashed: {e!r}", file=sys.stderr)
                failed.append(child)
    print(f"\nBatch done. Crashed: {', '.join(failed) if failed else 'none'}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
