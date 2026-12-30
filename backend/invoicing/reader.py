"""Short-lived PDF reader. No database connection or application secrets."""

import re
import sys

from backend.guard import suspicious

from .extract import MAX_BYTES, Extraction, parse


def read(raw: bytes) -> Extraction:
    import pymupdf

    if not raw.rstrip().endswith(b"%%EOF") or not re.match(
        rb"%PDF-(?:1\.[0-7]|2\.0)[\r\n]", raw
    ):
        raise ValueError("Invalid PDF envelope")
    pages = []
    scanned = []
    with pymupdf.open(stream=raw, filetype="pdf") as pdf:
        if (
            not pdf.is_pdf
            or pdf.is_encrypted
            or pdf.is_repaired
            or pdf.needs_pass
            or pdf.embfile_count()
            or pdf.xref_length() > 5000
            or pdf.version_count != 1
            or not 1 <= len(pdf) <= 5
        ):
            raise ValueError
        forbidden = re.compile(
            r"/(?:OpenAction|AA|JS|JavaScript|Launch|EmbeddedFile|EmbeddedFiles|RichMedia|AcroForm|XFA|URI|GoToR|SubmitForm|ImportData|FileAttachment|Sound|Movie)\b"
        )
        for xref in range(1, pdf.xref_length()):
            if forbidden.search(pdf.xref_object(xref, compressed=True)):
                raise ValueError("Active PDF content")
        pixels = 0
        for page in pdf:
            if not 0 < page.rect.width <= 1400 or not 0 < page.rect.height <= 1400:
                raise ValueError
            if page.first_annot or page.first_widget or page.first_link:
                raise ValueError("Interactive PDF")
            images = page.get_images()
            pixels += sum(image[2] * image[3] for image in images)
            if len(images) > 64 or pixels > 40000000:
                raise ValueError("Image budget exceeded")
            text = page.get_text(sort=True)
            if len(text.strip()) < 12 or (images and ":" not in text):
                try:
                    layer = page.get_textpage_ocr(language="eng", dpi=200, full=True)
                except RuntimeError as exc:
                    raise OSError from exc
                text = page.get_text(textpage=layer, sort=True)
                scanned.append(page.number + 1)
            if not text.strip() or len(text) > 30000 or suspicious(text):
                raise ValueError
            pages.append(text)
    return Extraction(document=parse("\n".join(pages)), ocr_pages=scanned)


if __name__ == "__main__":
    if sys.platform == "linux":
        import resource

        resource.setrlimit(resource.RLIMIT_AS, (1536 * 1024**2, 1536 * 1024**2))
        resource.setrlimit(resource.RLIMIT_CPU, (30, 30))
    try:
        output = read(sys.stdin.buffer.read(MAX_BYTES + 1))
        sys.stdout.buffer.write(output.model_dump_json().encode())
    except OSError:
        sys.exit(3)
    except Exception:
        sys.exit(2)
