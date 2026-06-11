import http from 'node:http';
import { readFile } from 'node:fs/promises';
import { execFile } from 'node:child_process';
import { dirname, extname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { promisify } from 'node:util';

const PORT = Number(process.env.PORT || 3110);
const REMOTE_STATUS_URL = process.env.REMOTE_STATUS_URL || '';
const REMOTE_DASHBOARD_URL = process.env.REMOTE_DASHBOARD_URL || '';
const ROOT = dirname(fileURLToPath(import.meta.url));
const execFileAsync = promisify(execFile);

const mimeTypes = {
  '.html': 'text/html; charset=utf-8',
  '.js': 'text/javascript; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.json': 'application/json; charset=utf-8',
};

async function send(res, status, body, type = 'text/plain; charset=utf-8') {
  res.writeHead(status, {
    'Content-Type': type,
    'Cache-Control': 'no-store',
    'Access-Control-Allow-Origin': '*',
  });
  res.end(body);
}

async function proxyStatus(res) {
  if (!REMOTE_STATUS_URL) {
    await send(
      res,
      500,
      JSON.stringify({ error: 'remote_status_not_configured', message: 'Set REMOTE_STATUS_URL before starting the dashboard.' }),
      'application/json; charset=utf-8',
    );
    return;
  }
  try {
    const upstream = await fetch(REMOTE_STATUS_URL, { cache: 'no-store' });
    const body = await upstream.text();
    await send(res, upstream.status, body, 'application/json; charset=utf-8');
  } catch (error) {
    await send(
      res,
      502,
      JSON.stringify({ error: 'remote_status_unreachable', message: error.message }),
      'application/json; charset=utf-8',
    );
  }
}

async function runRemoteTool(action, res) {
  try {
    const script = join(ROOT, 'remote-tools.py');
    const { stdout, stderr } = await execFileAsync('python', [script, action], {
      cwd: ROOT,
      timeout: 120_000,
      windowsHide: true,
      maxBuffer: 1024 * 1024 * 8,
    });
    const body = stdout.trim() || JSON.stringify({ ok: true, stderr });
    await send(res, 200, body, 'application/json; charset=utf-8');
  } catch (error) {
    await send(
      res,
      500,
      JSON.stringify({
        ok: false,
        error: 'remote_tool_failed',
        message: error.message,
        stdout: error.stdout,
        stderr: error.stderr,
      }),
      'application/json; charset=utf-8',
    );
  }
}

const server = http.createServer(async (req, res) => {
  const url = new URL(req.url, `http://${req.headers.host}`);

  if (req.method === 'OPTIONS') {
    res.writeHead(204, {
      'Access-Control-Allow-Origin': '*',
      'Access-Control-Allow-Methods': 'GET, OPTIONS',
      'Access-Control-Allow-Headers': 'Content-Type',
    });
    res.end();
    return;
  }

  if (url.pathname === '/api/status') {
    await proxyStatus(res);
    return;
  }

  if (url.pathname === '/api/config') {
    await send(res, 200, JSON.stringify({ remoteDashboardUrl: REMOTE_DASHBOARD_URL }), 'application/json; charset=utf-8');
    return;
  }

  if (url.pathname === '/api/monitor') {
    try {
      const body = await readFile(join(ROOT, 'monitor-state.json'), 'utf8');
      await send(res, 200, body, 'application/json; charset=utf-8');
    } catch (error) {
      await send(
        res,
        404,
        JSON.stringify({ ok: false, health: 'unknown', error: 'monitor_state_missing', message: error.message }),
        'application/json; charset=utf-8',
      );
    }
    return;
  }

  const toolRoutes = {
    '/api/remote/status': 'status',
    '/api/remote/logs': 'logs',
    '/api/remote/homework': 'homework',
    '/api/remote/containers': 'containers',
    '/api/bot/start': 'start',
    '/api/bot/stop': 'stop',
    '/api/bot/restart': 'restart',
  };
  if (toolRoutes[url.pathname]) {
    await runRemoteTool(toolRoutes[url.pathname], res);
    return;
  }

  const pathname = url.pathname === '/' ? '/index.html' : url.pathname;
  const safePath = pathname.replace(/^\/+/, '').replaceAll('..', '');
  const filePath = join(ROOT, safePath);

  try {
    const body = await readFile(filePath);
    await send(res, 200, body, mimeTypes[extname(filePath)] || 'application/octet-stream');
  } catch {
    await send(res, 404, 'Not found');
  }
});

server.listen(PORT, '127.0.0.1', () => {
  console.log(`Local LMS dashboard: http://127.0.0.1:${PORT}`);
  console.log(`Proxying status from: ${REMOTE_STATUS_URL || '(not configured)'}`);
});
