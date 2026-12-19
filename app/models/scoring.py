from datetime import UTC, date, datetime

from sqlalchemy import JSON, Date, DateTime, Float, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models import Base


class ComponentSnapshot(Base):
    __tablename__ = "component_snapshots"
    __table_args__ = (
        UniqueConstraint("component", "currency", "source_date", name="uq_component_currency_date"),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    component: Mapped[str] = mapped_column(String(12), nullable=False, index=True)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, index=True)
    source_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    score: Mapped[float] = mapped_column(Float, nullable=False)
    payload: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    event_id: Mapped[str] = mapped_column(String(80), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False
    )


class ProcessedEvent(Base):
    __tablename__ = "processed_events"
    event_id: Mapped[str] = mapped_column(String(80), primary_key=True)
    event_type: Mapped[str] = mapped_column(String(160), nullable=False)
    processed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False
    )


class CurrencyScore(Base):
    __tablename__ = "currency_scores"
    __table_args__ = (UniqueConstraint("currency", "score_date", name="uq_currency_score_date"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, index=True)
    score_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    cb_score: Mapped[float] = mapped_column(Float, nullable=False)
    macro_score: Mapped[float] = mapped_column(Float, nullable=False)
    cot_score: Mapped[float | None] = mapped_column(Float)
    overall_score: Mapped[float] = mapped_column(Float, nullable=False)
    bias: Mapped[str] = mapped_column(String(16), nullable=False)
    bias_strength: Mapped[str] = mapped_column(String(16), nullable=False)
    score_timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False
    )


class PairScore(Base):
    __tablename__ = "pair_scores"
    __table_args__ = (UniqueConstraint("pair", "score_date", name="uq_pair_score_date"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    pair: Mapped[str] = mapped_column(String(12), nullable=False, index=True)
    base_currency: Mapped[str] = mapped_column(String(3), nullable=False)
    quote_currency: Mapped[str] = mapped_column(String(3), nullable=False)
    score_divergence: Mapped[float] = mapped_column(Float, nullable=False)
    conviction_score: Mapped[float] = mapped_column(Float, nullable=False)
    conviction_label: Mapped[str] = mapped_column(String(16), nullable=False)
    bias: Mapped[str] = mapped_column(String(12), nullable=False)
    score_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)


class XauScore(Base):
    __tablename__ = "xau_scores"
    __table_args__ = (UniqueConstraint("score_date", name="uq_xau_score_date"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    score_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    real_yield: Mapped[float | None] = mapped_column(Float)
    gold_cot_score: Mapped[float | None] = mapped_column(Float)
    usd_overall_score: Mapped[float | None] = mapped_column(Float)
    overall_score: Mapped[float] = mapped_column(Float, nullable=False)
    bias: Mapped[str] = mapped_column(String(16), nullable=False)
    bias_strength: Mapped[str] = mapped_column(String(16), nullable=False)


class PairAnalysis(Base):
    __tablename__ = "pair_analysis"
    pair: Mapped[str] = mapped_column(String(12), primary_key=True)
    analysis: Mapped[str] = mapped_column(Text, nullable=False)
    base_score: Mapped[float] = mapped_column(Float, nullable=False)
    quote_score: Mapped[float] = mapped_column(Float, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False
    )
