// SARE's web view: the pages (`ui_page`) of a server's resources, drawn over
// the game. One hidden, see-through window holds a frame for every page and is
// sent to the game as pictures. The game starts it (see web_ui.rs) and is the
// only one it talks to. Pages get the files their resource lists and answers
// from its scripts, and can fetch fonts and libraries from the sites in SITES.
// They have no other way out, and none to the player's files.
const { app, BrowserWindow, session, net: web, ipcMain, protocol } = require('electron')
const fs = require('fs')
const net = require('net')
const path = require('path')

const { SARE_SCREEN_PORT: port, SARE_SCREEN_TOKEN: token } = process.env
const FIRST = JSON.parse(process.env.SARE_WEB_VIEW)
const ROOT = 'https://sare.invalid/'
const SITES = new Set([
  'fonts.googleapis.com', 'fonts.gstatic.com', 'ajax.googleapis.com', 'cdnjs.cloudflare.com', 'cdn.jsdelivr.net',
  'unpkg.com', 'code.jquery.com', 'use.fontawesome.com', 'maxcdn.bootstrapcdn.com', 'stackpath.bootstrapcdn.com'
])
const TYPES = {
  html: 'text/html; charset=utf-8', htm: 'text/html; charset=utf-8', js: 'text/javascript; charset=utf-8',
  mjs: 'text/javascript; charset=utf-8', css: 'text/css; charset=utf-8', json: 'application/json; charset=utf-8',
  svg: 'image/svg+xml', png: 'image/png', jpg: 'image/jpeg', jpeg: 'image/jpeg', gif: 'image/gif', webp: 'image/webp',
  avif: 'image/avif', ico: 'image/x-icon', woff: 'font/woff', woff2: 'font/woff2', ttf: 'font/ttf', otf: 'font/otf',
  mp3: 'audio/mpeg', ogg: 'audio/ogg', wav: 'audio/wav', mp4: 'video/mp4', webm: 'video/webm', wasm: 'application/wasm',
  txt: 'text/plain; charset=utf-8'
}
const CORS = { 'access-control-allow-origin': '*', 'access-control-allow-headers': '*', 'access-control-allow-methods': '*' }
const MAX_BODY = 1 << 20
const MAX_CALLS = 1000

// Resource, in lower case as in an address -> { name, files }.
const pages = new Map()
// Requests from the pages that wait for a script's answer.
const calls = new Map()
let last = 0

// A part is a line of JSON, [[path, size], ...], and then the files.
function readParts(parts) {
  const files = new Map()
  for (const file of parts) {
    const bytes = fs.readFileSync(file)
    const end = bytes.indexOf(10)
    let at = end + 1
    for (const [name, size] of JSON.parse(bytes.toString('utf8', 0, end))) {
      files.set(name, bytes.subarray(at, at + size))
      at += size
    }
  }
  return files
}
function sendFile(resource, name, request) {
  const bytes = pages.get(resource)?.files.get(name)
  if (!bytes) return new Response('', { status: 404, headers: CORS })
  const type = TYPES[path.extname(name).slice(1).toLowerCase()] || 'application/octet-stream'
  // Old scripts call back over http, which means the same here.
  const headers = { ...CORS, 'content-type': type, 'accept-ranges': 'bytes', 'content-security-policy': 'upgrade-insecure-requests' }
  // Sound and video ask for a part of the file.
  const range = /^bytes=(\d+)-(\d*)$/.exec(request.headers.get('range') || '')
  if (range && Number(range[1]) < bytes.length) {
    const from = Number(range[1])
    const to = Math.min(range[2] ? Number(range[2]) : Infinity, bytes.length - 1)
    headers['content-range'] = `bytes ${from}-${to}/${bytes.length}`
    return new Response(bytes.subarray(from, to + 1), { status: 206, headers })
  }
  return new Response(bytes, { headers })
}
async function callScript(resource, name, request, tell) {
  const answer = json => new Response(json, { headers: { ...CORS, 'content-type': 'application/json; charset=utf-8' } })
  if (request.method === 'OPTIONS') return answer('')
  const body = await request.text()
  if (body.length > MAX_BODY || calls.size >= MAX_CALLS) return new Response('', { status: 413, headers: CORS })
  const id = ++last
  return new Promise(resolve => {
    calls.set(id, { resource, resolve: json => resolve(answer(json)) })
    tell({ call: { id, resource, name, body } })
  })
}

