"""Voice outcomes (task 12.2): what the pharmacist did with each spoken counter request.

A spoken request is always shown first ("heard ... understood ...") and only added when the pharmacist
agrees. Each decision is recorded: added as understood, cancelled, or another medicine chosen from the
choices (a correction), or nothing found. That gives the live rates the rollout is judged on:
how often what was understood was wrong (the correction rate) and how long a line takes.

It records no audio and no customer data: the words heard, the language, the medicine and the outcome.
It is a measurement only - nothing in selling reads it.
"""
from __future__ import annotations

import json
import statistics

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import Integer, String, delete, select
from sqlalchemy.orm import Mapped, Session, mapped_column

from ...kernel.buses import HandlerContext, HandlerResult
from ...kernel.db import Base
from ...kernel.event_store import EventRow, NewEvent

_AGG = "voice"
OUTCOMES = ("added", "cancelled", "chose_other", "not_found")
CORRECTIONS = ("cancelled", "chose_other")


class RecordOutcomeInput(BaseModel):
    model_config = ConfigDict(extra="ignore")

    utteranceId: str = Field(min_length=8, max_length=64)     # minted by the counter, so a retry is the same record
    heard: str = Field(default="", max_length=300)
    lang: str = Field(default="", max_length=10)
    outcome: str = Field(pattern="^(added|cancelled|chose_other|not_found)$")
    productId: str = Field(default="", max_length=64)          # the one added or finally chosen
    suggestedId: str = Field(default="", max_length=64)        # what the system understood first
    close: bool = False                                        # the name was only close, so it asked first
    ms: int = Field(default=0, ge=0, le=3_600_000)              # from the words appearing to the decision


class VoiceOutcomeRow(Base):
    __tablename__ = "vc_outcomes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    utterance_id: Mapped[str] = mapped_column(String, unique=True, index=True)
    at: Mapped[str] = mapped_column(String, index=True, default="")
    lang: Mapped[str] = mapped_column(String, default="")
    heard: Mapped[str] = mapped_column(String, default="")
    outcome: Mapped[str] = mapped_column(String, index=True)
    product_id: Mapped[str] = mapped_column(String, default="")
    suggested_id: Mapped[str] = mapped_column(String, default="")
    close: Mapped[int] = mapped_column(Integer, default=0)
    ms: Mapped[int] = mapped_column(Integer, default=0)


class RecordOutcomeHandler:
    name = "voice.recordOutcome"
    context = "voice"

    def handle(self, payload: dict, ctx: HandlerContext) -> HandlerResult:  # noqa: ARG002
        data = RecordOutcomeInput(**(payload or {}))
        ev = NewEvent(_AGG, data.utteranceId, "VoiceOutcomeRecorded", {
            "utteranceId": data.utteranceId, "heard": data.heard, "lang": data.lang, "outcome": data.outcome,
            "productId": data.productId, "suggestedId": data.suggestedId, "close": data.close, "ms": data.ms,
        })
        return HandlerResult(events=[ev], result={"utteranceId": data.utteranceId})


class VoiceProjector:
    name = "vc_outcomes"
    context = "voice"
    version = 1

    def handles(self, event_type: str) -> bool:
        return event_type == "VoiceOutcomeRecorded"

    def apply(self, session: Session, ev: EventRow) -> None:
        p = json.loads(ev.payload)
        if session.execute(select(VoiceOutcomeRow).where(VoiceOutcomeRow.utterance_id == p["utteranceId"])).first():
            return
        session.add(VoiceOutcomeRow(
            utterance_id=p["utteranceId"], at=ev.wall, lang=p.get("lang", ""), heard=p.get("heard", ""),
            outcome=p["outcome"], product_id=p.get("productId", ""), suggested_id=p.get("suggestedId", ""),
            close=1 if p.get("close") else 0, ms=p.get("ms", 0)))

    def reset(self, session: Session) -> None:
        session.execute(delete(VoiceOutcomeRow))


def _summary(rows: list[VoiceOutcomeRow]) -> dict:
    total = len(rows)
    count = {o: sum(1 for r in rows if r.outcome == o) for o in OUTCOMES}
    corrections = sum(count[o] for o in CORRECTIONS)
    decided = [r.ms for r in rows if r.outcome == "added" and r.ms > 0]
    return {
        "total": total, "added": count["added"], "cancelled": count["cancelled"],
        "choseOther": count["chose_other"], "notFound": count["not_found"],
        "corrections": corrections,
        "correctionRate": round(corrections / total, 4) if total else None,
        "notFoundRate": round(count["not_found"] / total, 4) if total else None,
        "neededConfirmation": sum(1 for r in rows if r.close),
        "medianMsToAdd": int(statistics.median(decided)) if decided else None,
    }


class GetVoiceMetricsQuery:
    """`voice.getMetrics {since?}` - the correction rate, the not-found rate and the typical time to add a line,
    overall and per spoken language, plus the words most often corrected (so the spellings can be fixed)."""
    name = "voice.getMetrics"

    def read(self, params: dict, session: Session) -> dict:
        stmt = select(VoiceOutcomeRow).order_by(VoiceOutcomeRow.id)
        if params.get("since"):
            stmt = stmt.where(VoiceOutcomeRow.at >= str(params["since"]))
        rows = list(session.execute(stmt).scalars())
        langs = sorted({r.lang for r in rows})
        worst: dict[str, int] = {}
        for r in rows:
            if r.outcome in CORRECTIONS and r.heard:
                worst[r.heard.lower()] = worst.get(r.heard.lower(), 0) + 1
        return {
            **_summary(rows),
            "byLanguage": {lang or "unknown": _summary([r for r in rows if r.lang == lang]) for lang in langs},
            "mostCorrected": [{"heard": h, "times": n} for h, n in sorted(worst.items(), key=lambda kv: (-kv[1], kv[0]))[:10]],
        }


def register(command_bus, query_bus, projections) -> None:  # noqa: ANN001
    command_bus.register(RecordOutcomeHandler())
    query_bus.register(GetVoiceMetricsQuery())
    projections.register(VoiceProjector())
