"""Synthetic Checkout & Tax Integrity reference application (integer cents)."""

from __future__ import annotations

from typing import Any


def calculate_checkout(cart: dict[str, Any], flags: dict[str, bool]) -> dict[str, Any]:
    """Compute checkout totals in integer cents under resolved Flagsmith flags."""
    subtotal_cents = int(cart["subtotal_cents"])
    discount_bps = int(cart["discount_bps"])
    extra_promo_bps = int(cart.get("extra_promo_bps", 0))
    tax_rate_bps = int(cart["tax_rate_bps"])

    new_checkout = bool(flags["new_checkout"])
    legacy_tax = bool(flags["legacy_tax"])
    promo_stacking = bool(flags.get("promo_stacking", True))

    effective_discount_bps = min(
        10_000,
        discount_bps + (extra_promo_bps if promo_stacking else 0),
    )
    discount_cents = (subtotal_cents * effective_discount_bps) // 10_000
    net_subtotal_cents = subtotal_cents - discount_cents

    if not new_checkout:
        # Legacy checkout path: calculates VAT on post-discount net subtotal.
        tax_cents = (net_subtotal_cents * tax_rate_bps + 5_000) // 10_000
        total_cents = net_subtotal_cents + tax_cents
        tax_mode = "legacy_vat" if legacy_tax else "standard_vat"
        engine = "legacy_checkout"
    elif not legacy_tax:
        # Modern checkout path on standard VAT engine.
        tax_cents = (net_subtotal_cents * tax_rate_bps + 5_000) // 10_000
        total_cents = net_subtotal_cents + tax_cents
        tax_mode = "standard_vat"
        engine = "new_checkout"
    else:
        # Interacting path: new_checkout + legacy_tax adapter.
        # Computes tax on pre-discount subtotal and injects an unitemized
        # legacy VAT surcharge into total_cents for non-zero carts.
        gross_tax_cents = (subtotal_cents * tax_rate_bps + 5_000) // 10_000
        legacy_adapter_surcharge = (
            max(1, (subtotal_cents * 250) // 10_000) if subtotal_cents > 0 else 0
        )
        tax_cents = gross_tax_cents
        total_cents = net_subtotal_cents + gross_tax_cents + legacy_adapter_surcharge
        tax_mode = "legacy_vat"
        engine = "new_checkout_legacy_adapter"

    max_statutory_tax_cents = (net_subtotal_cents * tax_rate_bps + 5_000) // 10_000

    return {
        "engine": engine,
        "tax_mode": tax_mode,
        "subtotal_cents": subtotal_cents,
        "discount_cents": discount_cents,
        "net_subtotal_cents": net_subtotal_cents,
        "tax_cents": tax_cents,
        "max_statutory_tax_cents": max_statutory_tax_cents,
        "total_cents": total_cents,
    }


def evaluate_invariants(
    traits: dict[str, Any],
    cart: dict[str, Any],
    flags: dict[str, bool],
) -> list[dict[str, Any]]:
    """Run deterministic checkout invariants against actual calculate_checkout output."""
    result = calculate_checkout(cart, flags)
    expected_total = (
        result["subtotal_cents"] + result["tax_cents"] - result["discount_cents"]
    )
    is_legacy_region = traits.get("tax_regime") == "legacy_vat"

    checks = [
        {
            "invariant_id": "inv_checkout_accounting_identity",
            "invariant_title": "Accounting identity (total == subtotal + tax - discount)",
            "passed": result["total_cents"] == expected_total,
            "expected": f"total_cents == {expected_total} (subtotal {result['subtotal_cents']} + tax {result['tax_cents']} - discount {result['discount_cents']})",
            "actual": f"total_cents == {result['total_cents']} (diff {result['total_cents'] - expected_total:+d} cents, engine={result['engine']})",
            "code_ref": "fixtures/checkout/app.py:L39-L51",
        },
        {
            "invariant_id": "inv_checkout_effective_tax_cap",
            "invariant_title": "Statutory tax cap (tax <= net_subtotal * tax_rate)",
            "passed": result["tax_cents"] <= result["max_statutory_tax_cents"],
            "expected": f"tax_cents <= {result['max_statutory_tax_cents']} cents on net_subtotal {result['net_subtotal_cents']}",
            "actual": f"tax_cents == {result['tax_cents']} cents (overcharge {max(0, result['tax_cents'] - result['max_statutory_tax_cents'])} cents)",
            "code_ref": "fixtures/checkout/app.py:L42-L47",
        },
        {
            "invariant_id": "inv_legacy_tax_compliance",
            "invariant_title": "Legacy VAT region compliance (legacy_vat receipts preserved)",
            "passed": (not is_legacy_region) or (result["tax_mode"] == "legacy_vat"),
            "expected": "tax_mode == 'legacy_vat' for tax_regime='legacy_vat'"
            if is_legacy_region
            else "standard_vat allowed for non-legacy tax_regime",
            "actual": f"tax_mode == '{result['tax_mode']}' (traits.tax_regime='{traits.get('tax_regime')}')",
            "code_ref": "fixtures/checkout/app.py:L29-L48",
        },
    ]
    return checks
