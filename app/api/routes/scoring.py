import httpx
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import Principal, get_current_user, require_not_free
from app.core.config import get_settings
from app.core.database import get_session
from app.models.scoring import ComponentSnapshot, CurrencyScore, PairAnalysis, PairScore, XauScore

router = APIRouter(tags=["Scoring and analytics"])


@router.get("/currency/scores")
@router.get("/currency")
async def currency_scores(
    _: Principal = Depends(get_current_user), session: AsyncSession = Depends(get_session)
):
    rows = (
        await session.scalars(
            select(CurrencyScore).order_by(CurrencyScore.score_date.desc(), CurrencyScore.currency)
        )
    ).all()
    latest = {}
    for row in rows:
        latest.setdefault(row.currency, row)
    visible = list(latest.values())
    if _.plan == "free" and not _.is_admin:
        visible = [r for r in visible if r.currency in {"USD", "GBP"}]
    return [
        {
            "currency": r.currency,
            "overall_score": r.overall_score,
            "cb_score": r.cb_score,
            "macro_score": r.macro_score,
            "cot_score": r.cot_score,
            "bias": r.bias,
            "bias_strength": r.bias_strength,
            "score_date": r.score_date,
        }
        for r in visible
    ]


@router.get("/pairs/scores")
@router.get("/pairs")
async def pair_scores(_: Principal = Depends(require_not_free), session: AsyncSession = Depends(get_session)):
    rows = (await session.scalars(select(PairScore).order_by(PairScore.score_date.desc()))).all()
    latest = {}
    for r in rows:
        latest.setdefault(r.pair, r)
    return {
        "pairs": [
            {
                "pair": r.pair,
                "base_currency": r.base_currency,
                "quote_currency": r.quote_currency,
                "score_divergence": r.score_divergence,
                "conviction_score": r.conviction_score,
                "conviction_label": r.conviction_label,
                "bias": r.bias,
                "score_date": r.score_date,
            }
            for r in latest.values()
        ]
    }


@router.get("/xau/score")
async def xau_score(_: Principal = Depends(require_not_free), session: AsyncSession = Depends(get_session)):
    r = await session.scalar(select(XauScore).order_by(XauScore.score_date.desc()).limit(1))
    if not r:
        raise HTTPException(404, "No XAU score yet")
    return {
        "overall_score": r.overall_score,
        "bias": r.bias,
        "bias_strength": r.bias_strength,
        "real_yield": r.real_yield,
        "gold_cot_score": r.gold_cot_score,
        "usd_overall_score": r.usd_overall_score,
        "score_date": r.score_date,
    }


