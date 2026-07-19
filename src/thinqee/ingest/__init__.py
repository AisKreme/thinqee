# SPDX-License-Identifier: Apache-2.0
"""Source ingestion: fetch external material into text + provenance for the Librarian.

Raw source text is never written into the knowledge base — it lives only for the duration of a
pipeline run; only the distilled delta-note and the provenance are persisted (principle 5, and
the copyright story in ADR-004).
"""

from thinqee.ingest.fetchers import fetch_book, fetch_pdf, fetch_source, fetch_url

__all__ = ["fetch_book", "fetch_pdf", "fetch_source", "fetch_url"]
