-- SARE's built-in database resource. It offers the oxmysql API (exports and
-- @oxmysql/lib/MySQL.lua) on top of the server's SQLite database, so FiveM
-- scripts written for oxmysql run unchanged. This is SARE's own code, not
-- a copy of oxmysql.
fx_version 'cerulean'
game 'common'
author 'SARE'
description 'Server database (SQLite) with the oxmysql API'
-- Scripts ask for a version of the original: this one follows its API.
version '2.7.3'

provide 'mysql-async'

server_scripts {
  'lib/MySQL.lua',
  'server.lua',
}
