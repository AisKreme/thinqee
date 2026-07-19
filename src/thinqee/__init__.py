# SPDX-License-Identifier: Apache-2.0
"""thinqee — an honest, cite-or-abstain persona engine.

The engine is persona-agnostic: point it at a knowledge base (``THINQEE_KB_PATH``)
and it answers strictly from those signed notes, or abstains. A persona is an
*instance* (a ``knowledge/`` corpus + config), never something baked into this code.
"""

# Single source of truth is pyproject.toml — read the installed distribution's metadata so the two
# can never drift (the 0.9.0 wheel shipped a stale hardcoded string; caught by the release smoke test).
from importlib.metadata import PackageNotFoundError, version as _dist_version

try:
    __version__ = _dist_version("thinqee")
except PackageNotFoundError:  # a source tree that was never pip-installed
    __version__ = "0.0.0.dev0"

from thinqee.config import Settings, get_settings

__all__ = ["Settings", "get_settings", "__version__"]
