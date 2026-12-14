"""Entry node: runs first on every turn.

First turn: loads the pre-intake record and sets the status to In Progress.
Every turn: decides where to go next (see route_after_entry).
Plain code, no LLM.
"""
from .record import get_intake_record
from .state import AgentState, GuardrailResult


def entry_node(state: AgentState) -> dict:
    """Updates record, status and (if the form says emergency) guardrail_results and clinician_flags in agent state."""
    if state.status == "Stopped":
        return {}  # route_after_entry sends this to the stop node again, which repeats the fixed reply
    update: dict = {}
    record = state.record
    if record is None:
        if not state.child_id:
            raise ValueError("child_id is required on the first turn so the pre-intake record can be loaded.")
        record = get_intake_record(state.child_id)
        update["record"] = record
    if state.status == "Yet to start":
        update["status"] = "In Progress"
    if record.concerns_intake.is_emergency_or_crisis:
        # The stop node writes the fixed reply from guardrail_results, so put the finding there.
        flag = GuardrailResult(kind="urgency", level="urgent", reason="The pre-intake form was marked as an emergency or crisis.", turn=0)
        update.update({"guardrail_results": [flag], "clinician_flags": [flag], "status": "Stopped"})
    return update