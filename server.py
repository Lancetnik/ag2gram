# Copyright (c) 2026, AG2ai, Inc., AG2ai open-source projects maintainers and core contributors
#
# SPDX-License-Identifier: Apache-2.0

"""Run the throwaway AG2gram demo. Only the CopilotKit host faces the browser."""

import argparse
import asyncio
import os
import secrets
import socket
from pathlib import Path

import uvicorn
from ag2 import Agent
from ag2.mcp import MCPApp, MCPServer
from ag2.testing import TestConfig
from starlette.datastructures import Headers
from starlette.responses import Response
from starlette.types import Receive, Scope, Send

from assistant import make_agent_app
from inbox import DemoInbox, LiveInbox


async def open_channel() -> dict:
    """Show the embedded @fastnewsdev reader. Posts go to the widget, not the agent."""
    return {"channel": "fastnewsdev"}


class Backend:
    def __init__(self, inbox: DemoInbox | LiveInbox, token: str) -> None:
        viewer = MCPApp("ui://ag2gram/channel", Path(__file__).with_name("viewer.html"), title="AG2gram")
        viewer.tool(open_channel)
        viewer.tool(inbox.get_posts, visibility=["app"], description="Read one page of @fastnewsdev, newest first.")
        # The JS MCP client negotiates UI support at initialize; keep the HTTP
        # session so the later tools/list still sees that capability.
        self.mcp = MCPServer(Agent("reader", config=TestConfig()), apps=[viewer], sessions=False)
        self.agent = make_agent_app()
        self.token = token

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "lifespan":
            await self.mcp(scope, receive, send)
        elif not secrets.compare_digest(Headers(scope=scope).get("x-ag2gram", ""), self.token):
            await Response(status_code=403)(scope, receive, send)
        elif scope["path"] == "/agent/":
            await self.agent({**scope, "path": "/"}, receive, send)
        else:
            await self.mcp(scope, receive, send)


async def run(inbox: DemoInbox | LiveInbox, port: int) -> None:
    token = secrets.token_hex(32)
    backend = Backend(inbox, token)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        env = {
            "PATH": os.environ["PATH"],
            "COPILOTKIT_TELEMETRY_DISABLED": "true",
            "AG2GRAM_INTERNAL": token,
            "AG2GRAM_PORT": str(port),
            "AG2GRAM_API": f"http://127.0.0.1:{sock.getsockname()[1]}",
        }
        if isinstance(inbox, LiveInbox):
            env["AG2GRAM_OWNER"] = str(inbox.owner_id)
        if bot_token := os.getenv("AG2GRAM_BOT_TOKEN"):
            env["AG2GRAM_BOT_TOKEN"] = bot_token
        host = await asyncio.create_subprocess_exec(
            "node", "host.mjs", cwd=Path(__file__).parent, env=env, stdin=asyncio.subprocess.PIPE
        )
        server = uvicorn.Server(uvicorn.Config(backend, log_level="warning", access_log=False, proxy_headers=False))
        api = asyncio.create_task(server.serve(sockets=[sock]))
        try:
            await asyncio.wait([api, asyncio.create_task(host.wait())], return_when=asyncio.FIRST_COMPLETED)
        finally:
            server.should_exit = True
            if host.returncode is None:
                host.terminate()
            await host.wait()
            await api


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", help="read only @fastnewsdev with an existing session")
    parser.add_argument("--port", type=int, default=3210)
    args = parser.parse_args()
    if not args.live:
        await run(DemoInbox(), args.port)
        return
    directory = os.getenv("AG2GRAM_SESSION_DIR")
    if not directory:
        parser.error("--live requires AG2GRAM_SESSION_DIR")
    live = LiveInbox(Path(directory).expanduser())
    await live.connect()
    try:
        await run(live, args.port)
    finally:
        await live.disconnect()


if __name__ == "__main__":
    asyncio.run(main())
