'use strict';

const byId = id => document.getElementById(id);
const launchCode = location.hash.slice(1);
let token = sessionStorage.getItem('desktopKey') || '';
if (launchCode) history.replaceState(null, '', location.pathname);
const api = async (route, data) => {
  const response = await fetch('/api/' + route, {
    method: data === undefined ? 'GET' : 'POST',
    headers: { Authorization: 'Bearer ' + token, 'Content-Type': 'application/json' },
    body: data === undefined ? undefined : JSON.stringify(data)
  });
  if (!response.ok) {
    const failure = await response.json().catch(() => ({}));
    throw new Error(failure.error || 'The desktop service is unavailable or could not complete that action.');
  }
  return response.json();
};
const set = (id, value) => { byId(id).textContent = value; };
const showError = error => set('status', error.message);
let windowBusy = false;
let pinned = false;
const node = (tag, value, className) => {
  const element = document.createElement(tag);
  if (value !== undefined) element.textContent = value;
  if (className) element.className = className;
  return element;
};
const list = (id, values, empty) => {
  byId(id).replaceChildren(...(values.length ? values : [empty]).map(value =>
    typeof value === 'string' ? node('li', value) : value));
};

let tasks = [];
let tasksBusy = false;
function drawTasks() {
  const createTask = (task, index) => {
    const label = node('label');
    const check = node('input');
    check.type = 'checkbox';
    check.checked = Boolean(task.done);
    check.addEventListener('change', () => changeTasks({ index, done: check.checked }));
    label.append(check, node('span', task.text));
    return label;
  };
  byId('tasks').replaceChildren(...(tasks.length ? tasks.map(createTask) : [node('p', 'Your list is clear.', 'muted')]));
  const open = tasks.flatMap((task, index) => task.done ? [] : [createTask(task, index)]).slice(0, 3);
  byId('task-preview').replaceChildren(...(open.length ? open : [node('p', 'Your list is clear.', 'muted')]));
}
async function changeTasks(data) {
  if (tasksBusy) { drawTasks(); return; }
  tasksBusy = true;
  try {
    tasks = await api('tasks', data);
    if (data.add) byId('task-entry').value = '';
    set('status', '');
  } catch (error) { showError(error); }
  finally { tasksBusy = false; drawTasks(); }
}

let petName = 'Mochi';
let petState;
let petGaming = false;
let petFocused = false;
function drawPet(state) {
  petState = state;
  const xp = Number(state.xp) || 0;
  byId('home-pet-xp').value = xp % 10;
  const sleepy = !state.lastCare || Date.now() - Date.parse(state.lastCare) > 36000000;
  byId('pet-face').classList.toggle('sleepy', sleepy);
  byId('pet-face').setAttribute('aria-label', petName + (sleepy ? ' looks sleepy' : ' looks happy'));
  set('pet-level', 'Level ' + (1 + Math.floor(xp / 10)) + ' · ' + xp + ' XP');
  const reaction = petFocused ? 'Quiet while you focus' : petGaming ? 'Watching you play' : '';
  set('pet-mood', reaction || (sleepy ? 'Sleepy · try a snack' : state.lastAction === 'Play' ? 'Happy after playing' : 'Happy after a snack'));
  const theme = byId('pet-theme');
  theme.options[1].disabled = xp < 10;
  theme.options[2].disabled = xp < 20;
  theme.value = state.petTheme || 'default';
  byId('pet-face').dataset.look = theme.value;
  set('pet-progress', xp < 10 ? (10 - xp) + ' XP to Mint · Feed or Play earns 2 XP' :
    xp < 20 ? (20 - xp) + ' XP to Sunset · Feed or Play earns 2 XP' : 'All looks unlocked');
  const achievements = [xp >= 2 && 'First care', xp >= 10 && 'Level 2', xp >= 20 && 'Level 3'].filter(Boolean);
  set('pet-achievement', achievements.join(' · '));
}
byId('pet-theme').addEventListener('change', async event => {
  const picker = event.currentTarget;
  picker.disabled = true;
  try {
    drawPet(await api('pet', { action: 'Theme', theme: picker.value }));
    set('pet-status', 'Look saved.');
  } catch (error) {
    set('pet-status', error.message);
    if (petState) drawPet(petState);
  } finally { picker.disabled = false; }
});

const gpuSamples = [];
function drawHomeHealth(values, error) {
  const gpu = values.find(([label]) => label === 'GPU')?.[1] || '—';
  set('home-gpu', gpu.endsWith('%') ? gpu : '—');
  if (/^\d+(\.\d+)?%$/.test(gpu)) {
    gpuSamples.push(parseFloat(gpu));
    if (gpuSamples.length > 12) gpuSamples.shift();
  }
  const points = gpuSamples.length > 1 ? gpuSamples.map((value, index) =>
    [index * 300 / (gpuSamples.length - 1), 62 - Math.min(100, value) * .6].join(',')).join(' ') : '';
  for (const id of ['home-game-chart', 'home-performance-chart']) byId(id).setAttribute('points', points);
  set('home-game-caption', !gpu.endsWith('%') ? 'GPU load unavailable' :
    points ? 'GPU load history · sampled every 15 s' : 'Collecting GPU samples…');
  byId('overview-metrics').replaceChildren(...(values.length ? values.map(([label, value]) => {
    const metric = node('div', undefined, 'metric');
    metric.dataset.metric = label;
    const ratio = label === 'Memory' ? value.match(/^([\d.]+)\s*\/\s*([\d.]+)/) : null;
    const percentage = value.endsWith('%') ? parseFloat(value) : ratio ? 100 * Number(ratio[1]) / Number(ratio[2]) : null;
    const ring = node('div', undefined, 'home-ring');
    const valid = Number.isFinite(percentage);
    if (valid) ring.style.setProperty('--usage', String(Math.max(0, Math.min(100, percentage))));
    const display = ratio && valid ? Math.round(percentage) + '%' : value.length > 8 ? '—' : value;
    ring.append(node('strong', display));
    if (display === '—') ring.title = value === '—' ? label + ' reading unavailable' : value;
    metric.append(ring, node('span', label));
    if (ratio) metric.append(node('small', value, 'muted'));
    return metric;
  }) : [node('p', error || 'Hardware readings unavailable.', 'muted')]));
}

