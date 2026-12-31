"""Plan de medición sobre un manifiesto fijo, sin proveedor de IA."""

import re
from collections.abc import Callable
from typing import Annotated, Literal, TypedDict

from langgraph.graph import END, START, StateGraph
from langsmith import tracing_context
from pydantic import BaseModel, ConfigDict, Field, TypeAdapter


class _Inspect(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    action: Literal["inspect_finding"]
    finding_id: str = Field(pattern=r"^[a-zA-Z0-9_:-]{1,128}$")


class _Finish(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    action: Literal["finish"]


_DECISION = TypeAdapter(Annotated[_Inspect | _Finish, Field(discriminator="action")])


class _State(TypedDict):
    pending_ids: tuple[str, ...]
    finding_ids: tuple[str, ...]


def run_plan(
    ids: tuple[str, ...],
    measure: Callable[[str], None],
    finish: Callable[[], tuple[str, ...]],
    *,
    assisted: bool = False,
    reviewer: Callable[[tuple[str, ...]], object] | None = None,
    note: Callable[[str], None] | None = None,
    check: Callable[[], None] | None = None,
) -> None:
    """Medir cada ID una vez. Sólo una revisión local puede proponer una nota.

    El consumidor controla la cancelación y el presupuesto mediante check.
    La nota usa una plantilla del consumidor, nunca texto libre del agente.
    """
    if (
        not 1 <= len(ids) <= 30
        or len(set(ids)) != len(ids)
        or any(not re.fullmatch(r"[a-zA-Z0-9_-]{1,128}", item) for item in ids)
    ):
        raise ValueError("invalid_manifest")

    def batch(state: _State) -> _State:
        for item in state["pending_ids"][:20]:
            if check:
                check()
            measure(item)
        return {"pending_ids": state["pending_ids"][20:], "finding_ids": ()}

    def gate(state: _State) -> Literal["batch", "score"]:
        return "batch" if state["pending_ids"] else "score"

    def score(state: _State) -> _State:
        if check:
            check()
        return {"pending_ids": (), "finding_ids": finish()}

    def review(state: _State) -> _State:
        if not assisted or reviewer is None or note is None:
            return state
        offered = tuple(
            f
            for f in state["finding_ids"][:3]
            if re.fullmatch(r"[a-zA-Z0-9_:-]{1,128}", f)
        )
        if not offered:
            return state
        if check:
            check()
        try:
            decision = _DECISION.validate_python(reviewer(offered))
        except (ValueError, TypeError, OSError, RuntimeError):
            return state
        if isinstance(decision, _Inspect) and decision.finding_id in offered:
            if check:
                check()
            note(decision.finding_id)
        return state

    with tracing_context(enabled=False, parent=False):
        graph = StateGraph(_State)
        graph.add_node("batch", batch)
        graph.add_node("score", score)
        graph.add_node("review", review)
        graph.add_edge(START, "batch")
        graph.add_conditional_edges("batch", gate)
        graph.add_edge("score", "review")
        graph.add_edge("review", END)
        graph.compile().invoke(
            {"pending_ids": ids, "finding_ids": ()}, config={"recursion_limit": 6}
        )
