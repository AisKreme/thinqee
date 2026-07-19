# SPDX-License-Identifier: Apache-2.0
"""Prompt loading: packaged engine defaults, overridable per persona repo.

A persona repo may ship its own ``prompts/<name>.md`` (sibling of ``knowledge/``); if present it wins.

The value that actually busts the answer cache is ``PROMPT_VERSION`` (env, default in ``config.py``,
folded into ``cache_key``) — a prompt change must bump that. The ``<!-- prompt_version: … -->`` marker
in each prompt file is a human-readable label kept in sync with it by convention; ``extract_prompt_version``
reads that marker for tooling/manifests, but it is NOT itself wired into the cache key.
"""

from __future__ import annotations

import re
from importlib import resources
from pathlib import Path

_VERSION_RE = re.compile(r"prompt_version:\s*([^\s>]+)")


def load_prompt_text(name: str, *, override_dir: str | Path | None = None) -> str:
    """Return the raw text of prompt ``name`` (without the ``.md``), override taking precedence."""
    if override_dir is not None:
        candidate = Path(override_dir) / f"{name}.md"
        if candidate.is_file():
            return candidate.read_text(encoding="utf-8")
    return resources.files("thinqee.prompts").joinpath(f"{name}.md").read_text(encoding="utf-8")


def extract_prompt_version(text: str, default: str = "v1") -> str:
    match = _VERSION_RE.search(text)
    return match.group(1) if match else default
