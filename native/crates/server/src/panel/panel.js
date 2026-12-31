'use strict';
// The page of the admin panel. It shows what the server answers and hides
// what an account may not do; the server checks every call again.

const $ = (id) => document.getElementById(id);
/** An element. Text is always added as text, never as HTML. */
function el(tag, props, ...children) {
  const [name, ...classes] = tag.split('.');
  const node = document.createElement(name || 'div');
  if (classes.length) node.className = classes.join(' ');
  for (const [key, value] of Object.entries(props || {})) {
    if (key.startsWith('aria-')) node.setAttribute(key, value);
    else node[key] = value;
  }
  node.append(...children.flat(Infinity).filter((c) => c !== null && c !== undefined && c !== false)
    .map((c) => (c instanceof Node ? c : String(c))));
  return node;
}
const svg = (tag, attributes, ...children) => {
  const node = document.createElementNS('http://www.w3.org/2000/svg', tag);
  for (const [key, value] of Object.entries(attributes || {})) node.setAttribute(key, value);
  node.append(...children);
  return node;
};
const button = (text, onclick, kind = '') => el('button', { type: 'button', className: kind, onclick }, text);
const title = (text, ...more) => el('.title', {}, el('h2', {}, text), ...more);
const tag = (text, kind = '') => el('span', { className: `tag ${kind}` }, text);
const empty = (text) => el('p.empty', {}, text);
const table = (heads, rows) => el('.scroll', {}, el('table', {},
  el('thead', {}, el('tr', {}, heads.map((h) => (h instanceof Node ? h : el('th', {}, h))))), el('tbody', {}, rows)));
const cell = (...content) => el('td', {}, ...content);
const number = (text, kind = '') => el('td', { className: `number ${kind}` }, text);
const numberHead = (text) => el('th.number', {}, text);

