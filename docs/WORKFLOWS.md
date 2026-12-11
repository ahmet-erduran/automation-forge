# Workflow templates

Open **Workflows** to load synthetic examples and view schemas, or get them with `GET /api/workflows`. Submit the input as the `input` object and per-run overrides as `options`. These examples use the offline mock unless noted. All responses below represent the `result` field of a successful execution. A 422 indicates schema validation. Validly shaped payloads can still fail processing and expose an `error_code` in execution details.

## Email classification and summarization (`email`)

Classifies subject and body using configurable keyword categories and summarizes the body. The optional live provider refines only the summary. Set `categories` to a mapping of 1–20 labels to keywords and use `max_sentences` (1–12). No keyword match yields `other`.

- Input `{"subject":"Refund request","body":"I paid twice. Can you refund one payment?"}`
- Output `{"category":"billing","summary":"I paid twice. Can you refund one payment?"}`

## PDF invoice extraction (`invoice`)

Upload a PDF through the dashboard or send it as base64 through the API. The bundled example has a text layer. Set `max_pages` (1–20, default 8). A page without extractable text is rendered locally by Poppler and recognized by Tesseract. Configure `ocr` to disable the fallback, `ocr_language` to select `eng`, `tur` or `eng+tur`, and `max_ocr_pages` to cap scanned pages (1–4, default 4). The Compose image includes both OCR languages. Local extraction recognizes labeled English and Turkish fields and returns null for absent fields. Poor scans or complex layouts may require review. Encrypted, malformed or oversized PDFs yield safe errors. The original document follows execution retention. An approved live provider receives extracted text.

- Input `{"pdf_base64":"<base64 of the invoice PDF>"}`. For a usable sample, copy the invoice example from the workflow list.
- Output `{"invoice_number":"INV-42","invoice_date":"2026-01-12","total":"USD 120.00","vendor":"Example Co"}`

## Customer support ticket classification (`ticket`)

Uses the title and description for category scoring. Matches configured `urgent_terms` to assign `high` priority, defaults to `normal`, and summarizes the description using `max_sentences`. Override `categories` to match your support taxonomy.

- Input `{"title":"Production outage","description":"The checkout service is broken."}`
- Output `{"category":"support","priority":"high","summary":"The checkout service is broken."}`

## Excel and CSV report (`report`)

Creates a JSON report with row counts, headers and count, sum, minimum and maximum of each specified `numeric_columns` entry. Input formats are CSV text and base64-encoded `.xlsx` through `xlsx_base64`. For CSV, set `delimiter` to comma, semicolon, tab or pipe. Excel reads `sheet` or the first worksheet, using saved formula values. Blank rows are skipped, and cells outside the header columns are an error. Set `max_rows` (default 5,000). Include 1–100 unique headers and consistent row widths. Invalid sheets, inconsistent rows and invalid/non-finite numeric values yield an error. Floating-point aggregates suit general reporting. For exact financial rounding, use a decimal-based business adapter.

- Input `{"format":"csv","csv_text":"team,revenue\nNorth,120\nSouth,85\n"}`
- Options `{"numeric_columns":["revenue"]}`
- Output `{"row_count":2,"columns":["team","revenue"],"numeric":{"revenue":{"count":2,"sum":205,"min":85,"max":120}}}`

## Website change monitoring (`website`)

List the exact trusted HTTPS URL in `FORGE_FETCH_URLS`. The default `visible_text=true` ignores head, script and style text, and normalizes whitespace. Set it to false to hash the response bytes, which is required for pages that build their text with JavaScript. A page without visible text fails with `source_no_text`. A successful job stores the SHA-256 baseline by source and normalization mode. Omit `previous_sha256` to use the last completed baseline. Provide an explicit previous digest to compare against an independent snapshot. A fetched page must be at most 1 MB. Use the n8n hourly flow for scheduled checks.

- Input `{"url":"https://example.com/"}`
- Output for a fixture whose response is exactly `abc` and has no prior baseline `{"url":"https://example.com/","sha256":"ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad","changed":null}`

## RSS and news aggregation (`feeds`)

Accepts 1–5 allowlisted RSS or Atom URLs. Deduplicates by link, falling back to a case-folded title, and preserves source and feed order. Set `contains` to case-insensitively filter titles and `max_items` (1–100) to cap output. `unique_items` counts matched unique entries before truncation.

- Input `{"urls":["https://www.w3.org/news/feed/"]}`
- Output for a synthetic fixture `{"items":[{"title":"Forge update","link":"https://example.org/1","published":"","source":"https://www.w3.org/news/feed/"}],"unique_items":1}`

## Form submission (`form`)

Normalizes top-level string values and validates `required_fields` (default `["email"]`). Field validation checks presence and non-empty values. Apply client-specific validation before using fields as contact addresses or identifiers. If `deliver_webhook=true`, configure `FORGE_FORM_WEBHOOK_URL`, then explicitly approve the job. Successful delivery adds an HTTP `delivery_status` to the result; failed or ambiguous requests require checking the receiver.

- Input `{"form_id":"contact","fields":{"email":" reader@example.com "}}`
- Output without delivery `{"form_id":"contact","fields":{"email":"reader@example.com"}}`

## CRM lead qualification (`lead`)

Scores the lead using employee count (25), budget (40), matching industry (20), and a stated need of at least five words (15). Set `min_employees`, `min_budget_usd`, `preferred_industries`, and `qualified_score`. The result is a decision-support record for import into a CRM.

- Input `{"company":"Example Co","employee_count":25,"budget_usd":10000,"industry":"software","need":"Automate handoffs from intake to billing"}`
- Output `{"company":"Example Co","score":100,"qualified":true,"criteria":{"employee_count":true,"budget":true,"industry":true,"stated_need":true}}`

## Meeting transcript summarization (`meeting`)

Accepts transcript text. Local mode selects the first `max_sentences` lines or sentences, and extracts lines with action or decision markers. An approved live provider can refine these fields.

- Input `{"text":"We decided to ship.\nAction: Pat will write notes."}`
- Output `{"summary":"We decided to ship. Action: Pat will write notes.","action_items":["Action: Pat will write notes."],"decisions":["We decided to ship."]}`

## Document to structured JSON (`document`)

Set `keys` to the fields to extract. The local parser reads one `Key: value` pair per line, matches keys case-insensitively, and returns null for unmatched keys. Live providers can extract from free-form text while output remains limited to declared keys.

- Input `{"text":"Account: Example Co\nReference: A-42"}`
- Options `{"keys":["Account","Reference"]}`
- Output `{"fields":{"Account":"Example Co","Reference":"A-42"},"missing":[]}`
