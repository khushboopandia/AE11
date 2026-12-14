"""Try the Summary node on its own, with a previous summary, the question asked, and a new message.

    uv run python -m intake_agent.try_summary "My son is 7 and has trouble sleeping." --question "Since when?" --message "Since kindergarten."
Run it again with --previous "<the summary it printed>" to build a longer account.
"""
import argparse
from pathlib import Path

from dotenv import load_dotenv
from langchain_core.messages import AIMessage, HumanMessage

from .state import AgentState
from .summary import summary_node


def main():
    load_dotenv(Path(__file__).resolve().parent.parent / ".env")
    ap = argparse.ArgumentParser()
    ap.add_argument("previous", help="the summary so far ('' for none)")
    ap.add_argument("--question", default="")
    ap.add_argument("--message", required=True)
    a = ap.parse_args()
    msgs = ([AIMessage(content=a.question)] if a.question else []) + [HumanMessage(content=a.message)]
    out = summary_node(AgentState(messages=msgs, caregiver_input_summary=a.previous))
    print(out["caregiver_input_summary"])


if __name__ == "__main__":
    main()