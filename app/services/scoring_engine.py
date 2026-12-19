"""Pure scoring rules ported from the monolith scoring_service.py and xau_scoring.py."""

MAJOR_CURRENCIES = ["USD", "EUR", "GBP", "JPY", "AUD", "NZD", "CAD", "CHF"]
MAJOR_PAIRS = [
    ("EUR", "USD"),
    ("GBP", "USD"),
    ("USD", "JPY"),
    ("USD", "CHF"),
    ("AUD", "USD"),
    ("NZD", "USD"),
    ("USD", "CAD"),
    ("EUR", "GBP"),
    ("EUR", "JPY"),
    ("GBP", "JPY"),
    ("AUD", "JPY"),
    ("EUR", "AUD"),
    ("GBP", "AUD"),
    ("EUR", "NZD"),
    ("GBP", "NZD"),
]
MIN_DIVERGENCE_THRESHOLD = 5.0


def calculate_bias(score: float) -> tuple[str, str]:
    if score >= 70:
        return "bullish", "extreme"
    if score >= 60:
        return "bullish", "strong"
    if score >= 55:
        return "bullish", "moderate"
    if score >= 45:
        return "neutral", "weak"
    if score >= 40:
        return "bearish", "moderate"
    if score >= 30:
        return "bearish", "strong"
    return "bearish", "extreme"


def calculate_conviction(divergence: float) -> tuple[float, str]:
    score = min(100, divergence * 2)
    if divergence < MIN_DIVERGENCE_THRESHOLD:
        label = "Low"
    elif score >= 70:
        label = "Extreme"
    elif score >= 50:
        label = "High"
    elif score >= 30:
        label = "Moderate"
    else:
        label = "Low"
    return round(score, 2), label


def calculate_currency_score(cb_score: float, macro_score: float, cot_score: float | None) -> float:
    if cot_score is None:
        return (cb_score * 0.50 + macro_score * 0.35) / 0.85
    return cb_score * 0.50 + macro_score * 0.35 + cot_score * 0.15


def calculate_pair(base: float, quote: float) -> dict:
    divergence = abs(base - quote)
    conviction, label = calculate_conviction(divergence)
    bias = "neutral" if divergence < MIN_DIVERGENCE_THRESHOLD else ("long" if base > quote else "short")
    return {
        "score_divergence": round(divergence, 2),
        "conviction_score": conviction,
        "conviction_label": label,
        "bias": bias,
    }


def calculate_xau_score(
    real_yield: float | None, gold_cot_score: float | None, usd_overall_score: float | None
) -> float:
    score = 50.0
    if real_yield is not None:
        score += (2.0 - real_yield) * 20.0
    if usd_overall_score is not None:
        score += (50.0 - usd_overall_score) * 0.5
    if gold_cot_score is not None:
        score += (gold_cot_score - 50.0) * 0.4
    return max(-1000.0, min(1000.0, score))
