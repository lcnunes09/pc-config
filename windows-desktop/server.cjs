const http = require('node:http');
const fs = require('node:fs');
const path = require('node:path');
const { randomBytes, timingSafeEqual } = require('node:crypto');
const { execFile, spawn } = require('node:child_process');
const { promisify } = require('node:util');
const { once } = require('node:events');
const { createScreenshots } = require('./Screenshots.cjs');

const exec = promisify(execFile);
const root = __dirname;
const local = name => path.join(root, name);
const readJSON = (name, fallback) => {
  try { return JSON.parse(fs.readFileSync(local(name), 'utf8').replace(/^\uFEFF/, '')); }
  catch (error) { if (error.code === 'ENOENT') return fallback; throw error; }
};
const profile = readJSON('profile.json', {});
let state = readJSON('state.json', { tasks: [], xp: 0 });
state.tasks = Array.isArray(state.tasks) ? state.tasks : [];
const session = randomBytes(32).toString('hex');
const launcherKey = randomBytes(32).toString('hex');
const instanceFile = local('instance.json');
const launchCodes = new Map();
let pinned = false;
const ps = path.join(process.env.SystemRoot || 'C:\\Windows', 'System32', 'WindowsPowerShell', 'v1.0', 'powershell.exe');
const files = new Map([
  ['/ambience/rain.ogg', ['ambience/rain.ogg', 'audio/ogg']],
  ['/ambience/cafe.ogg', ['ambience/cafe.ogg', 'audio/ogg']],
  ['/ambience/forest.ogg', ['ambience/forest.ogg', 'audio/ogg']],
  ['/', ['index.html', 'text/html']],
  ['/desktop.css', ['desktop.css', 'text/css']],
  ['/desktop.js', ['desktop.js', 'text/javascript']],
  ['/screenshots.js', ['screenshots.js', 'text/javascript']],
  ['/app.ico', ['app.ico', 'image/x-icon']],
  ['/favicon.ico', ['app.ico', 'image/x-icon']]
]);
const workers = new Set(['Health', 'Media', 'MediaPlay', 'MediaPrevious', 'MediaNext', 'Office', 'Google']);
const pending = new Map();
let weatherCache;
let githubCache;
const edges = [process.env['ProgramFiles(x86)'], process.env.ProgramFiles, process.env.LOCALAPPDATA]
  .filter(Boolean).map(folder => path.join(folder, 'Microsoft', 'Edge', 'Application', 'msedge.exe'));
const edge = edges.find(file => fs.existsSync(file));

function save(next) {
  fs.writeFileSync(local('state.tmp'), JSON.stringify(next));
  fs.renameSync(local('state.tmp'), local('state.json'));
  state = next;
}

function focusState(endEarly = false) {
  const now = Date.now();
  const active = state.focusActive;
  const history = Array.isArray(state.focusHistory) ? state.focusHistory : [];
  if (!active || (!endEarly && active.endsAt > now)) return { active: active || null, history };
  const endedAt = Math.min(now, active.endsAt);
  const entry = { startedAt: active.startedAt, endedAt, completed: now >= active.endsAt, isBreak: active.isBreak === true };
  const next = { ...state, focusActive: null, focusHistory: [entry, ...history].slice(0, 100) };
  save(next);
  return { active: null, history: next.focusHistory };
}

async function githubNotifications() {
  if (githubCache && githubCache.until > Date.now()) return githubCache.items;
  if (pending.has('GitHub')) return pending.get('GitHub');
  const distro = typeof profile.officeWslDistro === 'string' && profile.officeWslDistro
    ? ['--distribution', profile.officeWslDistro] : [];
  const task = exec(path.join(process.env.SystemRoot || 'C:\\Windows', 'System32', 'wsl.exe'), [
    ...distro, '--exec', 'gh', 'api', '--hostname', 'github.com', 'notifications?per_page=8'
  ], { windowsHide: true, timeout: 10000, maxBuffer: 1024 * 1024, env: { ...process.env, GH_PROMPT_DISABLED: '1' } })
    .then(({ stdout }) => {
      const items = JSON.parse(stdout).map(item => ({
        title: item.subject?.title || 'GitHub notification',
        repository: item.repository?.full_name || ''
      }));
      githubCache = { items, until: Date.now() + 120000 };
      return items;
    }).finally(() => pending.delete('GitHub'));
  pending.set('GitHub', task);
  return task;
}

