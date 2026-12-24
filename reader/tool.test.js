import assert from 'node:assert/strict';
import test from 'node:test';
import { App } from '@modelcontextprotocol/ext-apps';
import { AppBridge } from '@modelcontextprotocol/ext-apps/app-bridge';
import { InMemoryTransport } from '@modelcontextprotocol/sdk/inMemory.js';
import { connectFeedTool, rankPosts, registerFeedTool } from './tool.js';

const info = { name: 'test', version: '1' };
const args = { action: 'search', query: 'MCP', limit: 0, metric: 'date', postId: 0 };

test('search ranks all matches before limiting the visible posts', () => {
  const ids = [105, 104, 103, 102];
  const summary = id => ({ id, reactions: id === 102 ? 10 : 2, views: 200 - id });
  assert.deepEqual(rankPosts(ids, summary, 'reactions', 2), { sample: 4, ids: [102, 105] });
  assert.deepEqual(rankPosts(ids, summary, 'views', 2).ids, [102, 103]);
  assert.deepEqual(rankPosts(ids, summary, 'date', 3).ids, [105, 104, 103]);
  assert.deepEqual(rankPosts(ids, summary, 'date', 0).ids, ids);
});

async function pair(t, execute) {
  const app = new App(info, { tools: {} }, { autoResize: false });
  const host = new AppBridge(null, info, { serverTools: {}, updateModelContext: { structuredContent: {} } });
  const [a, b] = InMemoryTransport.createLinkedPair();
  t.after(() => Promise.all([app.close(), host.close()]));
  const inputs = [], contexts = [];
  app.addEventListener('toolinput', event => inputs.push(event.arguments));
  host.onupdatemodelcontext = async ({ structuredContent }) => { contexts.push(structuredContent); return {}; };
  host.oncalltool = async ({ name, arguments: params }) => {
    assert.equal(name, 'get_posts');
    return { content: [], structuredContent: { query: params.query, count: 3 } };
  };
  registerFeedTool(app, command => execute(app, command));
  await host.connect(a);
  await app.connect(b);
  const tool = await connectFeedTool(host, { toolInput: {}, result: { content: [] } });
  return { tool, contexts, inputs };
}

test('tools/list exposes the full command schema, not an empty object', async t => {
  const { tool } = await pair(t, () => ({}));
  assert.equal(tool.name, 'control_feed');
  const schema = tool.parameters['~standard'].jsonSchema.input({ target: 'draft-07' });
  assert.deepEqual(schema.required.sort(), Object.keys(args).sort());
  assert.ok(schema.properties.action.enum.includes('inspect'));
});

test('nested view → server call returns to the host without an acknowledgement in context', async t => {
  const { tool, contexts, inputs } = await pair(t, async (app, command) => {
    const result = await app.callServerTool({ name: 'get_posts', arguments: { query: command.query } });
    await app.updateModelContext({ structuredContent: { selected: 105 } });
    return result.structuredContent;
  });
  assert.deepEqual(await tool.handler(args), { query: 'MCP', count: 3 });
  assert.deepEqual(await tool.handler({ ...args, query: 'AG2' }), { query: 'AG2', count: 3 });
  assert.deepEqual(inputs, [{}]);
  assert.deepEqual(contexts, [{ selected: 105 }, { selected: 105 }]);
});

test('invalid calls do not run; a view error cannot leak an exception or poison the next call', async t => {
  let calls = 0;
  const { tool } = await pair(t, () => {
    if (++calls === 1) throw Error('private data');
    return { selected: 107 };
  });
  assert.deepEqual(await tool.handler({ ...args, action: 'send' }), { error: 'Invalid reader command' });
  assert.equal(calls, 0);
  assert.deepEqual(await tool.handler(args), { error: 'Не удалось выполнить команду ленты' });
  assert.deepEqual(await tool.handler(args), { selected: 107 });
});
