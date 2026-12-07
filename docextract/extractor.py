import mimetypes
import os
import time
from pathlib import Path
from typing import Any, Optional

from pydantic import ValidationError

from .schema import Invoice

DEFAULT_MODEL = "gemini-2.5-flash"

PROMPT = (
    "Read this invoice and fill in the fields. "
    "Use only what is written on it, and use null for anything missing. "
    "Do not guess. Write numbers as printed, without currency symbols or commas."
)

TEXT_SUFFIXES = {".txt", ".md"}
MAX_ATTEMPTS = 2  # first try plus one retry
BUSY_CODES = {429, 503}  # Gemini busy or rate limited
BUSY_WAIT_SECONDS = 5


class ExtractionError(Exception):
    """Anything that stops us reading an invoice. The CLI and API show its message to the user."""


class MissingKeyError(ExtractionError):
    """No Gemini key in .env and none sent with the request."""


def make_gemini_client(api_key: Optional[str] = None) -> Any:
    """A Gemini client using the given key, or GEMINI_API_KEY from .env if none is given."""
    from google import genai

    api_key = api_key or os.environ.get("GEMINI_API_KEY")
    if not api_key:
        raise MissingKeyError("No Gemini API key. Add one on the page, or put GEMINI_API_KEY in .env.")
    return genai.Client(api_key=api_key)


def check_api_key(api_key: str, model: str = DEFAULT_MODEL) -> None:
    """Ask Google for the model's details with this key. Sends no invoice and uses no quota.

    Raises ExtractionError with Google's reason if the key doesn't work.
    """
    from google.genai import errors as genai_errors

    client = make_gemini_client(api_key)  # keep a reference: the client closes itself when freed
    try:
        client.models.get(model=model)
    except genai_errors.APIError as exc:
        raise ExtractionError(f"Google did not accept this key ({exc.code}): {exc.message}") from exc
    except Exception as exc:  # no internet, DNS, timeout
        raise ExtractionError(f"Could not reach Google to check the key: {exc}") from exc


class Extractor:
    # `client` can be passed in so the tests don't need the real API.

    def __init__(self, client: Optional[Any] = None, model: Optional[str] = None):
        self._client = client
        self.model = model or os.environ.get("GEMINI_MODEL", DEFAULT_MODEL)

    @property
    def client(self) -> Any:
        if self._client is None:
            self._client = make_gemini_client()
        return self._client

    def _prepare_input(self, data: bytes, filename: str) -> list[Any]:
        """Turn the file into what Gemini accepts: plain text, or the PDF/image bytes."""
        from google.genai import types

        suffix = Path(filename).suffix.lower()
        if suffix in TEXT_SUFFIXES:
            return [data.decode("utf-8", errors="replace")]
        mime, _ = mimetypes.guess_type(filename)
        if mime not in {"application/pdf", "image/png", "image/jpeg", "image/webp"}:
            raise ExtractionError(f"Unsupported file type: {suffix or filename}")
        return [types.Part.from_bytes(data=data, mime_type=mime)]

    def _ask_gemini(self, contents: list[Any], config: Any) -> Any:
        """Call Gemini. If it is busy (503) or rate limited (429), wait and try once more."""
        from google.genai import errors as genai_errors

        for attempt in range(2):
            try:
                return self.client.models.generate_content(
                    model=self.model, contents=contents, config=config
                )
            except genai_errors.APIError as exc:
                if exc.code in BUSY_CODES and attempt == 0:
                    time.sleep(BUSY_WAIT_SECONDS)
                    continue
                hint = " It is busy, try again in a minute." if exc.code in BUSY_CODES else ""
                raise ExtractionError(f"Gemini request failed ({exc.code}): {exc.message}.{hint}") from exc

    def extract_bytes(self, data: bytes, filename: str) -> Invoice:
        """Read an invoice. If Gemini's answer doesn't fit the Invoice fields, ask once more and say what was wrong."""
        from google.genai import types

        contents = self._prepare_input(data, filename)
        gemini_config = types.GenerateContentConfig(
            system_instruction=PROMPT,
            response_mime_type="application/json",
            response_schema=Invoice,
            temperature=0,
        )

        last_error: Optional[Exception] = None
        for _ in range(MAX_ATTEMPTS):
            request = list(contents)
            if last_error is not None:
                request.append(
                    "Your previous answer was invalid: "
                    f"{last_error}. Return valid JSON that matches the schema."
                )
            response = self._ask_gemini(request, gemini_config)
            try:
                return Invoice.model_validate_json(response.text)
            except (ValidationError, ValueError, TypeError) as exc:
                last_error = exc

        raise ExtractionError(f"Model output did not match the schema: {last_error}")

    def extract_file(self, path: str) -> Invoice:
        file_path = Path(path)
        return self.extract_bytes(file_path.read_bytes(), file_path.name)
