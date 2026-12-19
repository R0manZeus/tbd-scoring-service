import pytest

from app.services.scoring_engine import (
    calculate_bias,
    calculate_currency_score,
    calculate_pair,
    calculate_xau_score,
)


def test_bias_thresholds():
    assert calculate_bias(70) == ("bullish", "extreme")
    assert calculate_bias(50) == ("neutral", "weak")
    assert calculate_bias(29) == ("bearish", "extreme")


def test_composite_weights_and_missing_cot():
    assert calculate_currency_score(60, 50, 40) == pytest.approx(53.5)
    assert calculate_currency_score(60, 50, None) == pytest.approx(55.88235294)


def test_pair_neutral_threshold():
    assert calculate_pair(52, 49)["bias"] == "neutral"
    assert calculate_pair(60, 40)["bias"] == "long"


def test_xau_formula():
    assert calculate_xau_score(2.0, 50, 50) == pytest.approx(50.0)
