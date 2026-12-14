"""Summary node: keeps one running account of what the caregiver has said, across all their messages.

It is not a shorter version. Every detail stays, in the caregiver's own terms. The only job is to put the messages
together as one coherent story, so an answer like "since kindergarten" is attached to what it answers.
It runs at the start of the turn, in parallel with the extractor, and reads only the conversation (not the form).
"""
from functools import lru_cache

from langchain_core.messages import HumanMessage, SystemMessage

from .extractor import last_agent_question, latest_human_text
import logging

from .llm import get_llm
from .state import AgentState

log = logging.getLogger(__name__)

SUMMARY_PROMPT = """You keep a running account of what a caregiver has told a pediatric intake interviewer about their child.

You get the account so far, the question the interviewer last asked, and the caregiver's response to that question. Start from the account so far and add the information from the question and the response to it.

- Keep every detail the caregiver gave, using their own words and wording as far as possible. Do not shorten, generalize or leave anything out because it seems minor.
- Put it together as one coherent story. Example: the account says "he has trouble sleeping", the question was "since when?", and the reply is "since kindergarten", so the updated account says "He has had trouble sleeping since kindergarten."
- Connect a new message to something said earlier only when it clearly belongs there. Otherwise record it on its own, as said.
- If the caregiver corrects or changes something said earlier, write the latest version and note that it changed.
- Write in the third person. Refer to the child by name if the caregiver gave one, otherwise as "the child"; use the pronouns the caregiver used for the child. Always call the speaker "the caregiver" and never use a pronoun for them: write "the caregiver said" and "the caregiver's son", never "his son" or "her son". If they say how they are related to the child, record that as a fact ("The caregiver is the child's grandmother."). Never assume a relationship or a gender.
- Add nothing the caregiver did not say. No interpretation, no diagnosis, no advice, no questions.
- Output only the updated account, as plain prose."""


@lru_cache(maxsize=1)
def _llm():
    return get_llm()


def build_summary_message(previous: str, question: str, message: str) -> str:
    return (f"Account so far:\n{previous or '(nothing yet)'}\n\n"
            f"Question the interviewer last asked: {question or '(none, this is the first message)'}\n\n"
            f'Caregiver\'s response to that question:\n"""\n{message}\n"""\n\n'
            "Write the full updated account: everything in the account so far, with this response added to it. "
            'A short answer such as "no" or "I don\'t know" is still added as a fact, and nothing already in the account is dropped.')


def merge_summary(previous: str, new: str, message: str) -> str:
    """Use the model's updated account. Only if it returned nothing, keep the old account and add the caregiver's message
    as it was written, so nothing is lost. A shorter account is fine: merging an answer into earlier text can shorten it."""
    new = (new or "").strip()
    if new:
        return new
    return f"{previous}\n\n{message}".strip()


def summary_node(state: AgentState) -> dict:
    """Updates caregiver_input_summary in agent state."""
    message = latest_human_text(state.messages)
    if not message.strip():
        return {}
    reply = _llm().invoke([
        SystemMessage(content=SUMMARY_PROMPT),
        HumanMessage(content=build_summary_message(state.caregiver_input_summary, last_agent_question(state.messages), message)),
    ])
    text = reply.text  # joins the text of a plain string or of a list of content blocks (a list was dropped before)
    if not text.strip():  # the fallback below keeps the old account and appends the raw message; log why the model gave nothing
        log.warning("Summary: model returned no text (content type %s, metadata %s, usage %s)",
                    type(reply.content).__name__, getattr(reply, "response_metadata", None), getattr(reply, "usage_metadata", None))
    if text.strip() and len(text) < len(state.caregiver_input_summary) / 2:  # log only: the account lost more than half its text
        log.warning("Summary: account shrank from %d to %d chars. Question: %r. Reply: %r",
                    len(state.caregiver_input_summary), len(text), last_agent_question(state.messages), message)
    return {"caregiver_input_summary": merge_summary(state.caregiver_input_summary, text, message)}