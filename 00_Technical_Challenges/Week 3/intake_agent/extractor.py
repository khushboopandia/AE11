"""Extractor node: turns the caregiver's latest message into context items for the case file.

What the model does: split the message into items in the caregiver's exact words and label each with a kind.
What code does: check every phrase really is a quote of the message, drop overlaps and repeats,
and add the id, turn and source. The model never invents ids, turn numbers or sources.
"""
from functools import lru_cache
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from pydantic import BaseModel, Field

from .llm import get_llm
from .state import AgentState, ContextItem, ContextType

OPENING_QUESTION = (
    "Thank you for taking the time to talk with me. To start, can you tell me a little about your child and what led you to come in?"
)

EXTRACTOR_PROMPT = """You are the extraction step of a pediatric intake interview. A parent or caregiver has just written a message about their child. Your only job is to pull out what they said and label it, so it can be saved in the case file. You do not diagnose, name conditions, give advice, ask questions or reply to the caregiver. You record only what the caregiver actually said. Never infer or add anything.

PART A. List what the caregiver said.
Go through the caregiver's latest message and list each distinct thing they said, in their exact words. Rules for the list:
1. Copy the caregiver's exact words, character for character, from the latest message. Leave nothing out. Never put the same words in two items.
2. Each concern gets its own item, even when several are in one sentence ("he hates tags, he covers his ears at drills" is two items). A reason, comparison or timing in the same sentence stays with the one concern it belongs to ("he hits his brother because he's overtired"). It never joins two concerns into one item.
3. A sentence that lists tests, therapies or services, with no concern in it, is ONE item.
4. If the message says nothing about the child (a greeting, a thank-you, a question about this service), return no items.
5. Items already recorded are listed for you. Do not record them again. If the caregiver only repeats something already recorded, return no items for it.

PART B. Label each item with a single kind.
- concern: what the child does, does not do, feels or experiences, in attention, learning, memory, language, social behavior, emotions, behavior, movement, senses, sleep, everyday skills or development. It counts even when the caregiver downplays it ("he's just picky"), and it includes what teachers or others noticed.
- detail: it adds timing, how often, how much it affects daily life, what has been tried, or who else noticed, to something ALREADY recorded or just asked about, and it does not describe a new thing the child does or experiences ("it started in kindergarten", "it's every day", "we've tried a sticker chart").
- history: something done for or to the child: a test, evaluation, therapy, early-intervention service, referral, visit or report. It is history even when its name contains a word like sensory, speech or motor.
- family: the family situation, other people's health or habits, the caregiver's own feelings or plans.
- logistics: schedules, cost, who can attend.
- setting: where or when it happens or does not happen, such as "worse at school".
- medical: physical health or medical findings that these kinds do not cover (growth measurements, lab results, medications, injuries, a physical illness).
- other: anything else, including a statement that the child is doing fine, a strength, what the caregiver wants from the visit, and how the caregiver frames the scope of the worry.
Rules for the labels:
1. If an item says the child does or experiences something new, label it concern, even when it also holds a reason, a comparison or a detail. Decide by meaning, not by the word "no" or "not": a statement that the child has no difficulty ("no issues with friends", "no concerns about learning", "he's doing fine") is other. A statement that the child does not do something expected ("doesn't eat much at lunch", "won't go to sleep") describes a difficulty and is a concern.
2. If you cannot tell what an item is, use other. How other children behave is other, unless the caregiver says what their own child does.

SHORT REPLIES.
The caregiver is often answering the last question the interviewer asked. Record their exact words. Use the question only to decide the kind: "Kindergarten, I think." in answer to "When did you first notice this?" is a detail, and "No, just at school." in answer to "Does this happen at home too?" is a setting. Do not add words the caregiver did not say.

EXAMPLES. These are invented illustrations. Do not copy their wording; apply the rules to what the caregiver actually wrote.

Example 1. Nothing recorded yet. Last question: none. Message: "Our son Mateo is 6. His teacher says he can't sit through circle time and keeps interrupting. It only happens at school, at home he's fine. He's been seeing a speech therapist since last year. We're splitting custody so he's at his dad's on weekends, and I work nights so pickup is hard. He's been getting more tired lately, and his pediatrician is checking his thyroid."
Items:
- other: "Our son Mateo is 6"
- concern: "can't sit through circle time"
- concern: "keeps interrupting"
- setting: "It only happens at school, at home he's fine"
- history: "seeing a speech therapist since last year"
- family: "splitting custody so he's at his dad's on weekends"
- logistics: "I work nights so pickup is hard"
- concern: "getting more tired lately"
- medical: "his pediatrician is checking his thyroid"

Example 2. A history sentence stays whole, a concern is never hidden inside another item, and unclear is other. Message: "She had an evaluation at four, then some therapy for about a year, and the school psychologist wrote a report. Her teacher reached out because she keeps refusing to go to school on Mondays. Things have been rough lately."
Items:
- history (one item, not three): "She had an evaluation at four, then some therapy for about a year, and the school psychologist wrote a report"
- history: "Her teacher reached out"
- concern: "she keeps refusing to go to school on Mondays"
- other: "Things have been rough lately"
Wrong: one item holding the whole teacher sentence, which would hide the concern inside a history item.

Example 3. "No difficulty", strengths and scope are other. Message: "She's a happy kid at home and has lots of friends, no problems there. She loves drawing and is great with puzzles. She mixes up b and d when she writes, and she can't copy words from the board. We really just want to understand the writing."
Items:
- other: "She's a happy kid at home and has lots of friends, no problems there"
- other: "She loves drawing and is great with puzzles"
- concern: "She mixes up b and d when she writes"
- concern: "can't copy words from the board"
- other: "We really just want to understand the writing"

Example 4. A detail answers a question about something already recorded. Already recorded: concern "he melts down at school". Last question: "When did you first notice this?" Message: "It started in kindergarten, and his teacher noticed it too."
Items:
- detail: "It started in kindergarten, and his teacher noticed it too"

Example 5. A terse reply. Already recorded: concern "he melts down at school". Last question: "Does this happen at home too?" Message: "No, just at school."
Items:
- setting: "No, just at school"

Example 6. A repeat adds nothing. Already recorded: concern "he melts down at school". Message: "Like I said, he melts down at school."
Items: none.
"""


