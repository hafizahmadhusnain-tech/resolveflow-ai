"""Short-lived PDF reader. No database connection or application secrets."""

import sys

from .extract import MAX_BYTES, Extraction, parse


def read(raw: bytes) -> Extraction:
    import pymupdf

    pages = []
    scanned = []
    with pymupdf.open(stream=raw, filetype="pdf") as pdf:
        if (
            not pdf.is_pdf
            or pdf.is_encrypted
            or pdf.is_repaired
            or not 1 <= len(pdf) <= 5
        ):
            raise ValueError
        for page in pdf:
            if not 0 < page.rect.width <= 1400 or not 0 < page.rect.height <= 1400:
                raise ValueError
            text = page.get_text(sort=True)
            if len(text.strip()) < 12 or (page.get_images() and ":" not in text):
                try:
                    layer = page.get_textpage_ocr(language="eng", dpi=200, full=True)
                except RuntimeError as exc:
                    raise OSError from exc
                text = page.get_text(textpage=layer, sort=True)
                scanned.append(page.number + 1)
            if not text.strip() or len(text) > 30000:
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
