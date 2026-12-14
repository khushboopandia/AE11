"""Grounding node: attaches corpus evidence to each new concern.

For every concern context item that has no observation yet:
  1. retrieve corpus chunks for the child's age band (code)
  2. one LLM call: which chunks are really about this phrase, and which domains might it point to
  3. code keeps only chunk ids that were retrieved, and adds each kept chunk's own category to the domains
The corpus is a lookup, not an authority: an observation with no evidence is a model guess and is shown that way.
"""
from functools import lru_cache

from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel, Field

from .corpus import Chunk, search_corpus
from .llm import get_llm
from .state import AgentState, ConcernDomain, ContextItem, DomainOrUnknown, Evidence, Observation

GROUNDING_PROMPT = """You are one step of a pediatric intake system. A caregiver described something about their child. Reference excerpts were retrieved for it. Decide which excerpts are really about what the caregiver described, and which concern domains it may point to.

Rules:
- Keep an excerpt only if it describes the same kind of thing the caregiver said. A shared word is not enough.
- Domains: use the domain of the kept excerpts. If none were kept, you may still name a domain from the caregiver's words alone, or "unknown".
- Do not diagnose or name conditions. Do not judge how serious it is."""


class GroundingJudgment(BaseModel):
    relevant_chunk_ids: list[int] = Field(default_factory=list, description="Ids of the excerpts that fit. Empty if none do.")
    domains: list[DomainOrUnknown] = Field(default_factory=list, description="Domains the concern may point to.")


@lru_cache(maxsize=1)
def _judge_llm():
    return get_llm().with_structured_output(GroundingJudgment)


def format_chunks(chunks: list[Chunk]) -> str:
    if not chunks:
        return "(no excerpts found)"
    return "\n\n".join(f"[chunk_id={c.chunk_id}]\n{c.text}" for c in chunks)


def build_observation(item: ContextItem, chunks: list[Chunk], judgment: GroundingJudgment) -> Observation:
    """Code checks on the model's answer: only retrieved chunk ids count; the kept chunks' categories are added."""
    by_id = {c.chunk_id: c for c in chunks}
    kept = [by_id[i] for i in dict.fromkeys(judgment.relevant_chunk_ids) if i in by_id]
    domains: list[str] = [d for d in judgment.domains if d != "unknown"]
    domains += [c.category for c in kept]
    domains = list(dict.fromkeys(domains)) or ["unknown"]
    return Observation(
        context_item_id=item.id,
        evidence=[Evidence(chunk_id=c.chunk_id, text=c.text) for c in kept],
        possible_domains=domains,
    )


def new_concerns(state: AgentState) -> list[ContextItem]:
    done = {o.context_item_id for o in state.observations}
    return [c for c in state.context_items if c.type == "concern" and c.id not in done]


def grounding_node(state: AgentState) -> dict:
    """Updates observations in agent state (one per new concern)."""
    todo = new_concerns(state)
    if not todo:
        return {}
    age = state.record.child_age_years() if state.record else None
    out = []
    for item in todo:
        chunks = search_corpus(item.caregiver_phrase, age)
        judgment = _judge_llm().invoke([
            SystemMessage(content=GROUNDING_PROMPT),
            HumanMessage(content=f'Child age: {age if age is not None else "unknown"} years\nCaregiver said: "{item.caregiver_phrase}"\n\nExcerpts:\n{format_chunks(chunks)}'),
        ])
        out.append(build_observation(item, chunks, judgment))
    return {"observations": out}