@router.get("/currency/scores/{currency}")
async def currency_score(
    currency: str,
    principal: Principal = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    currency = currency.upper()
    if currency not in {"USD", "EUR", "GBP", "JPY", "AUD", "NZD", "CAD", "CHF"}:
        raise HTTPException(400, "Unsupported currency")
    if principal.plan == "free" and not principal.is_admin and currency not in {"USD", "GBP"}:
        raise HTTPException(403, "Upgrade required")
    row = await session.scalar(
        select(CurrencyScore)
        .where(CurrencyScore.currency == currency)
        .order_by(CurrencyScore.score_date.desc())
        .limit(1)
    )
    if not row:
        raise HTTPException(404, f"No score found for {currency}")
    return {
        "currency": row.currency,
        "overall_score": row.overall_score,
        "cb_score": row.cb_score,
        "macro_score": row.macro_score,
        "cot_score": row.cot_score,
        "bias": row.bias,
        "bias_strength": row.bias_strength,
        "score_date": row.score_date,
    }


@router.get("/currency/history/{currency}")
async def currency_history(
    currency: str,
    limit: int = Query(30, ge=1, le=365),
    _: Principal = Depends(require_not_free),
    session: AsyncSession = Depends(get_session),
):
    currency = currency.upper()
    if currency not in {"USD", "EUR", "GBP", "JPY", "AUD", "NZD", "CAD", "CHF"}:
        raise HTTPException(400, "Unsupported currency")
    rows = (
        await session.scalars(
            select(CurrencyScore)
            .where(CurrencyScore.currency == currency)
            .order_by(CurrencyScore.score_date.desc())
            .limit(limit)
        )
    ).all()
    return {
        "currency": currency,
        "history": [
            {
                "score_date": r.score_date,
                "overall_score": r.overall_score,
                "cb_score": r.cb_score,
                "macro_score": r.macro_score,
                "cot_score": r.cot_score,
                "bias": r.bias,
                "bias_strength": r.bias_strength,
            }
            for r in rows
        ],
    }


@router.get("/currency/drivers/{currency}")
async def score_drivers(
    currency: str, _: Principal = Depends(require_not_free), session: AsyncSession = Depends(get_session)
):
    currency = currency.upper()
    if currency not in {"USD", "EUR", "GBP", "JPY", "AUD", "NZD", "CAD", "CHF"}:
        raise HTTPException(400, "Unsupported currency")
    rows = (
        await session.scalars(
            select(CurrencyScore)
            .where(CurrencyScore.currency == currency)
            .order_by(CurrencyScore.score_date.desc())
            .limit(2)
        )
    ).all()
    if len(rows) < 2:
        return {
            "currency": currency,
            "score_delta": None,
            "message": "Not enough history yet to compare",
            "drivers": [],
        }
    latest, previous = rows[0], rows[1]
    drivers = []
    for component in ("macro", "cb", "cot"):
        snapshots = (
            await session.scalars(
                select(ComponentSnapshot)
                .where(ComponentSnapshot.component == component, ComponentSnapshot.currency == currency)
                .order_by(ComponentSnapshot.source_date.desc())
                .limit(2)
            )
        ).all()
        if not snapshots:
            continue
        payload = snapshots[0].payload
        if component == "macro" and payload.get("macro_driver"):
            drivers.append(payload["macro_driver"])
        elif component == "cb":
            tone = payload.get("tone")
            decision = payload.get("rate_decision")
            if tone:
                drivers.append(f"Central-bank guidance is {tone}")
            if decision in {"hike", "cut"}:
                drivers.append(f"Central bank {decision}d rates")
        elif component == "cot":
            change = payload.get("net_change")
            if change is not None and change != 0:
                drivers.append(
                    "Institutional positioning turned more bullish"
                    if change > 0
                    else "Institutional positioning turned more bearish"
                )
    return {
        "currency": currency,
        "score_delta": round(latest.overall_score - previous.overall_score, 2),
        "previous_score": previous.overall_score,
        "current_score": latest.overall_score,
        "previous_date": previous.score_date,
        "current_date": latest.score_date,
        "drivers": drivers,
    }


@router.get("/currency/rankings")
async def currency_rankings(
    _: Principal = Depends(require_not_free), session: AsyncSession = Depends(get_session)
):
    rows = (
        await session.scalars(
            select(CurrencyScore).order_by(
                CurrencyScore.score_date.desc(), CurrencyScore.overall_score.desc()
            )
        )
    ).all()
    latest = {}
    for r in rows:
        latest.setdefault(r.currency, r)
    return sorted(
        [
            {
                "currency": r.currency,
                "overall_score": r.overall_score,
                "bias": r.bias,
                "bias_strength": r.bias_strength,
                "score_date": r.score_date,
            }
            for r in latest.values()
        ],
        key=lambda x: x["overall_score"],
        reverse=True,
    )


@router.get("/pairs/compare/{base}/{quote}")
async def compare_pair(
    base: str,
    quote: str,
    _: Principal = Depends(require_not_free),
    session: AsyncSession = Depends(get_session),
):
    base = base.upper()
    quote = quote.upper()
    if (
        base not in {"USD", "EUR", "GBP", "JPY", "AUD", "NZD", "CAD", "CHF"}
        or quote not in {"USD", "EUR", "GBP", "JPY", "AUD", "NZD", "CAD", "CHF"}
        or base == quote
    ):
        raise HTTPException(400, "Both currencies must be different major currencies")
    rows = (
        await session.scalars(
            select(CurrencyScore)
            .where(CurrencyScore.currency.in_([base, quote]))
            .order_by(CurrencyScore.score_date.desc())
        )
    ).all()
    latest = {}
    for r in rows:
        latest.setdefault(r.currency, r)
    if base not in latest or quote not in latest:
        raise HTTPException(404, "Score not found for one or both currencies")
    b, q = latest[base], latest[quote]
    divergence = abs(b.overall_score - q.overall_score)
    pair_values = __import__("app.services.scoring_engine", fromlist=["calculate_pair"]).calculate_pair(
        b.overall_score, q.overall_score
    )
    return {
        "pair": f"{base}/{quote}",
        "base": {
            "currency": base,
            "overall_score": b.overall_score,
            "cb_score": b.cb_score,
            "macro_score": b.macro_score,
            "cot_score": b.cot_score,
            "bias": b.bias,
            "bias_strength": b.bias_strength,
        },
        "quote": {
            "currency": quote,
            "overall_score": q.overall_score,
            "cb_score": q.cb_score,
            "macro_score": q.macro_score,
            "cot_score": q.cot_score,
            "bias": q.bias,
            "bias_strength": q.bias_strength,
        },
        "divergence": round(divergence, 2),
        "conviction_label": pair_values["conviction_label"],
        "bias": pair_values["bias"],
    }


@router.get("/pairs/top")
async def top_pairs(_: Principal = Depends(require_not_free), session: AsyncSession = Depends(get_session)):
    rows = (
        await session.scalars(
            select(PairScore).order_by(PairScore.score_date.desc(), PairScore.conviction_score.desc())
        )
    ).all()
    seen = set()
    top = []
    for r in rows:
        if r.pair in seen:
            continue
        seen.add(r.pair)
        top.append(
            {
                "pair": r.pair,
                "base_currency": r.base_currency,
                "quote_currency": r.quote_currency,
                "score_divergence": r.score_divergence,
                "conviction_score": r.conviction_score,
                "conviction_label": r.conviction_label,
                "bias": r.bias,
                "score_date": r.score_date,
            }
        )
        if len(top) == 3:
            break
    return {"top_pairs": top}


@router.put("/pairs/{pair:path}/analysis")
async def save_analysis(
    pair: str,
    payload: dict,
    principal: Principal = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    if not principal.is_admin:
        raise HTTPException(403, "Admin access required")
    analysis = str(payload.get("analysis", "")).strip()
    if not analysis:
        raise HTTPException(422, "analysis is required")
    r = await session.get(PairAnalysis, pair.upper())
    if r is None:
        r = PairAnalysis(
            pair=pair.upper(),
            analysis=analysis,
            base_score=float(payload["base_score"]),
            quote_score=float(payload["quote_score"]),
        )
        session.add(r)
    else:
        r.analysis = analysis
        r.base_score = float(payload["base_score"])
        r.quote_score = float(payload["quote_score"])
    await session.commit()
    return {"success": True, "pair": r.pair}


@router.get("/pairs/analysis/{base}/{quote}")
async def get_pair_analysis(
    base: str,
    quote: str,
    principal: Principal = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Generate/cache pair analysis using only locally consumed event snapshots."""
    from app.services.scoring_engine import calculate_pair

    base, quote = base.upper(), quote.upper()
    if quote not in {"USD", "EUR", "GBP", "JPY", "AUD", "NZD", "CAD", "CHF"} or base not in {
        "XAU",
        "USD",
        "EUR",
        "GBP",
        "JPY",
        "AUD",
        "NZD",
        "CAD",
        "CHF",
    }:
        raise HTTPException(400, "Unsupported pair")
    if base == quote:
        raise HTTPException(400, "Base and quote must differ")
    from app.models.scoring import CurrencyScore, XauScore

    if base == "XAU":
        base_score_row = await session.scalar(select(XauScore).order_by(XauScore.score_date.desc()).limit(1))
        quote_score_row = await session.scalar(
            select(CurrencyScore)
            .where(CurrencyScore.currency == quote)
            .order_by(CurrencyScore.score_date.desc())
            .limit(1)
        )
        if not base_score_row or not quote_score_row:
            return {
                "pair": f"{base}/{quote}",
                "analysis": None,
                "message": "Not enough data yet for this pair",
            }
        base_score = base_score_row.overall_score
        quote_score = quote_score_row.overall_score
    else:
        rows = (
            await session.scalars(
                select(CurrencyScore)
                .where(CurrencyScore.currency.in_([base, quote]))
                .order_by(CurrencyScore.score_date.desc())
            )
        ).all()
        latest = {}
        for row in rows:
            latest.setdefault(row.currency, row)
        if base not in latest or quote not in latest:
            return {
                "pair": f"{base}/{quote}",
                "analysis": None,
                "message": "Not enough data yet for this pair",
            }
        base_score_row, quote_score_row = latest[base], latest[quote]
        base_score, quote_score = base_score_row.overall_score, quote_score_row.overall_score

    values = calculate_pair(base_score, quote_score)
    pair = f"{base}/{quote}"
    existing = await session.get(PairAnalysis, pair)
    if (
        existing
        and abs(base_score - existing.base_score) < 1.0
        and abs(quote_score - existing.quote_score) < 1.0
    ):
        return {"pair": pair, "analysis": existing.analysis}
    pair_data = {
        "pair": pair,
        "base_currency": base,
        "quote_currency": quote,
        "bias": values["bias"],
        "conviction_label": values["conviction_label"],
        "conviction_score": values["conviction_score"],
        "score_divergence": values["score_divergence"],
    }

    async def component_data(currency: str, score_row) -> dict:
        result = {
            "overall_score": score_row.overall_score,
            "cb_score": score_row.cb_score,
            "macro_score": score_row.macro_score,
            "cot_score": score_row.cot_score,
        }
        for component in ("cb", "macro", "cot"):
            snap = await session.scalar(
                select(ComponentSnapshot)
                .where(ComponentSnapshot.component == component, ComponentSnapshot.currency == currency)
                .order_by(ComponentSnapshot.source_date.desc())
                .limit(1)
            )
            if not snap:
                continue
            data = snap.payload
            if component == "cb":
                result.update(
                    {
                        "current_rate": data.get("current_rate"),
                        "tone": data.get("tone"),
                        "guidance": data.get("guidance"),
                        "cb_source_date": str(snap.source_date),
                    }
                )
            elif component == "macro":
                result.update(
                    {
                        "cpi": data.get("cpi"),
                        "gdp_growth": data.get("gdp_growth"),
                        "unemployment": data.get("unemployment"),
                        "macro_source_date": str(snap.source_date),
                    }
                )
        return result

    if base == "XAU":
        xau_row = base_score_row
        usd_data = await component_data("USD", quote_score_row)
        payload = {
            "pair_data": pair_data,
            "xau_data": {
                "overall_score": xau_row.overall_score,
                "real_yield": xau_row.real_yield,
                "gold_cot_score": xau_row.gold_cot_score,
                "usd_overall_score": xau_row.usd_overall_score,
            },
            "usd_data": usd_data,
        }
        method = "internal/v1/analyze/xau"
    else:
        payload = {
            "pair_data": pair_data,
            "base_data": await component_data(base, base_score_row),
            "quote_data": await component_data(quote, quote_score_row),
        }
        method = "internal/v1/analyze/pair"
    settings = get_settings()
    url = f"http://{settings.dapr_host}:{settings.dapr_http_port}/v1.0/invoke/{settings.gemini_app_id}/method/{method}"
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.post(url, json=payload)
            response.raise_for_status()
            analysis = (response.json().get("analysis") or "").strip()
        if not analysis:
            raise ValueError("Gemini returned empty analysis")
        if existing is None:
            existing = PairAnalysis(
                pair=pair, analysis=analysis, base_score=base_score, quote_score=quote_score
            )
            session.add(existing)
        else:
            existing.analysis = analysis
            existing.base_score = base_score
            existing.quote_score = quote_score
        await session.commit()
        return {"pair": pair, "analysis": analysis}
    except Exception:
        if existing:
            return {"pair": pair, "analysis": existing.analysis, "stale": True}
        return {"pair": pair, "analysis": None, "message": "Analysis is temporarily unavailable"}
