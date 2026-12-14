"""Try the Extractor on one caregiver message and print what it returns.

Run from the project root (the folder that contains the intake_agent package):

    uv run python -m intake_agent.try_extractor "Our son is 6. He can't sit through circle time."
    uv run python -m intake_agent.try_extractor --file statement.txt
    uv run python -m intake_agent.try_extractor --question "Does this happen at home too?" "No, just at school."

It does not use the graph or the database. It shows what the model returned, and which items the
code kept or dropped.
"""
import argparse
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

from langchain_core.messages import AIMessage, HumanMessage  # noqa: E402

from .extractor import (  # noqa: E402
    EXTRACTOR_PROMPT,
    _norm,
    _structured_llm,
    build_context_items,
    build_user_message,
)
from langchain_core.messages import SystemMessage  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the Extractor on one message.")
    parser.add_argument("text", nargs="?", help="the caregiver message")
    parser.add_argument("--file", help="read the caregiver message from a text file")
    parser.add_argument("--question", default="", help="the agent's last question, for testing short replies")
    parser.add_argument("--show-prompt", action="store_true", help="also print what is sent to the model")
    args = parser.parse_args()

    if not os.environ.get("OPENAI_API_KEY"):
        print("No OPENAI_API_KEY found.", file=sys.stderr)
        return 2
    message = Path(args.file).read_text().strip() if args.file else (args.text or "").strip()
    if not message:
        print("Give a message as text or with --file.", file=sys.stderr)
        return 2

    user_message = build_user_message(message, args.question, [])
    if args.show_prompt:
        print(user_message, "\n")

    result = _structured_llm().invoke([SystemMessage(content=EXTRACTOR_PROMPT), HumanMessage(content=user_message)])
    kept = build_context_items(result.items, message, [], turn=1)
    kept_phrases = {_norm(c.caregiver_phrase) for c in kept}

    print(f"Model returned {len(result.items)} item(s); code kept {len(kept)}.\n")
    for item in result.items:
        status = "kept   " if _norm(item.caregiver_phrase.strip()) in kept_phrases else "DROPPED"
        print(f"[{status}] {item.type:<9} \"{item.caregiver_phrase}\"")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())