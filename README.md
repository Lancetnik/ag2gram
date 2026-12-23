# AG2gram

**We put Telegram inside Telegram so you can read Telegram without leaving Telegram.**

Send “Открой мне Telegram” (“Open Telegram for me”). An [AG2](https://github.com/ag2ai/ag2) agent opens a working channel reader inside its reply. Scroll back through posts, expand long messages, or switch the reader to fullscreen. In live mode you can open a post in the *other* Telegram.

<img src="docs/demo.jpg" width="320" alt="The AG2gram chat showing a scrollable MCP App with fictional Russian-language posts">

## Run the demo

You need [uv](https://docs.astral.sh/uv/), Node.js 22.12+ and pnpm 10. The launcher installs dependencies, builds the UI and starts both servers. No bot, Telegram account or model API key is needed.

```sh
git clone https://github.com/Lancetnik/ag2gram.git
cd ag2gram
./run.sh
```

Open <http://127.0.0.1:3210>, press **↑** and try **Загрузить ещё** (load more). **Заново** resets the demo. To use another port, run `./run.sh --port 3211`.

The default feed contains eight fictional posts. The UI is in Russian. The agent is deliberately scripted: any nonempty message triggers the same tool. The AG-UI round trip, MCP tool calls and sandboxed widget are real.

## How it works

```text
Browser or Telegram Mini App
  └─ CopilotKit (React + Node)
       ├─ AG-UI → AG2 agent → open_channel()
       └─ MCP   → AG2 MCPServer → viewer.html → get_posts(before)
```

- [assistant.py](assistant.py) uses the `open_channel` tool advertised by [CopilotKit](https://docs.copilotkit.ai/ag2/generative-ui/mcp-apps). Its result identifies the channel, not the posts.
- [server.py](server.py) binds that tool to an [MCP App](https://docs.ag2.ai/docs/user-guide/tools/mcp_apps/). [main.jsx](main.jsx) renders the activity in a sandboxed iframe.
- [viewer.html](viewer.html) requests each page through `ag2ui.callTool`. Scrolling does not start another agent turn. [inbox.py](inbox.py) supplies either the fixtures or one public channel. There is no external LLM call.

## Optional: read the live channel

Live mode is a single-user prototype for [@fastnewsdev](https://t.me/fastnewsdev). It shows text, view counts and attachment labels, not media downloads. It does not enumerate dialogs, send messages or mark them read.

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