const two = (n) => String(n).padStart(2, '0');
const clock = (s) => { const d = new Date(s * 1000); return `${two(d.getHours())}:${two(d.getMinutes())}:${two(d.getSeconds())}`; };
const when = (s) => (s ? new Date(s * 1000).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' }) : 'never');
function span(seconds) {
  const s = Math.max(0, Math.round(seconds));
  if (s < 60) return `${s} s`;
  if (s < 3600) return `${Math.floor(s / 60)} min`;
  if (s < 86400) return `${Math.floor(s / 3600)} h ${Math.floor(s / 60) % 60} min`;
  return `${Math.floor(s / 86400)} d ${Math.floor(s / 3600) % 24} h`;
}
const megabytes = (bytes) => `${(bytes / 1048576).toFixed(1)} MB`;
const round = (n) => (n >= 100 ? n.toFixed(0) : n >= 10 ? n.toFixed(1) : n.toFixed(2)).replace(/\.0+$/, '');
const shortLicense = (license) => (license ? `${license.slice(0, 12)}…` : 'no license');

// ---- Talking to the server --------------------------------------------------

let me = null, status = null, reports = 0;
const can = (permission) => !!me && me.can.includes(permission);

async function call(path, body) {
  const options = { headers: { 'X-SARE-Panel': '1' }, credentials: 'same-origin' };
  if (body) Object.assign(options, { method: 'POST', body: JSON.stringify(body) });
  let response;
  try { response = await fetch(path, options); } catch { throw new Error('The server does not answer.'); }
  const data = await response.json().catch(() => ({}));
  if (response.status === 401 && path !== '/login') { showLogin(); throw new Error('Sign in first.'); }
  if (!response.ok) throw new Error(data.error || `The server answered ${response.status}.`);
  return data;
}
const load = (path, values) => call(`${path}?${Object.entries(values).map(([k, v]) => `${k}=${encodeURIComponent(v)}`).join('&')}`);
function toast(text, bad) {
  const node = el('div', { className: `toast ${bad ? 'bad' : ''}` }, text);
  $('toasts').append(node);
  setTimeout(() => node.remove(), bad ? 9000 : 5000);
}
/** Does something on the server, says how it went and shows the result. */
async function act(path, body, message) {
  try {
    const answer = await call(path, body);
    toast(message || answer.output || 'Done.');
    refresh(true);
    return answer;
  } catch (error) { toast(error.message, true); refresh(true); return null; }
}

// ---- Dialogs ----------------------------------------------------------------

function dialog(heading, content, wide) {
  const node = el(wide ? 'dialog.wide' : 'dialog', {}, title(heading, button('Close', () => node.close(), 'plain')), content);
  node.addEventListener('close', () => node.remove());
  document.body.append(node);
  node.showModal();
  return node;
}
/**
 * Asks for some values. Fields: { name, label, value, type, options, required }.
 * `send` gets them, and the dialog stays open while it returns nothing.
 */
function ask(heading, text, fields, action, send, danger) {
  const inputs = {};
  const rows = fields.map((f) => {
    const input = f.options
      ? el('select', {}, f.options.map((o) => el('option', { value: o.value ?? o, selected: (o.value ?? o) === f.value }, o.label ?? o)))
      : el('input', { type: f.type || 'text', value: f.value ?? '', required: !!f.required, maxLength: f.most || 300, autocomplete: f.type === 'password' ? 'new-password' : 'off' });
    if (f.type === 'number') Object.assign(input, { min: f.min ?? 0, max: f.max ?? 1000000 });
    inputs[f.name] = input;
    return el('label', {}, f.label, input);
  });
  const form = el('form', {}, text && el('p.dim', {}, text), rows,
    el('.end', {}, button('Cancel', () => node.close()), el('button', { type: 'submit', className: danger ? 'danger' : 'main' }, action)));
  const node = dialog(heading, form);
  form.onsubmit = async (event) => {
    event.preventDefault();
    const values = Object.fromEntries(Object.entries(inputs).map(([k, i]) => [k, i.type === 'number' ? Number(i.value) : i.value.trim()]));
    if (await send(values)) node.close();
  };
  form.querySelector('input, select, button.danger')?.focus();
}
const confirmThat = (heading, text, action, send) => ask(heading, text, [], action, send, true);

/** Draws again only when the data changed, so nothing moves under the mouse. */
function keep(node, data, draw) {
  const text = JSON.stringify(data);
  if (node.shown === text) return;
  node.shown = text;
  node.replaceChildren(...[draw(data)].flat().filter(Boolean));
}

// ---- Charts -----------------------------------------------------------------

/** Lines over time. `series`: [{ key, name }]; one unit for all of them. */
function chart(heading, unit, series, report) {
  const width = window.innerWidth < 820 ? 330 : 560, height = 150, left = 40, right = 8, top = 10, bottom = 22;
  const { from, to, step, points } = report;
  const highest = Math.max(...points.flatMap((p) => series.map((s) => p[s.key])), 0);
  const power = 10 ** Math.floor(Math.log10(highest || 1));
  const limit = highest ? [1, 2, 2.5, 5, 10].map((n) => n * power).find((n) => n >= highest) : 1;
  const x = (t) => left + ((t - from) / (to - from)) * (width - left - right);
  const y = (v) => height - bottom - (v / limit) * (height - top - bottom);
  const image = svg('svg', { viewBox: `0 0 ${width} ${height}`, preserveAspectRatio: 'none', role: 'img', 'aria-label': `${heading} in ${unit}` });
  for (const part of [0, 0.5, 1]) {
    const at = y(limit * part);
    image.append(svg('line', { x1: left, x2: width - right, y1: at, y2: at, class: 'rule' }));
    image.append(svg('text', { x: left - 6, y: at + 4, 'text-anchor': 'end' }, round(limit * part)));
  }
  const long = to - from > 86400;
  for (let i = 0; i <= 4; i++) {
    const t = from + ((to - from) * i) / 4;
    const d = new Date(t * 1000);
    const text = long ? d.toLocaleDateString(undefined, { day: 'numeric', month: 'short' }) : `${two(d.getHours())}:${two(d.getMinutes())}`;
    image.append(svg('text', { x: x(t), y: height - 6, 'text-anchor': ['start', 'middle', 'middle', 'middle', 'end'][i] }, text));
  }
  series.forEach((s, n) => {
    let path = '', before = null;
    for (const p of points) {
      // A gap where the server was not running.
      path += `${before && p.t - before.t <= step * 3 ? 'L' : 'M'}${x(p.t).toFixed(1)} ${y(p[s.key]).toFixed(1)}`;
      if (!before || p.t - before.t > step * 3) path += 'h0.01';
      before = p;
    }
    image.append(svg('path', { d: path, class: `line s${n + 1}`, 'vector-effect': 'non-scaling-stroke' }));
  });
  const cross = svg('line', { y1: top, y2: height - bottom, class: 'cross', visibility: 'hidden' });
  const tip = el('.tip', { hidden: true });
  image.append(cross);
  const holder = el('.chart', {}, image, tip);
  image.onpointermove = (event) => {
    if (!points.length) return;
    const box = image.getBoundingClientRect();
    const t = from + ((((event.clientX - box.left) / box.width) * width - left) / (width - left - right)) * (to - from);
    const near = points.reduce((a, b) => (Math.abs(b.t - t) < Math.abs(a.t - t) ? b : a));
    cross.setAttribute('x1', x(near.t)); cross.setAttribute('x2', x(near.t)); cross.setAttribute('visibility', 'visible');
    tip.replaceChildren(el('.dim', {}, when(near.t)), ...series.map((s, n) => el('div', {}, series.length > 1 && el(`i.k${n + 1}`), `${s.name}: ${round(near[s.key])} ${unit}`)));
    tip.hidden = false;
    const at = (x(near.t) / width) * box.width;
    tip.style.left = `${at > box.width / 2 ? at - tip.offsetWidth - 10 : at + 10}px`;
  };
  image.onpointerleave = () => { tip.hidden = true; cross.setAttribute('visibility', 'hidden'); };
  return el('.card', {}, title(heading,
    series.length > 1 && el('.legend', {}, series.map((s, n) => el('span', {}, el(`i.k${n + 1}`), s.name))), el('span.dim.small', {}, unit)),
  points.length ? holder : empty('The first measurement comes after a minute.'));
}
/** Horizontal bars: [[name, count]]. */
function bars(rows) {
  const most = Math.max(...rows.map((r) => r[1]), 1);
  return el('.bars', {}, rows.map(([name, count]) => [el('span', {}, name), el('progress', { max: most, value: count, 'aria-label': name }), el('span.number', {}, count.toLocaleString())]));
}

// ---- Pages ------------------------------------------------------------------
// A page: { name, group, needs, open(view, argument), live() }. `open` builds
// it once, `live` runs with every new status.

const pages = {};
let page = null;

/** Where players find the server, with what to do when they cannot. */
function invite({ home, internet, hidden, port }) {
  const row = (who, address, help, kind) => el('.invite', {}, el('span', {}, who), address ? el('b.mono', {}, address) : tag('not yet', kind),
    address && button('Copy', () => copy(address), 'small'), help && el('p.dim.small', {}, help));
  const router = `Nobody gets in from the internet yet. Open port ${port}, both TCP and UDP, in your router and let it lead to this computer${home ? ` (${home.split(':')[0]})` : ''}. Rented server: open it in the firewall there. This is checked again every minute.`;
  return el('.card', {}, title('Invite players'),
    el('p.dim', {}, 'They open SARE Client, choose Servers, paste the address under Join a friend and press Join.'),
    hidden ? row('Everywhere', null, 'The server is hidden, so SARE does not check its internet address. Give players the address of your router or rented server.', '')
      : !internet ? row('Everywhere', null, 'Checking from the internet. This takes up to a minute.', '')
        : internet.open ? row('Everywhere', internet.address) : row('Everywhere', null, router, 'warn'),
    home && row('In your network', home));
}
async function copy(text) {
  try { await navigator.clipboard.writeText(text); toast('Copied.'); } catch { toast(`Copy it by hand: ${text}`, true); }
}

let hours = 24;
pages.dashboard = {
  name: 'Dashboard', group: 'Server',
  open(view) {
    const range = el('.segments', { 'aria-label': 'Time range' });
    const drawRange = () => range.replaceChildren(...[[1, '1 hour'], [6, '6 hours'], [24, '24 hours'], [168, '7 days']].map(([n, text]) =>
      el('button', { type: 'button', 'aria-pressed': n === hours, onclick: () => { hours = n; drawRange(); this.history(); } }, text)));
    drawRange();
    this.notes = el('div'); this.invite = el('div'); this.tiles = el('.tiles'); this.charts = el('.grid'); this.more = el('.grid');
    view.append(el('.head', {}, el('h1', {}, 'Dashboard'),
      can('announce') && button('Announce', announce),
      can('power') && button('Restart', restart),
      can('power') && button('Stop', stop, 'danger')),
    this.notes, this.invite, this.tiles, el('.head', {}, el('h2', {}, 'History'), range), this.charts, this.more);
    this.loaded = 0;
    this.live();
  },
  live() {
    const s = status, now = s.live;
    const notes = [];
    if (s.restart) notes.push(['warn', `Restart in ${span(s.restart.seconds)}: ${s.restart.reason}`, can('power') && button('Cancel', () => act('/api/power', { action: 'cancel' }), 'small')]);
    if (s.resources.failed) notes.push(['bad', `${s.resources.failed} resources did not start as they should.`, button('Look', () => go('resources'), 'small')]);
    if (s.resources.script_errors) notes.push(['warn', `Scripts made ${s.resources.script_errors} errors since they started.`, button('Look', () => go('resources'), 'small')]);
    if (reports) notes.push(['warn', `${reports} open ${reports === 1 ? 'report' : 'reports'} from players.`, button('Look', () => go('reports'), 'small')]);
    if (me.server_password && !me.accounts) notes.push(['', 'You use the server password. Make an account for yourself and one for each helper: then you see who did what.', button('Accounts', () => go('accounts'), 'small')]);
    keep(this.notes, [notes.map((n) => [n[0], n[1], !!n[2]])], () => notes.map(([kind, text, more]) => el('div', { className: `note ${kind}` }, el('span', {}, text), more)));
    keep(this.invite, s.invite, invite);
    const players = s.players.length;
    keep(this.tiles, [now, players, s.max_players, Math.floor(s.uptime / 60), s.resources], () => [
      ['Players', `${players} / ${s.max_players}`, players ? `${Math.round(now.ping)} ms ping on average` : 'Nobody is playing'],
      ['Uptime', span(s.uptime), `SARE ${s.version}, build ${s.build.slice(0, 7)}${s.next_restart ? `, restarts ${clock(s.next_restart).slice(0, 5)}` : ''}`],
      ['Processor', `${round(now.cpu)} %`, 'of one core'],
      ['Memory', `${Math.round(now.memory)} MB`, 'the whole server'],
      ['Server frame', `${round(now.frame)} ms`, `slowest ${round(now.slowest)} ms`],
      ['Network', `${round(now.sent)} KB/s`, `out, ${round(now.received)} KB/s in`],
      ['Resources', `${s.resources.started} / ${s.resources.all}`, s.resources.failed ? `${s.resources.failed} with problems` : 'started, no problems'],
    ].map(([name, value, more]) => el('.tile', {}, el('span.dim', {}, name), el('b', {}, value), el('span.dim.small', {}, more))));
    if (Date.now() - this.loaded > 60000) this.history();
  },
  async history() {
    this.loaded = Date.now();
    const report = await load('/api/history', { hours }).catch(() => null);
    if (!report || page !== this) return;
    this.charts.replaceChildren(
      chart('Players', 'players', [{ key: 'players', name: 'Players' }], report),
      chart('Server frame', 'ms', [{ key: 'frame', name: 'Average' }, { key: 'slowest', name: 'Slowest' }], report),
      chart('Processor', '% of one core', [{ key: 'cpu', name: 'Processor' }], report),
      chart('Memory', 'MB', [{ key: 'memory', name: 'Memory' }], report),
      chart('Network', 'KB/s', [{ key: 'sent', name: 'Out' }, { key: 'received', name: 'In' }], report),
      chart('Ping', 'ms', [{ key: 'ping', name: 'Average of the players' }], report));
    const left = {};
    for (const e of report.events.filter((e) => e.kind === 'left')) {
      const why = e.text === 'Exiting' ? 'Left the game' : e.text.split(':')[0];
      left[why] = (left[why] || 0) + 1;
    }
    const reasons = Object.entries(left).sort((a, b) => b[1] - a[1]);
    const edges = report.frames.edges;
    const frames = report.frames.counts.map((n, i) => [i === edges.length ? `over ${edges[i - 1]} ms` : `up to ${edges[i]} ms`, n]);
    const events = report.events.filter((e) => e.kind !== 'left').reverse();
    const names = { start: ['Started', 'good'], stop: ['Stopped', ''], crash: ['Crashed', 'bad'] };
    this.more.replaceChildren(
      el('.card', {}, title('Why players left'), reasons.length ? bars(reasons) : empty('Nobody left in this time.')),
      el('.card', {}, title('Time per server frame', el('span.dim.small', {}, 'since the start')), bars(frames)),
      el('.card', {}, title('Starts and stops'), events.length ? table(['', 'When', 'What'], events.slice(0, 12).map((e) => el('tr', {},
        cell(tag(...names[e.kind])), cell(when(e.at)), cell(e.kind === 'start' ? `SARE ${e.text}` : e.text)))) : empty('Nothing in this time.')));
  },
};
function announce() {
  ask('Announce', 'Every player sees this in the chat.', [{ name: 'text', label: 'Message', required: true }], 'Send',
    (v) => act('/api/announce', v, 'Sent to everyone.'));
}
function restart() {
  ask('Restart the server', status.supervised ? 'Players are warned in the chat before it happens.' : 'This server was not started with start-server.cmd or start-server.sh, so it stops and does not start again by itself.',
    [{ name: 'minutes', label: 'In how many minutes (0 = now)', type: 'number', value: 5, max: 1440 }, { name: 'reason', label: 'Reason for the players', value: 'Server restart', most: 120 }], 'Restart',
    (v) => act('/api/power', { action: 'restart', ...v }));
}
function stop() {
  ask('Stop the server', 'Everyone is disconnected and this panel closes. You have to start the server again where it runs.', [{ name: 'reason', label: 'Reason for the players', value: 'The server is closed', most: 120 }], 'Stop the server',
    (v) => act('/api/power', { action: 'stop', ...v }, 'The server stops.'), true);
}

pages.players = {
  name: 'Players', group: 'Players',
  open(view) {
    this.search = el('input.filter', { type: 'search', placeholder: 'Name, ID or license', 'aria-label': 'Search players', oninput: () => this.live() });
    this.list = el('.card');
    view.append(el('.head', {}, el('h1', {}, 'Players'), this.search), this.list);
    this.live();
  },
  live() {
    const wanted = this.search.value.trim().toLowerCase();
    const players = status.players.filter((p) => `${p.id} ${p.name} ${p.license || ''}`.toLowerCase().includes(wanted));
    const shown = players.map((p) => [p.id, p.name, p.license, Math.floor(p.seconds / 60), Math.round((p.ping || 0) / 10), p.connected, p.loss > 0.02]);
    keep(this.list, [shown, status.players.length], () => (players.length ? table([numberHead('ID'), 'Player', numberHead('Ping'), el('th.number.optional', {}, 'Lost packets'), el('th.optional', {}, 'Playing for'), ''], players.map((p) => el('tr', {},
      number(p.id), cell(can('players') ? button(p.name, () => showPlayer(p), 'name') : p.name, !p.connected && [' ', tag('reconnecting', 'warn')], p.license && el('.dim.mono', { title: p.license }, shortLicense(p.license))),
      number(p.ping === null ? '' : `${p.ping} ms`, p.ping > 200 ? 'warn' : ''), number(p.loss === null ? '' : `${(p.loss * 100).toFixed(0)} %`, `optional ${p.loss > 0.05 ? 'warn' : ''}`), el('td.optional', {}, span(p.seconds)), cell(playerButtons(p)))))
      : empty(status.players.length ? 'No player matches.' : 'Nobody is playing.')));
  },
};
const acted = { warn: 'Warned', mute: 'Muted', unmute: 'Unmuted', kick: 'Kicked', ban: 'Banned' };
const onPlayer = (p, action, values) => act('/api/player', { id: p.id, name: p.name, action, ...values }, `${acted[action]} ${p.name}.`);
function playerButtons(p) {
  const reason = { name: 'reason', label: 'Reason', most: 120 };
  return el('.actions', {},
    can('players') && button('Warn', () => ask(`Warn ${p.name}`, 'They see it in the chat, and it is remembered.', [{ ...reason, required: true }], 'Warn', (v) => onPlayer(p, 'warn', v)), 'small'),
    can('players') && button('Mute', () => ask(`Mute ${p.name}`, 'Nobody sees what they write. It lasts also when they join again.', [{ name: 'minutes', label: 'Minutes (0 = until unmuted)', type: 'number', value: 30, max: 43200 }, reason], 'Mute', (v) => onPlayer(p, 'mute', v)), 'small'),
    can('players') && button('Kick', () => ask(`Kick ${p.name}`, 'They can join again.', [{ ...reason, value: 'Kicked by staff.' }], 'Kick', (v) => onPlayer(p, 'kick', v)), 'small'),
    can('bans') && button('Ban', () => ask(`Ban ${p.name}`, 'They cannot join this server until they are unbanned.', [{ ...reason, required: true }], 'Ban', (v) => onPlayer(p, 'ban', v), true), 'small danger'));
}
async function showPlayer(p) {
  let d;
  try { d = await load('/api/player', { id: p.id }); } catch (error) { return toast(error.message, true); }
  const facts = [
    ['License', d.license ? el('span.mono', {}, d.license) : 'none (not verified)'], ['Session ID', d.id], ['Playing for', span(d.seconds)],
    ['Position', el('span.mono', {}, d.position.join(', '))], ['Instance', d.instance || 'the shared world'],
    ['Connection', d.link ? `${d.link.ping} ms, ${(d.link.loss * 100).toFixed(1)} % lost, ${d.link.udp ? 'UDP' : 'TCP only'}` : 'unknown'],
    ['In-game groups', d.groups.join(', ') || 'none'],
    ['Muted', d.mute ? `${d.mute.until ? `until ${when(d.mute.until)}` : 'until unmuted'} by ${d.mute.by}${d.mute.reason ? `: ${d.mute.reason}` : ''}` : 'no'],
  ];
  const warnings = d.warnings || [];
  const node = dialog(d.name, el('div', {}, el('dl', {}, facts.map(([name, value]) => [el('dt', {}, name), el('dd', {}, value)])),
    el('h3', {}, `Warnings (${warnings.length})`), warnings.length ? table(['When', 'Reason', 'By'], warnings.slice().reverse().map((w) => el('tr', {}, cell(when(w.at)), cell(w.reason), cell(w.by)))) : el('p.dim', {}, 'None.'),
    el('.end', {}, d.mute && button('Unmute', async () => { if (await onPlayer(p, 'unmute', {})) node.close(); }), playerButtons(p))));
}

pages.reports = {
  name: 'Reports', group: 'Players', needs: 'players',
  open(view) {
    this.list = el('div');
    view.append(el('.head', {}, el('h1', {}, 'Reports')), this.list);
    this.live();
  },
  live() {
    keep(this.list, moderation, (data) => {
      if (!data) return empty('Loading...');
      const all = (data.reports || []).slice().reverse();
      return [
        !data.running && el('.note.warn', {}, el('span', {}, 'The resource moderation is not running. Without it players cannot send reports, and warnings and mutes do not work.')),
        el('.card', {}, title('From players'), all.length ? table(['', 'When', 'Who', 'What happened', ''], all.map((r) => el('tr', {},
          cell(r.open ? tag('open', 'warn') : tag('closed')), cell(when(r.at)), cell(r.target, el('.dim.small', {}, `reported by ${r.from}`)), cell(r.reason),
          cell(el('.actions', {}, r.open ? button('Close', () => act('/api/report', { number: r.n }), 'small') : el('span.dim.small', {}, r.closed_by ? `by ${r.closed_by}` : '')))))) : empty('No reports. Players send them with /report <id> <what happened>.')),
        el('.card', {}, title('Moderation log'), (data.log || []).length ? el('.log', {}, data.log.slice().reverse().map((line) => el('div', {}, line))) : empty('Nothing yet.'))];
    });
  },
};

pages.bans = {
  name: 'Bans', group: 'Players', needs: 'bans',
  open(view) { licenses(view, this, 'Bans', '/api/bans', 'Ban a license', 'Unban'); },
  live() { this.load(); },
};
pages.whitelist = {
  name: 'Whitelist', group: 'Players', needs: 'whitelist',
  open(view) { licenses(view, this, 'Whitelist', '/api/whitelist', 'Add a player', 'Remove'); },
  live() { this.load(); },
};
function licenses(view, self, heading, path, add, remove) {
  const banned = path === '/api/bans';
  const search = el('input.filter', { type: 'search', placeholder: 'Name, license or reason', 'aria-label': 'Search', oninput: () => draw() });
  const list = el('div');
  let data = null;
  const draw = () => {
    if (!data) return;
    const wanted = search.value.trim().toLowerCase();
    const rows = data.entries.filter((e) => `${e.name} ${e.license} ${e.reason}`.toLowerCase().includes(wanted)).sort((a, b) => b.at - a.at);
    keep(list, [data.on, rows], () => [
      !banned && el('div', { className: `note ${data.on ? 'good' : ''}` }, el('span', {}, data.on ? 'Only players on this list may join.' : 'The whitelist is off: everybody may join.'), can('settings') && button(data.on ? 'Turn off' : 'Turn on', () => act('/api/settings', { values: { sv_whitelist: String(!data.on) } }, 'Saved.'), 'small')),
      el('.card', {}, rows.length ? table(['Player', banned ? 'Reason' : '', 'Since', ''], rows.map((e) => el('tr', {},
        cell(e.name || 'Unknown name', el('.dim.mono', { title: e.license }, shortLicense(e.license))), cell(e.reason), cell(when(e.at)),
        cell(el('.actions', {}, button(remove, () => confirmThat(`${remove} ${e.name || 'this player'}?`, e.license, remove, () => act(path, { action: 'remove', license: e.license, name: e.name })), 'small')))))) : empty(data.entries.length ? 'Nothing matches.' : 'The list is empty.'))]);
  };
  self.load = async () => { data = await call(path).catch(() => data); if (page === self) draw(); };
  view.append(el('.head', {}, el('h1', {}, heading), search, button(add, () => ask(add, 'A license is the 64 letters and digits shown for a player. It also works for somebody who is not online.', [
    { name: 'license', label: 'License', required: true }, { name: 'name', label: 'Name, for you to remember', most: 24 }, ...(banned ? [{ name: 'reason', label: 'Reason', most: 120 }] : [])], add,
  (v) => act(path, { action: 'add', ...v })))), list);
  self.load();
}

// The console keeps what it has shown, also while another page is open.
const log = { lines: [], next: 0 };
const logLine = ([, at, level, , text]) => el('div', { className: level }, el('time', {}, clock(at)), text);
pages.console = {
  name: 'Live console', group: 'Server', needs: 'log',
  open(view) {
    this.search = el('input.filter', { type: 'search', placeholder: 'Search', 'aria-label': 'Search the console', oninput: () => this.draw() });
    this.level = el('select.filter', { 'aria-label': 'Level', onchange: () => this.draw() }, [['all', 'All lines'], ['warning', 'Warnings and errors'], ['error', 'Only errors']].map(([value, text]) => el('option', { value }, text)));
    this.from = el('select.filter', { 'aria-label': 'Resource', onchange: () => this.draw() }, el('option', { value: '' }, 'Everything'));
    this.out = el('.log', { tabIndex: 0, role: 'log', 'aria-label': 'Console' });
    this.follow = true; this.counts = el('span.dim.small');
    this.out.onscroll = () => { this.follow = this.out.scrollHeight - this.out.scrollTop - this.out.clientHeight < 40; };
    view.append(el('.head', {}, el('h1', {}, 'Live console'), this.counts, this.from, this.level, this.search), el('div', { id: 'console' }, this.out, can('console') && this.prompt()));
    this.draw();
  },
  prompt() {
    const input = el('input', { placeholder: 'A command, such as status. help lists all of them.', autocomplete: 'off', spellcheck: false, 'aria-label': 'Command' });
    const used = this.used ||= [];
    let at = used.length;
    input.onkeydown = (event) => {
      if (event.key !== 'ArrowUp' && event.key !== 'ArrowDown') return;
      event.preventDefault();
      at = Math.max(0, Math.min(used.length, at + (event.key === 'ArrowUp' ? -1 : 1)));
      input.value = used[at] || '';
    };
    return el('form.run', { onsubmit: async (event) => {
      event.preventDefault();
      const line = input.value.trim();
      if (!line) return;
      if (used.at(-1) !== line) used.push(line);
      at = used.length; input.value = ''; this.follow = true;
      await call('/api/command', { line }).catch((error) => toast(error.message, true));
      refresh(true);
    } }, input, el('button.main', { type: 'submit' }, 'Run'));
  },
  wanted([, , level, from, text]) {
    const least = this.level.value;
    return (least === 'all' || level === 'error' || level === least) && (!this.from.value || from === this.from.value) && text.toLowerCase().includes(this.search.value.toLowerCase());
  },
  draw() {
    const shown = log.lines.filter((l) => this.wanted(l));
    this.out.replaceChildren(...(shown.length ? shown.map(logLine) : [el('.dim', {}, 'No line matches.')]));
    this.drawn = shown.length; this.after();
  },
  add(lines) {
    const shown = lines.filter((l) => this.wanted(l));
    if (!this.drawn) return this.draw();
    this.out.append(...shown.map(logLine));
    while (this.out.childElementCount > 3000) this.out.firstChild.remove();
    this.after();
  },
  after() {
    if (this.follow) this.out.scrollTop = this.out.scrollHeight;
    const count = (level) => log.lines.filter((l) => l[2] === level).length;
    this.counts.textContent = `${count('error')} errors, ${count('warning')} warnings`;
    const names = [...new Set(log.lines.map((l) => l[3]).filter(Boolean))].sort();
    if (this.from.childElementCount !== names.length + 1) {
      const chosen = this.from.value;
      this.from.replaceChildren(el('option', { value: '' }, 'Everything'), ...names.map((n) => el('option', { value: n }, n)));
      this.from.value = chosen;
    }
  },
  live() {},
};
async function readLog() {
  const answer = await call(`/api/console?after=${log.next}`);
  // A smaller number: the server started again.
  if (answer.next < log.next) { log.next = 0; log.lines = []; return readLog(); }
  log.next = answer.next;
  if (!answer.lines.length) return;
  log.lines = log.lines.concat(answer.lines).slice(-5000);
  if (page === pages.console) page.add(answer.lines);
}

// What the console said before, also before a restart or a crash.
pages.logs = {
  name: 'Log files', group: 'Server', needs: 'log',
  async open(view) {
    const { files } = await call('/api/logs');
    if (page !== this) return;
    this.file = el('select.filter', { 'aria-label': 'Log file', onchange: () => this.read(true) }, files.map((f) => el('option', { value: f.name }, `${f.name.replace('.log', '')} (${f.size < 104858 ? `${Math.ceil(f.size / 1024)} KB` : megabytes(f.size)})`)));
    this.level = el('select.filter', { 'aria-label': 'Level', onchange: () => this.read(true) }, [['all', 'All lines'], ['warning', 'Warnings and errors'], ['error', 'Only errors']].map(([value, text]) => el('option', { value }, text)));
    this.search = el('input.filter', { type: 'search', placeholder: 'Search the whole file', 'aria-label': 'Search the log file', oninput: () => { clearTimeout(this.typing); this.typing = setTimeout(() => this.read(true), 300); } });
    this.note = el('p.dim', {}, 'Times are in the time zone of the server.');
    this.out = el('.log', { tabIndex: 0, role: 'log', 'aria-label': 'Log file' });
    view.append(el('.head', {}, el('h1', {}, 'Log files'), files.length > 0 && [this.file, this.level, this.search, button('Download', () => this.download())]),
      ...(files.length ? [this.note, el('div', { id: 'console' }, this.out)] : [empty('There are no log files. Set how many days to keep them under Settings.')]));
    if (files.length) this.read(true);
  },
  async read(end) {
    const asked = this.asked = {};
    const answer = await load('/api/log', { name: this.file.value, level: this.level.value, search: this.search.value }).catch((error) => { toast(error.message, true); });
    if (!answer || page !== this || this.asked !== asked) return;
    this.note.textContent = `Times are in the time zone of the server.${answer.more ? ` Only the last ${answer.lines.length} lines are shown: search, or download the file.` : ''}`;
    const kinds = { ERROR: 'error', WARN: 'warning' };
    this.out.replaceChildren(...(answer.lines.length ? answer.lines.map((l) => el('div', { className: kinds[l.slice(20, 25).trim()] || 'info' }, el('time', {}, l.slice(11, 19)), l.slice(26))) : [el('.dim', {}, 'No line matches.')]));
    if (end) this.out.scrollTop = this.out.scrollHeight;
  },
  async download() {
    const name = this.file.value;
    const answer = await load('/api/log', { name, whole: 1 }).catch((error) => { toast(error.message, true); });
    if (!answer) return;
    const link = el('a', { href: URL.createObjectURL(new Blob([answer.text], { type: 'text/plain' })), download: name });
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 10000);
  },
  live() {},
};