protocol.registerSchemesAsPrivileged([
  { scheme: 'nui', privileges: { standard: true, secure: true, supportFetchAPI: true, corsEnabled: true, stream: true } }
])
app.commandLine.appendSwitch('autoplay-policy', 'no-user-gesture-required')
app.commandLine.appendSwitch('disable-component-update')
app.commandLine.appendSwitch('dns-prefetch-disable')
// Or it fetches dictionaries from Google.
app.on('session-created', every => {
  every.setSpellCheckerEnabled(false)
  if (process.platform !== 'darwin') every.setSpellCheckerLanguages([])
})
// One process for all the pages: they come from the same server, it takes far
// less memory, and Electron gives the mouse and keys only to the first one.
app.commandLine.appendSwitch('disable-site-isolation-trials')
app.commandLine.appendSwitch('disable-features', 'IsolateOrigins,site-per-process')
app.on('window-all-closed', () => app.quit())
if (app.dock) app.dock.hide()

app.whenReady().then(() => {
  const game = net.connect(Number(port), '127.0.0.1', () => game.write(token))
  game.setNoDelay(true)
  game.on('error', () => app.quit())
  game.on('close', () => app.quit())
  // To the game: 1 and a picture, or 2 and a line of JSON.
  const tell = message => {
    const text = Buffer.from(JSON.stringify(message))
    const head = Buffer.alloc(5)
    head.writeUInt8(2, 0)
    head.writeUInt32LE(text.length, 1)
    game.write(Buffer.concat([head, text]))
  }

  // In memory only: nothing a server's page stores is kept.
  const own = session.fromPartition('web')
  own.setPermissionRequestHandler((_page, _permission, answer) => answer(false))
  own.setPermissionCheckHandler(() => false)
  own.on('will-download', event => event.preventDefault())
  const blocked = new Set()
  const block = host => {
    if (blocked.has(host) || blocked.size > 50) return
    blocked.add(host)
    tell({ log: `A web page asked for ${host}, which pages cannot reach. Put the file in the resource.` })
  }
  // Sockets do not pass the handlers below.
  own.webRequest.onBeforeRequest({ urls: ['ws://*/*', 'wss://*/*'] }, (details, answer) => {
    block(new URL(details.url).hostname)
    answer({ cancel: true })
  })
  const handle = async request => {
    const url = new URL(request.url)
    const host = url.hostname.toLowerCase()
    let name
    try {
      name = decodeURIComponent(url.pathname).replace(/^\/+/, '')
    } catch {
      return new Response('', { status: 400, headers: CORS })
    }
    if (url.protocol === 'nui:') return sendFile(host, name, request)
    if (url.href === ROOT) return new Response(LAYERS, { headers: { 'content-type': TYPES.html } })
    if (host.startsWith('cfx-nui-')) return sendFile(host.slice(8), name, request)
    if (!host.includes('.') && host !== 'localhost') return callScript(host, name, request, tell)
    if (url.protocol === 'https:' && SITES.has(host) && request.method === 'GET') {
      return web.fetch(url.href, { bypassCustomProtocolHandlers: true, credentials: 'omit' })
    }
    block(host)
    return new Response('', { status: 403, headers: CORS })
  }
  for (const scheme of ['https', 'http', 'nui']) own.protocol.handle(scheme, handle)
  ipcMain.on('resource', event => {
    let host = ''
    try {
      host = new URL(event.senderFrame.url).hostname.replace(/^cfx-nui-/, '')
    } catch {}
    event.returnValue = pages.get(host)?.name ?? null
  })

  const window = new BrowserWindow({
    width: FIRST.width,
    height: FIRST.height,
    show: false,
    frame: false,
    transparent: true,
    webPreferences: {
      session: own, preload: path.join(__dirname, 'preload.js'), offscreen: { deviceScaleFactor: FIRST.scale },
      sandbox: true, contextIsolation: true, nodeIntegration: false, nodeIntegrationInSubFrames: true,
      backgroundThrottling: false, spellcheck: false
    }
  })
  // Windows makes no new window larger than the screen without the taskbar. The
  // picture was then stretched over the game, and clicks landed beside it.
  window.setSize(FIRST.width, FIRST.height)
  const page = window.webContents
  page.setFrameRate(FIRST.fps)
  page.setWebRTCIPHandlingPolicy('disable_non_proxied_udp')
  page.setWindowOpenHandler(() => ({ action: 'deny' }))
  page.on('will-navigate', event => event.preventDefault())
  page.on('console-message', event => {
    if (event.level === 'error') tell({ log: `${event.sourceId || 'page'}:${event.lineNumber}: ${event.message}`.slice(0, 500) })
  })
  page.on('render-process-gone', (_event, why) => tell({ log: `The web pages stopped: ${why.reason}` }))

  // Only what changed since the last picture, when the game has shown that one:
  // a slow game would otherwise fall further and further behind.
  let newest = null
  let changed = null
  let sent = false
  const show = () => {
    if (!newest || sent) return
    const { width, height } = newest.getSize()
    const x = Math.max(0, Math.min(changed.left, width))
    const y = Math.max(0, Math.min(changed.top, height))
    const area = { x, y, width: Math.min(changed.right, width) - x, height: Math.min(changed.bottom, height) - y }
    const picture = newest
    newest = changed = null
    if (area.width <= 0 || area.height <= 0) return
    sent = true
    const head = Buffer.alloc(25)
    head.writeUInt8(1, 0)
    ;[width, height, area.x, area.y, area.width, area.height].forEach((n, i) => head.writeUInt32LE(n, 1 + i * 4))
    game.write(head)
    game.write(area.width === width && area.height === height ? picture.toBitmap() : picture.crop(area).toBitmap())
  }
  let size = ''
  page.on('paint', (_event, dirty, image) => {
    const now = image.getSize()
    const all = size !== `${now.width} ${now.height}`
    size = `${now.width} ${now.height}`
    const next = all ? { x: 0, y: 0, ...now } : dirty
    const old = all ? null : changed
    newest = image
    changed = {
      left: Math.min(next.x, old?.left ?? Infinity), top: Math.min(next.y, old?.top ?? Infinity),
      right: Math.max(next.x + next.width, old?.right ?? 0), bottom: Math.max(next.y + next.height, old?.bottom ?? 0)
    }
    show()
  })

  // The window is never shown, so Chromium takes its pages for out of focus and
  // tells them nothing when a text field gets the keyboard.
  try {
    page.debugger.attach()
    page.debugger.sendCommand('Emulation.setFocusEmulationEnabled', { enabled: true }).catch(() => {})
  } catch {}

  const layers = page.loadURL(ROOT)
  // `name` is one of the functions in LAYERS.
  const run = (name, ...args) => layers.then(() => page.executeJavaScript(`${name}(...${JSON.stringify(args)})`)).catch(() => {})
  const close = resource => {
    const key = resource.toLowerCase()
    pages.delete(key)
    for (const [id, call] of calls) {
      if (call.resource !== key) continue
      calls.delete(id)
      call.resolve('null')
    }
    run('close_page', key)
  }
  let held = []
  let click = { at: 0, x: 0, y: 0, count: 0 }
  const orders = {
    open({ resource, page: file, parts }) {
      close(resource)
      const key = resource.toLowerCase()
      try {
        pages.set(key, { name: resource, files: readParts(parts) })
      } catch (error) {
        tell({ log: `The web page of ${resource} could not be read: ${error.message}` })
        return
      }
      run('open_page', key, `https://cfx-nui-${key}/${file.split('/').map(encodeURIComponent).join('/')}`)
    },
    close,
    message: ({ resource, data }) => run('message', resource.toLowerCase(), data),
    reply({ id, json }) {
      calls.get(id)?.resolve(json)
      calls.delete(id)
    },
    focus(resource) {
      held = []
      if (resource === null) page.sendInputEvent({ type: 'mouseMove', x: -1, y: -1 })
      else page.focus()
      run('focus_page', resource && resource.toLowerCase())
    },
    shown() {
      sent = false
      show()
    },
    size: ({ width, height }) => window.setSize(width, height),
    muted: muted => page.setAudioMuted(muted),
    mouse({ type, x, y, button, wheel }) {
      const at = { x: Math.round(x), y: Math.round(y) }
      const buttons = () => held.map(b => `${b}ButtonDown`)
      if (type === 'wheel') {
        page.sendInputEvent({ type: 'mouseWheel', ...at, deltaX: wheel[0], deltaY: wheel[1], canScroll: true })
      } else if (type === 'move') {
        page.sendInputEvent({ type: 'mouseMove', ...at, button: held[0], modifiers: buttons() })
      } else {
        const down = type === 'down'
        if (down) {
          const again = Date.now() - click.at < 500 && Math.hypot(at.x - click.x, at.y - click.y) < 5 && click.button === button
          click = { at: Date.now(), ...at, button, count: again ? click.count + 1 : 1 }
        }
        held = held.filter(b => b !== button)
        if (down) held.push(button)
        page.sendInputEvent({ type: down ? 'mouseDown' : 'mouseUp', ...at, button, clickCount: click.count, modifiers: buttons() })
      }
    },
    key({ down, code, text, modifiers }) {
      if (code) page.sendInputEvent({ type: down ? 'keyDown' : 'keyUp', keyCode: code, modifiers })
      if (down && text) for (const letter of text) page.sendInputEvent({ type: 'char', keyCode: letter, modifiers })
    }
  }
  let rest = ''
  game.setEncoding('utf8')
  game.on('data', text => {
    const lines = (rest + text).split('\n')
    rest = lines.pop()
    for (const line of lines) {
      for (const [name, order] of Object.entries(JSON.parse(line))) orders[name](order)
    }
  })
})