async function weatherRequest(host, endpoint, params) {
  const url = new URL(endpoint, 'https://' + host);
  url.search = new URLSearchParams(params);
  const response = await fetch(url, { signal: AbortSignal.timeout(6000), redirect: 'error' });
  if (!response.ok) throw new Error('Weather provider unavailable');
  return response.json();
}

async function getWeather() {
  const place = state.weatherPlace;
  if (!place) return { place: null };
  if (weatherCache?.place === place && Date.now() < weatherCache.until) return weatherCache.report;
  const key = 'weather';
  if (pending.get(key)?.place === place) return pending.get(key).work;
  const coords = { latitude: place.latitude, longitude: place.longitude };
  const work = Promise.allSettled([
    weatherRequest('api.open-meteo.com', '/v1/forecast', {
      ...coords, current: 'temperature_2m,relative_humidity_2m,weather_code',
      daily: 'sunset,uv_index_max', forecast_days: '1', timezone: 'auto'
    }),
    weatherRequest('air-quality-api.open-meteo.com', '/v1/air-quality', { ...coords, current: 'us_aqi', forecast_days: '1' })
  ]).then(([forecast, air]) => {
    const data = forecast.value;
    const report = {
      place, temperature: data?.current?.temperature_2m, humidity: data?.current?.relative_humidity_2m,
      code: data?.current?.weather_code, sunset: data?.daily?.sunset?.[0], uv: data?.daily?.uv_index_max?.[0],
      aqi: air.value?.current?.us_aqi
    };
    weatherCache = { place, until: Date.now() + (data ? 15 : 1) * 60000, report };
    return report;
  }).finally(() => { if (pending.get(key)?.place === place) pending.delete(key); });
  pending.set(key, { place, work });
  return work;
}

function worker(action) {
  if (pending.has(action)) return pending.get(action);
  // The actions are fixed above. JSON avoids PowerShell's console table formatting.
  const command = `[Console]::OutputEncoding = [Text.UTF8Encoding]::new(); & '.\\Integrations.ps1' -Root (Get-Location).Path -Action '${action}' | ConvertTo-Json -Depth 18 -Compress`;
  const request = exec(ps, ['-NoProfile', '-NonInteractive', '-Command', command], {
    cwd: root, windowsHide: true, timeout: action === 'Google' ? 140000 : 40000, maxBuffer: 1024 * 1024
  }).then(({ stdout }) => JSON.parse(stdout.replace(/^\uFEFF/, '')))
    .finally(() => pending.delete(action));
  pending.set(action, request);
  return request;
}

function windowsStatus(action) {
  const key = 'Windows:' + action;
  if (pending.has(key)) return pending.get(key);
  const result = exec(ps, ['-NoProfile', '-NonInteractive', '-File', local('WindowsStatus.ps1'), '-Root', root, '-Action', action],
    { windowsHide: true, timeout: 12000, maxBuffer: 128 * 1024 })
    .then(({ stdout }) => JSON.parse(stdout)).finally(() => pending.delete(key));
  pending.set(key, result);
  return result;
}

async function input(request) {
  let size = 0;
  const chunks = [];
  for await (const chunk of request.iterator({ destroyOnReturn: false })) {
    size += chunk.length;
    if (size > 10000) {
      request.resume();
      throw Object.assign(new Error('Request too large'), { status: 413 });
    }
    chunks.push(chunk);
  }
  try {
    const data = JSON.parse(Buffer.concat(chunks).toString('utf8'));
    if (!data || typeof data !== 'object' || Array.isArray(data)) throw new Error();
    return data;
  } catch { throw Object.assign(new Error('Expected a JSON object'), { status: 400 }); }
}

function json(response, value, status = 200) {
  response.writeHead(status, { 'Content-Type': 'application/json; charset=utf-8' });
  response.end(JSON.stringify(value));
}

async function launchWindows(target) {
  const child = spawn(path.join(process.env.SystemRoot || 'C:\\Windows', 'explorer.exe'), [target], {
    detached: true, stdio: 'ignore'
  });
  await once(child, 'spawn');
  child.unref();
}

