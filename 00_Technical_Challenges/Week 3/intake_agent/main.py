"""Run and test the intake graph from the terminal, with LangSmith tracing.

main.py lives inside your package (next to graph.py, nodes.py, state.py).
Run it from the folder that CONTAINS the package:

    python -m <your_package>.main --new --child corin            # new chat for the child whose record is data/records/corin.json
    python -m <your_package>.main --thread intake-ab12cd34       # resume a saved chat (the record is already in its saved state)
    python -m <your_package>.main --smoke --child corin          # two turns on one thread, checks persistence
Add --debug to print the summary and the plan after every turn.
"""
import argparse
import os
import sys
import uuid
from pathlib import Path

from dotenv import load_dotenv

# Load .env from the project root (the folder that contains this package) before the graph is built,
# so the OpenAI and LangSmith settings are in the environment.
load_dotenv(Path(__file__).resolve().parent.parent / ".env")

from langchain_core.messages import AIMessage, HumanMessage  # noqa: E402

from .graph import build_agent_graph  # noqa: E402


def tracing_status() -> str:
    """Say whether LangSmith tracing will happen. Never prints the key itself."""
    on = (os.getenv("LANGSMITH_TRACING", "") or os.getenv("LANGCHAIN_TRACING_V2", "")).lower() == "true"
    has_key = bool(os.getenv("LANGSMITH_API_KEY") or os.getenv("LANGCHAIN_API_KEY"))
    project = os.getenv("LANGSMITH_PROJECT") or os.getenv("LANGCHAIN_PROJECT") or "default"
    if on and has_key:
        return f"LangSmith tracing ON (project: {project})"
    if on and not has_key:
        return "LangSmith tracing requested but no API key found: set LANGSMITH_API_KEY in .env"
    return "LangSmith tracing OFF (set LANGSMITH_TRACING=true, LANGSMITH_API_KEY, LANGSMITH_PROJECT in .env)"


def make_config(thread_id: str, turn: int) -> dict:
    # thread_id selects the saved conversation. run_name, tags and metadata show up in LangSmith.
    return {
        "configurable": {"thread_id": thread_id},
        "run_name": "intake_turn",
        "tags": ["intake-agent"],
        "metadata": {"thread_id": thread_id, "turn": turn},
    }


def saved_messages(graph, thread_id: str) -> list:
    """Messages stored in the checkpoint for this thread (full internal state, not the trimmed output)."""
    snapshot = graph.get_state({"configurable": {"thread_id": thread_id}})
    values = snapshot.values or {}
    if isinstance(values, dict):
        return values.get("messages", [])
    return getattr(values, "messages", [])


def saved_values(graph, thread_id: str) -> dict:
    snapshot = graph.get_state({"configurable": {"thread_id": thread_id}})
    values = snapshot.values or {}
    return values if isinstance(values, dict) else values.model_dump()


def has_record(graph, thread_id: str) -> bool:
    """True if this thread already loaded a pre-intake record (so child_id is not needed again)."""
    return saved_values(graph, thread_id).get("record") is not None


def print_debug(graph, thread_id: str) -> None:
    """Internal state after a turn: summary, plan, current section, flags. Not part of what the caller normally sees."""
    v = saved_values(graph, thread_id)
    print("\n  --- debug ---")
    print(f"  status: {v.get('status')}   gate: {v.get('gate_outcome')}   current section: {v.get('current_intake_id')}")
    print(f"  summary: {v.get('caregiver_input_summary') or '(empty)'}")
    for i in v.get("intakes", []):
        s = i.intake_section
        mark = "->" if i.id == v.get("current_intake_id") else "  "
        print(f"  {mark} [{s.intake_status}] #{s.order} {s.kind}{' (primary)' if s.is_primary else ''}: {s.what_to_learn[:90]}  (asked {len(i.q_n_as)})")
        if s.already_known:
            print("        known: " + s.already_known.replace("\n", "\n               "))
        if s.still_needed:
            print(f"        still needed: {s.still_needed}")
    for f in v.get("clinician_flags", []):
        print(f"  flag: {f.kind}/{f.level}: {f.reason}")