// The page that holds the others. Messages wait until their page has loaded.
const LAYERS = `<!doctype html><style>
  html, body { margin: 0; overflow: hidden; background: transparent }
  iframe { position: fixed; inset: 0; width: 100vw; height: 100vh; border: 0; pointer-events: none }
  iframe.focused { pointer-events: auto; z-index: 1 }
</style><script>
  const frames = new Map()
  function open_page(name, address) {
    const frame = document.createElement('iframe')
    const page = { frame, waiting: [] }
    frame.allow = 'autoplay'
    frame.onload = () => {
      for (const data of page.waiting || []) frame.contentWindow.postMessage(data, '*')
      page.waiting = null
    }
    frame.src = address
    frames.set(name, page)
    document.body.append(frame)
    focus_page(focused)
  }
  function close_page(name) {
    frames.get(name)?.frame.remove()
    frames.delete(name)
  }
  function message(name, data) {
    const page = frames.get(name)
    if (!page) return
    if (page.waiting) page.waiting.push(data)
    else page.frame.contentWindow.postMessage(data, '*')
  }
  let focused = null
  function focus_page(name) {
    focused = name
    for (const [other, { frame }] of frames) frame.className = other === name ? 'focused' : ''
    if (name) frames.get(name)?.frame.focus()
    else document.activeElement?.blur()
  }
</script><body></body>`