const screenshots = createScreenshots({
  root, profile, json, launch: launchWindows,
  ocr: async file => {
    const { stdout } = await exec(ps, ['-NoProfile', '-NonInteractive', '-File', local('ScreenshotOcr.ps1'), '-ImagePath', file],
      { cwd: root, windowsHide: true, timeout: 45000 });
    return JSON.parse(stdout.replace(/^\uFEFF/, '')).text;
  }
});

async function windowAction(action, pin = pinned) {
  const { stdout } = await exec(ps, ['-NoProfile', '-NonInteractive', '-File', local('WindowMode.ps1'),
    '-Action', action, '-Pin', pin ? 'on' : 'off'], { cwd: root, windowsHide: true, timeout: 8000 });
  return JSON.parse(stdout);
}

function authorized(request, secret) {
  const header = request.headers.authorization;
  const expected = 'Bearer ' + secret;
  return typeof header === 'string' && Buffer.byteLength(header) === expected.length &&
    timingSafeEqual(Buffer.from(header), Buffer.from(expected));
}

let lastUse = Date.now();
let lastShow = 0;
const server = http.createServer({ headersTimeout: 10000, requestTimeout: 30000, keepAliveTimeout: 3000 }, async (request, response) => {
  response.setHeader('Cache-Control', 'no-store');
  response.setHeader('X-Content-Type-Options', 'nosniff');
  response.setHeader('Referrer-Policy', 'no-referrer');
  response.setHeader('Content-Security-Policy', "default-src 'self'; img-src 'self' data: blob:; media-src 'self' blob:; script-src 'self'; style-src 'self' 'unsafe-inline'; form-action 'none'; frame-ancestors 'none'");
  try {
    const host = `127.0.0.1:${server.address().port}`;
    if (request.headers.host !== host) return json(response, {}, 403);
    if (!request.url?.startsWith('/') || request.url.startsWith('//') || request.url.includes('\\')) return json(response, {}, 400);
    const url = new URL(request.url, 'http://' + host);
    const file = files.get(url.pathname);
    if (request.method === 'GET' && file) {
      const content = fs.readFileSync(local(file[0]));
      const mime = file[1];
      const contentType = mime.startsWith('text/') ? mime + '; charset=utf-8' : mime;
      response.writeHead(200, { 'Content-Type': contentType, 'Content-Length': content.length });
      return response.end(content);
    }
    if (request.method === 'POST' && url.pathname === '/api/bootstrap') {
      if (request.headers.origin !== 'http://' + host) return json(response, {}, 403);
      const { code } = await input(request);
      const expiration = launchCodes.get(code);
      if (!expiration || expiration <= Date.now()) return json(response, {}, 401);
      launchCodes.delete(code);
      lastUse = Date.now();
      return json(response, { token: session });
    }
    if (request.method === 'POST' && url.pathname === '/api/launcher/show') {
      if (request.headers.origin || !authorized(request, launcherKey)) return json(response, {}, 401);
      if (Date.now() - lastShow > 750) {
        lastShow = lastUse = Date.now();
        windowAction('show').catch(openWindow);
      }
      return json(response, { ok: true });
    }
    if (!authorized(request, session)) return json(response, {}, 401);
    lastUse = Date.now();
    if (url.pathname === '/api/screenshots' || url.pathname.startsWith('/api/screenshots/')) {
      return await screenshots(request, response, url);
    }
    if (request.method === 'GET' && url.pathname === '/api/config') {
      return json(response, {
        name: profile.name || process.env.COMPUTERNAME || 'My PC',
        accent: profile.accent, background: profile.background, petName: profile.petName || 'Mochi',
        office: profile.officeUrl || 'http://localhost:4317/', pinned, googleCalendar: Boolean(profile.googleCalendar),
        shortcuts: (profile.shortcuts || []).map(({ label }, id) => ({ id, label })),
        state: { tasks: state.tasks, xp: state.xp, lastAction: state.lastAction, lastCare: state.lastCare, petTheme: state.petTheme }
      });
    }
    if (request.method === 'GET' && url.pathname === '/api/focus') return json(response, focusState());
    if (request.method === 'GET' && url.pathname === '/api/clipboard') return json(response, state.clipboard || []);
    if (request.method === 'GET' && url.pathname === '/api/weather') return json(response, await getWeather());
    if (request.method === 'GET' && url.pathname === '/api/github') {
      try { return json(response, { items: await githubNotifications() }); }
      catch { return json(response, { error: 'GitHub unavailable. Check your GitHub CLI sign-in in WSL.' }, 503); }
    }
    if (request.method === 'GET' && url.pathname === '/api/status') {
      const action = url.searchParams.get('kind');
      if (action === 'Windows') return json(response, await windowsStatus('Status'));
      if (!workers.has(action) || action.startsWith('Media') && action !== 'Media') return json(response, {}, 404);
      return json(response, await worker(action));
    }
    if (request.method === 'GET' && url.pathname === '/api/google/setup-status') {
      const setup = readJSON('google-setup-status.json', null);
      if (pending.has('Connect')) {
        return json(response, {
          phase: 'pending',
          message: setup && ['starting','waiting','verifying'].includes(setup.phase) ? setup.message : 'Preparing Google sign-in.'
        });
      }
      if (setup && ['starting','waiting','verifying'].includes(setup.phase)) {
        return json(response, { phase: 'failed', message: 'The last Google sign-in ended before it finished. Start again and keep Nyx open.' });
      }
      return json(response, setup || { phase: 'idle', message: '' });
    }
    if (request.method !== 'POST') return json(response, {}, 404);
    const data = await input(request);
    switch (url.pathname) {
      case '/api/windows/notifications': {
        await launchWindows('ms-settings:notifications');
        return json(response, { ok: true });
      }
      case '/api/focus': {
        if (data.action === 'end') return json(response, focusState(true));
        const isBreak = data.action === 'break';
        if (!isBreak && (data.action !== 'start' || ![15, 25, 50, 90].includes(data.minutes))) {
          return json(response, { error: 'Choose a supported focus duration.' }, 400);
        }
        const current = focusState();
        if (current.active) return json(response, current);
        const startedAt = Date.now();
        const focusActive = { startedAt, endsAt: startedAt + (isBreak ? 5 : data.minutes) * 60000,
          hideDistractions: !isBreak && data.hideDistractions === true, isBreak };
        save({ ...state, focusActive });
        return json(response, { active: focusActive, history: current.history });
      }
      case '/api/clipboard': {
        let entries = Array.isArray(state.clipboard) ? state.clipboard : [];
        if (data.action === 'add') {
          if (typeof data.text !== 'string' || !data.text.trim() || data.text.length > 2000 ||
              (data.label !== undefined && (typeof data.label !== 'string' || data.label.length > 80))) {
            return json(response, { error: 'Enter up to 2,000 characters and an optional name up to 80 characters.' }, 400);
          }
          const label = data.label?.trim() || '';
          const existing = entries.find(entry => entry.text === data.text && entry.label === label);
          const entry = { id: existing?.id || randomBytes(16).toString('hex'), text: data.text, label, savedAt: Date.now() };
          const rest = entries.filter(item => item.id !== entry.id);
          if (label && rest.filter(item => item.label).length >= 100) {
            return json(response, { error: 'Remove a snippet before saving another. Nyx can keep 100 snippets.' }, 400);
          }
          if (!label && rest.filter(item => !item.label).length >= 100) {
            const oldest = rest.findLastIndex(item => !item.label);
            rest.splice(oldest, 1);
          }
          entries = [entry, ...rest];
        } else if (data.action === 'remove' && typeof data.id === 'string') {
          entries = entries.filter(entry => entry.id !== data.id);
        } else {
          return json(response, { error: 'Choose a clipboard action.' }, 400);
        }
        save({ ...state, clipboard: entries });
        return json(response, entries);
      }
      case '/api/weather/find': {
        const name = typeof data.name === 'string' ? data.name.trim() : '';
        if (name.length < 2 || name.length > 80) return json(response, { error: 'Enter a city name.' }, 400);
        const result = await weatherRequest('geocoding-api.open-meteo.com', '/v1/search', { name, count: '5', language: 'en' });
        return json(response, (result.results || []).map(place => ({
          label: [...new Set([place.name, place.admin1, place.country].filter(Boolean))].join(', '),
          latitude: place.latitude, longitude: place.longitude
        })));
      }
      case '/api/weather/place': {
        const { label, latitude, longitude } = data;
        if (typeof label !== 'string' || !label.trim() || label.length > 160 ||
            !Number.isFinite(latitude) || Math.abs(latitude) > 90 || !Number.isFinite(longitude) || Math.abs(longitude) > 180) {
          return json(response, { error: 'Choose a city from the results.' }, 400);
        }
        save({ ...state, weatherPlace: { label, latitude, longitude } });
        return json(response, await getWeather());
      }
      case '/api/window': {
        if (!['pin','hide','icon','desktop'].includes(data.action) || typeof data.pinned !== 'boolean') return json(response, {}, 400);
        const change = await windowAction(data.action, data.pinned);
        if (data.action === 'pin' || data.action === 'desktop') pinned = change.pinned;
        return json(response, { pinned });
      }
      case '/api/tasks': {
        let tasks;
        if (typeof data.add === 'string' && data.add.trim() && state.tasks.length < 100) {
          tasks = [...state.tasks, { text: data.add.trim().slice(0, 240), done: false }];
        } else if (data.clear === true) {
          tasks = state.tasks.filter(task => !task.done);
        } else if (Number.isInteger(data.index) && state.tasks[data.index] && typeof data.done === 'boolean') {
          tasks = state.tasks.map((task, index) => index === data.index ? { ...task, done: data.done } : task);
        } else { return json(response, { error: 'Invalid task' }, 400); }
        save({ ...state, tasks });
        return json(response, tasks);
      }
      case '/api/pet': {
        if (data.action === 'Theme') {
          const unlock = new Map([['default', 0], ['mint', 10], ['sunset', 20]]);
          if (!unlock.has(data.theme) || (state.xp || 0) < unlock.get(data.theme)) {
            return json(response, { error: 'Earn more XP to unlock this look.' }, 400);
          }
          save({ ...state, petTheme: data.theme });
          return json(response, { xp: state.xp, lastCare: state.lastCare, lastAction: state.lastAction, petTheme: state.petTheme });
        }
        if (!['Feed', 'Play'].includes(data.action)) return json(response, {}, 400);
        const now = new Date().toISOString();
        save({ ...state, lastAction: data.action, lastCare: now, xp: (state.xp || 0) + 2 });
        return json(response, { xp: state.xp, lastCare: state.lastCare, lastAction: state.lastAction, petTheme: state.petTheme });
      }
      case '/api/media':
        if (!['MediaPlay', 'MediaPrevious', 'MediaNext'].includes(data.action)) return json(response, {}, 400);
        return json(response, await worker(data.action));
      case '/api/google/connect': {
        if (pending.has('Connect')) return json(response, { error: 'A Google sign-in is already in progress. Check your browser.' }, 409);
        const client = data.installed;
        const useSavedClient = data.useSavedClient === true;
        if (!useSavedClient && (typeof client?.client_id !== 'string' || !/^[a-z0-9_-]+\.apps\.googleusercontent\.com$/i.test(client.client_id) ||
            typeof client.client_secret !== 'string' || !/^[\x21-\x7e]+$/.test(client.client_secret))) {
          return json(response, { error: 'Choose a Google OAuth Desktop app JSON file.' }, 400);
        }
        const connection = (async () => {
          await pending.get('Google')?.catch(() => {});
          const command = "[Console]::OutputEncoding = [Text.UTF8Encoding]::new(); & '.\\Integrations.ps1' -Root (Get-Location).Path -Action Connect -ClientFromStdin | ConvertTo-Json -Depth 5 -Compress";
          const result = exec(ps, ['-NoProfile', '-NonInteractive', '-Command', command], {
            cwd: root, windowsHide: true, timeout: 210000
          });
          result.child.stdin.on('error', () => {});
          const credentials = useSavedClient ? { useSavedClient } :
            { installed: { client_id: client.client_id, client_secret: client.client_secret } };
          result.child.stdin.end(JSON.stringify({ ...credentials,
            calendar: typeof data.calendar === 'boolean' ? data.calendar : Boolean(profile.googleCalendar) }));
          return result;
        })().finally(() => pending.delete('Connect'));
        pending.set('Connect', connection);
        const { stdout } = await connection;
        return json(response, JSON.parse(stdout.replace(/^\uFEFF/, '')));
      }
      case '/api/launch': {
        if (['Downloads', 'Wsl', 'OneDrive', 'Steam', 'Xbox', 'Telegram', 'Discord', 'CloseTelegram', 'CloseDiscord'].includes(data.id)) {
          const result = await windowsStatus(data.id);
          return json(response, result, result.error ? 404 : 200);
        }
        const shortcut = profile.shortcuts?.[data.id];
        if (!Number.isInteger(data.id) || !shortcut) return json(response, {}, 404);
        const target = shortcut.target.replace(/%([^%]+)%/g, (match, key) => process.env[key] || match);
        if (!fs.existsSync(target) || !fs.statSync(target).isDirectory()) return json(response, { error: 'Folder unavailable' }, 404);
        await launchWindows(target);
        return json(response, { ok: true });
      }
      default: return json(response, {}, 404);
    }
  } catch (error) {
    const status = [400, 413].includes(error.status) ? error.status : 500;
    if (!response.headersSent) json(response, {
      error: status === 500 ? 'The local service could not finish that request.' : error.message
    }, status);
    else response.end();
  }
});
server.maxConnections = 64;