pages.resources = {
  name: 'Resources', group: 'Server',
  open(view, chosen) {
    this.search = el('input.filter', { type: 'search', placeholder: 'Search', 'aria-label': 'Search resources', oninput: () => this.draw() });
    this.kind = el('select.filter', { 'aria-label': 'State', onchange: () => this.draw() }, [['all', 'All'], ['started', 'Started'], ['stopped', 'Stopped'], ['problem', 'With problems']].map(([value, text]) => el('option', { value }, text)));
    this.list = el('.card'); this.data = null;
    view.append(el('.head', {}, el('h1', {}, 'Resources'), this.kind, this.search, can('resources') && button('Look for new ones', () => act('/api/resource', { action: 'refresh' }))), this.list);
    if (chosen) showResource(chosen);
    this.live();
  },
  async live() {
    this.data = (await call('/api/resources').catch(() => null))?.resources || this.data;
    if (page === this) this.draw();
  },
  draw() {
    if (!this.data) return;
    const wanted = this.search.value.trim().toLowerCase(), kind = this.kind.value;
    const rows = this.data.filter((r) => r.name.toLowerCase().includes(wanted) && (kind === 'all' || (kind === 'problem' ? r.problem || r.errors : r.started === (kind === 'started'))));
    rows.sort((a, b) => a.category.localeCompare(b.category) || a.name.localeCompare(b.name));
    keep(this.list, [rows.map((r) => ({ ...r, calls: 0, cpu: Math.round((r.cpu || 0) * 10), memory: Math.round((r.memory || 0) / 100000) }))], () => {
      if (!rows.length) return empty('No resource matches.');
      const lines = [];
      let group = null;
      for (const r of rows) {
        if (r.category !== group) { group = r.category; lines.push(el('tr.group', {}, el('td', { colSpan: 7 }, group || (r.missing ? 'Not found' : 'resources/')))); }
        lines.push(el('tr', {},
          cell(r.missing ? el('b', {}, r.name) : button(r.name, () => showResource(r.name), 'name'), r.problem && el('.bad.small', {}, r.problem)),
          cell(r.missing ? tag('missing', 'bad') : r.started ? tag('started', r.problem ? 'warn' : 'good') : tag(r.problem ? 'failed' : 'stopped', r.problem ? 'bad' : '')),
          number(r.started ? `${r.cpu.toFixed(1)} %` : '', r.cpu >= 10 ? 'warn' : ''), number(r.memory ? megabytes(r.memory) : ''),
          el('td.number', { title: r.longest_cause || '' }, r.longest_ms ? `${round(r.longest_ms)} ms` : ''), number(r.errors || '', 'bad'), cell(!r.missing && resourceButtons(r))));
      }
      return table(['Resource', 'State', numberHead('Processor'), numberHead('Memory'), numberHead('Longest call'), numberHead('Errors'), ''], lines);
    });
  },
};
function resourceButtons(r, after) {
  if (!can('resources')) return null;
  const run = (action) => async () => { await act('/api/resource', { action, name: r.name }); after?.(); };
  return el('.actions', {}, r.started ? [button('Restart', run('restart'), 'small'), button('Stop', run('stop'), 'small')] : button('Start', run('start'), 'small'));
}
async function showResource(name) {
  let d;
  try { d = await load('/api/resource', { name }); } catch (error) { return toast(error.message, true); }
  const states = { started: 'good', fine: 'good', stopped: 'warn', missing: 'bad', incompatible: 'bad' };
  const scripts = ['shared', 'server', 'client'].map((k, i) => d.scripts[i] && `${d.scripts[i]} ${k}`).filter(Boolean).join(', ');
  const facts = [['Description', d.description], ['Version', d.version], ['Made by', d.author], ['Scripts', scripts && `${scripts} (entries in the manifest)`],
    ['Needs', d.dependencies.length && el('.actions', {}, d.dependencies.map((x) => tag(`${x.name}: ${x.state}`, states[x.state])))],
    ['Needed by', d.dependents.join(', ')], ['Files', d.native_assets && 'Has game files that players get when they join: a change needs a server restart.']].filter((f) => f[1]);
  const node = dialog(d.name, el('div', {}, d.problems.map((p) => el('.note.bad', {}, el('span', {}, p))), facts.length > 0 && el('dl', {}, facts.map(([n, v]) => [el('dt', {}, n), el('dd', {}, v)])),
    d.usage.length > 0 && [el('h3', {}, 'What it spends time on'), el('.log', {}, d.usage.map((l) => el('div', {}, l)))],
    d.lines && [el('h3', {}, 'Its console lines'), d.lines.length ? el('.log', {}, d.lines.slice(-200).reverse().map(logLine)) : el('p.dim', {}, 'None.')],
    el('.end', {}, resourceButtons(d, () => { node.close(); showResource(name); }))), true);
}

