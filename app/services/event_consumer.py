
"""Idempotent Dapr event consumer. Upstream scores are copied as snapshots, never queried cross-database."""

from datetime import UTC, date, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.scoring import ComponentSnapshot, ProcessedEvent
from app.services.scoring_engine import (
    MAJOR_CURRENCIES,
    MAJOR_PAIRS,
    calculate_bias,
    calculate_currency_score,
    calculate_pair,
    calculate_xau_score,
)

EVENT_MAP = {
    "macro.data.updated": "macro",
    "centralbank.policy.updated": "cb",
    "cot.positioning.updated": "cot",
}


async def process_domain_event(session: AsyncSession, envelope: dict) -> dict:
    """Process direct domain events, Dapr CloudEvents, and flat COT events."""

    if not isinstance(envelope, dict):
        return {"status": "DROP", "reason": "invalid event"}

    # Direct Macro/CB domain-event envelope.
    if "event_type" in envelope and "data" in envelope:
        body = envelope

    # Dapr CloudEvent wrapping a domain-event envelope.
    elif (
        isinstance(envelope.get("data"), dict)
        and "event_type" in envelope["data"]
        and "data" in envelope["data"]
    ):
        body = envelope["data"]

    # Flat COT event contract, either direct or Dapr-wrapped.
    elif isinstance(envelope.get("data"), dict):
        body = envelope["data"]
    else:
        body = envelope

    if "event_type" in body and "data" in body:
        event_id = body["event_id"]
        event_type = body["event_type"]
        data = body["data"]
    else:
        event_id = body["event_id"]
        event_type = "cot.positioning.updated"
        data = body

    if event_type not in EVENT_MAP:
        return {"status": "DROP", "reason": "unsupported event"}

    if await session.get(ProcessedEvent, event_id):
        return {"status": "SUCCESS", "duplicate": True}

    component = EVENT_MAP[event_type]
    currency = data["currency"].upper()
    source_date = date.fromisoformat(
        data.get("source_date") or data.get("report_date")
    )

    score_field = {
        "macro": "overall_macro_score",
        "cb": "overall_cb_score",
        "cot": "cot_score",
    }[component]

    score = float(data[score_field])

    row = await session.scalar(
        select(ComponentSnapshot).where(
            ComponentSnapshot.component == component,
            ComponentSnapshot.currency == currency,
            ComponentSnapshot.source_date == source_date,
        )
    )

    if row is None:
        row = ComponentSnapshot(
            component=component,
            currency=currency,
            source_date=source_date,
            score=score,
            payload=data,
            event_id=event_id,
        )
        session.add(row)
    else:
        row.score = score
        row.payload = data
        row.event_id = event_id
        row.updated_at = datetime.now(UTC)

    session.add(
        ProcessedEvent(event_id=event_id, event_type=event_type)
    )
    await session.flush()

    if currency in MAJOR_CURRENCIES:
        await recompute_currency(session, currency)
        if currency == "USD":
            await recompute_xau(session)
    elif currency == "XAU":
        await recompute_xau(session)

    return {
        "status": "SUCCESS",
        "currency": currency,
        "component": component,
    }


async def latest_component(session, component, currency):
    return await session.scalar(
        select(ComponentSnapshot)
        .where(
            ComponentSnapshot.component == component,
            ComponentSnapshot.currency == currency,
        )
        .order_by(ComponentSnapshot.source_date.desc())
        .limit(1)
    )


async def recompute_currency(session: AsyncSession, currency: str):
    cb = await latest_component(session, "cb", currency)
    macro = await latest_component(session, "macro", currency)
    cot = await latest_component(session, "cot", currency)

    if not cb or not macro:
        return None

    score = calculate_currency_score(
        cb.score,
        macro.score,
        cot.score if cot else None,
    )
    bias, strength = calculate_bias(score)
    today = date.today()

    from app.models.scoring import CurrencyScore

    row = await session.scalar(
        select(CurrencyScore).where(
            CurrencyScore.currency == currency,
            CurrencyScore.score_date == today,
        )
    )

    if row is None:
        row = CurrencyScore(
            currency=currency,
            score_date=today,
            cb_score=cb.score,
            macro_score=macro.score,
            overall_score=score,
            bias=bias,
            bias_strength=strength,
        )
        session.add(row)

    row.cb_score = cb.score
    row.macro_score = macro.score
    row.cot_score = cot.score if cot else None
    row.overall_score = round(score, 2)
    row.bias = bias
    row.bias_strength = strength

    await session.flush()

    scores = {
        r.currency: r
        for r in (
            await session.scalars(
                select(CurrencyScore).where(
                    CurrencyScore.score_date == today
                )
            )
        ).all()
    }

    from app.models.scoring import PairScore

    for base, quote in MAJOR_PAIRS:
        if base not in scores or quote not in scores:
            continue

        values = calculate_pair(
            scores[base].overall_score,
            scores[quote].overall_score,
        )
        pair = f"{base}/{quote}"

        pr = await session.scalar(
            select(PairScore).where(
                PairScore.pair == pair,
                PairScore.score_date == today,
            )
        )

        if pr is None:
            pr = PairScore(
                pair=pair,
                base_currency=base,
                quote_currency=quote,
                score_date=today,
                **values,
            )
            session.add(pr)
        else:
            pr.score_divergence = values["score_divergence"]
            pr.conviction_score = values["conviction_score"]
            pr.conviction_label = values["conviction_label"]
            pr.bias = values["bias"]

    await session.flush()
    return row


async def recompute_xau(session: AsyncSession):
    from app.models.scoring import CurrencyScore, PairScore, XauScore

    gold = await latest_component(session, "cot", "XAU")
    macro = await latest_component(session, "macro", "USD")

    usd = await session.scalar(
        select(CurrencyScore)
        .where(CurrencyScore.currency == "USD")
        .order_by(CurrencyScore.score_date.desc())
        .limit(1)
    )

    if not usd:
        return None

    real_yield = (
        float(macro.payload["real_yield_10y"])
        if macro and macro.payload.get("real_yield_10y") is not None
        else None
    )

    overall = calculate_xau_score(
        real_yield,
        gold.score if gold else None,
        usd.overall_score,
    )
    bias, strength = calculate_bias(overall)
    today = date.today()

    row = await session.scalar(
        select(XauScore).where(XauScore.score_date == today)
    )

    if row is None:
        row = XauScore(
            score_date=today,
            overall_score=overall,
            bias=bias,
            bias_strength=strength,
        )
        session.add(row)

    row.real_yield = real_yield
    row.gold_cot_score = gold.score if gold else None
    row.usd_overall_score = usd.overall_score
    row.overall_score = round(overall, 2)
    row.bias = bias
    row.bias_strength = strength

    values = calculate_pair(overall, usd.overall_score)

    pair = await session.scalar(
        select(PairScore).where(
            PairScore.pair == "XAU/USD",
            PairScore.score_date == today,
        )
    )

    if pair is None:
        session.add(
            PairScore(
                pair="XAU/USD",
                base_currency="XAU",
                quote_currency="USD",
                score_date=today,
                **values,
            )
        )
    else:
        pair.score_divergence = values["score_divergence"]
        pair.conviction_score = values["conviction_score"]
        pair.conviction_label = values["conviction_label"]
        pair.bias = values["bias"]

    await session.flush()
    return row
