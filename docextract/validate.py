"""Checks on the extracted numbers.

The model can misread a digit or skip a row, so the figures are added up again
here and anything that doesn't match is reported.
"""
from .schema import Invoice

TOLERANCE = 0.01


def number_checks(invoice: Invoice) -> list[dict]:
    """Every arithmetic check, passed or not, with both numbers. The web page shows these.

    Each check: {"kind": "line" | "subtotal" | "total", "label", "computed", "printed", "ok"}
    """
    checks: list[dict] = []
    items_sum = round(sum(item.amount for item in invoice.line_items), 2)

    for item in invoice.line_items:
        computed = round(item.quantity * item.unit_price, 2)
        checks.append({
            "kind": "line", "label": item.description,
            "computed": computed, "printed": item.amount,
            "ok": abs(computed - item.amount) <= TOLERANCE,
        })

    if invoice.subtotal is not None:
        checks.append({
            "kind": "subtotal", "label": "Line items add up to the subtotal",
            "computed": items_sum, "printed": invoice.subtotal,
            "ok": abs(items_sum - invoice.subtotal) <= TOLERANCE,
        })

    if invoice.total is not None:
        base = invoice.subtotal if invoice.subtotal is not None else items_sum
        computed_total = round(base + (invoice.tax or 0.0), 2)
        checks.append({
            "kind": "total", "label": "Subtotal + tax gives the total",
            "computed": computed_total, "printed": invoice.total,
            "ok": abs(computed_total - invoice.total) <= TOLERANCE,
        })

    return checks


def check_totals(invoice: Invoice) -> list[str]:
    messages = {
        "line": "Line '{label}': quantity x unit price = {computed}, but amount is {printed}.",
        "subtotal": "Line items add up to {computed}, but subtotal is {printed}.",
        "total": "Subtotal + tax = {computed}, but total is {printed}.",
    }
    warnings = [messages[check["kind"]].format(**check) for check in number_checks(invoice) if not check["ok"]]
    if not invoice.line_items:
        warnings.append("No line items were extracted.")
    return warnings
