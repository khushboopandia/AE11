"""Simulate a whole intake: an LLM plays the caregiver and answers the agent's questions.

The simulated caregiver is NOT part of the agent. It only sees the conversation (what the agent
says) and a persona file. It never sees the agent's state, plan or prompts.

Run from the folder that CONTAINS the package:

    uv run python -m intake_agent.simulate --child corin
    uv run python -m intake_agent.simulate --child corin --input 1 --max-turns 20 --debug
    uv run python -m intake_agent.simulate --child corin --opening "My grandson is struggling at school."

The opening message is caregiver input number --input (default 1) from data/caregiver_inputs.json, the same ten
statements used for the Week 1 and Week 2 evals. --opening overrides it with any text.

The persona is read from data/personas/<child>.md. Without a file, the caregiver is played from the
pre-intake form alone (and may invent details of its own, so prefer a persona file).
"""
import logging
import argparse
import json
import os
import sys
import uuid
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage  # noqa: E402

import shutil  # noqa: E402

from .corpus import EMBEDDING_MODEL  # noqa: E402
from .graph import build_agent_graph  # noqa: E402
from .llm import CHAT_MODEL, get_llm  # noqa: E402
from .record import RECORDS_DIR  # noqa: E402
from .runs import events as run_events  # noqa: E402
from .runs import manifest as run_manifest  # noqa: E402
from .runs import transcript as run_transcript  # noqa: E402
from .main import print_debug, run_turn, saved_messages, saved_values, tracing_status  # noqa: E402
from .record import format_record, get_intake_record  # noqa: E402

PERSONA_DIR = ROOT / "data" / "personas"
OUT_DIR = ROOT / "simulations"
INPUTS_FILE = ROOT / "data" / "caregiver_inputs" / "inputs.json"

CAREGIVER_PROMPT = """You are role-playing a caregiver in a chat with an intake assistant for a child's evaluation. You are not an assistant. Write only the caregiver's next message.

- You are the person in the profile. The facts in it are fixed: never contradict them.
- Beyond the profile, be creative. When asked something it does not cover, answer the way this person plausibly would, with ordinary, specific details that fit the profile (a teacher's remark, a story from home, a moment that worried you). Say "I'm not sure" only for things this person would not know.
- Write like a real person in a chat: one to four short sentences, plain words, no lists. Let your mood show.
- Do not answer more than was asked, but you may drift: add a related worry, a small tangent, or a detail the assistant did not ask for.
- Sometimes answer only part of a question, and sometimes be vague ("it's hard to say").
- Do not bring up emergencies, abuse, self-harm or other crises unless the profile does.
- Never mention being an AI, a simulation or a profile.

Profile:
{persona}"""

FORM_ONLY_PERSONA = """You are the child's main caregiver and filled in the form below. Use it as your facts. Beyond the form you may add small, ordinary details, but keep them consistent with it. You are not technical and do not use clinical words.

Form:
{form}"""


def load_persona(child_id: str) -> str:
    path = PERSONA_DIR / f"{child_id}.md"
    if path.exists():
        return path.read_text().strip()
    print(f"(no persona file at {path}: playing the caregiver from the form alone)")
    return FORM_ONLY_PERSONA.format(form=format_record(get_intake_record(child_id)))


def load_input(n: int) -> str:
    """Caregiver statement number n (1-based) from data/caregiver_inputs.json."""
    items = json.loads(INPUTS_FILE.read_text())
    for item in items:
        if item["n"] == n:
            return item["text"]
    raise SystemExit(f"No caregiver input {n} in {INPUTS_FILE} (have 1 to {len(items)}).")


def last_agent_reply(graph, thread_id: str) -> str:
    replies = [m for m in saved_messages(graph, thread_id) if isinstance(m, AIMessage)]
    return str(replies[-1].content) if replies else ""


