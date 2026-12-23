// An MCP UI resource is one document. Bundle the official SDK into it, not from a CDN.
import { build } from 'esbuild';
import { readFile, writeFile } from 'node:fs/promises';
import { fileURLToPath } from 'node:url';

const html = await readFile(new URL('viewer.html', import.meta.url), 'utf8');
const module = html.match(/<script type="module">([\s\S]*?)<\/script>/);
if (!module) throw new Error('Missing reader module');
const { outputFiles } = await build({
  stdin: { contents: module[1], resolveDir: fileURLToPath(new URL('.', import.meta.url)), sourcefile: 'viewer.html' },
  bundle: true, minify: true, format: 'iife', write: false, target: 'es2022',
});
await writeFile('dist/viewer.html', html.replace(module[0], () => `<script>${outputFiles[0].text}</script>`));
