import { z } from 'zod/v4';

export const summaryRequest = 'Перескажи этот пост';

// Rank the entire sample before limiting what the reader and the agent see.
export function rankPosts(ids, summary, metric, limit) {
  const ranked = ids.map(summary).sort((a, b) =>
    metric === 'date' ? b.id - a.id : b[metric] - a[metric] || b.id - a.id);
  return { sample: ranked.length, ids: ranked.slice(0, limit || ranked.length).map(post => post.id) };
}

// One schema on both sides of the sandbox. Never expose arbitrary tools from a view.
const feedTool = {
  name: 'control_feed',
  description: 'Control the open reader. Search the channel (up to 12 recent matches), sort current results or loaded posts, select, inspect one post text, find related earlier loaded posts by words, go back, latest, reset or get status.',
  inputSchema: z.object({
    action: z.enum(['search', 'sort', 'select', 'inspect', 'related', 'back', 'latest', 'reset', 'status']),
    query: z.string().max(100).describe('Search term, otherwise empty'),
    metric: z.enum(['reactions', 'views', 'date']).describe('For search and sort: reactions for popularity, views for reach, otherwise date'),
    postId: z.number().int().nonnegative().describe('Loaded ID, 0 for current selection or visible post'),
    limit: z.number().int().nonnegative().describe('Number of posts to display for search, sort or related. 0 for all results'),
  }),
};

export function registerFeedTool(app, execute) {
  const { name, ...config } = feedTool;
  app.registerTool(name, config, async args => {
    try {
      const data = await execute(args);
      return { isError: !!data.error, structuredContent: data,
        content: [{ type: 'text', text: data.error || JSON.stringify(data) }] };
    } catch {
      return { isError: true, content: [{ type: 'text', text: 'Не удалось выполнить команду ленты' }] };
    }
  });
}

export async function connectFeedTool(bridge, opener) {
  // These notifications belong to the opening server call, exactly once per view.
  await bridge.sendToolInput({ arguments: opener.toolInput ?? {} });
  if (opener.result) await bridge.sendToolResult(opener.result);
  if (!bridge.getAppCapabilities()?.tools) throw new Error('Missing app tools');
  const { tools } = await bridge.listTools({});
  const tool = tools.find(item => item.name === feedTool.name);
  if (!tool?.inputSchema.properties?.action) throw new Error('Missing feed tool');

  // CopilotKit accepts Standard Schema. Use the discovered JSON Schema for the
  // model and a trusted local validator before sending anything into the frame.
  const schema = () => tool.inputSchema;
  return {
    name: tool.name, description: feedTool.description,
    parameters: { '~standard': {
      version: 1, vendor: 'ag2gram', validate: feedTool.inputSchema['~standard'].validate,
      jsonSchema: { input: schema, output: schema },
    } },
    async handler(args) {
      const input = feedTool.inputSchema.safeParse(args);
      if (!input.success) return { error: 'Invalid reader command' };
      try {
        const result = await bridge.callTool({ name: tool.name, arguments: input.data }, { timeout: 30000 });
        if (result.isError) return { error: result.content[0]?.text || 'Reader failed' };
        return result.structuredContent;
      } catch { return { error: 'Reader unavailable' }; }
    },
  };
}
