from .entry import entry_node  # noqa: F401
from .extractor import extractor_node  # noqa: F401
from .gate import gate_node, stop_node  # noqa: F401
from .grounding import grounding_node  # noqa: F401
from .guardrails import guardrails_node  # noqa: F401
from .interviewer import interviewer_node  # noqa: F401
from .llm import get_llm  # noqa: F401  (kept importable from here)
from .planner import planner_node  # noqa: F401
from .summary import summary_node  # noqa: F401
from .state import AgentState

# Every node returns a dict with ONLY the fields it owns (a partial state update), never the whole state.
# Returning the whole state would re-send every field through the reducers and break parallel nodes.
#
# Finished nodes live in their own files and are imported above:
#   extractor_node  -> extractor.py
#   guardrails_node -> guardrails.py
#   gate_node, stop_node -> gate.py
#   entry_node, route_after_entry -> entry.py
#   grounding_node -> grounding.py
#   planner_node -> planner.py
#   summary_node -> summary.py
#   interviewer_node -> interviewer.py
# There are no stubs left.