pages.settings = {
  name: 'Settings', group: 'Configuration', needs: 'settings',
  async open(view) {
    const { settings } = await call('/api/settings');
    if (page !== this) return;
    const changed = {};
    const save = button('Save', async () => {
      const answer = await act('/api/settings', { values: changed }, 'Saved.');
      if (!answer) return;
      if (answer.restart.length) toast(`After the next restart: ${answer.restart.join(', ')}.`);
      go('settings');
    }, 'main');
    save.disabled = true;
    const field = (s) => {
      const change = (value) => {
        if (value === s.value) delete changed[s.name]; else changed[s.name] = value;
        save.disabled = !Object.keys(changed).length;
        save.textContent = save.disabled ? 'Save' : `Save ${Object.keys(changed).length}`;
      };
      const help = [s.help, s.restart && ' Applies after a restart.'].filter(Boolean).join('');
      if (s.kind === 'switch') return el('label.check', {}, el('input', { type: 'checkbox', checked: s.value === 'true', onchange: (e) => change(String(e.target.checked)) }), el('span', {}, s.label, el('.dim.small', {}, help)));
      const input = s.kind.choice ? el('select', { onchange: (e) => change(e.target.value) }, s.kind.choice.map((o) => el('option', { value: o, selected: o === s.value }, o)))
        : s.kind.number ? el('input', { type: 'number', value: s.value, min: s.kind.number[0], max: s.kind.number[1], oninput: (e) => change(e.target.value) })
          : el('input', { value: s.value, maxLength: s.kind.text, oninput: (e) => change(e.target.value) });
      return el('label', {}, s.label, input, help && el('.small', {}, help));
    };
    const groups = [...new Set(settings.map((s) => s.group))];
    view.append(el('.head', {}, el('h1', {}, 'Settings'), save), el('p.dim', {}, 'Saved in the server\'s cfg files, on the line where each setting already is. The version before is kept in panel/backups.'),
      el('.grid', {}, groups.map((g) => el('.card', {}, title(g), settings.filter((s) => s.group === g).map(field)))));
  },
};

