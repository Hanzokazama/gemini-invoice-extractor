import json
from types import SimpleNamespace

from fastapi.testclient import TestClient

from docextract import api
from docextract.schema import Invoice

GOOD = Invoice.model_validate(
    {
        "vendor_name": "X",
        "line_items": [{"description": "A", "quantity": 1, "unit_price": 10, "amount": 10}],
        "subtotal": 10,
        "tax": 0,
        "total": 12,
    }
)


class StubExtractor:
    def extract_bytes(self, data, filename):
        return GOOD


def test_health():
    assert TestClient(api.app).get("/health").json() == {"status": "ok"}


def test_extract_returns_invoice_and_warnings(monkeypatch):
    monkeypatch.setattr(api, "extractor", StubExtractor())
    resp = TestClient(api.app).post("/extract", files={"file": ("a.txt", b"hello")})
    body = resp.json()
    assert resp.status_code == 200
    assert body["invoice"]["vendor_name"] == "X"
    assert any("total is 12" in w for w in body["warnings"])


def test_page_is_served():
    from fastapi.testclient import TestClient
    from docextract import api
    resp = TestClient(api.app).get("/")
    assert resp.status_code == 200
    assert "Invoice Extractor" in resp.text


def test_samples_endpoint():
    from fastapi.testclient import TestClient
    from docextract import api
    client = TestClient(api.app)
    assert "invoice_1.txt" in client.get("/samples").json()
    assert "SUNRISE" in client.get("/samples/invoice_1.txt").text
    assert client.get("/samples/README.md").status_code == 404


def test_check_endpoint_rechecks_a_corrected_invoice():
    from fastapi.testclient import TestClient
    from docextract import api
    invoice = GOOD.model_dump() | {"total": 10}  # GOOD's total is off on purpose; make it add up first
    client = TestClient(api.app)
    assert client.post("/check", json=invoice).json()["warnings"] == []
    invoice["total"] = 999
    body = client.post("/check", json=invoice).json()
    assert body["warnings"] and any(not c["ok"] for c in body["checks"])


def test_setup_reports_whether_env_has_a_key(monkeypatch):
    client = TestClient(api.app)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    assert client.get("/setup").json()["server_key"] is False
    monkeypatch.setenv("GEMINI_API_KEY", "from-env")
    assert client.get("/setup").json()["server_key"] is True


def test_setup_check_reports_bad_keys(monkeypatch):
    def fake_check(key, model):
        if key != "good-key":
            raise api.ExtractionError("Google did not accept this key (400): API key not valid.")

    monkeypatch.setattr(api, "check_api_key", fake_check)
    client = TestClient(api.app)
    assert client.post("/setup/check", json={"api_key": " good-key "}).json()["ok"] is True
    bad = client.post("/setup/check", json={"api_key": "nope"})
    assert bad.status_code == 400 and "not valid" in bad.json()["detail"]
    assert client.post("/setup/check", json={"api_key": "  "}).status_code == 422


def test_key_from_page_is_used_for_the_request(monkeypatch):
    gemini = SimpleNamespace(models=SimpleNamespace(
        generate_content=lambda model, contents, config: SimpleNamespace(text=GOOD.model_dump_json())))
    keys_used = []

    def fake_make_client(key=None):
        keys_used.append(key)
        return gemini

    monkeypatch.setattr(api, "make_gemini_client", fake_make_client)
    resp = TestClient(api.app).post(
        "/extract", files={"file": ("a.txt", b"invoice")}, headers={"X-Gemini-Key": "page-key-123"}
    )
    assert resp.status_code == 200
    assert resp.json()["invoice"]["vendor_name"] == "X"
    assert keys_used == ["page-key-123"]


def test_missing_key_returns_401(monkeypatch):
    def no_key(data, filename):
        raise api.MissingKeyError("No Gemini API key.")

    monkeypatch.setattr(api.extractor, "extract_bytes", no_key)
    resp = TestClient(api.app).post("/extract", files={"file": ("a.txt", b"hi")})
    assert resp.status_code == 401


def test_oversized_upload_is_refused(monkeypatch):
    monkeypatch.setattr(api, "MAX_BYTES", 10)
    resp = TestClient(api.app).post("/extract", files={"file": ("a.txt", b"x" * 11)})
    assert resp.status_code == 413
