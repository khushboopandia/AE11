"""Stage 2: wrap the retriever as a tool the agent may choose to call.

This is the line that makes RAG *agentic*: the retriever becomes a tool, and the model
decides whether to use it. You wrote a version of this in Session 4 Task 4, Step 3 — but
there the tool returned a loose string. Here the output format matters, because
`service.answer_question` has to recover `Source` objects from it later.
"""

import os
import re

from langchain_core.retrievers import BaseRetriever
from langchain_core.tools import BaseTool, tool
from .schemas import IntakePlan, SortInput
from qdrant_client import models
from contextvars import ContextVar

SCORE_CUTOFF = 0.4   # keep chunks scoring at least this (Week 1 rule)
TOP_K = 5            # chunks per search
PLAN_TOOL_NAME = "record_intake_plan"
# The per-source line format the tool must emit, and the service must parse. Keep them in
# sync — this one constant is the contract between the tool and the API response.
SOURCE_LINE = "[source chunk_id={chunk_id} score={score:.3f}]"

# The name your search tool must carry. `answer_question` keys `used_retrieval` and `sources`
# off this exact name, so give the inner @tool function in make_search_tool() this name.
CONCERN_DOMAIN_TOOL_NAME =  "search_concern_corpus"
SORT_TOOL_NAME = "record_sort"
request_state: ContextVar[dict | None] = ContextVar("request_state", default=None)

def new_request_state(statement: str) -> dict:
    return {"statement": statement, "sorted": False, "concerns": [], "norm": [],
            "context": [], "searched": set(), "plan_ok": False,
            "empty": {},   # norm phrase -> original phrase, for searches that returned nothing
            "web": [],     # normalized queries sent to the web tool
        }

def _state() -> dict | None:
    return request_state.get()

def _norm(s: str) -> str:
    s = s.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s']", " ", s.lower())).strip()

def _get(x, k):
    return x[k] if isinstance(x, dict) else getattr(x, k)

def allowed_age_bands(age_text):
    """'2 years' -> ['Age band: all ages', 'Age band: under 4 years']"""
    years = float(age_text.split()[0])      # '0.9 years' -> 0.9

    if years < 4:
        band = "under 4 years"
    elif years < 6:
        band = "4 to 5 years"
    elif years < 12:
        band = "6 to 11 years"
    elif years < 18:
        band = "12 to 17 years"
    else:
        band = None                          # 18+: all ages only

    allowed = ["Age band: all ages"]
    if band:
        allowed.append(f"Age band: {band}")
    return allowed

def make_web_tool(tavily):
    @tool("tavily_search")
    def web_search(query: str) -> str:
        """Web search for ONE caregiver concern phrase that search_concern_corpus
        answered with "Nothing found in the concern corpus for that query."
        Query = that exact phrase plus the word "child". Do not use for anything else."""
        state = _state()
        if state is not None:
            state["web"].append(_norm(query))
        return str(tavily.invoke({"query": query}))
    return web_search



def check_plan(observations, state: dict) -> list[str]:
    have = {_norm(_get(o, "caregiver_phrase")) for o in (observations or [])}
    want = set(state.get("norm", []))
    problems = []
    for c, n in zip(state.get("concerns", []), state.get("norm", [])):
        if n not in have:
            problems.append(f"Missing observation for concern: '{c}'")
    for o in (observations or []):
        if _norm(_get(o, "caregiver_phrase")) not in want:
            problems.append(f"Observation for a phrase that is not a recorded concern: '{_get(o, 'caregiver_phrase')}'")
    for n, phrase in state["empty"].items():
        if not any(n in w for w in state["web"]):
            problems.append(
                f'The guide returned nothing for "{phrase}". Call tavily_search once '
                f'for it (phrase + "child"), then call record_intake_plan again.'
            )
    return problems

def make_search_tool(retriever: BaseRetriever) -> BaseTool:
    """Build the concern-corpus search tool, closed over a ready retriever."""

    @tool(CONCERN_DOMAIN_TOOL_NAME)
    def search_tool(query: str, age: str) -> str:
        """Search the pediatric concern reference corpus for excerpts that match something a
        caregiver described about their child.

        Call record_sort first. Then call this once for each concern you recorded, using the
        caregiver's exact phrase as the query. It refuses any other query. Do not put a domain
        name in the query. Do not call it for greetings or for questions unrelated to a child's
        development or behavior.

        Args:
            query: The caregiver's phrase describing one concern, in their own words.
            age: The child's age as the caregiver stated it, e.g. "9 years" or "0.92 years".
                 If the statement gives no age, do not call this tool. Ask the caregiver for the age instead.

        Returns:
            Excerpts separated by blank lines. Each starts with a line giving its chunk_id
            and similarity score, then the excerpt text, which begins with its own header
            (Category and Age band). Returns a "nothing found" message if no excerpt for the
            child's age is similar enough.
        """
        state = _state()
        if state is None:
            return "Internal error: no request state."
        if not state.get("sorted"):
            return "Not searched: call record_sort first."
        if not state["concerns"]:
            return "Not searched: the sort has no concerns to search."
        n = _norm(query)
        if n not in state["norm"]:
            return "Not searched: that is not a recorded concern. Search only these exact phrases: " + "; ".join(state["concerns"])
        if n in state["searched"]:
            return "Not searched: this concern was already searched. Use the earlier results."

        try:
            allowed = allowed_age_bands(age)
        except (ValueError, IndexError):
            return 'Could not read the age. Pass it like "7 years".'
        state["searched"].add(n)          # only after the call is valid

        age_filter = models.Filter(
            must=[models.FieldCondition(key="metadata.age_band", match=models.MatchAny(any=allowed))]
        )
        results = retriever.vectorstore.similarity_search_with_score(
            f"ChildAge: {age} {query}", k=TOP_K, filter=age_filter
        )

        blocks = []
        for doc, score in results:
            if score < SCORE_CUTOFF:
                continue
            chunk_id = doc.metadata.get("chunk_id", "unknown")
            header = SOURCE_LINE.format(chunk_id=chunk_id, score=score)
            blocks.append(f"{header}\n{doc.page_content}")

        if not blocks:
            state["empty"][n] = query
            return "Nothing found in the concern corpus for that query."
        
        return "\n\n".join(blocks)

    return search_tool

