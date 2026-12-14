from typing import Annotated, Literal, TypedDict
import sqlite3

from langchain_core.messages import BaseMessage, SystemMessage
from langchain_core.runnables import Runnable
from langchain_core.tools import BaseTool
from langgraph.graph.message import add_messages
from langgraph.graph import StateGraph, START, END
from langgraph.graph import MessagesState
from langchain_core.messages import AIMessage
from langchain_openai import ChatOpenAI
from langgraph.prebuilt import ToolNode
from langgraph.prebuilt import tools_condition
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer


from .prompts import SYSTEM_PROMPT_INTAKE_AGENT
from .nodes import extractor_node, planner_node, stop_node, summary_node, gate_node, guardrails_node, interviewer_node, grounding_node
from .state import AgentState, AgentOutput, AgentInput, GateOutcome
from .entry import entry_node

DB_PATH="state_db/intake.db"
STATE_TYPES = ["PreIntakeRecord", "ContextItem", "Observation", "Intake", "IntakeSection",
               "QuestionAnswer", "Evidence", "GuardrailResult"]


def should_gate(state: AgentState) -> Literal["grounding", "stop"]:
    if state.gate_outcome == "stop":
        return "stop"
    else:
        return "grounding"

def route_after_entry(state: AgentState) -> list[str] | str:
    """A stopped session (or one the form just stopped) goes to the stop node. Otherwise the three turn-start nodes run in parallel."""
    if state.status == "Stopped":
        return "stop"
    return ["extractor", "guardrails", "summary"]

def get_sqlite_memory() -> SqliteSaver:
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    serde = JsonPlusSerializer(allowed_msgpack_modules=[("intake_agent.state", n) for n in STATE_TYPES])
    memory = SqliteSaver(conn,serde=serde)
    return memory

# tools: list[BaseTool]
def build_agent_graph() -> Runnable:
    builder = StateGraph(AgentState, input_schema=AgentInput, output_schema=AgentOutput)
    builder.add_node("summary", summary_node)
    builder.add_node("extractor", extractor_node)
    builder.add_node("guardrails", guardrails_node)
    builder.add_node("gate", gate_node)
    builder.add_node("grounding", grounding_node)
    builder.add_node("planner", planner_node)
    builder.add_node("interviewer", interviewer_node)
    builder.add_node("stop", stop_node)
    builder.add_node("entry", entry_node)

    # Graph.
    builder.add_edge(START, "entry")
    builder.add_conditional_edges("entry", route_after_entry, ["extractor", "guardrails", "summary", "stop"])    
    builder.add_edge(["extractor", "guardrails", "summary"], "gate")
    # Now check if there is gating that needs to be done.

    builder.add_conditional_edges(
        "gate",
        should_gate,
        {
            "stop": "stop",
            "grounding": "grounding",
        }
    )
    builder.add_edge("stop", END)
    
    builder.add_edge("grounding", "planner")
    builder.add_edge("planner", "interviewer")
    builder.add_edge("interviewer", END)

    graph = builder.compile(checkpointer=get_sqlite_memory())
    return graph