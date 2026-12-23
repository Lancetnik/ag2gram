#!/bin/sh
set -eu
cd "$(dirname "$0")"
if [ "${1:-}" = "--live" ] && [ -z "${AG2GRAM_SESSION_DIR:-}" ]; then
  echo 'Set AG2GRAM_SESSION_DIR to a private directory outside the repository.' >&2
  exit 1
fi
pnpm install --frozen-lockfile --ignore-scripts --config.auto-install-peers=false
pnpm build
exec uv run --no-project --python 3.13 --with 'ag2[ag-ui,mcp,openai]==1.4.4' \
  --with 'telethon==1.46.0' --with python-dotenv --with uvicorn python server.py "$@"
