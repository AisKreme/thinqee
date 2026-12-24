# SPDX-License-Identifier: Apache-2.0
"""The MCP server: two sharp tools wrapping the pipeline. Adapter only — no core logic here."""

from __future__ import annotations

import inspect
from typing import Annotated, Any, Callable

# Not lazy, unlike elsewhere: this module is only ever loaded to run an MCP server, and the
# tool signatures below have to resolve `Context` from here.
from mcp.server.mcpserver import Context, MCPServer
from mcp.types import ToolAnnotations
from pydantic import Field

from thinqee.api.schemas import MAX_QUESTION_CHARS
from thinqee.observability import span

# The same bounds as /api/ask, written into the tool's schema so a client knows them beforehand.
Question = Annotated[str, Field(min_length=1, max_length=MAX_QUESTION_CHARS)]

# Where the answers come from, injected: the adapter never builds it. Two kinds:
#   * a plain function (question, mode) -> AskResult: the pipeline itself, for the owner's own stdio server;
#   * a coroutine function (question, mode, request) -> AskResponse: the guarded path of the public API,
#     which needs the HTTP request to know whose rate limit a question counts against.
AnswerFn = Callable[..., Any]

_ASK_DESC = (
    "Ask this person how they actually work, think, and decide (their methods, values, and "
    "logistics). Answers are grounded ONLY in their signed notes and cite their sources. If "
    "something is not in their notes you get an honest 'not in my notes' — surface that as-is; do "
    "NOT retry, paraphrase around it, or answer on their behalf. Private, third-party, or off-topic "
    "prompts get a one-line in-voice refusal. Read-only and rate-limited."
)
_PERSPECTIVE_DESC = (
    "Get this person's perspective on a contested topic: their position, the strongest "
    "counter-position they genuinely take seriously, and what would change their mind — all from "
    "their signed position notes. If they have no documented stance you get an honest 'no documented "
    "stance', which you should relay rather than invent one. Read-only."
)


def _format(result) -> str:
    text = getattr(result, "answer", str(result))
    sources = getattr(result, "sources", None) or []
    if sources:
        text += "\n\nsources: " + ", ".join(getattr(s, "path", s) for s in sources)
    return text


def register_persona_tools(mcp, answer_fn: AnswerFn) -> None:
    """Register the two public persona tools (``ask``/``perspective``) on an MCP server. Shared so
    the owner-MCP proxy (Q18) mounts the same read-only persona tools without a second definition."""
    read_only = ToolAnnotations(read_only_hint=True, idempotent_hint=True, open_world_hint=False)

    # The pipeline is synchronous (pydantic-ai run_sync); MCP handlers run inside an event loop,
    # so we offload to a worker thread — exactly as the HTTP API does with run_in_threadpool.
    from anyio.to_thread import run_sync as run_in_thread

    async def answered(tool: str, question: str, mode: str, ctx: Context) -> str:
        with span("thinqee.mcp", **{"surface": "mcp", "thinqee.tool": tool}):
            if inspect.iscoroutinefunction(answer_fn):
                return _format(await answer_fn(question, mode, ctx.request_context.request))
            return _format(await run_in_thread(answer_fn, question, mode))

    @mcp.tool(description=_ASK_DESC, annotations=read_only)
    async def ask(question: Question, ctx: Context) -> str:
        return await answered("ask", question, "qa", ctx)

    @mcp.tool(description=_PERSPECTIVE_DESC, annotations=read_only)
    async def perspective(topic: Question, ctx: Context) -> str:
        return await answered("perspective", topic, "perspective", ctx)


def build_mcp_server(answer_fn: AnswerFn, *, persona_name: str = "the persona"):
    """Build an MCP server exposing ``ask`` and ``perspective`` over the injected pipeline."""
    mcp = MCPServer(
        f"thinqee · {persona_name}",
        instructions=(
            f"Consult {persona_name}'s thinqee persona. Answers are grounded in their signed notes "
            "and cited, or honestly declined. 'Not in my notes' is a valid, expected result."
        ),
    )
    register_persona_tools(mcp, answer_fn)
    return mcp
