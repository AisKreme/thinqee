# SPDX-License-Identifier: Apache-2.0
"""Pre-warm the answer cache with the persona's chip questions.

This used to be a `thinqee warm` command you had to remember to run after every deploy and every
knowledge-base change — and forgetting it meant the first visitor paid the full model latency on a
question you had already promised them on the front page. It is now automatic: `serve` runs it once
at startup, in a background thread, because a KB change requires a restart anyway (the KB is loaded
once) — so "at boot" covers every case the manual command covered.

The work is a plain function so it stays testable, and so a boot-time model or network failure is a
logged line rather than a server that won't come up.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from thinqee.config import Settings
    from thinqee.kb.loader import KnowledgeBase


def warm_jobs(kb: "KnowledgeBase") -> list[tuple[str, str | None]]:
    """The ``(question, page)`` pairs to warm: the terminal's en+de chips (page-less), plus the chat
    skin's per-page site chips WITH their ``page_path`` — a site chip's cache key carries the page, so
    a page-less warm would never populate the entries the chat skin actually reads."""
    from thinqee.api.app import _chips

    chip_langs = [c for c in kb.chips if c != "site"]
    jobs: list[tuple[str, str | None]] = [(q, None) for c in chip_langs for q in _chips(kb, c)]
    for page_path, entry in (kb.chips.get("site") or {}).items():
        for q in (entry.get("chips") or []) if isinstance(entry, dict) else []:
            jobs.append((q, page_path))
    return jobs


def warm_cache(settings: "Settings", kb: "KnowledgeBase", model) -> tuple[int, int]:
    """Fill the answer cache with the chip questions. Returns ``(warmed, total)``.

    Mirrors the API's two-stage cache exactly (via the shared ``store_key``): a non-``site`` answer is
    stored page-less, so one warmed chip serves every page and both skins instead of one entry per URL.
    Warming never touches the daily visitor budget — it is the owner's own traffic.
    """
    import os

    from thinqee.agents.pipeline import ask as run_pipeline
    from thinqee.api.app import _result_to_payload, store_key
    from thinqee.api.cache import Cache, cache_key

    cache = Cache(settings.data_dir / "cache.db")
    base_url = os.environ.get("THINQEE_BASE_URL", "")
    jobs = warm_jobs(kb)

    def _key(question: str, page: str | None) -> str:
        return cache_key(question, kb_sha=kb.manifest.kb_commit_sha,
                         prompt_version=settings.prompt_version,
                         model_id=settings.model_id, page=page)

    warmed = 0
    for question, page in jobs:
        key_page, key_pageless = _key(question, page), _key(question, None)
        if cache.get(key_page) is not None or cache.get(key_pageless) is not None:
            continue
        result = run_pipeline(question, kb, model, override_dir=settings.prompts_dir, page=page)
        payload = _result_to_payload(result, kb=kb, base_url=base_url)
        cache.set(store_key(payload["lane"], key_page, key_pageless), payload)
        warmed += 1
    return warmed, len(jobs)
