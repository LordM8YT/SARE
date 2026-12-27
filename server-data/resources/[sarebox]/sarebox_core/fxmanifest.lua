fx_version 'cerulean'
game 'common'
lua54 'yes'

description 'SARE Box core: saved characters with money, jobs and metadata, in the shape of QBCore/Qbox.'
version '0.2.0'

-- Other resources depend on and call `sarebox`.
provide 'sarebox'

dependencies {
  'spawnmanager',
  'oxmysql',
}

shared_scripts { 'shared/config.lua', 'shared/groups.lua' }
server_scripts {
  '@oxmysql/lib/MySQL.lua',
  'server/player.lua',
  'server/functions.lua',
  'server/main.lua',
}
client_script 'client/main.lua'
