import { HttpAgent } from '@ag-ui/client';
import { CopilotRuntime, createCopilotRuntimeHandler } from '@copilotkit/runtime/v2';
import { serve } from '@hono/node-server';
import { serveStatic } from '@hono/node-server/serve-static';
import { parse, validate } from '@tma.js/init-data-node';
import { Hono } from 'hono';

// Shut down with the Python parent even if it is killed during a run.
process.stdin.on('end', () => process.exit(0)).resume();
const port = Number(process.env.AG2GRAM_PORT);
const api = process.env.AG2GRAM_API;
const headers = { 'x-ag2gram': process.env.AG2GRAM_INTERNAL };
const owner = process.env.AG2GRAM_OWNER;
const botToken = process.env.AG2GRAM_BOT_TOKEN;
const runtime = new CopilotRuntime({
  agents: { reader: new HttpAgent({ url: `${api}/agent/`, headers }) },
  mcpApps: { servers: [{ type: 'http', url: `${api}/mcp`, serverId: 'ag2gram', headers }] },
});
const handle = createCopilotRuntimeHandler({ runtime, basePath: '/api/copilotkit' });
const app = new Hono();

// Without a bot token the live reader is for loopback only. In Mini App mode
// require Telegram-signed launch data for the session owner on every API call.
app.use('*', async (c, next) => {
  const host = c.req.header('host');
  if (!botToken && host !== `127.0.0.1:${port}` && host !== `localhost:${port}`) return c.text('Local only', 403);
  if (c.req.path.startsWith('/api/')) {
    if (c.req.header('sec-fetch-site') === 'cross-site') return c.text('Forbidden', 403);
    if (botToken) {
      try {
        const data = c.req.header('x-telegram-init-data') || '';
        validate(data, botToken, { expiresIn: 3600 });
        if (owner && String(parse(data).user?.id) !== owner) throw new Error();
      } catch {
        return c.text('Откройте Mini App заново в Telegram.', 403);
      }
      c.req.raw.headers.delete('x-telegram-init-data');
    }
    c.req.raw.headers.delete('x-ag2gram');
    c.header('Cache-Control', 'no-store');
    if (c.req.path === '/api/mode') return c.json({ agent: process.env.AG2GRAM_AGENT === '1' });
  }
  await next();
});
app.all('/api/copilotkit/*', c => handle(c.req.raw));
app.use('*', serveStatic({ root: './dist' }));
serve({ fetch: app.fetch, hostname: '127.0.0.1', port }, () => {
  console.log(`AG2gram · ${owner ? 'live' : 'demo'} · http://127.0.0.1:${port} ${botToken ? '(Telegram only)' : ''}`);
});