pages.startup = {
  name: 'Startup order', group: 'Configuration', needs: 'files',
  async open(view) {
    const [{ items }, { resources }] = await Promise.all([call('/api/startup'), call('/api/resources')]);
    if (page !== this) return;
    const before = JSON.stringify(items.map((i) => i.name));
    const list = el('.card');
    const save = button('Save', async () => { if (await act('/api/startup', { items: items.map((i) => i.name) }, 'Saved. It counts from the next restart.')) go('startup'); }, 'main');
    const move = (at, by) => { items.splice(at + by, 0, items.splice(at, 1)[0]); draw(); list.querySelectorAll('tbody tr')[at + by].querySelector(by < 0 ? 'button' : 'button:nth-child(2)').focus(); };
    const draw = () => {
      save.disabled = JSON.stringify(items.map((i) => i.name)) === before;
      const free = resources.filter((r) => !r.missing && !items.some((i) => i.name.split(' ').includes(r.name) || (i.name.startsWith('[') && r.category.split('/').includes(i.name)))).map((r) => r.name);
      const add = el('select.filter', { 'aria-label': 'Add a resource', onchange: () => { items.push({ name: add.value, found: true, file: 'new' }); draw(); } }, el('option', { value: '' }, 'Add a resource...'), free.map((n) => el('option', { value: n }, n)));
      list.replaceChildren(title(`${items.length} lines`, add), table([numberHead('#'), 'Starts', 'In', ''], items.map((item, at) => el('tr', {},
        number(at + 1), cell(item.name, !item.found && [' ', tag('not found', 'bad')], item.name.startsWith('[') && el('.dim.small', {}, 'every resource in that folder')), cell(el('span.dim', {}, item.file.split('/').pop())),
        cell(el('.actions', {}, el('button', { type: 'button', className: 'small', disabled: at === 0, 'aria-label': `Move ${item.name} up`, onclick: () => move(at, -1) }, '↑'), el('button', { type: 'button', className: 'small', disabled: at === items.length - 1, 'aria-label': `Move ${item.name} down`, onclick: () => move(at, 1) }, '↓'),
          button('Remove', () => { items.splice(at, 1); draw(); }, 'small')))))));
    };
    draw();
    view.append(el('.head', {}, el('h1', {}, 'Startup order'), save), el('p.dim', {}, 'What the server starts, from the top. A resource that others need starts before them whatever the order.'), list);
  },
};

