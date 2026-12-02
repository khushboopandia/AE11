"""Stage 4: run the agent and shape its messages into the AskResponse contract.

`build_agent` is written for you (it just composes your three stubs). `answer_question`
is YOURS — and it is the real lesson of the week: an agent emits a sprawling list of
messages; an API promises one clean, validated object. You close that gap here.
"""
import os
from pathlib import Path

from langchain_core.messages import HumanMessage, AIMessage, ToolMessage
from langchain_core.runnables import Runnable

from .graph import build_agent_graph
from .index import build_retriever
from .schemas import AskRequest, AskResponse, Source, TraceStep
from .tools import make_web_tool, make_search_tool, make_plan_tool, make_sort_tool, request_state, new_request_state, SORT_TOOL_NAME
import json

from langgraph.errors import GraphRecursionError
from pydantic import ValidationError

from .schemas import AskRequest, AskResponse, IntakePlan, Source, TraceStep
from .tools import CONCERN_DOMAIN_TOOL_NAME, PLAN_TOOL_NAME

import re

# Matches: [source chunk_id=<id> score=<float>] followed by the chunk text
SOURCE_HEADER_PATTERN = re.compile(
    r"^\[source chunk_id=(?P<chunk_id>[^\]]+?)\s+score=(?P<score>[-+]?\d*\.?\d+)\]\s*$",
    re.MULTILINE,
)

def build_agent(corpus_path: Path, k: int = 3) -> Runnable:
    """Compose the three stubs into one ready agent. Called ONCE at startup by api.py.

    This is the plumbing that shows how your pieces fit: an index -> a tool over it ->
    a graph that can call the tools. It will raise NotImplementedError until the three
    stubs it calls are filled in.

    The agent gets a second source for free: `build_web_search_tool()` (written for you)
    returns a Tavily tool when `TAVILY_API_KEY` is set, and `None` otherwise. We append it to
    the tool list, so the agent can reach the live web the moment you add a key — and the graph
    needs no change, because `build_agent_graph` takes the whole list.
    """
    retriever = build_retriever(corpus_path, k=k)

    search_tool = make_search_tool(retriever)
    tools = [search_tool]
    if not os.environ.get("TAVILY_API_KEY"):
        return None
    else:
        from langchain_tavily import TavilySearch
        tavily = TavilySearch(max_results=3)
        web_search_tool = make_web_tool(tavily)  # None unless TAVILY_API_KEY is set
        if web_search_tool is not None:
            print("WebSearch tool name is: ", web_search_tool.name)
            tools.append(web_search_tool)
        else:
            print("WebSearch tool is None.")
    tools.append(make_plan_tool())
    tools.append(make_sort_tool())
    return build_agent_graph(tools)


def answer_question(request: AskRequest, agent: Runnable) -> AskResponse:
    """Run the agent for one caregiver statement and build the AskResponse.

    (docstring unchanged)
    """
    fallback_answer = (
        "Sorry, I had trouble working through that. Could you tell me again, in a sentence "
        "or two, what you have noticed about your child?"
    )

    state = new_request_state(request.question)
    token = request_state.set(state)
    try:
        result = agent.invoke({"messages": [HumanMessage(content=request.question)]})
    except GraphRecursionError:
        return AskResponse(
            answer=fallback_answer,
            used_retrieval=False,
            trace=[TraceStep(node="agent", detail="stopped: recursion limit reached")],
        )
    finally:
        request_state.reset(token)
    messages = result["messages"]

    # Result of each tool call, by id, so a plan call can be matched to its outcome.
    tool_results = {
        m.tool_call_id: (m.content if isinstance(m.content, str) else str(m.content))
        for m in messages
        if isinstance(m, ToolMessage)
    }

    response = AskResponse(answer="", used_retrieval=False)
    best_source_by_id: dict[int, Source] = {}

    for idx, message in enumerate(messages):
        is_last = idx == len(messages) - 1

        if isinstance(message, HumanMessage):
            response.trace.append(TraceStep(node="human", detail=f"question asked: {message.content[:300]}"))

        elif isinstance(message, AIMessage):
            tool_calls = getattr(message, "tool_calls", None)
            if tool_calls:
                parts = []
                for tool_call in tool_calls:
                    args_text = json.dumps(tool_call["args"], ensure_ascii=False)
                    limit = 2000 if tool_call["name"] == SORT_TOOL_NAME else 300
                    parts.append(f"{tool_call['name']}({args_text[:limit]})")

                    if tool_call["name"] == CONCERN_DOMAIN_TOOL_NAME:
                        response.used_retrieval = True

                    if tool_call["name"] == PLAN_TOOL_NAME:
                        outcome = tool_results.get(tool_call["id"], "")
                        if outcome.startswith("Intake plan recorded"):   # the check passed
                            try:
                                response.plan = IntakePlan.model_validate(tool_call["args"])
                            except ValidationError:
                                pass  # keep the last valid plan
                response.trace.append(TraceStep(node="agent", detail="tool_call: " + "; ".join(parts)))
            else:
                content = message.content
                if isinstance(content, list):  # some models return a list of content blocks
                    content = "".join(
                        part.get("text", "") if isinstance(part, dict) else str(part)
                        for part in content
                    )
                content = (content or "").strip()
                if is_last:
                    response.answer = content
                    response.trace.append(TraceStep(node="agent", detail=f"final_answer: {content[:300]}"))
                else:
                    response.trace.append(TraceStep(node="agent", detail=f"reply: {content[:300]}"))

        elif isinstance(message, ToolMessage):
            content = message.content if isinstance(message.content, str) else str(message.content)

            if message.name == CONCERN_DOMAIN_TOOL_NAME:
                matches = list(SOURCE_HEADER_PATTERN.finditer(content))
                found_ids = []
                for i, match in enumerate(matches):
                    text_end = matches[i + 1].start() if i + 1 < len(matches) else len(content)
                    chunk_text = content[match.end():text_end].strip()
                    try:
                        chunk_id = int(match.group("chunk_id").strip())
                    except ValueError:
                        continue  # a chunk with no usable id cannot be a Source
                    score = float(match.group("score"))
                    found_ids.append(chunk_id)
                    existing = best_source_by_id.get(chunk_id)
                    if existing is None or score > existing.score:
                        best_source_by_id[chunk_id] = Source(
                            chunk_id=chunk_id, score=score, preview=chunk_text[:160]
                        )
                detail = f"search returned chunks {found_ids}" if found_ids else f"search returned nothing: {content[:200]}"
                response.trace.append(TraceStep(node="tools", detail=detail))
            else:
                response.trace.append(TraceStep(node="tools", detail=f"{message.name}: {content}"))

        else:
            raise ValueError(f"Unexpected message type: {type(message).__name__}")

    # The context list comes from the sort, not from the model's plan call.
    if response.plan is not None:
        response.plan = IntakePlan.model_validate(
            {**response.plan.model_dump(), "context": state["context"]}
        )

    response.sources = sorted(best_source_by_id.values(), key=lambda s: s.score, reverse=True)
    if not response.answer:
        response.answer = fallback_answer
    return response