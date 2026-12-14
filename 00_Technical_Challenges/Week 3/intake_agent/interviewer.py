"""Interviewer node: writes the next message to the caregiver.

It asks about the section the Planner picked (current_intake_id). It can use anything in the system: the form (including
recorded diagnoses), the summary, and the conversation. When the Planner has nothing left to ask, it closes the intake with
a fixed message. There is no handoff or end-of-intake summary yet.
"""
from functools import lru_cache

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage

from .extractor import _text
from .llm import get_llm
from .record import format_record
from .state import AgentState, Intake

INTERVIEWER_PROMPT = """You are a warm, careful intake interviewer talking with a parent or caregiver about their child. You are not a clinician. You never diagnose, name conditions the caregiver has not named, give advice, or say what a problem means or will lead to.

Write your next message. It has two parts:
1. One short sentence that acknowledges what the caregiver just said, in plain words. Skip it on the first message.
2. One question, about what we still want to learn in the current section.

Rules:
- Ask only one question, in plain, everyday language. No lists, no multi-part questions.
- Use what we already know (the pre-intake form, including any recorded diagnoses, and what the caregiver said) so you do not ask for something already known. You may refer to it naturally.
- Do not repeat a question already asked. Pick the most useful thing still missing, and follow the caregiver's lead if they are in the middle of something.
- Be brief and kind. Do not make promises or reassure about outcomes."""

CLOSING_MESSAGE = "Thank you for taking the time to tell me about {child}. That covers everything I wanted to ask for now."
FALLBACK_QUESTION = "Can you tell me a bit more about that?"


@lru_cache(maxsize=1)
def _llm():
    return get_llm()


def find_current(state: AgentState) -> Intake | None:
    return next((i for i in state.intakes if i.id == state.current_intake_id), None)


def recent_conversation(messages: list, n: int = 6) -> str:
    lines = []
    for m in messages[-n:]:
        who = "Caregiver" if isinstance(m, HumanMessage) else "Interviewer"
        lines.append(f"{who}: {_text(m)}")
    return "\n".join(lines) or "(no messages yet)"


def build_interviewer_message(state: AgentState, intake: Intake) -> str:
    s = intake.intake_section
    # Every question asked so far, from all sections (oldest first), so a question is not repeated across sections.
    all_asked = sorted((q for i in state.intakes for q in i.q_n_as), key=lambda q: q.turn)
    asked = "\n".join(f"- {q.question}" for q in all_asked) or "(none yet)"
    return (f"Pre-intake form:\n{format_record(state.record) if state.record else '(none)'}\n\n"
            f"What the caregiver has said so far:\n{state.caregiver_input_summary or '(nothing yet)'}\n\n"
            f"Current section, what we want to learn: {s.what_to_learn}\n"
            + (f"Already known for this section:\n{s.already_known}\n" if s.already_known else "")
            + (f"Still missing, as last judged: {s.still_needed}\n" if s.still_needed else "")
            + f"Questions already asked so far, in any section:\n{asked}\n\n"
            f"Recent conversation:\n{recent_conversation(state.messages)}")


def closing_message(state: AgentState) -> str:
    name = state.record.child.first_name if state.record and state.record.child.first_name else "your child"
    return CLOSING_MESSAGE.format(child=name)


def interviewer_node(state: AgentState) -> dict:
    """Updates messages in agent state (one AIMessage)."""
    intake = find_current(state)
    if intake is None:  # the Planner found nothing left to ask
        return {"messages": [AIMessage(content=closing_message(state))]}
    reply = _llm().invoke([
        SystemMessage(content=INTERVIEWER_PROMPT),
        HumanMessage(content=build_interviewer_message(state, intake)),
    ])
    text = (reply.content if isinstance(reply.content, str) else "").strip()
    return {"messages": [AIMessage(content=text or FALLBACK_QUESTION)]}