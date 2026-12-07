# Invoice Extractor

A small Python tool that reads an invoice and gives back the details as clean JSON: vendor, date, line items, subtotal, tax and total. It uses Google Gemini to read the document, then adds the numbers up again itself and warns you if something doesn't match.

I made this to practise one habit: don't trust what a model returns until you've checked it.

**Live demo:** https://invoice-extractor-kmqo.onrender.com

It runs on a free server, so the first visit after a quiet spell can take about a minute. You need your own Gemini API key; the page shows how to get a free one. Use the samples or made-up invoices.

## What it does

- Reads `.txt`, `.pdf`, `.png`, `.jpg` and `.webp` invoices
- Returns JSON that follows a fixed schema (`docextract/schema.py`)
- Tries once more if the reply isn't valid, then stops with a clear error
- Re-checks the maths: quantity x price for each line, lines vs subtotal, subtotal + tax vs total
- Lets you fix a field on the web page and re-checks the maths as you type
- Exports the result as JSON or CSV
- Works from the command line, as a small web API or as a web page

## How it works

```
invoice file -> Gemini reads it -> check against schema (one retry) -> check the numbers -> JSON + warnings
```

A wrong total is easy to miss by eye, so the numbers are checked in plain Python (`docextract/validate.py`). The model reads the document, and the code does the arithmetic.

## Setup

You need Python 3.10 or newer and a Gemini API key from [Google AI Studio](https://aistudio.google.com/apikey).

```bash
git clone https://github.com/Hanzokazama/gemini-invoice-extractor.git
cd gemini-invoice-extractor
python -m venv .venv
source .venv/bin/activate        # on Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env             # then put your key in .env
```

On Windows (Command Prompt):

```cmd
git clone https://github.com/Hanzokazama/gemini-invoice-extractor.git
cd gemini-invoice-extractor
python -m venv .venv
.venv\Scripts\activate.bat
pip install -r requirements.txt
copy .env.example .env
```

### Your Gemini key: two ways

- **In `.env`** (as above). The server uses it for every request.
- **On the web page.** If there is no key in `.env`, the page opens a short setup: how to get a free key from Google AI Studio, a box to paste it in, and a **Test key** button. The test asks Google for the model's details with that key, so it sends no invoice and uses no quota. A working key is kept in your browser, for this tab only unless you tick **Remember on this device**, and is sent with each request in an `X-Gemini-Key` header. The server uses it for that one request and doesn't store it.

You can change or remove the key at any time from the key button on the page (right of the top bar).

Your key stays in `.env`, which git ignores. Don't commit it.

## Usage

Web page:

```bash
uvicorn docextract.api:app --reload
```

Open `http://localhost:8000` (not the HTML file directly; the page needs the server). Choose an invoice, or one of the samples, and press **Extract**.

The page is split in two. On the left is the document itself (text, image or PDF). On the right:

- **Number checks.** Each line (quantity x unit price), the line total against the subtotal, and subtotal + tax against the total, with computed and printed values side by side and PASS or FAIL.
- **Fields and line items.** Every value can be edited. Edited fields are highlighted, and the number checks run again shortly after you stop typing, so you can see a fix turn a FAIL into a PASS.
- **Export.** Copy the JSON, or download it as JSON or CSV. The export includes your edits.

Edits only live in the page. Nothing is saved on the server.

Command line:

```bash
python -m docextract.cli samples/invoice_1.txt
python -m docextract.cli samples/invoice_2_mismatch.txt
```

The JSON is printed to the screen and warnings go to stderr. The second sample has a mistake on purpose: 645.00 + 51.60 tax is 696.60, but the invoice says 700.00, so you should see a warning.

Web API:

```bash
uvicorn docextract.api:app --reload
curl -F "file=@samples/invoice_1.txt" http://localhost:8000/extract
```

The response has the extracted `invoice`, a list of `warnings` and the `checks` behind them (each with what was computed, what was printed and whether they match).

Add an `X-Gemini-Key` header to use a key other than the one in `.env`. `GET /setup` tells the page whether `.env` has a key, and `POST /setup/check` tests a pasted key with Google.

`POST /check` takes an invoice as JSON and returns `warnings` and `checks` without calling Gemini. The page uses it to re-check after an edit. `GET /samples` and `GET /samples/{name}` serve the sample invoices to the page. Interactive docs are at `http://localhost:8000/docs`.

The JSON looks like this (values depend on the document):

```json
{
  "vendor_name": "...",
  "invoice_number": "...",
  "invoice_date": "YYYY-MM-DD",
  "currency": "INR",
  "line_items": [
    {"description": "...", "quantity": 1.0, "unit_price": 0.0, "amount": 0.0}
  ],
  "subtotal": 0.0,
  "tax": 0.0,
  "total": 0.0
}
```

## Deploy

`render.yaml` describes a free [Render](https://render.com) web service. In Render choose **New**, then **Blueprint**, and pick this repo. It sets `DEMO_MODE=1`, a 5 MB upload limit and a health check at `/health`.

No Gemini key is set on the server on purpose: each visitor pastes their own key in the setup dialog, so a public link can't use up yours. With `DEMO_MODE=1` the page asks visitors to use made-up invoices. Free Render services sleep when idle, so the first visit can take about a minute.

## Settings

Set these in `.env`:

| Name | What it does | Default |
|---|---|---|
| `GEMINI_API_KEY` | Your Gemini key. Optional if you paste one on the page | none |
| `GEMINI_MODEL` | Which Gemini model to use | `gemini-2.5-flash` |
| `MAX_UPLOAD_MB` | Largest file the API accepts | `10` |
| `DEMO_MODE` | Set to `1` on a public deploy to show the demo notice | off |

## Tests

```bash
pytest
```

There are 25 tests. They use a stand-in for the Gemini client, so they run without a key or internet. They cover parsing, the retry, what happens when Gemini is busy, unsupported files, PDF input, the number checks, the re-check endpoint, the key setup, the upload size limit and the rest of the API.

The web page itself has no automated tests. I checked it by hand in a browser at desktop and phone widths.

The tests check the code. I have run both samples against the real Gemini API and got the expected results, but I haven't measured accuracy on real invoices, so read the warnings and check anything important.

## Project layout

```
docextract/
  schema.py      the invoice fields
  extractor.py   calls Gemini, handles retry and file types
  validate.py    checks the numbers, line by line
  cli.py         command line
  api.py         web API and the page
  static/        the web page (index.html)
samples/         made-up example invoices
tests/
```

All data in `samples/` is made up.

## Limits

- One invoice per file. Multi-page batches aren't handled.
- Warnings point out problems but don't fix them. A person should look at flagged invoices.
- The API has no login, so don't put it on the public internet as it is.
- A key pasted on the page travels to the server with each request. On your own computer that stays local. Anywhere else, the server needs HTTPS, or the key can be read on the way.

## Ideas for later

- A set of invoices with known answers to measure accuracy
- Flag fields the model is unsure about
- Batch uploads

## Built with

Python, Google Gemini (`google-genai`), Pydantic, FastAPI, pytest

## Licence

MIT. See `LICENSE`.