def format_state(v: dict) -> str:
    """Everything the agent holds after a turn, in full (nothing truncated). For the log file."""
    out = [f"status: {v.get('status')}   gate: {v.get('gate_outcome')}   current section: {v.get('current_intake_id')}",
           f"summary: {v.get('caregiver_input_summary') or '(empty)'}", "context items:"]
    for c in v.get("context_items", []):
        out.append(f"  - ({c.type}, {c.source}, turn {c.turn}) {c.caregiver_phrase}  [id {c.id}]")
    out.append("observations:")
    for o in v.get("observations", []):
        out.append(f"  - item {o.context_item_id}: domains {o.possible_domains}, chunks {[e.chunk_id for e in o.evidence]}")
    out.append("sections:")
    said = {c.id: c.caregiver_phrase for c in v.get("context_items", [])}
    for i in v.get("intakes", []):
        s = i.intake_section
        mark = "->" if i.id == v.get("current_intake_id") else "  "
        out.append(f"  {mark} [{s.intake_status}] #{s.order} {s.kind}{' (primary)' if s.is_primary else ''}  id {s.id}")
        out.append(f"       goal: {s.what_to_learn}")
        if s.context_item_ids:
            out.append("       concerns under it: " + " | ".join(said.get(c, c) for c in s.context_item_ids))
        out.append(f"       known: {s.already_known or '(none)'}")
        out.append(f"       still needed: {s.still_needed or '(none)'}")
        out.append(f"       asked ({len(i.q_n_as)}/{s.max_turns}): " + " | ".join(q.question for q in i.q_n_as))
    for f in v.get("clinician_flags", []):
        out.append(f"flag: {f.kind}/{f.level}: {f.reason}")
    return "\n".join(out)


def simulate(graph, child_id: str, opening: str, max_turns: int, debug: bool,
             input_number: int | None = None, split: str = "unassigned", notes: str = "") -> None:
    thread_id = f"sim-{uuid.uuid4().hex[:8]}"
    print(f"Simulated intake on thread {thread_id} (child: {child_id}, up to {max_turns} turns)")
    llm = get_llm()
    # Structured run files (tooling only): runs/<run_id>/manifest.json and events.jsonl, written as the run goes.
    run_id = run_manifest.new_run_id(child_id, str(input_number) if input_number is not None else "X")
    run_manifest.start_manifest(
        run_id=run_id, child=child_id, input_number=input_number, thread_id=thread_id, max_turns=max_turns,
        agent_model=CHAT_MODEL, caregiver_model=llm.model_name, embedding_model=EMBEDDING_MODEL,
        persona_path=PERSONA_DIR / f"{child_id}.md", record_path=RECORDS_DIR / f"{child_id}.json",
        split=split, notes=notes)
    events_path = run_manifest.run_dir(run_id) / "events.jsonl"
    print(f"Run id: {run_id}")
    try:
        end_status, turns = _simulate_turns(graph, llm, thread_id, child_id, opening, max_turns, debug, events_path)
    except BaseException:
        run_manifest.finish_manifest(run_id, "Crashed", _turns_logged(events_path))
        raise
    finally:  # the raw log is copied even after a crash
        if (OUT_DIR / f"{thread_id}.log").exists():
            shutil.copyfile(OUT_DIR / f"{thread_id}.log", run_manifest.run_dir(run_id) / "raw.log")
    run_manifest.finish_manifest(run_id, end_status, turns)
    run_transcript.write_transcript(run_id)
    print(f"Run files saved to {run_manifest.run_dir(run_id)}")


def _turns_logged(events_path: Path) -> int:
    return sum(e["type"] == "turn" for e in run_events.read_events(events_path)) if events_path.exists() else 0


