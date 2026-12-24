# SPDX-License-Identifier: Apache-2.0
"""What to tell the owner when the model gives no answer.

A wrong key is the most common first mistake, and the traceback of one is 450 lines long. The command line,
the console and the server's log all take their sentence from here. It names the setting to look at and
never repeats the request, because the log must not hold what visitors ask.
"""

from __future__ import annotations

import re
import sys

_FOR_STATUS = {
    400: "The provider rejects the request. It may not support AI_OUTPUT_MODE, AI_REASONING_EFFORT or another "
         "AI_… setting of yours.",
    401: "The provider refuses the key. Check AI_API_KEY.",
    402: "The account at the provider has no credit left.",
    403: "The key is not allowed to use this model. Check AI_API_KEY and AI_MODEL.",
    404: "The provider does not know this model or this address. Check AI_MODEL and AI_BASE_URL.",
    422: "The provider rejects the request. It may not support AI_OUTPUT_MODE, AI_REASONING_EFFORT or another "
         "AI_… setting of yours.",
    429: "The provider is limiting you: too many questions at once, or the quota is used up.",
}
# The status says as little as "rejected" about it, and every server has words of its own.
_TOO_LONG = re.compile(r"context.?(?:length|size|window)|prompt is too long", re.IGNORECASE)


def _errors():
    """pydantic-ai is an optional extra. Whoever got an error from it has it loaded."""
    return sys.modules.get("pydantic_ai.exceptions")


def is_unusable_reply(exc: BaseException) -> bool:
    """The model did reply, but with nothing the engine can use, not even after asking again."""
    errors = _errors()
    return errors is not None and isinstance(exc, errors.UnexpectedModelBehavior)


def explain(exc: BaseException) -> str | None:
    """One sentence for a failed model call, or None for any other error."""
    errors = _errors()
    if errors is None:
        return None
    if isinstance(exc, errors.ModelHTTPError):
        status, model = getattr(exc, "status_code"), getattr(exc, "model_name")
        said = _FOR_STATUS.get(status, "The provider has a problem. Try again later.")
        if 400 <= status < 500 and _TOO_LONG.search(str(getattr(exc, "body", ""))):
            said = ("The notes and the question are more than the model can read at once. Give it more room (with "
                    "Ollama: OLLAMA_CONTEXT_LENGTH=16384 or more), or set AI_MODEL to one that has it.")
        return f"{said} (HTTP {status} for {model})"
    if isinstance(exc, errors.IncompleteToolCall):
        return "The answer was cut off. AI_MAX_OUTPUT_TOKENS may be too small."
    if is_unusable_reply(exc):
        return "The model did not keep to the format. Try another AI_OUTPUT_MODE or another AI_MODEL."
    if isinstance(exc, errors.ModelAPIError):
        return "The model cannot be reached. Check AI_BASE_URL and whether the server behind it is running."
    return None
