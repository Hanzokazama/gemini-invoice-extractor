from docextract import Invoice, LineItem, check_totals


def make(**overrides):
    base = dict(
        vendor_name="Test Co",
        line_items=[
            LineItem(description="A", quantity=2, unit_price=10.0, amount=20.0),
            LineItem(description="B", quantity=1, unit_price=5.0, amount=5.0),
        ],
        subtotal=25.0,
        tax=2.5,
        total=27.5,
    )
    base.update(overrides)
    return Invoice(**base)


def test_clean_invoice_has_no_warnings():
    assert check_totals(make()) == []


def test_wrong_total_is_flagged():
    warnings = check_totals(make(total=30.0))
    assert any("total is 30.0" in w for w in warnings)


def test_wrong_subtotal_is_flagged():
    warnings = check_totals(make(subtotal=40.0, total=42.5))
    assert any("subtotal is 40.0" in w for w in warnings)


def test_line_math_is_checked():
    items = [LineItem(description="A", quantity=2, unit_price=10.0, amount=25.0)]
    warnings = check_totals(make(line_items=items, subtotal=25.0, total=27.5))
    assert any("quantity x unit price" in w for w in warnings)


def test_missing_optional_totals_are_skipped():
    assert check_totals(make(subtotal=None, tax=None, total=None)) == []


def test_empty_line_items_are_flagged():
    warnings = check_totals(make(line_items=[], subtotal=None, tax=None, total=None))
    assert "No line items were extracted." in warnings


def test_sample_invoice_2_total_mismatch_is_caught():
    """Mirrors samples/invoice_2_mismatch.txt: 645.00 + 51.60 tax is 696.60, not 700.00."""
    invoice = Invoice(
        vendor_name="Northwind Cloud Services",
        line_items=[
            LineItem(description="Compute instance (monthly)", quantity=3, unit_price=120.0, amount=360.0),
            LineItem(description="Managed database (monthly)", quantity=1, unit_price=210.0, amount=210.0),
            LineItem(description="Support plan", quantity=1, unit_price=75.0, amount=75.0),
        ],
        subtotal=645.0,
        tax=51.6,
        total=700.0,
    )
    warnings = check_totals(invoice)
    assert len(warnings) == 1
    assert "696.6" in warnings[0]


def test_number_checks_list_every_check():
    from docextract.validate import number_checks
    checks = number_checks(make(total=30.0))
    kinds = [c["kind"] for c in checks]
    assert kinds.count("line") == len(make().line_items)
    assert "subtotal" in kinds and "total" in kinds
    assert [c for c in checks if not c["ok"]][0]["kind"] == "total"
