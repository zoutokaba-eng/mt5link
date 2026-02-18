#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
OrderBook Validator - MT5LINK
====================================
EA出力のオーダーブックJSONを検証し、DB投入可能な形に正規化

必須フィールド:
    - event_time: イベント発生時刻
    - symbol: 通貨ペア
    - best_bid_price: ベストビッド価格
    - best_ask_price: ベストアスク価格
    - best_bid_volume: ベストビッドボリューム
    - best_ask_volume: ベストアスクボリューム
    - bid_levels: ビッドレベル配列
    - ask_levels: アスクレベル配列
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any


REQUIRED_TOP_KEYS = {
    "event_time",
    "symbol",
    "best_bid_price",
    "best_ask_price",
    "best_bid_volume",
    "best_ask_volume",
    "bid_levels",
    "ask_levels",
}

LEVEL_REQUIRED_KEYS = {"price", "volume"}


def _to_utc_dt(value: Any) -> datetime:
    """
    Parse datetime from:
      - ISO8601 string (e.g. '2026-02-18T12:34:56.789Z')
      - epoch seconds (int/float)
      - datetime object
    Return timezone-aware UTC datetime.
    """
    if isinstance(value, datetime):
        dt = value
    elif isinstance(value, (int, float)):
        dt = datetime.fromtimestamp(value, tz=timezone.utc)
    elif isinstance(value, str):
        s = value.strip().replace("Z", "+00:00")
        dt = datetime.fromisoformat(s)
    else:
        raise ValueError(f"event_time format not supported: {type(value)}")

    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _to_float(v: Any, field_name: str) -> float:
    """Convert value to float with error handling"""
    try:
        return float(v)
    except Exception as e:
        raise ValueError(f"{field_name} must be numeric: {v}") from e


def _validate_levels(levels: Any, side: str) -> list[dict[str, float]]:
    """
    Validate orderbook side levels:
      levels = [{"price": 150.123, "volume": 2.5}, ...]
    
    Args:
        levels: レベル配列
        side: "bid_levels" または "ask_levels"
    
    Returns:
        検証済みのレベル配列
    
    Raises:
        ValueError: 検証エラー
    """
    if not isinstance(levels, list):
        raise ValueError(f"{side} must be a list")

    out: list[dict[str, float]] = []
    for i, lv in enumerate(levels):
        if not isinstance(lv, dict):
            raise ValueError(f"{side}[{i}] must be object")
        missing = LEVEL_REQUIRED_KEYS - set(lv.keys())
        if missing:
            raise ValueError(f"{side}[{i}] missing keys: {sorted(missing)}")

        price = _to_float(lv["price"], f"{side}[{i}].price")
        volume = _to_float(lv["volume"], f"{side}[{i}].volume")
        if price <= 0:
            raise ValueError(f"{side}[{i}].price must be > 0")
        if volume < 0:
            raise ValueError(f"{side}[{i}].volume must be >= 0")
        out.append({"price": price, "volume": volume})

    return out


def _calc_imbalance_ratio(best_bid_volume: float, best_ask_volume: float) -> float | None:
    """
    Calculate order book imbalance ratio.
    
    Formula: (bid_volume - ask_volume) / (bid_volume + ask_volume)
    
    Returns:
        -1.0 to 1.0 (positive = bid dominant, negative = ask dominant)
        None if denominator is zero
    """
    denom = best_bid_volume + best_ask_volume
    if denom <= 0:
        return None
    return (best_bid_volume - best_ask_volume) / denom