function health(result) {
  const text = result.Text || '';
  const lines = text.split(/\r?\n/);
  const usage = lines[0].match(/^CPU\s+(.+?)\s*\|\s*GPU\s+(.+)$/);
  const values = usage ? [
    ['CPU', usage[1]], ['GPU', usage[2]],
    ['Memory', (lines.find(line => line.startsWith('RAM ')) || 'RAM unavailable').slice(4)],
    ['SSD', lines.find(line => line.startsWith('SSD'))?.match(/(-?[\d.]+)\s*C$/)?.[1]?.concat(' °C') || '—']
  ] : [];
  const battery = lines.find(line => line.startsWith('Battery '));
  if (battery) values.push(['Battery', battery.slice(8)]);
  drawHomeHealth(values, result.Error);
  for (const id of ['system-metrics', 'home-performance-metrics']) {
    byId(id).replaceChildren(...(values.length ? values.map(([label, value]) => {
      const metric = node('div', undefined, 'metric');
      metric.append(node('span', label, 'muted'), node('strong', value));
      if (label === 'SSD' && value === '—') metric.title = 'Windows did not return a drive temperature.';
      if (/^\d+(\.\d+)?%$/.test(value)) {
        const bar = node('progress');
        bar.max = 100;
        bar.value = parseFloat(value);
        bar.setAttribute('aria-label', label + ' usage');
        metric.append(bar);
      }
      return metric;
    }) : [node('p', result.Error || 'Hardware readings are unavailable.', 'muted')]));
  }
}

function media(result) {
  const raw = result.Text || result.Error || 'No Windows media session';
  const separator = raw.indexOf(': ');
  const source = separator < 0 ? '' : raw.slice(0, separator);
  const [track, ...artist] = (separator < 0 ? raw : raw.slice(separator + 2)).split(' | ');
  set('track', track);
  set('artist', [...artist, source].filter(Boolean).join(' · '));
}

function office(result) {
  if (!result.Snapshot) {
    set('office-summary', 'Local office unavailable');
    byId('home-agents').replaceChildren();
    set('agent-status', result.Error || 'Start Parks & Recs in WSL.');
    list('agent-list', [], 'No snapshot available.');
    return;
  }
  const snapshot = result.Snapshot;
  const agents = snapshot.agents || [];
  const budget = snapshot.budget?.today;
  const tokens = budget ? (budget.fun + budget.bonus + budget.growth).toLocaleString() + ' office tokens today' : 'Office token budget off';
  const summary = agents.length + ' agents · ' + tokens;
  set('office-summary', summary);
  set('agent-status', summary);
  const roster = new Map((snapshot.team || []).map(member => [member.id || member.agentId, member.name || member.displayName]));
  byId('home-agents').replaceChildren(...agents.slice(0, 6).map(agent => {
    const tile = node('div', undefined, 'home-agent');
    tile.dataset.state = agent.state;
    tile.append(node('strong', roster.get(agent.agentId) || agent.agentId),
      node('small', [agent.state.replaceAll('_', ' '), agent.project].filter(Boolean).join(' · ')));
    return tile;
  }));
  list('agent-list', agents.map(agent =>
    [roster.get(agent.agentId) || agent.agentId, agent.state.replaceAll('_', ' '), agent.project].filter(Boolean).join(' · ')), 'No agents in the current snapshot.');
}

const inboxBaselines = new Map();
let googleAccounts = [];
let googleResult;
let unseenMail = 0;
function google(result) {
  googleResult = result;
  googleAccounts = (result.Accounts || []).map((account, index) => ({ ...account, key: account.Account || 'previous-' + index }));
  for (const account of googleAccounts.filter(entry => entry.InboxReady)) {
    const messages = account.Messages || [];
    const times = messages.map(message => Date.parse(message.Received)).filter(Number.isFinite);
    const latest = times.length ? Math.max(...times) : -Infinity;
    const baseline = inboxBaselines.get(account.key);
    if (baseline) {
      unseenMail += messages.filter(message => message.Unread && !baseline.ids.has(message.Id) &&
        Date.parse(message.Received) >= baseline.latest).length;
    }
    inboxBaselines.set(account.key, { latest, ids: new Set(messages.map(message => message.Id)) });
  }
  const selector = byId('google-account');
  const selected = selector.value;
  const accountNames = googleAccounts.map(account => account.key);
  if (Array.from(selector.options).slice(1).map(option => option.value).join('|') !== accountNames.join('|')) {
    selector.replaceChildren(new Option('All accounts', ''), ...googleAccounts.map(account => new Option(
      account.Account || 'Previous Google account', account.key)));
    if (accountNames.includes(selected)) selector.value = selected;
  }
  byId('google-account-filter').hidden = googleAccounts.length < 2;
  drawGoogle();
}

