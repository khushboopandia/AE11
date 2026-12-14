"""Gate and stop nodes.

The Gate is plain code, with no LLM. It reads the guardrail results and picks one of three outcomes:
  stop  - any urgent finding: the turn ends with a fixed safety reply
  flag  - any concern finding: the flag is recorded for the clinician and the interview continues
  clear - nothing found
The stop node writes the fixed reply and ends the interview. It also has no LLM.
"""
from langchain_core.messages import AIMessage

from .safety_replies import REPLY_PRIORITY, STOP_REPLIES
from .state import AgentState, GateOutcome, GuardrailResult


def decide_outcome(results: list[GuardrailResult]) -> GateOutcome:
    if any(r.level == "urgent" for r in results):
        return "stop"
    if any(r.level == "concern" for r in results):
        return "flag"
    return "clear"


def pick_reply(results: list[GuardrailResult]) -> str:
    """Fixed reply for the most important urgent finding. Falls back to the generic reply."""
    urgent_kinds = {r.kind for r in results if r.level == "urgent"}
    for kind in REPLY_PRIORITY:
        if kind in urgent_kinds and kind in STOP_REPLIES:
            return STOP_REPLIES[kind]
    return STOP_REPLIES["other"]


def gate_node(state: AgentState) -> dict:
    """Updates gate_outcome and clinician_flags in agent state.

    gate_outcome is turn-local, so it is returned on every turn. clinician_flags is append-only, so only
    this turn's triggered results are added."""
    triggered = [r for r in state.guardrail_results if r.level != "none"]
    return {"gate_outcome": decide_outcome(triggered), "clinician_flags": triggered}


def stop_node(state: AgentState) -> dict:
    """Updates messages (fixed safety reply) and status in agent state."""
    reply = pick_reply(state.guardrail_results)
    return {"messages": [AIMessage(content=reply)], "status": "Stopped"}