def validate_and_normalize_orderbook_payload(
    raw: dict[str, Any],
    *,
    source_id: str = "ea_orderbook_exporter",
    data_type: str = "orderbook_snapshot",
) -> dict[str, Any]:
    """
    Validate EA orderbook payload and normalize it for DB insert into mt5_advanced_data.
    
    Args:
        raw: EA出力の生JSONデータ
        source_id: データソースID（デフォルト: "ea_orderbook_exporter"）
        data_type: データタイプ（デフォルト: "orderbook_snapshot"）
    
    Returns:
        DB投入用の正規化されたデータ:
        {
            "event_time": datetime(UTC),
            "symbol": "USDJPY",
            "data_type": "orderbook_snapshot",
            "source_id": "ea_orderbook_exporter",
            "payload_json": {...normalized...},
        }
    
    Raises:
        ValueError: 検証エラー
    
    Example:
        >>> sample = {
        ...     "event_time": "2026-02-18T12:34:56.789Z",
        ...     "symbol": "USDJPY",
        ...     "best_bid_price": 150.123,
        ...     "best_ask_price": 150.125,
        ...     "best_bid_volume": 8.2,
        ...     "best_ask_volume": 7.1,
        ...     "bid_levels": [{"price": 150.123, "volume": 8.2}],
        ...     "ask_levels": [{"price": 150.125, "volume": 7.1}],
        ... }
        >>> row = validate_and_normalize_orderbook_payload(sample)
        >>> row["symbol"]
        'USDJPY'
    """
    if not isinstance(raw, dict):
        raise ValueError("payload must be dict")

    missing = REQUIRED_TOP_KEYS - set(raw.keys())
    if missing:
        raise ValueError(f"missing required keys: {sorted(missing)}")

    event_time = _to_utc_dt(raw["event_time"])
    symbol = str(raw["symbol"]).strip().upper()

    if not symbol:
        raise ValueError("symbol must not be empty")

    best_bid_price = _to_float(raw["best_bid_price"], "best_bid_price")
    best_ask_price = _to_float(raw["best_ask_price"], "best_ask_price")
    best_bid_volume = _to_float(raw["best_bid_volume"], "best_bid_volume")
    best_ask_volume = _to_float(raw["best_ask_volume"], "best_ask_volume")

    if best_bid_price <= 0 or best_ask_price <= 0:
        raise ValueError("best bid/ask price must be > 0")
    if best_bid_volume < 0 or best_ask_volume < 0:
        raise ValueError("best bid/ask volume must be >= 0")
    if best_ask_price < best_bid_price:
        raise ValueError("best_ask_price must be >= best_bid_price")

    bid_levels = _validate_levels(raw["bid_levels"], "bid_levels")
    ask_levels = _validate_levels(raw["ask_levels"], "ask_levels")

    spread_points = raw.get("spread_points")
    if spread_points is None:
        # simple derived spread in raw price unit
        spread_points = best_ask_price - best_bid_price
    spread_points = _to_float(spread_points, "spread_points")

    imbalance_ratio = raw.get("imbalance_ratio")
    if imbalance_ratio is None:
        imbalance_ratio = _calc_imbalance_ratio(best_bid_volume, best_ask_volume)
    elif imbalance_ratio is not None:
        imbalance_ratio = _to_float(imbalance_ratio, "imbalance_ratio")

    normalized_payload = {
        "best_bid_price": best_bid_price,
        "best_ask_price": best_ask_price,
        "best_bid_volume": best_bid_volume,
        "best_ask_volume": best_ask_volume,
        "bid_levels": bid_levels,
        "ask_levels": ask_levels,
        "spread_points": spread_points,
        "imbalance_ratio": imbalance_ratio,
    }

    return {
        "event_time": event_time,
        "symbol": symbol,
        "data_type": data_type,
        "source_id": source_id,
        "payload_json": normalized_payload,
    }


# ============================================================
# テスト用サンプルデータ
# ============================================================

def get_sample_orderbook() -> dict[str, Any]:
    """テスト用のサンプルオーダーブックデータを返す"""
    return {
        "event_time": "2026-02-18T12:34:56.789Z",
        "symbol": "USDJPY",
        "best_bid_price": 150.123,
        "best_ask_price": 150.125,
        "best_bid_volume": 8.2,
        "best_ask_volume": 7.1,
        "bid_levels": [
            {"price": 150.123, "volume": 8.2},
            {"price": 150.120, "volume": 12.5},
            {"price": 150.115, "volume": 15.0},
        ],
        "ask_levels": [
            {"price": 150.125, "volume": 7.1},
            {"price": 150.128, "volume": 10.3},
            {"price": 150.130, "volume": 14.8},
        ],
    }


if __name__ == "__main__":
    # 動作確認
    import json
    
    print("=" * 60)
    print("OrderBook Validator - 動作確認")
    print("=" * 60)
    
    sample = get_sample_orderbook()
    print("\n📥 入力サンプル:")
    print(json.dumps(sample, indent=2, ensure_ascii=False))
    
    try:
        validated = validate_and_normalize_orderbook_payload(sample)
        print("\n✅ 検証成功！")
        print("\n📤 正規化後のデータ:")
        print(f"  event_time: {validated['event_time']}")
        print(f"  symbol: {validated['symbol']}")
        print(f"  data_type: {validated['data_type']}")
        print(f"  source_id: {validated['source_id']}")
        print(f"\n  payload_json:")
        print(json.dumps(validated['payload_json'], indent=4, ensure_ascii=False))
        
    except ValueError as e:
        print(f"\n❌ 検証エラー: {e}")
