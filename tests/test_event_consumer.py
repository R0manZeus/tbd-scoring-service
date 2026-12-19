import pytest

pytest.importorskip("aiosqlite")
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.models import Base
from app.models.scoring import CurrencyScore, ProcessedEvent
from app.services.event_consumer import process_domain_event


@pytest.mark.asyncio
async def test_macro_cb_events_create_composite_and_dedupe():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with factory() as session:
        cb = {
            "event_id": "cb-1",
            "event_type": "centralbank.policy.updated",
            "data": {
                "currency": "USD",
                "source_date": "2026-12-01",
                "overall_cb_score": 60,
                "current_rate": 4.5,
                "rate_decision": "hold",
                "tone": "hawkish",
                "guidance": "tightening",
            },
        }
        macro = {
            "event_id": "macro-1",
            "event_type": "macro.data.updated",
            "data": {
                "currency": "USD",
                "source_date": "2026-12-02",
                "overall_macro_score": 50,
                "real_yield_10y": 1.8,
            },
        }
        await process_domain_event(session, cb)
        await session.commit()
        await process_domain_event(session, macro)
        await session.commit()
        score = await session.scalar(select(CurrencyScore).where(CurrencyScore.currency == "USD"))
        assert score is not None and score.overall_score == pytest.approx(
    round((60 * 0.5 + 50 * 0.35) / 0.85, 2)
)
        duplicate = await process_domain_event(session, macro)
        assert duplicate["duplicate"] is True
        assert (
            await session.scalar(select(ProcessedEvent).where(ProcessedEvent.event_id == "macro-1"))
            is not None
        )
    await engine.dispose()


@pytest.mark.asyncio
async def test_cot_flat_event_contract_is_accepted():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with factory() as session:
        event = {
            "event_id": "cot-1",
            "schema_version": 1,
            "currency": "USD",
            "report_date": "2026-12-04",
            "net_position": 1234,
            "net_change": 200,
            "cot_score": 65,
            "sentiment": "bullish",
        }
        result = await process_domain_event(session, event)
        await session.commit()
        assert result["component"] == "cot"
    await engine.dispose()
