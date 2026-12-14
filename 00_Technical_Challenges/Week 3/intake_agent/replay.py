"""Replay one Summary step from a simulation log, several times, and print the model's reasoning summary for each.

    uv run python -m intake_agent.replay_summary simulations/sim-26e0354a.log --turn 23 --runs 5

It takes the summary after the previous turn, the question the caregiver was answering, and the caregiver's reply at
--turn, builds the same message the Summary node builds, and calls the model with reasoning summaries switched on.
The API gives a short summary of the model's reasoning, not its raw thoughts. If the model does no reasoning on this
call, the reasoning line says so. Each run is marked WIPE when the new account is under half the old one.
"""
import argparse
import re
from pathlib import Path

from dotenv import load_dotenv
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI

from .llm import CHAT_MODEL
from .summary import SUMMARY_PROMPT, build_summary_message


OLD_INTRO = "Merge the information from the question and the response into the account so far, and write the full updated account."
NEW_INTRO = "Start from the account so far and add the information from the question and the response to it."
CLOSING = ('Write the full updated account: everything in the account so far, with this response added to it. '
           'A short answer such as "no" or "I don\'t know" is still added as a fact, and nothing already in the account is dropped.')


def read_step(log_text: str, turn: int) -> tuple[str, str, str]:
    """(summary before this turn, question the caregiver answered, the caregiver's reply) for the given turn."""
    turns = re.split(r"\n={20,}\n(?=\[turn )", log_text)[1:]
    cur, prev = turns[turn - 1], turns[turn - 2]
    reply = re.search(r"caregiver: (.*?)\n\n", cur, re.S).group(1).strip()
    question = re.search(r"agent: (.*?)\n\n", prev, re.S).group(1).strip()
    summary = re.search(r"\nsummary: (.*?)\ncontext items:", prev, re.S).group(1).strip()
    return summary, question, reply


def reasoning_and_text(reply) -> tuple[str, str]:
    reasoning = []
    for b in reply.content_blocks:
        if b.get("type") == "reasoning" and b.get("reasoning"):
            reasoning.append(b["reasoning"])
    return "\n".join(reasoning), reply.text


def main():
    load_dotenv(Path(__file__).resolve().parent.parent / ".env")
    ap = argparse.ArgumentParser()
    ap.add_argument("log")
    ap.add_argument("--turn", type=int, required=True, help="the turn whose caregiver reply is merged")
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument("--fix", action="store_true", help="try the proposed wording: new opening line and a closing line after the reply")
    ap.add_argument("--effort", default=None, help="reasoning effort, e.g. low; the default is whatever the model does with none set")
    a = ap.parse_args()
    previous, question, message = read_step(Path(a.log).read_text(), a.turn)
    print(f"Account so far: {len(previous)} chars\nQuestion: {question}\nReply: {message}\n")
    reasoning_cfg = {"summary": "auto", **({"effort": a.effort} if a.effort else {})}
    llm = ChatOpenAI(model=CHAT_MODEL, reasoning=reasoning_cfg, output_version="responses/v1")
    prompt, user = SUMMARY_PROMPT, build_summary_message(previous, question, message)
    if a.fix:
        prompt = prompt.replace(OLD_INTRO, NEW_INTRO)
        assert prompt != SUMMARY_PROMPT, "opening line not found in SUMMARY_PROMPT"
        user += "\n\n" + CLOSING
    print(f"Variant: {'fix wording' if a.fix else 'current prompt'}, effort: {a.effort or 'default'}\n")
    msgs = [SystemMessage(content=prompt), HumanMessage(content=user)]
    wipes = 0
    for n in range(1, a.runs + 1):
        reasoning, text = reasoning_and_text(llm.invoke(msgs))
        flag = "  <-- WIPE" if len(text) < len(previous) / 2 else ""
        wipes += len(text) < len(previous) / 2
        print(f"=== run {n}: new account {len(text)} chars{flag}")
        print("Reasoning summary:", reasoning or "(none returned)")
        print("Output start:", text[:300].replace("\n", " "), "\n")
    print(f"Wipes: {wipes} of {a.runs}")


if __name__ == "__main__":
    main()