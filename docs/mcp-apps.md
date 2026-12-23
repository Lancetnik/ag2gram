# How an agent controls an open MCP App

`open_channel` runs on the AG2 MCP server. `control_feed` runs in the **already open view**, where the scroll position, selection, loaded pages and navigation history live. No copy of that state has to move to Python for the agent to change the view.

## Why not send another tool input?

The [published MCP Apps specification](https://github.com/modelcontextprotocol/ext-apps/blob/main/specification/2026-01-26/apps.mdx) defines `ui/notifications/tool-input` as the complete input of the opening tool call, sent at most once per view. It is not a command stream. `ui/update-model-context` supplies context for future turns, not responses to pending calls.

The [draft specification](https://github.com/modelcontextprotocol/ext-apps/blob/main/specification/draft/apps.mdx) explicitly describes bidirectional `tools/list` and `tools/call`. The [official App SDK](https://apps.extensions.modelcontextprotocol.io/api/classes/app.App.html) and [AppBridge](https://apps.extensions.modelcontextprotocol.io/api/classes/app-bridge.AppBridge.html) implement them. This is a negotiated capability, not a feature every MCP Apps host offers. This demo pins `@modelcontextprotocol/ext-apps` 1.7.5, the version already used by the installed CopilotKit renderer.

## Example: “Find MCP posts”

```mermaid
sequenceDiagram
    participant Agent as AG2 via AG-UI
    participant Host as CopilotKit + AppBridge
    participant App as Reader App
    participant Server as AG2 MCPServer
    Agent->>Host: open_channel()
    Host->>Server: tools/call open_channel
    Server-->>Host: result + UI resource reference
    Host->>Server: resources/read ui://ag2gram/channel
    Server-->>Host: self-contained HTML
    App->>Host: ui/initialize (tools capability)
    Host-->>App: capabilities + initial host context
    App->>Host: ui/notifications/initialized
    Host->>App: opening tool-input and tool-result, once
    Host->>App: tools/list
    App-->>Host: control_feed + inputSchema
    Note over Host: Register allowlisted tool via useFrontendTool
    Agent->>Host: control_feed(search, MCP)
    Host->>App: tools/call control_feed
    App->>Host: tools/call get_posts(query)
    Host->>Server: tools/call get_posts (app only)
    Server-->>Host: posts
    Host-->>App: posts
    App->>Host: ui/update-model-context (selection and viewport)
    App-->>Host: CallToolResult with structuredContent
    Host-->>Agent: count and ranked metadata, not the page
```

A click on a post changes the context without an LLM call. The summary button beside each post updates the selection first, then sends **Перескажи этот пост** via `ui/message`. The host marks this turn as a reader action in AG-UI metadata so the chat shows only the reply. The agent gets the ID from context and calls `inspect`. Manually typed messages stay visible even if the wording is identical. The host renders `inline` as split view, `fullscreen` as a modal, and `pip` as a compact tray. No mode change replaces the iframe.

## Where host-specific code remains

- AG2 1.4.4's injected `ag2ui` runtime can call server tools but does not register view tools. [server.py](../server.py) uses `MCPApp(..., inject_runtime=False)` and serves the [bundled App](../reader/build.mjs) instead. Do not initialize two SDKs in the same frame.
- CopilotKit 1.93.1's `MCPAppsActivityRenderer` keeps its bridge private. [Reader.jsx](../reader/Reader.jsx) uses CopilotKit's `buildSandboxHTML` and an official `AppBridge` rather than patching the renderer. The sandbox does not grant `allow-same-origin`. The host only accepts the configured server/resource, exposes `control_feed` to the model, and forwards only `get_posts` from the widget.
- CopilotKit's `__proxiedMCPRequest` envelope is **runtime-specific**, not MCP. It is isolated in `proxy()`. A separate AG-UI client for each presentation request avoids blocking a nested server read behind the chat turn waiting for that very read. The Telegram launch header stays in the host, never in the app document.
- The CopilotKit runtime ends the opener run after returning the activity. [main.jsx](../main.jsx) resumes the turn once if it ended with a tool result, after discovery and registration. This is orchestration, not a protocol requirement. Revisit it and `proxy()` on a CopilotKit upgrade.

## Verification

`pnpm test` connects a real `App` and `AppBridge` using the SDK's paired in-memory transports. It verifies schema discovery, nested calls, separate context updates, one opening input across multiple commands, invalid input and error recovery. It does not need Telegram, a browser or an OpenAI key.

For a browser check, run `./run.sh --agent` and ask **Открой Telegram и найди посты про MCP**. The fixture has three matches. Collapse the view, ask **Топ-2 по реакциям**, select №104, then ask **О чём этот пост?**. The answer should describe dark mode. **Верни как было** restores the three matches. From fullscreen, tap the summary icon next to a different post. Check that the view returns to split mode, the selection changes and the summary appears in chat.