pages.staff = {
  name: 'In-game staff', group: 'Configuration', needs: 'files',
  async open(view) {
    const { members, rules } = await call('/api/staff');
    if (page !== this) return;
    const groups = [...new Set(['group.admin', ...rules.map((r) => r.who), ...members.map((m) => m.group)])].filter((g) => g.startsWith('group.'));
    const done = (answer) => { if (answer) go('staff'); return answer; };
    const online = status.players.filter((p) => p.license);
    const add = () => ask('Add staff', 'They get what the group may do in the game: chat commands and the staff menu (Home). This is separate from accounts in this panel.', [
      ...(online.length ? [{ name: 'online', label: 'Somebody who is playing now', options: [{ value: '', label: '' }, ...online.map((p) => ({ value: p.license, label: p.name }))] }] : []),
      { name: 'who', label: online.length ? 'or a license' : 'License' }, { name: 'name', label: 'Name, for you to remember', most: 24 }, { name: 'group', label: 'Group', options: groups, value: 'group.admin' }], 'Add',
    async (v) => done(await act('/api/staff', { action: 'add', group: v.group, who: v.online || v.who, name: v.name || online.find((p) => p.license === v.online)?.name || '' }, 'Added.')));
    view.append(el('.head', {}, el('h1', {}, 'In-game staff'), button('Add staff', add, 'main')),
      el('.card', {}, title('Members'), members.length ? table(['Who', 'Group', ''], members.map((m) => el('tr', {}, cell(m.online && el('b', {}, `${m.online} `), el('span.mono', { title: m.who }, m.who.length > 50 ? `${m.who.slice(0, 40)}…` : m.who)), cell(m.group),
        cell(el('.actions', {}, button('Remove', () => confirmThat('Remove from the group?', `${m.who} no longer belongs to ${m.group}.`, 'Remove', async () => done(await act('/api/staff', { action: 'remove', who: m.who, group: m.group }, 'Removed.'))), 'small')))))) : empty('Nobody has a role in the game yet.')),
      el('.card', {}, title('What groups may do'), el('p.dim', {}, 'The rules are add_ace lines in the cfg files. "command" means every command.'), table(['Who', 'What', ''], rules.map((r) => el('tr', {}, cell(r.who), cell(el('span.mono', {}, r.what)), cell(r.allow ? tag('allowed', 'good') : tag('denied', 'bad')))))));
  },
};