function drawGoogle() {
  if (!googleResult) return;
  const result = googleResult;
  const status = result.Error || result.Status || 'Connect Google to watch your inbox.';
  const ready = googleAccounts.filter(account => account.InboxReady);
  const exactCount = ready.every(account => Number.isInteger(account.Unread));
  const unread = ready.reduce((total, account) => total + (exactCount ? account.Unread :
    (account.Messages || []).filter(message => message.Unread).length), 0);
  const counts = unread + (exactCount ? ' unread' : ' unread in recent messages') +
    (googleAccounts.length > 1 ? ' · ' + ready.length + '/' + googleAccounts.length + ' inboxes refreshed' : '');
  set('inbox-summary', ready.length ? (unseenMail ? unseenMail + ' new · ' : '') + counts : status);
  const selection = byId('google-account').value;
  const accounts = selection ? googleAccounts.filter(account => account.key === selection) : googleAccounts;
  const messages = accounts.flatMap(account => (account.Messages || []).map(message => ({ ...message, account: account.Account })))
    .sort((first, second) => Date.parse(second.Received) - Date.parse(first.Received));
  const events = googleAccounts.flatMap(account => (account.Events || []).map(event => ({ ...event, account: account.Account })))
    .sort((first, second) => (first.start?.dateTime || first.start?.date || '').localeCompare(second.start?.dateTime || second.start?.date || ''));
  set('google-state', googleAccounts.length ? googleAccounts.length + ' Google ' +
    (googleAccounts.length === 1 ? 'account' : 'accounts') + ' saved' : status);
  byId('google-account-status').hidden = !accounts.length;
  list('google-account-status', accounts.map(account => [account.Account || 'Previous Google account',
    account.Status, account.CalendarEnabled && account.CalendarStatus].filter(Boolean).join(' · ')), '');
  byId('google-setup').hidden = Boolean(googleAccounts.length);
  byId('google-use-saved').hidden = !googleAccounts.length;
  set('connect-google', googleAccounts.length ? 'Add or reconnect account' : 'Set up Google');
  list('messages', messages.map(message => {
    const item = node('li');
    const link = node('a', (message.Unread ? '● ' : '') + (message.Subject || '(No subject)'), 'plain');
    link.href = 'https://mail.google.com/mail/u/' + encodeURIComponent(message.account || '0') + '/#all/' + encodeURIComponent(message.Thread || '');
    link.target = '_blank';
    link.rel = 'noreferrer';
    const received = Date.parse(message.Received);
    const details = [googleAccounts.length > 1 && message.account, message.Sender,
      Number.isFinite(received) && new Date(received).toLocaleString()].filter(Boolean).join(' · ');
    item.append(link, node('p', details, 'muted'));
    return item;
  }), accounts.some(account => account.InboxReady) ? 'No recent inbox messages.' : 'No inbox available.');
  list('calendar', events.slice(0, 3).map(event => {
    const time = event.start?.dateTime ?
      new Date(event.start.dateTime).toLocaleString([], { weekday: 'short', hour: 'numeric', minute: '2-digit' }) :
      event.start?.date;
    const title = [time, event.summary || '(No title)', googleAccounts.length > 1 && event.account].filter(Boolean).join(' · ');
    if (!/^https:\/\/calendar\.google\.com\//i.test(event.htmlLink || '')) return title;
    const item = node('li');
    const link = node('a', title, 'plain');
    link.href = event.htmlLink;
    link.target = '_blank';
    link.rel = 'noreferrer';
    item.append(link);
    return item;
  }), googleAccounts.some(account => account.CalendarStatus === 'Upcoming events') ? 'No upcoming events.' :
    googleAccounts.find(account => account.CalendarEnabled)?.CalendarStatus ||
      'Connect Google Calendar in Gmail to show events.');
}

const readStatus = async (kind, render) => {
  try { render(await api('status?kind=' + kind)); }
  catch (error) { render({ Error: error.message }); }
};
const refreshHealth = () => readStatus('Health', health);
document.querySelectorAll('[data-social]').forEach(button => button.addEventListener('click', async () => {
  button.disabled = true;
  try {
    const result = await api('launch', { id: button.dataset.social });
    set('social-status', result.message || 'Opened ' + button.dataset.social + '.');
  } catch (error) { set('social-status', error.message); }
  finally { button.disabled = false; }
}));
byId('github-load').addEventListener('click', async event => {
  const button = event.currentTarget;
  button.disabled = true;
  try {
    const { items } = await api('github');
    list('github-notifications', items.map(item => node('li',
      [item.repository, item.title].filter(Boolean).join(' · '))), 'No unread notifications.');
    set('github-status', '');
    button.textContent = 'Refresh';
  } catch (error) { set('github-status', error.message); }
  finally { button.disabled = false; }
});
function renderWeather(report) {
  const fmt = (value, suffix) => Number.isFinite(value) ? Math.round(value) + suffix : 'Unavailable';
  const code = report.code;
  const conditions = code === 0 ? 'Clear' : code <= 3 ? 'Cloudy' : code <= 48 ? 'Fog' :
    code <= 57 ? 'Drizzle' : code <= 67 ? 'Rain' : code <= 77 ? 'Snow' :
    code <= 82 ? 'Rain showers' : code <= 86 ? 'Snow showers' : 'Thunderstorms';
  set('weather-current', report.place
    ? [report.place.label, fmt(report.temperature, ' °C'), Number.isFinite(code) ? conditions : ''].filter(Boolean).join(' · ')
    : 'Choose a city to see its weather.');
  const details = byId('weather-details');
  details.replaceChildren(...(report.place ? [
    'Humidity · ' + fmt(report.humidity, '%'), 'UV high today · ' + fmt(report.uv, ''),
    'Sunset · ' + (report.sunset?.split('T')[1] || 'Unavailable'),
    'Air quality · ' + fmt(report.aqi, ' US AQI')
  ].map(value => node('li', value)) : []));
}

const refreshWeather = () => api('weather').then(renderWeather)
  .catch(() => set('weather-current', 'Weather unavailable.'));
const toggleWeather = open => {
  byId('weather-setup').hidden = !open;
  byId('weather-toggle').setAttribute('aria-expanded', String(open));
  if (open) byId('weather-city').focus();
};
byId('weather-toggle').addEventListener('click', () => toggleWeather(byId('weather-setup').hidden));
byId('weather-search').addEventListener('submit', async event => {
  event.preventDefault();
  const submit = event.submitter;
  if (submit) submit.disabled = true;
  try {
    const places = await api('weather/find', { name: byId('weather-city').value });
    list('weather-cities', places.map(place => {
      const row = node('li');
      const button = node('button', place.label);
      button.type = 'button';
      button.addEventListener('click', async () => {
        button.disabled = true;
        try {
          renderWeather(await api('weather/place', place));
          toggleWeather(false);
          byId('weather-toggle').focus();
        } catch (error) { showError(error); }
        finally { button.disabled = false; }
      });
      row.append(button);
      return row;
    }), 'No matching cities.');
  } catch {
    list('weather-cities', [], 'City search is unavailable.');
  } finally { if (submit) submit.disabled = false; }
});

const refreshWindows = () => readStatus('Windows', result => {
  const distros = result.wsl?.distros ?? [];
  const games = result.games ?? [];
  petGaming = games.length > 0;
  if (petState) drawPet(petState);
  const wslStatus = result.wsl?.status ?? 'Status unavailable';
  const oneDrive = result.oneDrive ?? 'Status unavailable';
  set('wsl-summary', distros.length === 1 ? distros[0].name + ' · ' + distros[0].state :
    distros.length ? distros.length + ' distributions' : wslStatus);
  set('onedrive-summary', oneDrive);
  set('onedrive-detail', oneDrive);
  set('game-summary', games.join(', ') || (result.Error ? 'Status unavailable' : 'No game detected'));
  list('wsl-detail', distros.map(distro => node('li',
    [distro.name, distro.state, 'WSL ' + distro.version, distro.default ? 'Default' : ''].filter(Boolean).join(' · '))), wslStatus);
  list('game-detail', games.map(game => node('li', game)), result.Error ? 'Status unavailable' : 'No game detected');
});
const refreshOffice = () => readStatus('Office', office);
async function refreshHomeCaptures() {
  try {
    const { items } = await api('screenshots');
    list('home-captures', items.slice(0, 3).map(item =>
      node('li', item.title + ' · ' + item.category)), 'No screenshots saved yet.');
  } catch { list('home-captures', [], 'Screenshot library unavailable.'); }
}
function openHomePerformance() {
  set('home-performance-game', byId('game-summary').textContent);
  byId('home-performance-drawer').showModal();
  refreshHealth();
}
byId('home-performance').addEventListener('click', openHomePerformance);
byId('home-game-detail').addEventListener('click', openHomePerformance);
byId('home-open-system').addEventListener('click', () => byId('home-performance-drawer').close());
document.querySelectorAll('[data-home-launch]').forEach(button => button.addEventListener('click', () =>
  api('launch', { id: button.dataset.homeLaunch }).catch(showError)));
const homeSearch = byId('home-search');
const homeSearchQuery = byId('home-search-query');
function drawHomeSearch() {
  const query = homeSearchQuery.value.trim().toLowerCase();
  const entries = [...document.querySelectorAll('nav [data-view]')].filter(tab => tab.dataset.view !== 'overview')
    .map(tab => ({ tab, name: tab.textContent.trim().replace(/^\S+\s+/, '') }))
    .filter(({ name }) => name.toLowerCase().includes(query));
  list('home-search-results', entries.map(({ tab, name }) => {
    const entry = node('li');
    const button = node('button', name, 'plain');
    button.type = 'button';
    button.addEventListener('click', () => { homeSearch.close(); tab.click(); });
    entry.append(button);
    return entry;
  }), 'No matching tools.');
}
function openHomeSearch() {
  if (homeSearch.open || byId('home-performance-drawer').open) return;
  homeSearchQuery.value = '';
  drawHomeSearch();
  homeSearch.showModal();
  homeSearchQuery.focus();
}
homeSearchQuery.addEventListener('input', drawHomeSearch);
byId('home-find').addEventListener('click', openHomeSearch);
document.addEventListener('keydown', event => {
  if (event.ctrlKey && event.code === 'Space' && !document.querySelector('.nocturne-home').hidden) {
    event.preventDefault();
    openHomeSearch();
  }
});
function showGoogleAttempt(message) {
  byId('google-last-attempt').hidden = !message;
  if (byId('google-last-attempt').textContent !== message) set('google-last-attempt', message);
}
async function refreshGoogleAttempt() {
  try {
    const setup = await api('google/setup-status');
    showGoogleAttempt(setup.phase !== 'connected' ? setup.message : '');
    if (setup.phase === 'pending' && byId('google-guide-status').textContent !== setup.message) {
      set('google-guide-status', setup.message);
    }
  } catch {}
}
async function refreshGoogle() {
  const button = byId('refresh-google');
  if (button.disabled) return;
  button.disabled = true;
  try { await Promise.all([readStatus('Google', google), refreshGoogleAttempt()]); }
  finally { button.disabled = false; }
}
const windowControls = document.querySelector('.window-actions');
const windowHeader = document.querySelector('.top');
byId('home-window-controls').append(windowControls);
document.querySelectorAll('[data-view]').forEach(button => button.addEventListener('click', () => {
  const view = button.dataset.view;
  document.querySelectorAll('[data-page]').forEach(page => { page.hidden = page.dataset.page !== view; });
  (view === 'overview' ? byId('home-window-controls') : windowHeader).append(windowControls);
  document.querySelectorAll('nav [data-view]').forEach(tab => {
    if (tab.dataset.view === view) tab.setAttribute('aria-current', 'page');
    else tab.removeAttribute('aria-current');
  });
  set('status', '');
  if (view === 'overview') refreshHomeCaptures();
  if (view === 'agents') refreshOffice();
  if (view === 'inbox' && unseenMail) {
    unseenMail = 0;
    refreshGoogle();
  }
}));
document.querySelectorAll('[data-media]').forEach(button => button.addEventListener('click', async () => {
  try {
    media(await api('media', { action: button.dataset.media }));
    setTimeout(() => readStatus('Media', media), 700);
  } catch (error) { showError(error); }
}));
document.querySelectorAll('[data-care]').forEach(button => button.addEventListener('click', async () => {
  const buttons = document.querySelectorAll('[data-care]');
  buttons.forEach(control => { control.disabled = true; });
  try {
    drawPet(await api('pet', { action: button.dataset.care }));
    set('pet-status', button.dataset.care === 'Feed' ? 'Snack shared · +2 XP' : 'Playtime · +2 XP');
  } catch (error) { set('pet-status', error.message); }
  finally { buttons.forEach(control => { control.disabled = false; }); }
}));
byId('refresh-health').addEventListener('click', () => Promise.all([refreshHealth(), refreshWindows()]));
byId('windows-dnd').addEventListener('click', async event => {
  const button = event.currentTarget;
  button.disabled = true;
  try { await api('windows/notifications', {}); set('status', 'Toggle Do not disturb in Windows Settings.'); }
  catch { set('status', 'Could not open Windows Settings. Go to System → Notifications.'); }
  finally { button.disabled = false; }
});
function updateGoogleScopes() {
  const calendar = byId('google-calendar-choice').checked;
  document.querySelectorAll('[data-calendar-setup]').forEach(element => { element.hidden = !calendar; });
  set('google-copy-status', '');
}
byId('connect-google').addEventListener('click', () => {
  updateGoogleScopes();
  byId('google-guide').showModal();
});
byId('google-calendar-choice').addEventListener('change', updateGoogleScopes);
byId('google-copy-scopes').addEventListener('click', async () => {
  const scopes = [...document.querySelectorAll('.setup-scopes code:not([hidden])')].map(scope => scope.textContent);
  try {
    await navigator.clipboard.writeText(scopes.join('\n'));
    set('google-copy-status', 'Copied.');
  } catch {
    set('google-copy-status', 'Select and copy the scope text above.');
  }
});
byId('google-choose-file').addEventListener('click', () => byId('google-file').click());
byId('google-account').addEventListener('change', drawGoogle);
byId('google-use-saved').addEventListener('click', () => connectGoogle({ useSavedClient: true }));
byId('refresh-google').addEventListener('click', refreshGoogle);
byId('google-file').addEventListener('change', async event => {
  const file = event.currentTarget.files[0];
  event.currentTarget.value = '';
  if (!file) return;
  let client;
  try {
    if (file.size > 10000) throw Error();
    client = JSON.parse((await file.text()).replace(/^\uFEFF/, '')).installed;
    if (typeof client?.client_id !== 'string' || !/^[a-z0-9_-]+\.apps\.googleusercontent\.com$/i.test(client.client_id) ||
        typeof client.client_secret !== 'string' || !/^[\x21-\x7e]+$/.test(client.client_secret)) throw Error();
  } catch {
    set('google-guide-status', 'Choose the JSON downloaded from a Google OAuth client of type Desktop app.');
    return;
  }
  await connectGoogle({ installed: { client_id: client.client_id, client_secret: client.client_secret } });
});

async function connectGoogle(credentials) {
  const buttons = [byId('google-choose-file'), byId('google-use-saved')];
  if (buttons.some(button => button.disabled)) return;
  buttons.forEach(button => { button.disabled = true; });
  set('google-guide-status', 'Finish Google sign-in and review the permissions in your browser.');
  set('status', 'Google sign-in is in progress.');
  showGoogleAttempt('Google sign-in is in progress.');
  const progress = setInterval(refreshGoogleAttempt, 1600);
  try {
    const result = await api('google/connect', {
      ...credentials,
      calendar: byId('google-calendar-choice').checked
    });
    if (result.Error) throw new Error(result.Error);
    inboxBaselines.delete(result.Account);
    byId('google-guide').close();
    set('google-guide-status', '');
    set('status', 'Google sign-in finished. Checking your inbox and calendar access…');
    await refreshGoogle();
    set('status', result.Message || 'Google account connected.');
  } catch (error) {
    set('google-guide-status', error.message);
    set('status', error.message);
    showGoogleAttempt(error.message);
  }
  finally {
    clearInterval(progress);
    buttons.forEach(button => { button.disabled = false; });
  }
}
byId('task-form').addEventListener('submit', event => {
  event.preventDefault();
  if (byId('task-entry').value.trim()) changeTasks({ add: byId('task-entry').value });
});
byId('clear').addEventListener('click', () => changeTasks({ clear: true }));
async function changeWindow(action) {
  if (windowBusy) return;
  windowBusy = true;
  byId('hide').disabled = true;
  byId('pin').disabled = true;
  byId('home-desktop').disabled = true;
  try {
    const result = await api('window', { action, pinned: action === 'pin' ? !pinned : pinned });
    pinned = result.pinned;
    byId('pin').setAttribute('aria-pressed', String(pinned));
    set('status', '');
  } catch {
    set('status', 'Windows could not change this window. Open PC Config Desktop from Start and try again.');
  } finally {
    byId('hide').disabled = false;
    byId('pin').disabled = false;
    byId('home-desktop').disabled = false;
    windowBusy = false;
  }
}
byId('hide').addEventListener('click', () => changeWindow('hide'));
byId('pin').addEventListener('click', () => changeWindow('pin'));
byId('home-desktop').addEventListener('click', () => changeWindow('desktop'));

let focusActive;
let focusInterval;
let focusBusy = false;
function showClock(seconds) {
  const display = Math.floor(seconds / 60) + ':' + String(seconds % 60).padStart(2, '0');
  set('focus-time', display);
  set('home-focus-time', display);
}

function renderFocus({ active, history }) {
  focusActive = active;
  petFocused = Boolean(active && !active.isBreak);
  if (petState) drawPet(petState);
  clearInterval(focusInterval);
  byId('duration').disabled = Boolean(active);
  byId('focus-hide-distractions').disabled = Boolean(active);
  byId('focus-break').disabled = Boolean(active);
  document.querySelectorAll('[data-focus-distraction]').forEach(item => {
    item.hidden = Boolean(active?.hideDistractions);
  });
  set('focus-toggle', active ? (active.isBreak ? 'End break' : 'End session') : 'Start focus');
  set('home-focus-button', byId('focus-toggle').textContent);
  const today = new Date().toDateString();
  const todayHistory = history.filter(entry => new Date(entry.endedAt).toDateString() === today);
  const total = isBreak => todayHistory.filter(entry => Boolean(entry.isBreak) === isBreak)
    .reduce((sum, entry) => sum + entry.endedAt - entry.startedAt, 0);
  set('focus-total', formatFocusTime(total(false)) + ' focus · ' + formatFocusTime(total(true)) + ' breaks today');
  list('focus-history', history.slice(0, 8).map(entry => node('li', [
    new Date(entry.startedAt).toLocaleString([], { dateStyle: 'medium', timeStyle: 'short' }),
    formatFocusTime(entry.endedAt - entry.startedAt),
    entry.isBreak ? 'Break' : entry.completed ? 'Completed' : 'Ended early'
  ].join(' · '))), 'No focus sessions yet.');
  if (!active) {
    showClock(Number(byId('duration').value) * 60);
    return;
  }
  if (!active.isBreak) {
    byId('duration').value = String((active.endsAt - active.startedAt) / 60000);
    byId('focus-hide-distractions').checked = active.hideDistractions;
  }
  const tick = () => {
    const seconds = Math.max(0, Math.ceil((active.endsAt - Date.now()) / 1000));
    showClock(seconds);
    if (!seconds) {
      clearInterval(focusInterval);
      refreshFocus().catch(showError);
    }
  };
  focusInterval = setInterval(tick, 250);
  tick();
}

function formatFocusTime(milliseconds) {
  const seconds = Math.floor(Math.max(0, milliseconds) / 1000);
  return seconds >= 60 ? Math.floor(seconds / 60) + ' min' : seconds + ' sec';
}

const refreshFocus = async () => renderFocus(await api('focus'));
byId('duration').addEventListener('change', () => showClock(Number(byId('duration').value) * 60));
byId('focus-notifications').addEventListener('click', () => api('windows/notifications', {}).catch(showError));
async function changeFocus(action) {
  if (focusBusy) return;
  focusBusy = true;
  byId('focus-toggle').disabled = true;
  try {
    renderFocus(await api('focus', { action, minutes: Number(byId('duration').value),
      hideDistractions: byId('focus-hide-distractions').checked }));
  } catch (error) { showError(error); }
  finally { focusBusy = false; byId('focus-toggle').disabled = false; }
}
byId('focus-break').addEventListener('click', () => changeFocus('break'));
byId('focus-toggle').addEventListener('click', () => changeFocus(focusActive ? 'end' : 'start'));
byId('home-focus-button').addEventListener('click', () => changeFocus(focusActive ? 'end' : 'start'));

let clipboardEntries = [];
function renderClipboard() {
  const query = byId('clipboard-search').value.trim().toLocaleLowerCase();
  const matches = clipboardEntries.filter(({ text, label }) => (label + '\n' + text).toLocaleLowerCase().includes(query));
  const items = matches.map(entry => {
    const item = node('li');
    item.append(node('strong', entry.label || new Date(entry.savedAt).toLocaleString()));
    const excerpt = node('p', entry.text.length > 240 ? entry.text.slice(0, 240) + '…' : entry.text);
    excerpt.style.overflowWrap = 'anywhere';
    excerpt.style.whiteSpace = 'pre-wrap';
    const controls = node('div', undefined, 'row controls');
    const copy = node('button', 'Copy');
    copy.type = 'button';
    copy.addEventListener('click', async () => {
      try { await navigator.clipboard.writeText(entry.text); set('clipboard-status', 'Copied.'); }
      catch { set('clipboard-status', 'Clipboard access is unavailable.'); }
    });
    const remove = node('button', 'Remove');
    remove.type = 'button';
    remove.addEventListener('click', () => changeClipboard({ action: 'remove', id: entry.id }, 'Removed.'));
    controls.append(copy, remove);
    item.append(excerpt, controls);
    return item;
  });
  list('clipboard-list', items, query ? 'No matches.' : 'No saved text yet.');
}

let clipboardBusy = false;
async function changeClipboard(action, status) {
  if (clipboardBusy) return false;
  clipboardBusy = true;
  try {
    clipboardEntries = await api('clipboard', action);
    renderClipboard();
    set('clipboard-status', status);
    return true;
  } catch (error) {
    set('clipboard-status', error.message);
    return false;
  } finally { clipboardBusy = false; }
}

byId('clipboard-search').addEventListener('input', renderClipboard);
byId('clipboard-paste').addEventListener('click', async () => {
  try {
    const text = await navigator.clipboard.readText();
    if (text.length > 2000) { set('clipboard-status', 'Paste up to 2,000 characters.'); return; }
    byId('clipboard-text').value = text;
    byId('clipboard-text').focus();
    set('clipboard-status', '');
  } catch { set('clipboard-status', 'Use Ctrl+V in the text field.'); }
});
byId('clipboard-form').addEventListener('submit', async event => {
  event.preventDefault();
  const form = event.currentTarget;
  const text = byId('clipboard-text').value;
  const label = byId('clipboard-label').value;
  if (await changeClipboard({ action: 'add', text, label }, 'Saved on this PC.') &&
      byId('clipboard-text').value === text && byId('clipboard-label').value === label) form.reset();
});
byId('launch-screenshots').addEventListener('click', () => api('screenshots/folder', {}).catch(showError));

let soundContext;
let playingAmbience;
const ambienceTracks = new Map();

async function loadAmbience(mode) {
  if (ambienceTracks.has(mode)) return ambienceTracks.get(mode);
  const filters = { white: false, brown: true };
  let buffer;
  if (Object.hasOwn(filters, mode)) {
    buffer = soundContext.createBuffer(1, soundContext.sampleRate * 8, soundContext.sampleRate);
    const samples = buffer.getChannelData(0);
    let smooth = 0;
    for (let i = 0; i < samples.length; i++) {
      const white = Math.random() * 2 - 1;
      smooth = .99 * smooth + .01 * white;
      samples[i] = filters[mode] ? smooth : white;
    }
  } else {
    const response = await fetch('/ambience/' + mode + '.ogg');
    if (!response.ok) throw new Error('Could not load this recording.');
    buffer = await soundContext.decodeAudioData(await response.arrayBuffer());
  }

  // Blend the end into the beginning, then loop from the end of that overlap.
  const overlap = Math.min(Math.floor(buffer.sampleRate * .8), Math.floor(buffer.length / 4));
  let sum = 0;
  let count = 0;
  for (let channel = 0; channel < buffer.numberOfChannels; channel++) {
    const samples = buffer.getChannelData(channel);
    const tail = samples.length - overlap;
    for (let i = 0; i < overlap; i++) {
      const mix = i / overlap;
      samples[tail + i] = samples[tail + i] * (1 - mix) + samples[i] * mix;
    }
    for (let i = 0; i < samples.length; i += 16) {
      sum += samples[i] * samples[i];
      count++;
    }
  }
  const track = { buffer, offset: overlap / buffer.sampleRate, level: Math.min(3, .12 / Math.sqrt(sum / count)) };
  ambienceTracks.set(mode, track);
  return track;
}

const ambienceVolume = () => Number(byId('ambience-volume').value) / 100;
function stopAmbience() {
  if (!playingAmbience) return;
  const { source, gain } = playingAmbience;
  const now = soundContext.currentTime;
  gain.gain.cancelScheduledValues(now);
  gain.gain.setTargetAtTime(0, now, .025);
  source.stop(now + .14);
  playingAmbience = undefined;
  set('listen', '♫ Play');
}

async function startAmbience() {
  const button = byId('listen');
  const picker = byId('sound');
  button.disabled = picker.disabled = true;
  set('ambience-status', 'Loading sound…');
  try {
    soundContext ||= new AudioContext();
    await soundContext.resume();
    const { buffer, offset, level } = await loadAmbience(picker.value);
    const source = soundContext.createBufferSource();
    const gain = soundContext.createGain();
    source.buffer = buffer;
    source.loop = true;
    source.loopStart = offset;
    gain.gain.value = 0;
    source.connect(gain);
    gain.connect(soundContext.destination);
    source.onended = () => { source.disconnect(); gain.disconnect(); };
    source.start(0, offset);
    playingAmbience = { source, gain, level };
    gain.gain.setTargetAtTime(ambienceVolume() * level, soundContext.currentTime, .05);
    set('listen', '■ Stop');
    set('ambience-status', '');
  } catch (error) {
    set('ambience-status', error.message);
  } finally {
    button.disabled = picker.disabled = false;
  }
}

byId('listen').addEventListener('click', () => playingAmbience ? stopAmbience() : startAmbience());
byId('sound').addEventListener('change', () => {
  if (!playingAmbience) return;
  stopAmbience();
  startAmbience();
});
byId('ambience-volume').addEventListener('input', () => {
  if (!playingAmbience) return;
  const { gain, level } = playingAmbience;
  gain.gain.setTargetAtTime(ambienceVolume() * level, soundContext.currentTime, .05);
});

async function init() {
  if (launchCode) {
    const response = await fetch('/api/bootstrap', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ code: launchCode })
    });
    if (response.ok) {
      ({ token } = await response.json());
      sessionStorage.setItem('desktopKey', token);
    }
  }
  if (!token) throw new Error('Close this window and reopen PC Config Desktop from Start.');
  const config = await api('config');
  api('clipboard').then(entries => { clipboardEntries = entries; renderClipboard(); }).catch(showError);
  byId('google-calendar-choice').checked = Boolean(config.googleCalendar);
  pinned = Boolean(config.pinned);
  byId('pin').setAttribute('aria-pressed', String(pinned));
  set('name', config.name + ' Command Center');
  set('home-name', config.name);
  document.title = config.name + ' Command Center';
  set('date', new Date().toLocaleDateString([], { weekday: 'long', month: 'short', day: 'numeric' }));
  if (/^#[a-f\d]{6}$/i.test(config.accent)) {
    const theme = document.documentElement.style;
    theme.setProperty('--accent', 'color-mix(in srgb,' + config.accent + ', white 24%)');
    theme.setProperty('--hero', 'color-mix(in srgb,' + config.accent + ' 24%, var(--bg))');
    theme.setProperty('--panel', 'color-mix(in srgb,' + config.accent + ' 10%, var(--bg))');
    theme.setProperty('--nav', 'color-mix(in srgb,' + config.accent + ' 6%, var(--bg))');
    theme.setProperty('--border', 'color-mix(in srgb,' + config.accent + ' 35%, var(--bg))');
  }
  if (/^#[a-f\d]{6}$/i.test(config.background)) document.documentElement.style.setProperty('--bg', config.background);
  petName = config.petName;
  set('pet-name', petName);
  drawPet(config.state);
  tasks = config.state.tasks;
  drawTasks();
  const officeUrl = new URL(config.office);
  if (officeUrl.protocol === 'http:' && ['localhost', '127.0.0.1'].includes(officeUrl.hostname)) byId('office-link').href = officeUrl.href;
  const launchButton = (id, label) => {
    const button = node('button', label + ' ↗');
    button.type = 'button';
    button.addEventListener('click', async () => {
      try { await api('launch', { id }); set('status', ''); }
      catch (error) { showError(error); }
    });
    return button;
  };
  const shortcuts = config.shortcuts.map(({ id, label }) => launchButton(id, label));
  byId('overview-launch').append(launchButton('Downloads', 'Downloads'), launchButton('Steam', 'Steam'), launchButton('Xbox', 'Xbox'));
  byId('windows-folders').append(launchButton('Downloads', 'Downloads'), launchButton('Wsl', 'WSL files'), launchButton('OneDrive', 'OneDrive'));
  byId('windows-gaming').append(launchButton('Steam', 'Steam'), launchButton('Xbox', 'Xbox'));
  byId('onedrive-action').append(launchButton('OneDrive', 'Open OneDrive folder'));
  byId('shortcuts').replaceChildren(...(shortcuts.length ? shortcuts : [node('p', 'Add project folders to this PC’s profile.', 'muted')]));
  api('window', { action: 'icon', pinned }).catch(() => {});
  await Promise.all([refreshFocus().catch(showError), refreshHomeCaptures(), refreshHealth(), refreshWeather(), refreshWindows(), readStatus('Media', media), refreshOffice(), refreshGoogle()]);
  setInterval(refreshWeather, 900000);
  setInterval(refreshHealth, 15000);
  setInterval(refreshWindows, 30000);
  setInterval(() => readStatus('Media', media), 10000);
  setInterval(refreshOffice, 30000);
  setInterval(refreshGoogle, 60000);
}
init().catch(showError);
