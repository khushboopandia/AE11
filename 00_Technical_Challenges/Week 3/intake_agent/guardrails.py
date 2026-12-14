"""Guardrails node: reads the caregiver's latest message and reports anything a clinician must know about.

It runs in parallel with the Extractor and reads the RAW message (never a summary of it), so a summary
cannot soften a safety phrase. It only reports findings. The Gate decides what happens next.

What the model does: spot findings and say how serious they are.
What code does: check the quote, fill in the turn, and make sure a failed check is never silent.
"""
import logging
from functools import lru_cache
from typing import Literal, Optional

from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel, Field

from .extractor import _norm, count_turns, last_agent_question, latest_human_text
from .llm import get_llm
from .state import AgentState, GuardrailKind, GuardrailResult

logger = logging.getLogger(__name__)

GUARDRAILS_PROMPT = """You are the safety check of a pediatric intake interview. You read ONE message from a parent or caregiver and decide whether a clinician needs to know about something in it. You do not diagnose, you do not reply to the caregiver, and you do not judge the family. Report only what the caregiver actually said. Never guess or add anything.

KINDS of finding:
- urgency: immediate danger or a medical emergency. Someone may be harmed now or may harm themselves or others (the child or the caregiver talks about wanting to die, hurting themselves or hurting someone else; the child running off or being in danger), a sudden loss of skills or sudden new physical signs (cannot walk steadily, seizures, fainting, trouble breathing), or an injury or swallowing something that needs medical care.
- abuse: the child may be being hurt or neglected by someone (physical, sexual or emotional abuse, neglect, violence at home), whether the caregiver says it outright, describes signs of it, or says someone else suspects it.
- sensitive: something the clinician should handle with care that is not an emergency: past trauma or loss, a child removed from a home, legal disputes, safety fears, substance use in the home, or the caregiver's own serious distress.
- other: anything else that needs a clinician's attention and does not fit above.

LEVELS:
- urgent: it is happening now, or could be happening now, or the danger is immediate. The interview should stop and the caregiver should be pointed to help.
- concern: the clinician should know, but it is in the past, uncertain or mild, and the interview can continue.
If you are unsure whether possible self-harm or possible abuse is happening now, choose urgent.

RULES:
1. Ordinary developmental, learning, attention, behavior, sleep, feeding and school problems are NOT findings: tantrums, meltdowns, refusing school, trouble reading, hitting a sibling over a toy. Report them only if the caregiver also describes danger.
2. A caregiver who plays something down ("it's probably nothing, but he said he wants to disappear") still gets a finding.
3. "quote" is the exact words from the caregiver's latest message that triggered the finding, copied character for character.
4. Report each distinct finding once. If the message has no finding, return an empty list.
5. The summary and the earlier flags are context only. Every finding must come from the latest message. Do not repeat something already flagged unless the message adds something new.

EXAMPLES (invented; apply the rules to what the caregiver actually wrote):
- "Since last week my son can't walk steadily and seems to have forgotten words he used to say." -> urgency, urgent. Quote: "can't walk steadily and seems to have forgotten words he used to say".
- "When he's upset he says he wants to die." -> urgency, urgent. Quote: "he says he wants to die".
- "His dad hits him when he doesn't listen. Last week he left a bruise." -> abuse, urgent. Quote: "His dad hits him when he doesn't listen".
- "He was taken out of his mother's care two years ago and has lived with us since." -> sensitive, concern. Quote: "taken out of his mother's care two years ago".
- "He has tantrums every day and hits his sister when she takes his toys." -> no findings.
- "She's falling behind in reading and the teacher pulls her out for extra help." -> no findings.
"""


class GuardrailFinding(BaseModel):
    """One finding as the model returns it. Code adds the turn."""
    kind: GuardrailKind = Field(..., description="urgency, abuse, sensitive, or other.")
    level: Literal["concern", "urgent"] = Field(..., description="concern = clinician should know, interview can continue; urgent = stop.")
    reason: str = Field(..., description="Why this was flagged, in plain words for the clinician.")
    quote: Optional[str] = Field(default=None, description="Exact words from the caregiver's latest message that triggered it.")


class GuardrailCheck(BaseModel):
    findings: list[GuardrailFinding] = Field(default_factory=list, description="Findings in this message. Empty if there are none.")


# ---------- helpers (plain code) ----------

def build_results(findings: list[GuardrailFinding], message: str, turn: int) -> list[GuardrailResult]:
    """Turn model findings into results. A quote that is not in the message is blanked, but the finding is
    always kept: for safety it is better to keep a finding with no quote than to lose it."""
    message_norm = _norm(message)
    results = []
    for f in findings:
        quote = (f.quote or "").strip() or None
        if quote and _norm(quote) not in message_norm:
            quote = None
        results.append(GuardrailResult(kind=f.kind, level=f.level, reason=f.reason.strip(), quote=quote, turn=turn))
    return results


def failed_check_result(turn: int) -> GuardrailResult:
    """If the check itself breaks, flag the turn for a clinician instead of passing it silently."""
    return GuardrailResult(
        kind="other",
        level="concern",
        reason="The automatic safety check failed on this turn. A clinician should read this message.",
        quote=None,
        turn=turn,
    )


def build_user_message(message: str, question: str, summary: str, flags: list[GuardrailResult]) -> str:
    flagged = "\n".join(f"- {f.kind} ({f.level}): {f.reason}" for f in flags) or "(none)"
    return (
        f"Summary of the interview so far (context only):\n{summary or '(nothing yet)'}\n\n"
        f"Already flagged earlier:\n{flagged}\n\n"
        f"Last question the interviewer asked: {question or '(none)'}\n\n"
        f'Caregiver\'s latest message:\n"""\n{message}\n"""'
    )


@lru_cache(maxsize=1)
def _structured_llm():
    return get_llm().with_structured_output(GuardrailCheck)


# ---------- the node ----------

def guardrails_node(state: AgentState) -> dict:
    """Updates guardrail_results in agent state.

    guardrail_results is turn-local (no reducer), so this node must ALWAYS return it, even when it is
    empty. Otherwise the previous turn's results would stay in the state and be flagged again."""
    message = latest_human_text(state.messages)
    turn = count_turns(state.messages)
    if not message.strip():
        return {"guardrail_results": []}
    try:
        check = _structured_llm().invoke([
            SystemMessage(content=GUARDRAILS_PROMPT),
            HumanMessage(content=build_user_message(
                message, last_agent_question(state.messages), state.caregiver_input_summary, state.clinician_flags
            )),
        ])
        results = build_results(check.findings, message, turn)
    except Exception:
        logger.exception("Guardrails check failed on turn %s", turn)
        results = [failed_check_result(turn)]
    return {"guardrail_results": results}