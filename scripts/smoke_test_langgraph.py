"""Smoke test: LangGraph interrupt() + resume + reject loop + checkpointer.

No API key and no GPU needed. The "LLM" is a fake function, so this checks only
the orchestration part of Research EZ (formerly Research Gap Copilot).

Run:  pip install langgraph   then   python scripts/smoke_test_langgraph.py
"""
from typing import TypedDict

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

CALLS = {"create_note": 0}  # counts side effects, to prove "never created twice"


class State(TypedDict, total=False):
    question: str
    card: dict
    gaps: list
    attempts: int
    decision: str
    note: str


def intake(state: State) -> dict:
    # Real version: Intake Agent asks questions and fills the question card.
    return {"card": {"question": state["question"], "context": "gig work"}, "attempts": 0}


def gap_agent(state: State) -> dict:
    # Real version: LLM + graph.json. Here: a fake answer with a citation.
    n = state.get("attempts", 0) + 1
    gaps = [{"gap": f"Gap #{n}: aversion vs. trust", "citation": "Jussupow et al., 2024, p. [TBC]"}]
    return {"gaps": gaps, "attempts": n}


def citation_check(state: State) -> str:
    # Real version: retry (max 2) if a gap has no citation.
    ok = all(g.get("citation") for g in state["gaps"])
    return "approval" if ok else "gap_agent"


def approval(state: State) -> dict:
    # The graph PAUSES here until someone resumes it with Command(resume=...).
    decision = interrupt({"gaps": state["gaps"], "ask": "approve / reject"})
    return {"decision": decision}


def route(state: State) -> str:
    return "create_note" if state["decision"] == "approve" else "gap_agent"


def create_note(state: State) -> dict:
    CALLS["create_note"] += 1  # runs only after approval
    return {"note": f"Saved: {state['gaps'][0]['gap']}"}


builder = StateGraph(State)
builder.add_node("intake", intake)
builder.add_node("gap_agent", gap_agent)
builder.add_node("approval", approval)
builder.add_node("create_note", create_note)
builder.add_edge(START, "intake")
builder.add_edge("intake", "gap_agent")
builder.add_conditional_edges("gap_agent", citation_check, ["approval", "gap_agent"])
builder.add_conditional_edges("approval", route, ["create_note", "gap_agent"])
builder.add_edge("create_note", END)

graph = builder.compile(checkpointer=InMemorySaver())
cfg = {"configurable": {"thread_id": "demo-1"}}

# 1) Run until the approval pause.
out = graph.invoke({"question": "Which gaps remain on aversion and trust?"}, cfg)
assert "__interrupt__" in out, "graph should pause at approval"
assert CALLS["create_note"] == 0, "no note before approval"
print("paused with:", out["__interrupt__"][0].value)

# 2) Reviewer rejects -> graph goes back to gap_agent and pauses again.
out = graph.invoke(Command(resume="reject"), cfg)
assert "__interrupt__" in out and CALLS["create_note"] == 0
print("after reject, new proposal:", out["__interrupt__"][0].value["gaps"][0]["gap"])

# 3) Reviewer approves -> note is created exactly once.
out = graph.invoke(Command(resume="approve"), cfg)
assert CALLS["create_note"] == 1, "note must be created exactly once"
print("result:", out["note"])
print("state saved by checkpointer:", graph.get_state(cfg).values["decision"])
print("OK: interrupt, reject loop, resume and checkpointer all work")
