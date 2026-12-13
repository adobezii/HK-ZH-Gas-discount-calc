# -*- coding: utf-8 -*-

from copy import deepcopy

from gas_dashboard import (
    build_quotes,
    cnpc_direct_discount,
    default_state,
    cnpc_date_rule_label,
    gd_shell_discount,
    gd_shell_date_rule_label,
    hk_sinopec_date_rule_label,
    hk_sinopec_discount,
    load_city_snapshot,
    shell_date_rule_label,
)


def quote(quotes, station_id):
    return next(item for item in quotes if item["station_id"] == station_id)


def test_city_defaults_and_overrides():
    state = default_state()
    state["date"] = "2026-11-12"
    snapshot = deepcopy(load_city_snapshot())
    snapshot["cities"]["guangdong/zhuhai.shtml"]["p98"] = 11.0
    snapshot["cities"]["guangdong/shenzhen.shtml"]["p98"] = 12.0
    snapshot["cities"]["guangdong/guangzhou.shtml"]["p98"] = 13.0

    quotes = build_quotes(state, snapshot=snapshot)
    assert quote(quotes, "gd-shell")["city"] == "zhuhai"
    assert quote(quotes, "gd-sinopec")["city"] == "zhuhai"

    state["global_city"] = "shenzhen"
    state["gd_shell"]["city_mode"] = "override"
    state["gd_shell"]["override_city"] = "guangzhou"
    quotes = build_quotes(state, snapshot=snapshot)
    assert quote(quotes, "gd-shell")["city"] == "guangzhou"
    assert quote(quotes, "gd-sinopec")["city"] == "shenzhen"


def test_discount_rules():
    assert cnpc_direct_discount("2026-11-12") == 12.6
    assert cnpc_direct_discount("2026-11-18") == 13.9
    assert cnpc_direct_discount("2026-11-20") == 0
    assert hk_sinopec_discount("2026-11-18", "premium", False) == 13.51
    assert hk_sinopec_discount("2026-11-18", "premium", True) == 15.1
    assert hk_sinopec_discount("2026-11-21", "standard", True) == 6.61
    assert gd_shell_discount("2026-11-18") == 1.88
    assert gd_shell_discount("2026-11-21") == 0.98
    assert shell_date_rule_label("2026-11-12", "auto") == "平日日期優惠"
    assert cnpc_date_rule_label("2026-11-18", None) == "星期三直減"
    assert hk_sinopec_date_rule_label(
        "2026-11-21",
        {"discount_override": None, "member": True, "fuel": "premium"},
    ) == "週末日期優惠"
    assert gd_shell_date_rule_label("2026-11-18") == "日期優惠取較大"


def test_sinopec_payback_and_independent_toll():
    state = default_state()
    state["date"] = "2026-11-12"
    state["gd_sinopec"]["manual_price"] = 11.65
    state["gd_sinopec"]["include_toll"] = False
    quotes = build_quotes(state)
    result = quote(quotes, "gd-sinopec")
    assert abs(result["total"] - (11.65 - 2.0) * 60 * 1.08) < 1e-6
    assert {"label": "卡費回本", "value": "294L"} in result["breakdown"]

    state["gd_sinopec"]["include_toll"] = True
    quotes = build_quotes(state)
    tolled = quote(quotes, "gd-sinopec")
    assert abs(tolled["total"] - ((11.65 - 2.0) * 60 * 1.08 + 142.5 * 2 * 1.08)) < 1e-5
    assert abs(tolled["list_saving"] - 2.0 * 60 * 1.08) < 1e-6


def test_province_api_does_not_claim_city_scope():
    state = default_state()
    state["date"] = "2026-11-12"
    for key in ("gd_shell", "gd_sinopec"):
        state[key]["manual_price"] = {
            "value": 9.8,
            "scope": "province",
            "label": "廣東全省 API",
        }
    quotes = build_quotes(state)
    for key in ("gd-shell", "gd-sinopec"):
        item = quote(quotes, key)
        assert item["city"] is None
        assert item["price_scope"] == "province"
        assert item["source_label"] == "廣東全省 API"


def test_date_mode_defaults_to_automatic():
    assert default_state()["date_mode"] == "auto"


def test_golden_cases_match_cross_language_spec():
    import json
    from pathlib import Path

    golden = json.loads(
        (Path(__file__).resolve().parent / "data/golden_cases.json").read_text(encoding="utf-8")
    )
    snapshot = golden["snapshot"]
    for case in golden["cases"]:
        state = default_state()
        state["date"] = case["date"]
        state["liters"] = case["liters"]
        state["fx"] = case["fx"]
        state["global_city"] = case["globalCity"]
        state["hk_shell"].update(
            {
                "fuel": case["hkShell"]["fuel"],
                "offer_day": case["hkShell"]["offerDay"],
                "include_points": case["hkShell"]["includePoints"],
                "coupon_min": case["hkShell"]["couponMin"],
                "coupon_value": case["hkShell"]["couponValue"],
                "rebate_percent": case["hkShell"]["rebatePercent"],
            }
        )
        state["hk_caltex"].update(
            {
                "fuel": case["hkCaltex"]["fuel"],
                "card_id": case["hkCaltex"]["cardId"],
                "coupon_id": case["hkCaltex"]["couponId"],
                "rebate_percent": case["hkCaltex"]["rebatePercent"],
            }
        )
        state["gd_shell"].update(
            {
                "include_toll": case["gdShell"]["includeToll"],
                "detour_km": case["gdShell"].get("detourKm", 0),
                "consumption_per_100km": case["gdShell"].get("consumptionPer100Km", 10),
            }
        )
        quotes = build_quotes(state, snapshot=snapshot)
        for station_id, expected_total in case["expected"].items():
            actual = quote(quotes, station_id)["total"]
            assert abs(actual - expected_total) < 0.015, (
                f"{case['name']} / {station_id}: actual={actual:.4f}, expected={expected_total:.2f}"
            )