class ExtractedItem(BaseModel):
    """One item as the model returns it. The model does not set ids, turns or sources: code does."""
    caregiver_phrase: str = Field(..., description="Exact words copied from the caregiver's latest message.")
    type: ContextType = Field(..., description="The kind of this item.")


class ExtractionResult(BaseModel):
    items: list[ExtractedItem] = Field(default_factory=list, description="Items in the order the caregiver said them. Empty if there is nothing to record.")


# ---------- helpers (plain code, no LLM, easy to test) ----------

def _text(message) -> str:
    content = getattr(message, "content", "")
    return content if isinstance(content, str) else ""


def latest_human_text(messages: list) -> str:
    """The caregiver's latest message."""
    for m in reversed(messages):
        if isinstance(m, HumanMessage):
            return _text(m)
    return ""


def last_agent_question(messages: list) -> str:
    """The last thing the agent said before the caregiver's latest message ('' on the first turn)."""
    last_human = None
    for i in range(len(messages) - 1, -1, -1):
        if isinstance(messages[i], HumanMessage):
            last_human = i
            break
    if last_human is None:
        return ""
    for m in reversed(messages[:last_human]):
        if isinstance(m, AIMessage):
            return _text(m)
    return OPENING_QUESTION


def count_turns(messages: list) -> int:
    """Turn number = how many caregiver messages there have been, including the latest one."""
    return sum(isinstance(m, HumanMessage) for m in messages)


def _norm(text: str) -> str:
    """Normalize for comparing quotes: straight quotes, collapsed whitespace, case-insensitive."""
    text = (text.replace("’", "'").replace("‘", "'")
                .replace("“", '"').replace("”", '"'))
    return " ".join(text.split()).casefold()


def format_existing(existing: list[ContextItem]) -> str:
    if not existing:
        return "(nothing recorded yet)"
    return "\n".join(f'- {c.type}: "{c.caregiver_phrase}"' for c in existing)


def build_context_items(
    extracted: list[ExtractedItem],
    message: str,
    existing: list[ContextItem],
    turn: int,
) -> list[ContextItem]:
    """Keep only items that are real quotes of the message and not repeats, and add id, turn and source.

    Dropped: a phrase that is not in the message; a phrase already recorded; a phrase that sits inside
    another kept phrase (the same words must not be in two items).
    """
    message_norm = _norm(message)
    seen = {_norm(c.caregiver_phrase) for c in existing}
    kept: list[ExtractedItem] = []
    for item in extracted:
        phrase = item.caregiver_phrase.strip()
        norm = _norm(phrase)
        if not norm or norm not in message_norm:
            continue  # not an exact quote of what the caregiver wrote
        if norm in seen:
            continue  # already recorded
        seen.add(norm)
        kept.append(item.model_copy(update={"caregiver_phrase": phrase}))

    # Overlap: if one phrase contains another, keep the longer one so no words are lost.
    final: list[ExtractedItem] = []
    for item in kept:
        n = _norm(item.caregiver_phrase)
        if any(n != _norm(o.caregiver_phrase) and n in _norm(o.caregiver_phrase) for o in kept):
            continue
        final.append(item)

    return [
        ContextItem(caregiver_phrase=item.caregiver_phrase, type=item.type, turn=turn, source="caregiver")
        for item in final
    ]


@lru_cache(maxsize=1)
def _structured_llm():
    return get_llm().with_structured_output(ExtractionResult)


def build_user_message(message: str, question: str, existing: list[ContextItem]) -> str:
    return (
        f"Items already recorded:\n{format_existing(existing)}\n\n"
        f"Last question the interviewer asked: {question or '(none)'}\n\n"
        f'Caregiver\'s latest message:\n"""\n{message}\n"""'
    )


# ---------- the node ----------

def extractor_node(state: AgentState) -> dict:
    """Updates context_items in agent state."""
    message = latest_human_text(state.messages)
    if not message.strip():
        return {}
    question = last_agent_question(state.messages)
    result = _structured_llm().invoke([
        SystemMessage(content=EXTRACTOR_PROMPT),
        HumanMessage(content=build_user_message(message, question, state.context_items)),
    ])
    items = build_context_items(result.items, message, state.context_items, count_turns(state.messages))
    return {"context_items": items} if items else {}