pages.files = {
  name: 'server.cfg', group: 'Configuration', needs: 'files',
  async open(view, chosen) {
    const { files } = await call('/api/files');
    const name = files.includes(chosen) ? chosen : files[0];
    if (!name) { view.append(empty('This server was started without a cfg file.')); return; }
    const file = await load('/api/file', { name });
    if (page !== this) return;
    const area = el('textarea.file', { value: file.text, spellcheck: false, wrap: 'off', 'aria-label': name });
    const found = el('div');
    let timer = 0;
    const same = () => area.value === file.text;
    const save = button('Save', async () => { if (await act('/api/file', { name, text: area.value, version: file.version }, 'Saved. It counts from the next restart.')) { file.text = area.value; go('files', name); } }, 'main');
    const jump = (line) => {
      const at = area.value.split('\n').slice(0, line - 1).join('\n').length + (line > 1 ? 1 : 0);
      area.focus(); area.setSelectionRange(at, at + (area.value.split('\n')[line - 1] || '').length);
      area.scrollTop = (line - 5) * 19.5;
    };
    const check = async () => {
      const { problems } = await call('/api/check', { text: area.value }).catch(() => ({ problems: [] }));
      save.disabled = same() || problems.some((p) => p.error);
      found.replaceChildren(...(problems.length ? problems.map((p) => el('div', { className: `note ${p.error ? 'bad' : 'warn'}` }, el('span', {}, `Line ${p.line}: ${p.text}`), button('Go there', () => jump(p.line), 'small'))) : [el('.note.good', {}, el('span', {}, 'No mistakes found.'))]));
    };
    area.oninput = () => { save.disabled = true; clearTimeout(timer); timer = setTimeout(check, 400); };
    this.unsaved = () => !same();
    view.append(el('.head', {}, el('h1', {}, name.split('/').pop()), files.length > 1 && el('select.filter', { 'aria-label': 'File', onchange: (e) => go('files', e.target.value) }, files.map((f) => el('option', { value: f, selected: f === name }, f))), save),
      el('p.dim', {}, 'The whole file, passwords included. It is checked while you write, and the version before is kept in panel/backups.'), found, area);
    save.disabled = true;
    check();
  },
};

pages.accounts = {
  name: 'Accounts', group: 'Security', needs: 'owner',
  async open(view) {
    const data = await call('/api/accounts');
    if (page !== this) return;
    const done = (answer) => { if (answer) go('accounts'); return answer; };
    const send = (path, body, text) => act(path, body, text).then(done);
    const roles = ['owner', ...Object.keys(data.roles)];
    const secret = { name: 'password', label: `A first password, at least ${data.min_password} characters`, type: 'password', required: true };
    const add = () => ask('New account', 'They have to choose their own password when they sign in the first time.', [{ name: 'name', label: 'Name (a-z, 0-9, _ - .)', required: true, most: 24 }, { ...secret }, { name: 'role', label: 'Role', options: roles, value: 'moderator' }], 'Create', (v) => send('/api/accounts/create', v, 'Created.'));
    const accountRow = (a) => el('tr', {}, cell(el('b', {}, a.name), a.name === me.name && ' (you)', a.must_change && [' ', tag('first sign-in pending')]),
      cell(a.name === me.name ? a.role : el('select.filter', { 'aria-label': `Role of ${a.name}`, onchange: (e) => send('/api/accounts/role', { name: a.name, role: e.target.value }, 'Saved.') }, roles.map((r) => el('option', { value: r, selected: r === a.role }, r)))), cell(when(a.last_login)),
      cell(a.name !== me.name && el('.actions', {}, button('New password', () => ask(`New password for ${a.name}`, 'They are signed out, and choose their own when they come back.', [{ ...secret }], 'Save', (v) => send('/api/accounts/password', { name: a.name, ...v }, 'Saved.')), 'small'),
        button('Delete', () => confirmThat(`Delete ${a.name}?`, 'They are signed out at once.', 'Delete', () => send('/api/accounts/delete', { name: a.name }, 'Deleted.')), 'small danger'))));
    const roleCard = (name, granted) => {
      const fixed = name === 'owner';
      const boxes = me.permissions.map((p) => [p.id, el('input', { type: 'checkbox', checked: fixed || granted.includes(p.id), disabled: fixed })]);
      return el('.card', {}, title(name, !fixed && button('Delete', () => confirmThat(`Delete the role ${name}?`, '', 'Delete', () => send('/api/roles/delete', { name }, 'Deleted.')), 'small danger'),
        !fixed && button('Save', () => send('/api/roles/save', { name, can: boxes.filter(([, b]) => b.checked).map(([id]) => id) }, 'Saved. It counts at once.'), 'small')),
      fixed ? el('p.dim', {}, 'Everything, and the only role that manages accounts, roles and sessions.') : me.permissions.map((p, i) => el('label.check', {}, boxes[i][1], el('span', {}, p.name, p.full && [' ', tag('full control', 'warn')]))));
    };
    view.append(el('.head', {}, el('h1', {}, 'Accounts'), button('New role', () => ask('New role', 'It may do nothing until you tick what it may.', [{ name: 'name', label: 'Name (a-z, 0-9, _ - .)', required: true, most: 24 }], 'Create', (v) => send('/api/roles/save', { name: v.name, can: [] }, 'Created.'))), button('New account', add, 'main')),
      data.server_password && el('.note', {}, el('span', {}, 'The server password in server.cfg (adminpanel_password) signs in as an owner. When you have an owner account of your own you can take it out: the panel stays on.')),
      el('.card', {}, title('Who may sign in'), data.accounts.length ? table(['Name', 'Role', 'Last sign-in', ''], data.accounts.map(accountRow)) : empty('No accounts yet.')),
      el('.head', {}, el('h2', {}, 'Roles')), el('.grid', {}, roleCard('owner', []), Object.entries(data.roles).map(([name, granted]) => roleCard(name, granted))),
      el('.card', {}, title('Signed in now'), table(['Name', 'From', 'Since', 'Last used', ''], data.sessions.map((s) => el('tr', {}, cell(s.name, s.mine && ' (this one)'), cell(s.from, el('.dim.small', {}, s.browser)), cell(when(s.at)), cell(`${span(s.idle)} ago`),
        cell(!s.mine && el('.actions', {}, button('Sign out', () => send('/api/sessions/end', { id: s.id }, 'Signed out.'), 'small'))))))));
  },
};

