import json
from types import SimpleNamespace

import pytest

from docextract import Extractor
from docextract.extractor import ExtractionError

GOOD = {
    "vendor_name": "Sunrise Office Supplies",
    "invoice_number": "SOS-2026-0417",
    "invoice_date": "2026-03-14",
    "currency": "INR",
    "line_items": [
        {"description": "A4 Paper Ream (500)", "quantity": 10, "unit_price": 285.0, "amount": 2850.0}
    ],
    "subtotal": 2850.0,
    "tax": 513.0,
    "total": 3363.0,
}


class FakeClient:
    """Stands in for genai.Client and returns queued responses."""

    def __init__(self, *texts):
        self.texts = list(texts)
        self.calls = []
        self.models = SimpleNamespace(generate_content=self._generate)

    def _generate(self, model, contents, config):
        self.calls.append(contents)
        item = self.texts.pop(0)
        if isinstance(item, Exception):
            raise item
        return SimpleNamespace(text=item)


def test_valid_response_is_parsed():
    client = FakeClient(json.dumps(GOOD))
    invoice = Extractor(client=client).extract_bytes(b"some invoice text", "a.txt")
    assert invoice.vendor_name == "Sunrise Office Supplies"
    assert invoice.line_items[0].quantity == 10
    assert len(client.calls) == 1


def test_invalid_json_is_retried_once():
    client = FakeClient("not json at all", json.dumps(GOOD))
    invoice = Extractor(client=client).extract_bytes(b"text", "a.txt")
    assert invoice.total == 3363.0
    assert len(client.calls) == 2
    assert "previous answer was invalid" in client.calls[1][-1]


def test_gives_up_after_two_bad_answers():
    client = FakeClient("bad", "still bad")
    with pytest.raises(ExtractionError):
        Extractor(client=client).extract_bytes(b"text", "a.txt")


def test_unsupported_file_type_is_rejected():
    with pytest.raises(ExtractionError):
        Extractor(client=FakeClient()).extract_bytes(b"x", "notes.docx")


def test_pdf_is_sent_as_bytes_part():
    client = FakeClient(json.dumps(GOOD))
    Extractor(client=client).extract_bytes(b"%PDF-1.4 fake", "inv.pdf")
    part = client.calls[0][0]
    assert part.inline_data.mime_type == "application/pdf"


def _api_error(code):
    from google.genai import errors
    return errors.APIError(code, {"error": {"code": code, "message": "test", "status": "X"}})


def test_busy_model_is_retried_once(monkeypatch):
    monkeypatch.setattr("docextract.extractor.BUSY_WAIT_SECONDS", 0)
    client = FakeClient(_api_error(503), json.dumps(GOOD))
    Extractor(client=client).extract_bytes(b"some invoice text", "a.txt")
    assert len(client.calls) == 2


def test_api_errors_become_a_clean_error(monkeypatch):
    monkeypatch.setattr("docextract.extractor.BUSY_WAIT_SECONDS", 0)
    still_busy = FakeClient(_api_error(429), _api_error(429))
    with pytest.raises(ExtractionError, match="try again"):
        Extractor(client=still_busy).extract_bytes(b"x", "a.txt")
    bad_key = FakeClient(_api_error(403))
    with pytest.raises(ExtractionError, match="403"):
        Extractor(client=bad_key).extract_bytes(b"x", "a.txt")
    assert len(bad_key.calls) == 1  # no point retrying a bad key
