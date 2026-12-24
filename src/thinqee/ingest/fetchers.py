# SPDX-License-Identifier: Apache-2.0
"""Fetchers turn a source reference into ``(text | None, Provenance)``.

- URL: fetch + strip HTML to main text.
- PDF: local text extraction (pure-Python ``pypdf``); scanned PDFs (no text) return ``None``.
- Book: works from owner-provided notes if any, else returns ``None`` → a question-only stub.

``text is None`` signals "no usable text" — the Librarian then produces a stub, never fabricates.
"""

from __future__ import annotations

import html
import re
import ssl
import urllib.request
from pathlib import Path

from thinqee.kb.models import Provenance


def _ssl_context() -> ssl.SSLContext:
    """A verifying SSL context backed by certifi's CA bundle when available (fixes macOS stdlib)."""
    try:
        import certifi

        return ssl.create_default_context(cafile=certifi.where())
    except ImportError:  # pragma: no cover - certifi ships transitively with the agents extra
        return ssl.create_default_context()

_TAG_RE = re.compile(r"<[^>]+>")
_SCRIPT_STYLE_RE = re.compile(r"<(script|style)[^>]*>.*?</\1>", re.IGNORECASE | re.DOTALL)
_TITLE_RE = re.compile(r"<title[^>]*>(.*?)</title>", re.IGNORECASE | re.DOTALL)
_WS_RE = re.compile(r"[ \t]*\n[ \t]*")


def _strip_html(raw: str) -> tuple[str, str | None]:
    """Return (text, title). A tiny readability substitute — good enough for delta distillation."""
    title_match = _TITLE_RE.search(raw)
    title = html.unescape(_TAG_RE.sub("", title_match.group(1))).strip() if title_match else None
    without_scripts = _SCRIPT_STYLE_RE.sub(" ", raw)
    text = html.unescape(_TAG_RE.sub(" ", without_scripts))
    text = _WS_RE.sub("\n", re.sub(r"[ \t]{2,}", " ", text)).strip()
    return text, title


# Cap the download so a giant page can't exhaust memory (safety, not a size we ever need).
_MAX_FETCH_BYTES = 8_000_000


def _download(url: str, timeout: float) -> tuple[bytes, str]:
    """What is at ``url`` and its charset. Python would open ``file://`` just as well, and a sitemap
    written by somebody else could then name a file of the owner."""
    if not url.lower().startswith(("http://", "https://")):
        raise ValueError(f"only http and https addresses are fetched, not {url!r}")
    req = urllib.request.Request(url, headers={"User-Agent": "thinqee-ingest/0.1"})
    with urllib.request.urlopen(req, timeout=timeout, context=_ssl_context()) as resp:  # noqa: S310
        return resp.read(_MAX_FETCH_BYTES), resp.headers.get_content_charset() or "utf-8"


def fetch_url(url: str, *, timeout: float = 20.0) -> tuple[str | None, Provenance]:
    """Fetch a URL and extract its main text. Never writes the raw page to disk."""
    raw, charset = _download(url, timeout)
    text, title = _strip_html(raw.decode(charset, errors="replace"))
    return (text or None), Provenance(title=title or url, url=url)


def fetch_pdf(path: str | Path) -> tuple[str | None, Provenance]:
    """Extract text from a local PDF. Scanned PDFs (no embedded text) return ``None``."""
    try:
        from pypdf import PdfReader
    except ImportError as exc:  # pragma: no cover - install-path guidance
        raise RuntimeError(
            "PDF ingestion needs the [ingest] extra: pip install 'thinqee[ingest]'"
        ) from exc

    p = Path(path)
    reader = PdfReader(str(p))
    pages = [(page.extract_text() or "").strip() for page in reader.pages]
    text = "\n\n".join(filter(None, pages)).strip()
    meta = reader.metadata or {}
    provenance = Provenance(title=(meta.get("/Title") or p.stem), author=meta.get("/Author"))
    return (text or None), provenance  # None ⇒ scanned/empty → caller logs and skips


def fetch_book(title: str, *, author: str | None = None, notes: str | None = None) -> tuple[str | None, Provenance]:
    """A book with no full text: use owner-provided notes if any, else None (→ question stub)."""
    return (notes or None), Provenance(title=title, author=author)


def _sitemap_locs(url: str, *, timeout: float = 20.0) -> list[str]:
    # defusedxml disables entity expansion + external DTD/entity fetching (XXE / billion-laughs).
    try:
        from defusedxml.ElementTree import fromstring
    except ImportError as exc:  # pragma: no cover - install-path guidance
        raise RuntimeError(
            "Sitemap ingestion needs the [ingest] extra: pip install 'thinqee[ingest]'"
        ) from exc

    raw, _charset = _download(url, timeout)
    root = fromstring(raw)
    return [el.text.strip() for el in root.iter() if el.tag.endswith("loc") and el.text]


def fetch_sitemap(url: str, *, timeout: float = 20.0) -> list[str]:
    """Return the page URLs in a sitemap (expands a sitemap *index* one level to its page URLs)."""
    locs = _sitemap_locs(url, timeout=timeout)
    if locs and all(u.endswith(".xml") for u in locs):  # a <sitemapindex> → expand to page URLs
        pages: list[str] = []
        for sub in locs:
            pages.extend(_sitemap_locs(sub, timeout=timeout))
        return pages
    return locs


def fetch_source(source: str, *, notes: str | None = None) -> tuple[str | None, Provenance, str]:
    """Dispatch by shape: URL, local PDF, or a bare title (book). Returns (text, provenance, kind)."""
    if source.startswith(("http://", "https://")):
        text, prov = fetch_url(source)
        return text, prov, "url"
    if source.lower().endswith(".pdf") or Path(source).suffix.lower() == ".pdf":
        text, prov = fetch_pdf(source)
        return text, prov, "pdf"
    text, prov = fetch_book(source, notes=notes)
    return text, prov, "book"
