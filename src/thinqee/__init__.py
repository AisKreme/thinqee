# SPDX-License-Identifier: Apache-2.0
"""thinqee — an honest, cite-or-abstain persona engine.

The engine is persona-agnostic: point it at a knowledge base (``THINQEE_KB_PATH``)
and it answers strictly from those signed notes, or abstains. A persona is an
*instance* (a ``knowledge/`` corpus + config), never something baked into this code.
"""

__version__ = "0.8.0"

from thinqee.config import Settings, get_settings

__all__ = ["Settings", "get_settings", "__version__"]