function launchUrl() {
  launchCodes.clear();
  const code = randomBytes(24).toString('hex');
  launchCodes.set(code, Date.now() + 20000);
  return `http://127.0.0.1:${server.address().port}/#${code}`;
}

function openWindow() {
  if (!server.listening) return;
  const url = launchUrl();
  const browser = spawn(edge, [`--app=${url}`, '--window-size=1320,900', `--user-data-dir=${local('edge-profile')}`], { stdio: 'ignore', detached: true });
  browser.on('error', error => console.error(error.message));
  browser.unref();
}

const test = process.argv.includes('--test');
let ownsInstance = false;
function removeInstance() {
  if (!ownsInstance) return;
  ownsInstance = false;
  try {
    if (readJSON('instance.json', null)?.pid === process.pid) fs.unlinkSync(instanceFile);
  } catch {}
}

async function start() {
  if (!test && !edge) throw new Error('Microsoft Edge is required to open the desktop window.');
  await new Promise((resolve, reject) => {
    server.once('error', reject);
    server.listen(0, '127.0.0.1', resolve);
  });
  if (test) { console.log(launchUrl()); return; }
  const record = JSON.stringify({ pid: process.pid, port: server.address().port, key: launcherKey });
  for (let attempt = 0; attempt < 10; attempt++) {
    try {
      fs.writeFileSync(instanceFile, record, { flag: 'wx', mode: 0o600 });
      ownsInstance = true;
      openWindow();
      return;
    } catch (error) { if (error.code !== 'EEXIST') throw error; }
    let current;
    try { current = readJSON('instance.json', null); } catch {}
    if (Number.isInteger(current?.pid) && current.pid > 0 && Number.isInteger(current.port) &&
        current.port > 0 && current.port <= 65535 && /^[a-f0-9]{64}$/.test(current.key)) {
      try {
        const response = await fetch(`http://127.0.0.1:${current.port}/api/launcher/show`, {
          method: 'POST', headers: { Authorization: 'Bearer ' + current.key }, signal: AbortSignal.timeout(1200)
        });
        if (response.ok) { server.close(); return; }
      } catch {}
      try { process.kill(current.pid, 0); }
      catch (error) {
        if (error.code === 'ESRCH') {
          const now = readJSON('instance.json', null);
          if (now?.key === current.key) fs.unlinkSync(instanceFile);
        }
      }
    }
    await new Promise(resolve => setTimeout(resolve, 100));
  }
  throw new Error('Could not contact the existing PC Config Desktop window.');
}
server.on('close', removeInstance);
process.on('exit', removeInstance);
start().catch(error => { console.error(error.message); server.close(); });
setInterval(() => { if (server.listening && Date.now() - lastUse > 120000) server.close(); }, 30000).unref();
