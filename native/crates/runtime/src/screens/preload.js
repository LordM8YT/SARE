// Runs before the page's own scripts. Twitch often starts, and stays, at a low
// quality here, so this picks the channel's own quality ("Source" in Twitch's
// settings menu, 1080p for most) the way that menu does.
if (location.hostname === 'player.twitch.tv') {
  try {
    localStorage.setItem('video-quality', JSON.stringify({ default: 'chunked' }))
  } catch {}
}
