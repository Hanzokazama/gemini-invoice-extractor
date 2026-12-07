import os
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv
from fastapi import FastAPI, File, Header, HTTPException, UploadFile
from fastapi.responses import FileResponse, PlainTextResponse
from pydantic import BaseModel

from .extractor import Extractor, ExtractionError, MissingKeyError, check_api_key, make_gemini_client
from .schema import Invoice
from .validate import check_totals, number_checks

load_dotenv()

app = FastAPI(title="Gemini Invoice Extractor")
extractor = Extractor()

MAX_UPLOAD_MB = int(os.getenv("MAX_UPLOAD_MB", "10"))
MAX_BYTES = MAX_UPLOAD_MB * 1024 * 1024
# Public demo: the page asks visitors to use made-up invoices
DEMO_MODE = os.getenv("DEMO_MODE") == "1"
PAGE = Path(__file__).parent / "static" / "index.html"
SAMPLES_DIR = Path(__file__).parent.parent / "samples"


class KeyCheck(BaseModel):
    api_key: str


def extractor_for(api_key: Optional[str]) -> Extractor:
    """The shared extractor (key from .env), or a new one using the key the page sent.

    A key from the page is used for this one request only. It is never stored.
    """
    if not api_key:
        return extractor
    return Extractor(client=make_gemini_client(api_key.strip()), model=extractor.model)


@app.get("/", include_in_schema=False)
def page():
    return FileResponse(PAGE)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/setup")
def setup_status():
    """Tells the page whether a key is already set in .env, so it knows to ask for one."""
    return {"server_key": bool(os.environ.get("GEMINI_API_KEY")), "model": extractor.model, "demo": DEMO_MODE}


@app.post("/setup/check")
def check_key(body: KeyCheck):
    key = body.api_key.strip()
    if not key:
        raise HTTPException(status_code=422, detail="Paste a key first.")
    try:
        check_api_key(key, extractor.model)
    except ExtractionError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {"ok": True, "model": extractor.model}


@app.get("/samples")
def list_samples():
    return sorted(path.name for path in SAMPLES_DIR.glob("*.txt"))


@app.get("/samples/{name}", response_class=PlainTextResponse)
def get_sample(name: str):
    # Only names from the list above, so nobody can ask for files outside samples/
    if name not in list_samples():
        raise HTTPException(status_code=404, detail="No such sample.")
    return (SAMPLES_DIR / name).read_text(encoding="utf-8")


@app.post("/extract")
def extract(file: UploadFile = File(...), x_gemini_key: Optional[str] = Header(None)):
    # Plain def: FastAPI runs it in a worker thread, so a slow Gemini call doesn't block other requests.
    data = file.file.read(MAX_BYTES + 1)  # never hold more than the limit in memory
    if len(data) > MAX_BYTES:
        raise HTTPException(status_code=413, detail=f"File is larger than {MAX_UPLOAD_MB} MB.")
    try:
        invoice = extractor_for(x_gemini_key).extract_bytes(data, file.filename or "upload.txt")
    except MissingKeyError as exc:
        raise HTTPException(status_code=401, detail=str(exc))
    except ExtractionError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    return {"invoice": invoice.model_dump(), "warnings": check_totals(invoice), "checks": number_checks(invoice)}


@app.post("/check")
def check(invoice: Invoice):
    """Re-run the number checks on an invoice someone has corrected by hand. No Gemini call."""
    return {"warnings": check_totals(invoice), "checks": number_checks(invoice)}