def run_turn(graph, thread_id: str, text: str, child_id: str | None = None, debug: bool = False) -> None:
    turn = sum(isinstance(m, HumanMessage) for m in saved_messages(graph, thread_id)) + 1
    config = make_config(thread_id, turn)
    print(f"\n[turn {turn}] caregiver: {text}")
    # stream_mode="updates" prints each node as it finishes, so you can see the parallel start,
    # the gate, and which branch ran. A node that returns {} may not appear: check LangSmith for the full trace.
    # child_id is only used the first time (the entry node loads the record then). Sending it again is harmless.
    payload = {"messages": [HumanMessage(content=text)]}
    if child_id:
        payload["child_id"] = child_id
    for update in graph.stream(payload, config, stream_mode="updates"):
        for node in update:
            print(f"  ran: {node}")
    messages = saved_messages(graph, thread_id)
    replies = [m for m in messages if isinstance(m, AIMessage)]
    if replies:
        print(f"agent: {replies[-1].content}")
    else:
        print("agent: (no reply)")
    if debug:
        print_debug(graph, thread_id)


def smoke_test(graph, child_id: str, debug: bool) -> None:
    thread_id = f"smoke-{uuid.uuid4().hex[:8]}"
    print(f"Smoke test on thread {thread_id} (child: {child_id})")
    run_turn(graph, thread_id, "My son is struggling at school.", child_id, debug)
    n1 = len(saved_messages(graph, thread_id))
    run_turn(graph, thread_id, "It started in kindergarten.", None, debug)
    n2 = len(saved_messages(graph, thread_id))
    snapshot = graph.get_state({"configurable": {"thread_id": thread_id}})
    print(f"\nmessages in saved state: after turn 1 = {n1}, after turn 2 = {n2}")
    print("PASS: second turn saw the first turn's state" if n2 > n1 else "FAIL: state did not carry over")
    print(f"nodes still waiting to run (should be empty): {snapshot.next}")


def chat(graph, thread_id: str, child_id: str | None, debug: bool) -> None:
    print(f"Thread: {thread_id}  (use --thread {thread_id} to resume later). Type 'quit' to exit.")
    while True:
        try:
            text = input("\ncaregiver> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if text.lower() in {"quit", "exit"}:
            break
        if text:
            run_turn(graph, thread_id, text, child_id, debug)


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the intake agent graph.")
    parser.add_argument("--smoke", action="store_true", help="two turns on a fresh thread, then check persistence")
    parser.add_argument("--thread", help="thread id to resume or start")
    parser.add_argument("--new", action="store_true", help="start a fresh thread with a generated id")
    parser.add_argument("--child", help="child id: loads data/records/<child>.json. Needed for a new thread.")
    parser.add_argument("--debug", action="store_true", help="print the summary and plan after every turn")
    args = parser.parse_args()

    if not os.environ.get("OPENAI_API_KEY"):
        print("No OPENAI_API_KEY found.", file=sys.stderr)
        print("  cp .env.example .env    then put your key in it", file=sys.stderr)
        return 2

    print(tracing_status())
    os.makedirs("state_db", exist_ok=True)  # the SQLite checkpoint folder used in graph.py
    graph = build_agent_graph()

    if args.smoke:
        if not args.child:
            print("--smoke needs --child <child_id>", file=sys.stderr)
            return 2
        smoke_test(graph, args.child, args.debug)
        return 0

    thread_id = args.thread or (f"intake-{uuid.uuid4().hex[:8]}" if args.new else "demo")
    if not has_record(graph, thread_id) and not args.child:
        print(f"Thread {thread_id} has no pre-intake record yet. Pass --child <child_id> "
              f"(a file in data/records/).", file=sys.stderr)
        return 2
    chat(graph, thread_id, args.child, args.debug)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())