# Five-minute demo

Everything here is synthetic and runs offline with `FORGE_PROVIDER=mock`. Start the stack and create the `admin` account with the [quick start](../README.md#quick-start) first.

## Check the stack before you present

```sh
python demo/run.py
```

The script needs Python 3.12 and no packages. It asks for the admin password, runs nine jobs through the real API, queue and worker, and checks each result. Expect `9/9 passed` in under two minutes. Set `FORGE_URL` if you changed the port.

## Present

| Minute | Do | Point to make |
| --- | --- | --- |
| 0–1 | **Workflows → Email classification → Run workflow**, then **Executions → View**. | The email is sorted as `billing`. The rules are local, so no model is needed. |
| 1–2 | Change the body to `Could you share your pricing?`, the subject to `Quote`, and run it again. | The category becomes `sales`. Both runs stay in the history with their input and settings. |
| 2–3 | **PDF invoice extraction → Load a PDF**, choose `tests/fixtures/scanned-invoice.pdf`, and run. | The file is an image. OCR returns `INV-204`, `Cedar Supply` and `USD 825.50`. |
| 3–4 | **Excel and CSV report → Load a CSV or Excel file**, choose `demo/sales.csv`, run, then **Download result JSON**. | Three rows with a revenue sum of 2690, ready for another system. |
| 4–5 | Run the invoice example with `{"pdf_base64": "????"}`, then open **Errors** and **Usage**. | Failures are recorded with a readable reason. Offline usage costs $0. |

Website monitoring and feeds make outbound requests to addresses you allowlist, so this demo leaves them out. Webhook delivery needs `FORGE_FORM_WEBHOOK_URL` and an administrator's approval.

## Be accurate about

- In mock mode, summaries are the first sentences of the text. A configured model rewrites them after approval.
- Invoice extraction reads labeled fields. Unusual layouts return empty fields and need a person to check them.