def make_plan_tool() -> BaseTool:
    """Build the `record_intake_plan` tool.

    The tool does nothing with the plan. Its job is to be the structured channel the agent
    uses to hand over the plan: the arguments are validated against IntakePlan, and
    `service.answer_question` reads them back out of the AI message's tool call.
    """

    @tool(PLAN_TOOL_NAME, args_schema=IntakePlan)
    def record_intake_plan(
        observations: list,
        questions: list,
        web_suggestions: list | None = None,
        context: list | None = None,
        note: str = "",
    ) -> str:
        """Record the intake plan for a caregiver's statement about their child.

        Call this exactly once, after record_sort, all corpus searches and any web fallback
        are done, and before writing your final message to the caregiver. Do not call it for
        greetings, questions about what you do, messages unrelated to a child's development
        or behavior, or when the age is missing.

        Args:
            observations: one per concern phrase you recorded in record_sort, and no others,
                with its evidence, source header, age_match and possible domains.
            questions: follow-up questions, each with its related domains and any answer
                already stated by the caregiver.
            web_suggestions: web-based suggestions for phrases the corpus could not cover.
            context: leave empty. It is filled in automatically from your sort.
            note: empty, or a short note for the record.

        Returns:
            A confirmation string. After this, write your final message to the caregiver.
        """
        state = _state()
        if state is None:
            return "Internal error: no request state."
        if not state.get("sorted"):
            return "Plan NOT recorded: call record_sort first."
        problems = check_plan(observations, state)
        if problems:
            return "Plan NOT recorded. Fix and call record_intake_plan again:\n- " + "\n- ".join(problems)
        state["plan_ok"] = True
        return "Intake plan recorded. Now write your reply to the caregiver."
    return record_intake_plan



def make_sort_tool() -> BaseTool:
    """Build the `record_sort` tool: the agent's one-time sort of the caregiver's statement.

    The tool validates the sort and stores it in the per-request state. The search tool and the
    plan tool read that state, and the service copies the non-concern items into the plan's
    `context`.
    """

    @tool(SORT_TOOL_NAME, args_schema=SortInput)
    def record_sort(items: list) -> str:
        """Record how you sorted what the caregiver said. Call this once, first, after finding
        the child's age and before any search.

        Args:
            items: every distinct thing the caregiver said, in their exact words, each once,
                with one kind: concern, history, family, logistics, setting, medical or other.

        Returns:
            The concern phrases to search, or a list of problems to fix before calling again.
        """
        state = _state()
        if state is None:
            return "Internal error: no request state."
        if state.get("sorted"):
            return "Sort already recorded. Do not call record_sort again; search the recorded concerns."
        stmt = _norm(state["statement"])
        parsed = [(_get(i, "caregiver_phrase").strip(), _get(i, "kind"), _norm(_get(i, "caregiver_phrase")))
                  for i in (items or [])]
        problems = []
        if not parsed:
            problems.append("No items. List everything the caregiver said, each with a kind.")
        for phrase, _, n in parsed:
            if not n or n not in stmt:
                problems.append(f"Not the caregiver's exact words: '{phrase}'")
        for i in range(len(parsed)):
            for j in range(i + 1, len(parsed)):
                a, b = parsed[i][2], parsed[j][2]
                if a and b and (a in b or b in a):
                    problems.append(
                        f"Overlap: '{parsed[i][0]}' and '{parsed[j][0]}' share the same words. "
                        "Each part of the statement goes in one item; split the sentence into separate pieces.")
        if problems:
            return "Sort NOT recorded. Fix and call record_sort again:\n- " + "\n- ".join(problems)

        concerns = [p for p, k, _ in parsed if k == "concern"]
        state["concerns"] = concerns
        state["norm"] = [n for _, k, n in parsed if k == "concern"]
        state["context"] = [{"caregiver_phrase": p, "kind": k} for p, k, _ in parsed if k != "concern"]
        state["searched"] = set()
        state["sorted"] = True
        if not concerns:
            return "Sort recorded. There are no concerns to search. Call record_intake_plan with empty observations and questions."
        return "Sort recorded. Search each of these concerns exactly once, using the exact phrase: " + "; ".join(f'"{c}"' for c in concerns)

    return record_sort