pages.audit = {
  name: 'Audit log', group: 'Security', needs: 'log',
  open(view) {
    this.search = el('input.filter', { type: 'search', placeholder: 'Name or action', 'aria-label': 'Search the log', oninput: () => this.draw() });
    this.list = el('.card'); this.entries = null;
    view.append(el('.head', {}, el('h1', {}, 'Audit log'), this.search), el('p.dim', {}, 'Everything that was done in this panel. The whole log is in panel/audit.jsonl.'), this.list);
    this.live();
  },
  async live() {
    this.entries = (await call('/api/audit').catch(() => null))?.entries || this.entries;
    if (page === this) this.draw();
  },
  draw() {
    const wanted = this.search.value.toLowerCase();
    const rows = (this.entries || []).filter((e) => `${e.who} ${e.what} ${e.from}`.toLowerCase().includes(wanted)).slice(0, 300);
    keep(this.list, rows, () => (rows.length ? table(['When', 'Who', 'What', 'From'], rows.map((e) => el('tr', {}, cell(when(e.at)), cell(e.who), el('td', { className: e.ok ? '' : 'bad' }, e.what), cell(el('span.dim', {}, e.from))))) : empty('Nothing here.')));
  },
};

// ---- The frame --------------------------------------------------------------

const allowed = (p) => !p.needs || (p.needs === 'owner' ? me.role === 'owner' : can(p.needs));
function drawSide() {
  const groups = ['Server', 'Players', 'Configuration', 'Security'];
  const now = Object.keys(pages).find((id) => pages[id] === page);
  $('side').replaceChildren(...groups.flatMap((group) => {
    const links = Object.entries(pages).filter(([, p]) => p.group === group && allowed(p)).map(([id, p]) => {
      const count = id === 'reports' ? reports : id === 'resources' ? status?.resources.failed : 0;
      const link = el('a', { href: `#${id}` }, p.name, count ? el('span.count', {}, count) : null);
      if (id === now) link.setAttribute('aria-current', 'page');
      return link;
    });
    return links.length ? [el('h3', {}, group), ...links] : [];
  }));
}
function go(id, argument) {
  const hash = `#${id}${argument ? `/${encodeURIComponent(argument)}` : ''}`;
  if (location.hash === hash) open(); else location.hash = hash;
}
async function open() {
  if (!me || !status) return;
  const [id, argument] = location.hash.slice(1).split('/');
  const next = pages[id] && allowed(pages[id]) ? pages[id] : pages.dashboard;
  if (page?.unsaved?.() && !window.confirm('Leave without saving the file?')) { history.back(); return; }
  if (page) page.unsaved = null;
  const moved = page !== next;
  page = next;
  const view = el('main', { id: 'view', tabIndex: -1 });
  $('view').replaceWith(view);
  document.title = `${page.name} · ${status.hostname}`;
  $('side').classList.remove('open');
  $('menu').setAttribute('aria-expanded', 'false');
  drawSide();
  if (moved) window.scrollTo(0, 0);
  try { await page.open(view, argument && decodeURIComponent(argument)); } catch (error) { view.append(el('.note.bad', {}, el('span', {}, error.message))); }
}
window.onhashchange = open;
window.onbeforeunload = (event) => { if (page?.unsaved?.()) event.preventDefault(); };
$('menu').onclick = () => $('menu').setAttribute('aria-expanded', $('side').classList.toggle('open'));

function showLogin() {
  me = null; status = null; page = null; log.lines = []; log.next = 0; moderation = null;
  document.querySelectorAll('dialog').forEach((d) => d.close());
  $('app').hidden = true; $('login').hidden = false;
  const code = /^#setup=(\w+)$/.exec(location.hash)?.[1];
  $('setupForm').hidden = !code; $('loginForm').hidden = !!code;
}
$('loginForm').onsubmit = async (event) => {
  event.preventDefault();
  $('loginError').textContent = '';
  try {
    await call('/login', { name: $('loginName').value, password: $('loginPassword').value });
    $('loginPassword').value = '';
    await begin();
  } catch (error) { $('loginError').textContent = error.message; }
};
$('setupForm').onsubmit = async (event) => {
  event.preventDefault();
  const password = $('setupPassword').value;
  if (password !== $('setupAgain').value) { $('setupError').textContent = 'The passwords are not the same.'; return; }
  try {
    await call('/setup', { code: location.hash.slice('#setup='.length), name: $('setupName').value, password });
    $('setupPassword').value = $('setupAgain').value = '';
    history.replaceState(null, '', '/');
    await begin();
  } catch (error) { $('setupError').textContent = error.message; }
};
function newPassword(first) {
  ask('Change password', first ? 'Somebody else chose your password. Choose your own before you go on.' : 'You are signed out everywhere else.', [
    { name: 'old', label: 'The password you have now', type: 'password', required: true }, { name: 'new', label: 'New password, at least 10 characters', type: 'password', required: true }, { name: 'again', label: 'New password again', type: 'password', required: true }], 'Change', async (v) => {
    if (v.new !== v.again) { toast('The new passwords are not the same.', true); return false; }
    try { await call('/api/password', { old: v.old, new: v.new }); } catch (error) { toast(error.message, true); return false; }
    toast('Your password is changed.');
    begin();
    return true;
  });
}
$('account').onclick = () => {
  const node = dialog(me.server_password ? 'Server password' : me.name, el('div', {}, el('p', {}, `You are signed in as ${me.role}.`),
    el('.end', {}, !me.server_password && button('Change password', () => { node.close(); newPassword(false); }), button('Sign out', async () => { await call('/logout', {}).catch(() => {}); showLogin(); }))));
};

let moderation = null, busy = false;
async function refresh(now) {
  if (!me || me.must_change || (busy && !now)) return;
  busy = true;
  try {
    status = await call('/api/status');
    if (can('players')) { moderation = await call('/api/moderation'); reports = (moderation.reports || []).filter((r) => r.open).length; }
    if (can('log')) await readLog();
    $('link').textContent = 'Online'; $('link').className = 'tag good';
    $('hostname').textContent = status.hostname;
    $('summary').textContent = `${status.players.length}/${status.max_players} players, up ${span(status.uptime)}${status.restart ? `, restarts in ${span(status.restart.seconds)}` : ''}`;
    drawSide();
    if (page) page.live?.(); else await open();
  } catch (error) {
    if (me) { $('link').textContent = 'No answer'; $('link').className = 'tag bad'; }
  } finally { busy = false; }
}
async function begin() {
  me = await call('/api/me');
  $('login').hidden = true; $('app').hidden = false;
  $('account').textContent = me.server_password ? 'Server password' : `${me.name} (${me.role})`;
  if (me.must_change) return newPassword(true);
  await refresh(true);
}
begin().catch(() => showLogin());
setInterval(() => { if (!document.hidden) refresh(); }, 3000);
document.onvisibilitychange = () => { if (!document.hidden) refresh(); };
