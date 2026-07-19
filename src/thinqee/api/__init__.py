# SPDX-License-Identifier: Apache-2.0
"""The public HTTP surface: a hardened /api/ask, an answer cache, rate limits, and the widget.

Import requires the ``[api]`` extra (FastAPI + uvicorn). Every guard here exists to let a public
link (a stranger's phone, a LinkedIn spike) hit the engine safely without leaking the key or
bankrupting a free tier.
"""

from thinqee.api.app import create_app

__all__ = ["create_app"]
