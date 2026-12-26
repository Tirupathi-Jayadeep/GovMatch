"""PDF downloader and text extraction using PyMuPDF (Finding D7: TLS verification, magic byte checks, domain filtering)."""

import logging
from pathlib import Path
from typing import Optional

import pymupdf
import httpx

from app.ingestion.classifier import is_allowed_domain

logger = logging.getLogger(__name__)

PDF_DATA_DIR = Path("data/pdfs")
MAX_PDF_BYTES = 50 * 1024 * 1024  # 50 MB cap


def ensure_pdf_dir(source_code: str) -> Path:
    """Ensure directory exists for storing PDFs for a source."""
    target_dir = PDF_DATA_DIR / source_code.lower()
    target_dir.mkdir(parents=True, exist_ok=True)
    return target_dir


async def download_pdf(url: str, source_code: str, notification_id: int) -> Optional[Path]:
    """Download a PDF file from an official URL to local disk with strict security checks (Finding D7)."""
    # 1. Domain allow-list check
    if not is_allowed_domain(url):
        logger.warning(f"Rejected download from untrusted/unallowed domain: {url}")
        return None

    dest_dir = ensure_pdf_dir(source_code)
    dest_path = dest_dir / f"notification_{notification_id}.pdf"

    if dest_path.exists() and dest_path.stat().st_size > 1000:
        return dest_path

    # Honest official crawler User-Agent
    headers = {
        "User-Agent": "GovMatch-Ingestion-Bot/1.0 (+https://govmatch.gov.in/bot)",
        "Accept": "application/pdf,application/octet-stream,*/*",
    }

    try:
        # TLS verification enabled (Finding D7)
        async with httpx.AsyncClient(timeout=25.0, follow_redirects=True, verify=True) as client:
            resp = await client.get(url, headers=headers)
            if resp.status_code != 200:
                logger.warning(f"Failed to download PDF from {url}: HTTP {resp.status_code}")
                return None

            content = resp.content

            # 2. File size cap check
            if len(content) > MAX_PDF_BYTES:
                logger.warning(f"Rejected PDF from {url}: Size {len(content)} exceeds maximum {MAX_PDF_BYTES} bytes")
                return None

            # 3. %PDF magic byte check (Finding D7)
            if not content.startswith(b"%PDF"):
                logger.warning(f"Rejected downloaded content from {url}: Missing %PDF magic byte header")
                return None

            dest_path.write_bytes(content)
            logger.info(f"Downloaded verified PDF for notification {notification_id} ({len(content)} bytes)")
            return dest_path
    except Exception as e:
        logger.error(f"Error downloading PDF from {url}: {e}")

    return None


def extract_text_from_pdf(pdf_path: Path, max_pages: int = 25) -> str:
    """Extract raw text from a PDF file using PyMuPDF."""
    if not pdf_path.exists():
        return ""

    text_parts: list[str] = []
    try:
        doc = pymupdf.open(str(pdf_path))
        num_pages = min(len(doc), max_pages)

        for page_num in range(num_pages):
            page = doc[page_num]
            page_text = page.get_text("text")
            if page_text:
                text_parts.append(page_text)

        doc.close()
    except Exception as e:
        logger.error(f"Error extracting text from {pdf_path}: {e}")

    return "\n\n".join(text_parts).strip()
