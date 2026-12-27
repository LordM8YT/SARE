-- Who the character is (first name, last name, birthdate, gender) and the
-- gang it is in, both JSON, as in QBCore's `players` table. A name from before
-- this column is in metadata.identity; server/player.lua moves it on login.
ALTER TABLE players ADD COLUMN charinfo TEXT;
ALTER TABLE players ADD COLUMN gang TEXT;
