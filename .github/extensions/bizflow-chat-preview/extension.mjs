import http from 'node:http';
import { readFile } from 'node:fs/promises';
import { fileURLToPath } from 'node:url';
import { CanvasError, createCanvas, joinSession } from '@github/copilot-sdk/extension';
import declaration from './extension.json' with { type: 'json' };

const here = fileURLToPath(new URL('.', import.meta.url));
const instances = new Map();

const actionHandlers = {
  set_theme: async ({ instanceId, input }) => {
    const state = instances.get(instanceId);
    if (!state) throw new CanvasError('instance-not-found', 'The preview instance is not open.');
    if (!input || !['dark', 'light'].includes(input.theme)) {
      throw new CanvasError('invalid-theme', 'Theme must be dark or light.');
    }
    state.theme = input.theme;
    return { theme: state.theme };
  },
};

async function createPreviewServer(instanceId) {
  const state = instances.get(instanceId);
  if (!state) throw new CanvasError('instance-not-found', 'The preview instance is not open.');

  const server = http.createServer(async (request, response) => {
    try {
      const url = new URL(request.url || '/', 'http://127.0.0.1');

      if (request.method === 'GET' && url.pathname === '/api/state') {
        response.writeHead(200, {'Content-Type': 'application/json'});
        response.end(JSON.stringify({ theme: state.theme }));
        return;
      }

      if (request.method === 'POST' && url.pathname === '/api/theme') {
        let body = '';
        for await (const chunk of request) body += chunk;
        let payload;
        try {
          payload = JSON.parse(body || '{}');
        } catch {
          throw new CanvasError('invalid-json', 'Theme data must be valid JSON.');
        }
        if (!payload.theme || !['dark', 'light'].includes(payload.theme)) {
          throw new CanvasError('invalid-theme', 'Theme must be dark or light.');
        }
        state.theme = payload.theme;
        response.writeHead(200, {'Content-Type': 'application/json'});
        response.end(JSON.stringify({ theme: state.theme }));
        return;
      }

      if (request.method === 'GET' && (url.pathname === '/' || url.pathname === '/index.html')) {
        const html = await readFile(`${here}/index.html`, 'utf8');
        response.writeHead(200, {'Content-Type': 'text/html; charset=utf-8'});
        response.end(html);
        return;
      }

      response.writeHead(404, {'Content-Type': 'text/plain; charset=utf-8'});
      response.end('Not found');
    } catch (error) {
      const status = error instanceof CanvasError ? 400 : 500;
      response.writeHead(status, {'Content-Type': 'application/json'});
      response.end(JSON.stringify({
        error: error instanceof CanvasError ? error.code : 'server-error',
        message: error.message,
      }));
    }
  });

  await new Promise((resolve, reject) => {
    server.once('error', reject);
    server.listen(0, '127.0.0.1', resolve);
  });

  const address = server.address();
  if (!address || typeof address === 'string') {
    server.close();
    throw new CanvasError('server-start-failed', 'Could not start the preview server.');
  }
  state.server = server;
  state.url = `http://127.0.0.1:${address.port}/`;
  return state.url;
}

await joinSession({
  canvases: declaration.canvases.map((canvas) => createCanvas({
    ...canvas,
    actions: canvas.actions?.map((action) => ({
      ...action,
      handler: actionHandlers[action.name],
    })),
    open: async ({ instanceId }) => {
      let state = instances.get(instanceId);
      if (!state) {
        state = { theme: 'dark', server: null, url: null };
        instances.set(instanceId, state);
      }
      if (!state.server?.listening) await createPreviewServer(instanceId);
      return state.url;
    },
    onClose: async ({ instanceId }) => {
      const state = instances.get(instanceId);
      if (state?.server) await new Promise((resolve) => state.server.close(resolve));
      instances.delete(instanceId);
    },
  })),
});
