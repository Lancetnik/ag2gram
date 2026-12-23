# AG2gram

**We put Telegram inside Telegram so you can read Telegram without leaving Telegram.**

Send “Открой мне Telegram” (“Open Telegram for me”). An [AG2](https://github.com/ag2ai/ag2) agent opens a working channel reader inside its reply. The reader opens at the latest post. Scroll up for older messages, search the loaded posts, or switch to fullscreen. In live mode you can open a post in the *other* Telegram.

<img src="docs/demo.jpg" width="320" alt="The AG2gram chat showing a scrollable MCP App with fictional Russian-language posts">

## Run the demo

You need [uv](https://docs.astral.sh/uv/), Node.js 22.12+ and pnpm 10. The launcher installs dependencies, builds the UI and starts both servers. No bot, Telegram account or model API key is needed.

```sh
git clone https://github.com/Lancetnik/ag2gram.git
cd ag2gram
./run.sh
```

Open <http://127.0.0.1:3210>, type and send “Открой мне Telegram” and scroll up inside the channel. Tap **↓** to jump back to the latest post. **Заново** resets the demo. To use another port, run `./run.sh --port 3211`.

The default feed contains eight fictional posts. The UI is in Russian. The agent is deliberately scripted: any nonempty message triggers the same tool. The AG-UI round trip, MCP tool calls and sandboxed widget are real.

## Optional: chat with the reader

Set `OPENAI_API_KEY` in the server environment or in `~/.config/ag2gram/openai.env` (keep this file private, mode `0600`). Run `./run.sh --agent` with the fictional feed, or add `--agent` to the live command below. The agent uses `gpt-6-luna` via the Responses API with medium reasoning and `store=False`. API usage is billed to your OpenAI account. With a bot token, agent mode requires the live owner check.

Try **Открой Telegram и найди посты про MCP** → **Покажи топ-3 по реакциям**. Tap a post, ask **А о чём этот?**, then **Что было раньше на ту же тему?** and **Верни меня назад**. Tap the arrows with sparkles beside any post to get a summary in the chat. Use the down chevron in the reader header to collapse it to a tray. Tap the tray to restore the split view, or use the fullscreen icon in the header to expand the reader. These transitions keep the same iframe.

Live agent search requests up to 12 recent matches from Telegram. Sorting ranks the current selection or loaded timeline, not the entire channel. Related posts use word overlap among older loaded posts. The header's manual search only scans the current view.

**Data flow:** agent mode sends chat history, widget state (IDs, search terms and selection) and tool results to OpenAI. `inspect` includes the requested post's text (up to 5,000 characters), which can remain in later turns. Scrolling alone makes no model calls. Telegram credentials, thumbnails and full feed pages are not supplied to the model. Omit `--agent` to avoid OpenAI entirely.

## How it works

```text
Browser or Telegram Mini App
  └─ CopilotKit (React + Node)
       ├─ AG-UI ↔ AG2 agent (scripted or GPT-6 Luna)
       ├─ MCP runtime ↔ AG2 MCPServer: open_channel, get_posts (app only)
       └─ AppBridge ↔ sandboxed App: control_feed (view tool), context, messages
```

- [assistant.py](assistant.py) uses the `open_channel` tool advertised by [CopilotKit](https://docs.copilotkit.ai/ag2/generative-ui/mcp-apps). Its result identifies the channel, not the posts.
- [server.py](server.py) binds the opener to an [AG2 MCP App](https://docs.ag2.ai/docs/user-guide/tools/mcp_apps/). The build bundles [the reader](reader/viewer.html) and the official MCP Apps SDK into one HTML resource. Only the reader can call `get_posts` via `App.callServerTool`.
- [Reader.jsx](reader/Reader.jsx) hosts the view in CopilotKit's sandbox using the official `AppBridge`. It discovers the view's `control_feed` tool via `tools/list` and exposes it to the agent through `useFrontendTool`. Calls go back into the same iframe via `tools/call`; the tool returns a normal MCP result, not a context update.
- `ui/update-model-context` carries the selection and viewport, `ui/message` starts a question, and `ui/request-display-mode` switches between inline, fullscreen and a compact `pip` presentation.

See [MCP Apps integration notes](docs/mcp-apps.md) for the protocol trace, host-specific adapters and known limits. Run `pnpm test` for offline SDK round-trip tests.

## Optional: read the live channel

Live mode is a single-user prototype for [@fastnewsdev](https://t.me/fastnewsdev). It shows formatted text, link previews, small Telegram-hosted thumbnails, view counts, reactions and comment counts. Reactions are read-only; discussion links open Telegram. It does not enumerate dialogs, send messages or mark them read.

Use your **own** authorized Telethon session. Keep these files in a private directory **outside** the checkout:

- `session.session` — an existing Telethon SQLite session, not in use by another process.
- `.env` — `TG_API_ID` and `TG_API_HASH` from your [Telegram application](https://core.telegram.org/api/obtaining_api_id).

```sh
AG2GRAM_SESSION_DIR="$HOME/.config/ag2gram" ./run.sh --live
```

The Python process opens the SQLite file read-only and uses an in-memory client. The session itself grants account access; the read-only restriction is in this application, not in the credential. Treat the session like a password. Never commit it, share it, or run two clients with the same session simultaneously.

## Optional: launch inside Telegram

1. Create a bot with [BotFather](https://t.me/BotFather). Set `AG2GRAM_BOT_TOKEN` in the server environment **before** running the launcher. Do not put it in frontend code.
2. Start the demo or live mode. Route an HTTPS origin to the Node listener on `127.0.0.1:3210`, preserving paths and streaming responses. Never expose the internal Python port.
3. Set that HTTPS URL as the bot's [Main Mini App](https://core.telegram.org/bots/webapps#launching-the-main-mini-app). Open it from the bot profile.

With the token set, the host requires Telegram-signed launch data no more than one hour old. Live mode additionally checks the user ID against the Telethon session owner. Without the token, the local preview has no user authentication: **do not publish or tunnel it**.

This is an unofficial demo, not a general-purpose Telegram client. Review the [Telegram API terms](https://core.telegram.org/api/terms) and [content licensing rules](https://telegram.org/tos/content-licensing) before adapting it.
