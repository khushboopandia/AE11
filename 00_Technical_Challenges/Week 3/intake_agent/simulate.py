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

from .graph import build_agent_graph  # noqa: E402
from .llm import get_llm  # noqa: E402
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


def simulate(graph, child_id: str, opening: str, max_turns: int, debug: bool) -> None:
    thread_id = f"sim-{uuid.uuid4().hex[:8]}"
    print(f"Simulated intake on thread {thread_id} (child: {child_id}, up to {max_turns} turns)")
    llm = get_llm()
    # From the simulated caregiver's side: the agent is the "human", the caregiver's own lines are "assistant".
    seen = [SystemMessage(content=CAREGIVER_PROMPT.format(persona=load_persona(child_id))),
            AIMessage(content=opening)]
    transcript: list[tuple[str, str]] = []
    OUT_DIR.mkdir(exist_ok=True)
    log_path = OUT_DIR / f"{thread_id}.log"
    log_path.write_text(f"Simulated intake {thread_id} (child: {child_id})\nPersona: {PERSONA_DIR / (child_id + '.md')}\n")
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
        if status in ("Completed", "Stopped"):
            print(f"\nIntake ended with status: {status}")
            break
        seen.append(HumanMessage(content=reply))
        text = str(llm.invoke(seen, config={"run_name": "simulated_caregiver", "tags": ["simulator"]}).content).strip()
        seen.append(AIMessage(content=text))
    else:
        print(f"\nStopped after {max_turns} turns (intake not finished).")

    if not debug:  # with --debug the state was already printed after every turn
        print_debug(graph, thread_id)
    out = OUT_DIR / f"{thread_id}.md"
    lines = [f"# Simulated intake {thread_id} (child: {child_id})", ""]
    for n, (c, a) in enumerate(transcript, 1):
        lines += [f"**[{n}] Caregiver:** {c}", "", f"**Agent:** {a}", ""]
    out.write_text("\n".join(lines))
    logging.getLogger("intake_agent").removeHandler(warn_handler)
    print(f"\nTranscript saved to {out}\nFull log (state after every turn) saved to {log_path}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Simulate a full intake with an LLM playing the caregiver.")
    parser.add_argument("--child", required=True, help="child id: data/records/<child>.json (and data/personas/<child>.md)")
    parser.add_argument("--input", type=int, default=1, help="which caregiver input to open with (1 = Corin)")
    parser.add_argument("--opening", help="the caregiver's first message, instead of --input")
    parser.add_argument("--max-turns", type=int, default=30)
    parser.add_argument("--debug", action="store_true", help="print the summary and plan after every turn")
    args = parser.parse_args()

    if not os.environ.get("OPENAI_API_KEY"):
        print("No OPENAI_API_KEY found.", file=sys.stderr)
        return 2
    print(tracing_status())
    os.makedirs("state_db", exist_ok=True)
    simulate(build_agent_graph(), args.child, args.opening or load_input(args.input), args.max_turns, args.debug)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())