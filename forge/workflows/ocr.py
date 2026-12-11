import os
import shutil
import subprocess  # noqa: S404 — only fixed executables and validated arguments
from collections.abc import Sequence
from pathlib import Path
from tempfile import TemporaryDirectory

from forge.errors import WorkflowError


def command(executable: str, args: Sequence[str], timeout: int) -> bytes:
    target = shutil.which(executable)
    if target is None:
        raise WorkflowError(
            "ocr_unavailable", "Install Poppler and Tesseract to process scanned PDFs."
        )
    try:
        result = subprocess.run(  # noqa: S603 — local tool, no shell or user-defined arguments
            [target, *args],
            check=True,
            timeout=timeout,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            env={"PATH": os.defpath, "OMP_THREAD_LIMIT": "1"},
        )
    except subprocess.TimeoutExpired as exc:
        raise WorkflowError("ocr_timeout", "OCR exceeded its time limit.") from exc
    except (OSError, subprocess.CalledProcessError) as exc:
        raise WorkflowError(
            "ocr_failed", "A scanned PDF page could not be rendered or recognized."
        ) from exc
    return result.stdout


def scan_pages(payload: bytes, pages: list[int], language: str) -> list[str]:
    with TemporaryDirectory(prefix="forge-ocr-") as directory:
        root = Path(directory)
        pdf_path, image = root / "invoice.pdf", root / "page"
        pdf_path.write_bytes(payload)
        recognized = []
        for page in pages:
            command(
                "pdftoppm",
                [
                    "-f",
                    str(page),
                    "-l",
                    str(page),
                    "-scale-to",
                    "2200",
                    "-gray",
                    "-png",
                    "-singlefile",
                    str(pdf_path),
                    str(image),
                ],
                8,
            )
            text = command(
                "tesseract",
                [str(image.with_suffix(".png")), "stdout", "-l", language, "--psm", "6"],
                15,
            )
            recognized.append(text.decode("utf-8", errors="replace")[:8000])
            image.with_suffix(".png").unlink()
        return recognized
