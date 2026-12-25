// Runs before the page's own scripts. Twitch often starts, and stays, at a low
// quality here, so this picks 720p the way its settings menu does. Without a
// 720p version Twitch chooses for itself.
if (location.hostname === 'player.twitch.tv') {
  try {
    localStorage.setItem('video-quality', JSON.stringify({ default: '720p60' }))
  } catch {}
}
