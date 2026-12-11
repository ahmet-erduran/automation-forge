from base64 import b64encode
from pathlib import Path

import pytest

from forge.errors import WorkflowError
from forge.workflows.files import InvoiceConfig, InvoiceInput, invoice

SCANNED_INVOICE = Path(__file__).parent / "fixtures/scanned-invoice.pdf"


def test_scanned_invoice_selects_ocr_and_parses_extracted_labels(monkeypatch):
    payload = SCANNED_INVOICE.read_bytes()
    data = InvoiceInput(pdf_base64=b64encode(payload).decode())

    def scan_pages(pdf, pages, language):
        assert (pdf, pages, language) == (payload, [1], "eng+tur")
        return ["Fatura Numarası: INV-204\nSatıcı: Cedar Supply\nGenel Toplam: 825,50 TL"]

    monkeypatch.setattr("forge.workflows.files.scan_pages", scan_pages)
    result, _ = invoice(data, InvoiceConfig(ocr_language="eng+tur"))
    assert result["invoice_number"] == "INV-204" and result["total"] == "825,50 TL"
    with pytest.raises(WorkflowError) as issue:
        invoice(data, InvoiceConfig(ocr=False))
    assert issue.value.code == "pdf_no_text"
