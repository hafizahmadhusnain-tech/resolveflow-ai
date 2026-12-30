from typing import TypedDict

from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

from backend.invoicing.schema import Amount, Code, Currency
from backend.observability import emit, span

from .contracts import ACTIONS, Kind, Source
from .models import Action, Run


class Reply(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ticket_id: int
    recipient: str = Field(min_length=1, max_length=320)
    reply: str = Field(min_length=1, max_length=5000)


class Payable(BaseModel):
    model_config = ConfigDict(extra="forbid")
    invoice_id: int
    supplier: Code
    number: Code
    amount: Amount = Field(gt=0)
    currency: Currency


class State(TypedDict, total=False):
    kind: Kind
    source_id: int
    fingerprint: str
    reason: str | None
    action: str
    status: str


def supervisor(state: State) -> Command:
    return Command(
        goto={"support": "support", "invoice": "invoice"}[state["kind"]],
        update={"status": "routing"},
    )


def gate(state: State) -> dict:
    response = interrupt(
        {"action": state["action"], "fingerprint": state["fingerprint"]}
    )
    if response["decision"] == "reject":
        return {"status": "rejected"}
    if response["decision"] != "approve":
        raise ValueError("Invalid decision")
    if response["reason"] or state["fingerprint"] != response["fingerprint"]:
        return {"status": "blocked", "reason": response["reason"] or "source_changed"}
    return {"status": "authorized"}


def build(run: Run, source: Source | None, staged: list[Action]) -> StateGraph:
    # Only references and decisions cross the checkpoint boundary.
    def prepare(kind: Kind) -> dict:
        if not source or kind != run.kind:
            raise RuntimeError("Source mismatch")
        if kind == "support":
            key = Reply.model_validate(source.payload).ticket_id
        else:
            key = Payable.model_validate(source.payload).invoice_id
        if key != run.source_id:
            raise RuntimeError("Invalid source reference")
        return {
            "action": ACTIONS[kind],
            "fingerprint": source.fingerprint,
            "reason": source.reason,
            "status": "pending",
        }

    def dispatch(state: State) -> dict:
        if (
            run.status != "approved"
            or run.decision != "approve"
            or not run.reviewer
            or state["status"] != "authorized"
            or state["source_id"] != run.source_id
            or state["action"] != run.action
            or not source
            or source.reason
            or source.fingerprint != run.fingerprint
        ):
            raise RuntimeError("Unauthorized dispatch")
        prepare(run.kind)
        staged.append(Action(run_id=run.id, name=run.action, payload=source.payload))
        return {"status": "completed"}

    graph = StateGraph(State)
    graph.add_node("supervisor", supervisor, destinations=("support", "invoice"))
    graph.add_node("support", lambda state: prepare("support"))
    graph.add_node("invoice", lambda state: prepare("invoice"))
    graph.add_node("gate", gate)
    graph.add_node("blocked", lambda state: {"status": "blocked"})
    graph.add_node("dispatch", dispatch)
    graph.add_edge(START, "supervisor")
    for branch in ("support", "invoice"):
        graph.add_conditional_edges(
            branch, lambda s: "blocked" if s["reason"] else "gate", ["blocked", "gate"]
        )
    graph.add_conditional_edges(
        "gate",
        lambda s: "dispatch" if s["status"] == "authorized" else END,
        ["dispatch", END],
    )
    graph.add_edge("dispatch", END)
    graph.add_edge("blocked", END)
    return graph


def advance(db: Session, run: Run, source: Source | None = None) -> State:
    # A single PostgreSQL transaction covers checkpoints, approval, audit and mock action.
    conn = db.connection()
    previous = conn.scalar(text("SHOW search_path"))
    conn.execute(text("SET LOCAL search_path TO rf_graph"))
    saver = PostgresSaver(conn.connection.driver_connection)
    staged: list[Action] = []
    graph = build(run, source, staged).compile(checkpointer=saver)
    config = {"configurable": {"thread_id": run.id}, "recursion_limit": 10}
    if run.decision is None:
        payload = {
            "kind": run.kind,
            "source_id": run.source_id,
        }
    else:
        payload = Command(
            resume={
                "decision": run.decision,
                "fingerprint": source.fingerprint if source else run.fingerprint,
                "reason": source.reason if source else None,
            }
        )
    with span("workflow"):
        result = graph.invoke(payload, config, durability="sync")
    conn.execute(
        text("SELECT set_config('search_path',:path,true)"), {"path": previous}
    )
    if (
        result.get("kind") != run.kind
        or result.get("source_id") != run.source_id
        or result.get("fingerprint") != run.fingerprint
        or result.get("action") != ACTIONS[run.kind]
    ):
        raise RuntimeError("Inconsistent workflow checkpoint")
    if bool(result.get("__interrupt__")) != (result.get("status") == "pending") or len(
        staged
    ) != int(result.get("status") == "completed"):
        raise RuntimeError("Inconsistent workflow transition")
    db.add_all(staged)
    emit("routing", kind=run.kind, status=result["status"], staged=bool(staged))
    return result