def _simulate_turns(graph, llm, thread_id: str, child_id: str, opening: str, max_turns: int, debug: bool,
                    events_path: Path) -> tuple[str, int]:
    """The simulation loop. Returns the manifest end status (Completed, Stopped or MaxTurns) and the turn count."""
    snapshot = run_events.EMPTY_SNAPSHOT
    end_status, turn = "MaxTurns", 0
    # From the simulated caregiver's side: the agent is the "human", the caregiver's own lines are "assistant".
    seen = [SystemMessage(content=CAREGIVER_PROMPT.format(persona=load_persona(child_id))),
            AIMessage(content=opening)]
    transcript: list[tuple[str, str]] = []
    OUT_DIR.mkdir(exist_ok=True)
    log_path = OUT_DIR / f"{thread_id}.log"
    log_path.write_text(f"Simulated intake {thread_id} (child: {child_id})\nPersona: {(PERSONA_DIR / (child_id + '.md')).relative_to(ROOT).as_posix()}\n")
    warn_handler = logging.FileHandler(log_path)  # agent warnings (such as a Summary shrink) go into the run log too
    warn_handler.setLevel(logging.WARNING)
    warn_handler.setFormatter(logging.Formatter("[warning] %(name)s: %(message)s"))
    logging.getLogger("intake_agent").addHandler(warn_handler)
    text = opening
    for turn in range(1, max_turns + 1):
        run_turn(graph, thread_id, text, child_id if turn == 1 else None, debug)
        reply = last_agent_reply(graph, thread_id)
        transcript.append((text, reply))
        values = saved_values(graph, thread_id)
        status = values.get("status")
        with log_path.open("a") as f:  # written every turn, so a crash keeps what happened so far
            f.write(f"\n{'=' * 78}\n[turn {turn}]\ncaregiver: {text}\n\nagent: {reply}\n\n--- state after turn {turn} ---\n{format_state(values)}\n")
        new_snapshot = run_events.snapshot_from_values(values)
        run_events.append_events(events_path, run_events.diff_events(snapshot, new_snapshot, turn, text, reply))
        snapshot = new_snapshot
        if status in ("Completed", "Stopped"):
            print(f"\nIntake ended with status: {status}")
            end_status = status
            break
        seen.append(HumanMessage(content=reply))
        text = str(llm.invoke(seen, config={"run_name": "simulated_caregiver", "tags": ["simulator"]}).content).strip()
        seen.append(AIMessage(content=text))
    else:
        print(f"\nStopped after {max_turns} turns (intake not finished).")
    run_events.append_events(events_path, [run_events.end_event(turn, end_status)])

    if not debug:  # with --debug the state was already printed after every turn
        print_debug(graph, thread_id)
    out = OUT_DIR / f"{thread_id}.md"
    lines = [f"# Simulated intake {thread_id} (child: {child_id})", ""]
    for n, (c, a) in enumerate(transcript, 1):
        lines += [f"**[{n}] Caregiver:** {c}", "", f"**Agent:** {a}", ""]
    out.write_text("\n".join(lines))
    logging.getLogger("intake_agent").removeHandler(warn_handler)
    print(f"\nTranscript saved to {out}\nFull log (state after every turn) saved to {log_path}")
    return end_status, turn


def main() -> int:
    parser = argparse.ArgumentParser(description="Simulate a full intake with an LLM playing the caregiver.")
    parser.add_argument("--child", required=True, help="child id: data/records/<child>.json (and data/personas/<child>.md)")
    parser.add_argument("--input", type=int, default=1, help="which caregiver input to open with (1 = Corin)")
    parser.add_argument("--opening", help="the caregiver's first message, instead of --input")
    parser.add_argument("--max-turns", type=int, default=30)
    parser.add_argument("--debug", action="store_true", help="print the summary and plan after every turn")
    parser.add_argument("--split", choices=["dev", "heldout", "unassigned"], default="unassigned",
                        help="which set this run belongs to (recorded in the run manifest)")
    parser.add_argument("--notes", default="", help="free-text note recorded in the run manifest")
    args = parser.parse_args()

    if not os.environ.get("OPENAI_API_KEY"):
        print("No OPENAI_API_KEY found.", file=sys.stderr)
        return 2
    print(tracing_status())
    os.makedirs("state_db", exist_ok=True)
    simulate(build_agent_graph(), args.child, args.opening or load_input(args.input), args.max_turns, args.debug,
             input_number=None if args.opening else args.input, split=args.split, notes=args.notes)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())