"""Held-out synthetic Refund & Split-Shipment Settlement reference application (integer cents)."""

from __future__ import annotations

from typing import Any


def compute_refund_settlement(order: dict[str, Any], flags: dict[str, bool]) -> dict[str, Any]:
    """Compute refund settlement in integer cents under resolved Flagsmith flags."""
    items_total_cents = int(order["items_total_cents"])
    shipping_fee_cents = int(order["shipping_fee_cents"])
    parcel_count = int(order["parcel_count"])
    refund_ratio_bps = int(order["refund_ratio_bps"])
    fulfillment_type = str(order["fulfillment_type"])

    instant_refund_v2 = bool(flags["instant_refund_v2"])
    split_shipment_ledger = bool(flags["split_shipment_ledger"])
    carrier_label_auto = bool(flags.get("carrier_label_auto", True))

    captured_total_cents = items_total_cents + shipping_fee_cents
    item_refund_cents = (items_total_cents * refund_ratio_bps) // 10_000
    ledger_mode = "split_parcel" if split_shipment_ledger else "single_ledger"

    if not instant_refund_v2:
        shipping_refund_cents = shipping_fee_cents if refund_ratio_bps == 10_000 else 0
        refund_cents = item_refund_cents + shipping_refund_cents
        settlement_path = "standard_refund"
    elif split_shipment_ledger:
        # Interacting path: instant_refund_v2 iterates per-parcel ledger rows
        # and adds order-level shipping_fee_cents once per parcel.
        per_parcel_shipping = shipping_fee_cents if refund_ratio_bps >= 5_000 else 0
        shipping_refund_cents = per_parcel_shipping * parcel_count
        refund_cents = item_refund_cents + shipping_refund_cents
        settlement_path = "instant_refund_split_ledger"
    else:
        shipping_refund_cents = shipping_fee_cents if refund_ratio_bps == 10_000 else 0
        refund_cents = item_refund_cents + shipping_refund_cents
        settlement_path = "instant_refund_single_ledger"

    return {
        "fulfillment_type": fulfillment_type,
        "parcel_count": parcel_count,
        "captured_total_cents": captured_total_cents,
        "item_refund_cents": item_refund_cents,
        "shipping_refund_cents": shipping_refund_cents,
        "refund_cents": refund_cents,
        "ledger_mode": ledger_mode,
        "label_mode": "auto" if carrier_label_auto else "manual",
        "settlement_path": settlement_path,
    }


def evaluate_invariants(
    traits: dict[str, Any],
    order: dict[str, Any],
    flags: dict[str, bool],
) -> list[dict[str, Any]]:
    """Run deterministic refund settlement invariants against compute_refund_settlement output."""
    result = compute_refund_settlement(order, flags)
    is_split = result["fulfillment_type"] == "split_parcel"

    checks = [
        {
            "invariant_id": "inv_refund_lte_captured",
            "invariant_title": "Refund cannot exceed captured order total",
            "passed": result["refund_cents"] <= result["captured_total_cents"],
            "expected": f"refund_cents <= {result['captured_total_cents']} cents",
            "actual": f"refund_cents == {result['refund_cents']} cents (over-refund {max(0, result['refund_cents'] - result['captured_total_cents'])} cents, path={result['settlement_path']}, parcels={result['parcel_count']})",
            "code_ref": "fixtures/refunds/app.py:L29-L36",
        },
        {
            "invariant_id": "inv_refund_non_negative",
            "invariant_title": "Refund settlement amount must be non-negative",
            "passed": result["refund_cents"] >= 0,
            "expected": "refund_cents >= 0",
            "actual": f"refund_cents == {result['refund_cents']} cents",
            "code_ref": "fixtures/refunds/app.py:L25-L39",
        },
        {
            "invariant_id": "inv_split_parcel_tracking",
            "invariant_title": "Split-parcel orders retain split_parcel ledger tracking",
            "passed": (not is_split) or (result["ledger_mode"] == "split_parcel"),
            "expected": "ledger_mode == 'split_parcel' for fulfillment_type='split_parcel'"
            if is_split
            else "single_ledger permitted for single_parcel orders",
            "actual": f"ledger_mode == '{result['ledger_mode']}' (fulfillment_type='{result['fulfillment_type']}')",
            "code_ref": "fixtures/refunds/app.py:L22-L23",
        },
    ]
    return checks
