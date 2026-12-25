// SARE's video player: one hidden page with YouTube's or Twitch's own player,
// sent to the game as pictures. The game starts it (see screens.rs) and is the
// only one it talks to. It can open nothing but those two players, and a video
// file from the world while one of its songs plays.
const { app, BrowserWindow, session } = require('electron')
const net = require('net')
const path = require('path')
const { pathToFileURL } = require('url')

const { SARE_SCREEN_PORT: port, SARE_SCREEN_TOKEN: token } = process.env
// Pictures of 1920 x 1080: the page is half that with two pixels to a point,
// because a window cannot be larger than the computer's own display.
const SIZE = { width: 960, height: 540 }
const SCALE = 2
const FPS = 30
// Who is showing the video, as YouTube asks apps to say.
const APP = 'https://com.github.lordm8yt.sare/'

function address({ service, id, start }, position) {
  if (service === 'youtube' && /^[\w-]{11}$/.test(id)) {
    return `https://www.youtube.com/embed/${id}?autoplay=1&playsinline=1&rel=0&start=${Number(start) || 0}`
  }
  const parent = 'parent=com.github.lordm8yt.sare&autoplay=true&muted=false'
  if (service === 'twitch' && /^\w{3,25}$/.test(id)) return `https://player.twitch.tv/?channel=${id}&${parent}`
  if (service === 'twitch_video' && /^\d{1,12}$/.test(id)) return `https://player.twitch.tv/?video=v${id}&time=${Math.floor(position)}s&${parent}`
  return null
}
function allowed(url) {
  try {
    const { protocol, hostname, pathname } = new URL(url)
    return protocol === 'https:' &&
      ((hostname === 'www.youtube.com' && pathname.startsWith('/embed/')) || hostname === 'player.twitch.tv')
  } catch {
    return false
  }
}

app.commandLine.appendSwitch('autoplay-policy', 'no-user-gesture-required')
// Only YouTube and Twitch are contacted, not Google's update service.
app.commandLine.appendSwitch('disable-component-update')
app.on('window-all-closed', () => app.quit())
if (app.dock) app.dock.hide()

app.whenReady().then(() => {
  // In memory only: no cookies or sign-ins are kept.
  const own = session.fromPartition('screen')
  own.setPermissionRequestHandler((_page, _permission, answer) => answer(false))
  own.setPermissionCheckHandler(() => false)
  own.on('will-download', event => event.preventDefault())
  const window = new BrowserWindow({
    ...SIZE,
    show: false,
    frame: false,
    webPreferences: {
      session: own, preload: path.join(__dirname, 'preload.js'), offscreen: { deviceScaleFactor: SCALE }, sandbox: true, contextIsolation: true,
      nodeIntegration: false, backgroundThrottling: false
    }
  })
  const page = window.webContents
  page.setFrameRate(FPS)
  page.setWindowOpenHandler(() => ({ action: 'deny' }))
  for (const name of ['will-navigate', 'will-redirect']) {
    page.on(name, event => {
      if (event.isMainFrame !== false && !allowed(event.url)) event.preventDefault()
    })
  }

  const game = net.connect(Number(port), '127.0.0.1', () => game.write(token))
  game.setNoDelay(true)
  game.on('error', () => app.quit())
  game.on('close', () => app.quit())
  // At most FPS pictures a second (Electron does not always keep to the rate
  // it was given), fewer when the game is slow, and always the newest one.
  let newest = null
  page.on('paint', (_event, _dirty, image) => { newest = image })
  setInterval(() => {
    if (!newest || game.writableLength > 0) return
    const { width, height } = newest.getSize()
    const head = Buffer.alloc(8)
    head.writeUInt32LE(width, 0)
    head.writeUInt32LE(height, 4)
    game.write(head)
    game.write(newest.toBitmap())
    newest = null
  }, 1000 / FPS)

  // The game's log says how sharp the video itself is: the services choose
  // that, and it is often less than the picture has room for.
  let sharpness = ''
  setInterval(() => {
    page.executeJavaScript(
      `(() => { const v = document.querySelector('video'); return v && v.videoWidth ? v.videoWidth + ' x ' + v.videoHeight : '' })()`
    ).then(now => {
      if (!now || now === sharpness) return
      sharpness = now
      const text = Buffer.from(`${playing.service} sends ${now}`)
      const head = Buffer.alloc(8)
      head.writeUInt32LE(text.length, 4)
      game.write(Buffer.concat([head, text]))
    }).catch(() => {})
  }, 2000)

  let volume = 0
  let paused = false
  // Watching together: when the video would have been at 0:00. Null alone.
  let began = null
  let playing = null
  const open = () => {
    const position = began === null ? Number(playing.start) || 0 : (Date.now() - began) / 1000
    if (playing.service === 'visuals') {
      page.loadFile(path.join(__dirname, 'visuals.html'), { query: { file: pathToFileURL(playing.file).href } }).catch(() => {})
      return
    }
    const url = address(playing, position)
    if (url) page.loadURL(url, { httpReferrer: APP }).catch(() => {})
  }
  // Goes to where the others are when this video is more than two seconds off:
  // after an advert, a pause or a late start. Live streams are left alone, and
  // so are adverts and the end of the video.
  const together = () => {
    if (began === null || paused) return
    if (playing.service === 'visuals') {
      page.executeJavaScript(
        `(() => { const v = document.querySelector('video'); if (!v || !v.duration) return
          const at = ${(Date.now() - began) / 1000} % v.duration; const off = Math.abs(v.currentTime - at)
          if (Math.min(off, v.duration - off) > 0.3) v.currentTime = at })()`).catch(() => {})
      return
    }
    if (playing.service !== 'youtube') return
    page.executeJavaScript(
      `(() => { const p = document.getElementById('movie_player'); const at = ${(Date.now() - began) / 1000};
        if (!p || !p.seekTo || p.classList.contains('ad-showing') || p.getPlayerState() !== 1) return
        if (p.getVideoData().isLive || at > p.getDuration() - 2) return
        if (Math.abs(p.getCurrentTime() - at) > 2) p.seekTo(at, true) })()`).catch(() => {})
  }
  // Not more often, so a slow connection can load what it was sent to.
  setInterval(together, 5000)
  const apply = () => {
    page.setAudioMuted(volume <= 0)
    page.executeJavaScript(
      `document.querySelectorAll('video').forEach(v => { v.volume = ${volume}; ` +
      `if (${paused}) { if (!v.paused) { v.pause(); v.dataset.sare = '1' } } ` +
      `else if (v.dataset.sare) { delete v.dataset.sare; v.play() } })`).catch(() => {})
  }
  // The page makes its video when it is ready, and again after an advert.
  setInterval(apply, 1000)
  let rest = ''
  game.setEncoding('utf8')
  game.on('data', text => {
    const lines = (rest + text).split('\n')
    rest = lines.pop()
    for (const line of lines) {
      const order = JSON.parse(line)
      if (order.play) {
        playing = order.play
        began = typeof playing.position === 'number' ? Date.now() - playing.position * 1000 : null
        open()
      }
      if (order.volume !== undefined) volume = Math.min(1, Math.max(0, Number(order.volume) || 0))
      if (order.paused !== undefined) {
        const back = paused && order.paused !== true
        paused = order.paused === true
        // Twitch's player can only be told the time when it opens.
        if (back && began !== null && playing?.service === 'twitch_video') open()
      }
      apply()
    }
  })
})
