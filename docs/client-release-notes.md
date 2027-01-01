SARE free-roam test client, built and tested from the linked commit.

Unreleased:

Version 0.100.1 — Multiplayer and loading improvements:
- Players on the same server now share the same day and night clock, even when they join at different times.
- Passengers can look around freely while their camera follows the car.
- Getting into a server vehicle now requires being within the same 4.5-metre range as the in-game prompt.
- Short jumps now play their landing recovery instead of snapping straight back to standing.
- Server selection stays in the SARE Launcher. Joining now uses a full-screen loading view instead of the in-game Online menu.

Version 0.100.0 — Servers that look after themselves:
- Releases have a version now, such as "SARE 0.100.0", and say only what is new since the last one. A new one comes when there is something to tell, not for every change to the code. Updates arrive by themselves as before.
- Servers: the console and the admin panel show which build of SARE runs, and `sa-server --version` prints it.
- Creators: docs/versioning.md says what a version number promises, which versions can play together and how a resource or world asks for the SARE it needs.
- Servers: `set sv_restartTimes "00:00 12:00 18:00"` restarts the server at the same times every day, in the time zone of `sv_timeZone`. Players are warned in the chat from 30 minutes before, and scripts that listen for FiveM's scheduled restart get to save. A server update that was waiting for an empty server is installed at the same time.
- Servers: the console is saved in `logs/`, a file for each day, kept for 14 days. The admin panel has a page to search and download the files, so you can find out what went wrong after a restart or a crash.

Version 0.99.1 — Video screens on Windows:
- YouTube and Twitch show on video screens, such as the one at Meridian Square, on Windows computers where the screen stayed off. The video player sent a picture a few pixels larger than the game accepted.

Version 0.99.0 — Smoother on weak PCs:
- Detailed worlds like Port Meridian ask much less of the graphics card and look the same. It works out about 40% fewer corners of the town, its cars and its people, and shadows skip most of the work that nobody sees.
- Being inside a detailed building is cheaper: walls and furniture hidden behind something are no longer lit and shaded.
- Moving people cost the processor about half as much as before, so a crowded square leaves more for the rest.
- Press F3 to see how long the graphics card spends on shadows, the world, glow and menus, if your graphics card can tell.
- World creators: `--measure` counts what each view of a world costs. See docs/freeroam-status.md.
- Measured with a software renderer; not yet tested on a real weak graphics card.

Version 0.98.0 — Room for bigger worlds:
- A world can now be 512 MB unpacked (was 256) and have 512 different props (was 256), in Studio, in Discover and on servers. The ZIP you share is still at most 256 MB.
- Studio exports worlds with up to 4096 files, the same number Discover and servers take. It stopped at 1024 before.
- Furnished rooms are always complete when you walk in. A building between 60 and 140 metres from where you started could stay half empty.
- For servers: players need SARE 0.98.0 or newer to join a server whose world is larger than the old limits.

Version 0.97.0 — The last three cars:
- The pickup, the ambulance and the tow truck are detailed cars too, so all nine in SARE's worlds are new. The pickup has an open bed, the ambulance a tall body with warning lamps on the roof and sides, and the tow truck a crane with cable and hook, tool lockers and a lifting fork.
- The paint over the wheels of the sedan, the taxi, the police cruiser and the SUV mirrors the sky evenly, without pale spots.

Version 0.96.2 — The GPS follows the road:
- In SARE worlds the GPS line on the radar and the map follows the streets, round every corner. Before, it was a straight line through the houses.
- It works on servers whose scripts name the streets with `SetStreetNames`, such as Port Meridian with Qbox, and in worlds with roads drawn in SARE Studio. Elsewhere it is still a straight line.
- Script authors: give a bend in `SetStreetNames` as many points as it needs, because the GPS line goes through them. See docs/client-scripts.md.

Version 0.96.1 — Lamps without a lamp:
- Fixed lamps that are only a light, as many interiors have, and lamps inside saved models. They were dark in 0.95.0.
- Mac: packages now come a little after the Windows and Linux ones. SARE on a Mac updates to the newest version that has a Mac package, instead of saying that the update is unavailable.

Version 0.96.0 — Cars that look like cars:
- Six cars in SARE's worlds are new: the sedan, the compact, the SUV, the sports car, the police cruiser and the taxi. They are detailed cars of our own design, with doors, glass lamps, grilles, wheels with brake discs, seats and a dashboard. The pickup, the ambulance and the tow truck follow.
- Drivers hold the wheel, lean back in the seat and have their feet inside the car. You see your own character at the wheel again.
- Paint, glass and metal on cars shine and mirror the sky, also on cars made by the community.
- The graphics card moves the cars now, so a detailed car costs your processor no more than a plain one, and cars far away are drawn with simpler shapes.
- World creators: a vehicle's *Roughness* and *Metallic* now count, a colour attribute darkens its corners, and `.lod1` and `.lod2` name simpler shapes for afar. See "Vehicles" in docs/content-packs.md.
- Players no longer see "Client script bundle rejected" when a server restarts a resource twice in a row.

Version 0.95.0 — Street lights that light the street:
- Lamps in SARE worlds light the road, the walls, the cars and the people around them. Before, most only painted a circle on the ground. Those far away still do, so it costs little.
- In Port Meridian every street lamp works, on the freeway, the pier and in the hills too, and shops have lanterns that light the pavement. Comes with version 0.2.0 of the town.
- Headlights light what is in front of the car, and you see the lights of other players' cars. They are on when someone drives.
- Lamps have a small bright bulb in a soft halo instead of a white ball.
- Turn it off with Graphics → Lamp lighting if you want more speed at night.
- World creators: props can have `lights`. See docs/content-packs.md.

Version 0.94.0 — New people:
- SARE has new people: a realistic man and woman with eight faces each, old and young, and 14 hairstyles. They are in every world without characters of its own, and in the worlds shared before too.
- Clothes come one by one: 15 tops for men and 19 for women, trousers, skirts, dresses, shoes, hats, glasses, masks, a vest and a backpack, and uniforms for police, paramedics and mechanics. RP Town's look creator and clothes shop offer the new faces and clothes, and every colour row starts with the garment's own colour.
- People move more like people: they carry, work, type, kneel, wave, talk on the phone, drink and more when a script asks for it, with the thing in their hand, and everyone sees it. `TaskPlayAnim` and `TaskStartScenarioInPlace` pick the movement that looks most like the one asked for.
- For servers: `SetPedComponentVariation`, `SetPedPropIndex` and the rest of FiveM's clothing natives work, with FiveM's component numbers. The clothes are SARE's own, so their numbers mean other garments than in GTA. See docs/client-scripts.md.
- World creators: characters may have clothing slots, a picture for each garment and simpler shapes from afar, and models may use JPEG pictures. See docs/content-packs.md.
- The download is about 20 MB larger, and SARE uses about 110 MB more memory in a town.

Version 0.93.1 — Less memory for shiny worlds:
- Worlds with bumps and gloss need less memory, on the PC and on the graphics card: about 90 MB less of each in the new Port Meridian. They look the same.
- Discover offers a world's update only when your SARE is new enough to run it. World creators: see `newer` in community/README.md.

Version 0.93.0 — Lights on at night:
- When it gets dark in Port Meridian, people turn on their lights: windows in homes and offices, shops, and the signs above them. Towers have a different pattern of lit rooms on every floor. Comes with version 0.2.0 of the town.
- World creators: an *Emission* image makes a surface shine from dusk to dawn, on meshes exported without normals. See docs/content-packs.md.

Version 0.92.0 — Real materials in Port Meridian:
- Streets, pavements, brick, concrete, roofs, wood and stone in Port Meridian have real bumps and gloss, so low sun shows every stone and joint. You see it when you download version 0.2.0 of the town.
- Windows and glass towers in the town mirror the sky and its clouds, in the shade too.
- World creators: a mesh without normals keeps its vertex colours on glossy and bumpy materials, so one brick wall can have many colours. See docs/content-packs.md.

Version 0.91.0 — Water, sun rays and shadows of your own:
- Water in SARE worlds mirrors the sky and its colours, moves in small waves, and glitters towards the sun.
- When you look towards the sun, its rays come through trees and between buildings.
- Corners and the ground under benches, cars and people get soft shade, so things stand on the ground instead of floating over it.
- You cast a shadow in first person too, and when the camera is right behind you.
- Turn rays and soft shade off with Graphics → Rays and contact shadows. The Performance preset, and playing without sun shadows, leaves them out.
- World creators: water made in SARE Studio gets this by itself. In Blender, name the material `WATER`, `WATER_…` or `…_water`.

Version 0.90.0 — A real sun:
- SARE worlds have a real sky: a sun that rises and sets, drifting clouds, sunsets, a moon and stars. Rain and cloudy weather turn it grey.
- Sunlight is warm and shade is cool, and evenings turn golden. Shadows close to you are twice as sharp, and buildings and trees now cast them about 280 m away instead of 90 m.
- Rooms are lit softly when you walk in, and shiny things outdoors mirror the sky.
- Turn it off with Graphics → Natural light if you want the old look or a little more speed.
- World creators: name a painted sky's material `SKY`, `SKY_…` or `…_sky`, and SARE hides it when it draws its own.

Version 0.89.0 — Lights on indoors:
- World creators: tick *Always on* on a lamp in SARE Studio and it shines by day too, as in a shop or a room without windows.
- World creators: call a material `GLOW` or `GLOW_…` in Blender and it shines day and night, for neon signs, screens and light tubes. Lamps and materials made before look the same as they did.
- Joining a server with a newer copy of the world you are already in now gets the new one. Before, you stayed in the old world and missed what the server had added, until you closed SARE.

Version 0.88.1 — Furniture for Port Meridian:
- World creators: `tools/studio/meridian` builds Port Meridian with about 570 detailed chairs, desks, sofas, tables, plants and more in its public buildings, and with photographed surfaces (Poly Haven, CC0) on streets, walls and roofs. The town in Discover gets them in a later update.

Version 0.88.0 — Furnished interiors from FiveM:
- World creators: `tools/import-mlo.py` puts SARE's own furniture where a FiveM interior (MLO) had GTA V's props: chairs, things for a desk, cabinets, shelves, vending machines, boxes, plants and more. Walls, floors and wood get real pictures instead of plain colours. `--no-furniture` leaves the rooms empty. See docs/blender-interiors.md.
- World creators: 42 realistic pieces of furniture in tools/furniture/models, free to use in your worlds. Drop them on SARE Studio, or change them with the Blender scripts beside them. Some, and the wall and floor pictures, come from Poly Haven (CC0).

Version 0.87.0 — Surfaces that shine:
- World creators: models can look like steel, chrome, glass, leather or worn paint. A material with a normal map, or an image for roughness and metal, now reflects light, shows small dents and has smooth round shapes. It works for worlds, props, interiors and models you bring into SARE Studio. See docs/content-packs.md.
- Worlds made before look the same as they did.

Version 0.86.0 — Clicks that land, and interiors from FiveM:
- Fixed on Windows: clicks in a server's screens (phones, inventories, menus) landed beside what you pointed at in full screen.
- Fixed on Windows: joining a server with a world of its own left a second, dead SARE window open.
- Script authors: `SetMinimapComponentPosition` and `SetMinimapClipType` move SARE's minimap and make it square or round, so HUDs made for FiveM (Qbox's) get theirs where they expect it. SARE's own `DisplayStatus(false)` hides its status box and key hints for a HUD that shows health itself.
- World creators: `tools/import-mlo.py` turns a FiveM interior (MLO) that you made, or may use, into an interior for SARE Studio: solid walls and stairs, doors that open with E, and lamps. GTA V's own props and textures are left out. See docs/blender-interiors.md.

Version 0.85.0 — Bigger scripts with their own screens:
- Script authors: Sky Phone, a free phone with calls, messages, a bank, a map and an app store, runs on SARE with the changes in our Qbox fork.
- Screens from a server (phones, inventories) download four times as fast while you play, and SARE says so while it gets them.
- Fixed: text fields in a server's screens showed no cursor, and what you typed in a phone could also move you or open SARE's menus.
- Script authors: the database takes `UPDATE` and `DELETE` with `JOIN` or `LIMIT`, `ALTER TABLE`, and more of MySQL's date and text functions. docs/database.md lists them.
- Script authors: `GetPasswordHash` and `VerifyPasswordHash` on the server, `TriggerLatentServerEventInternal`, and the clock and weather natives that phones ask for (`GetClockYear`, `GetClockMonth`, `GetClockDayOfMonth`).
- Script authors: a resource may take 3 seconds to load, not a quarter of one. `LoadResourceFile` reads files that are not text.
- Fixed: `SetTimeout` ran at once in a resource that started after the player joined.

Version 0.84.0 — Voice chat:
- Talk to players near you: hold N. You hear where a voice comes from, and it gets weaker with the distance. The one who talks is shown at the right side of the screen.
- Settings > Audio: push to talk, open microphone or off, the volume of voices, which microphone to use and how loud it is. "Hear yourself" lets you try it. Background noise is removed. The talk key can be changed in Controls.
- The game opens the microphone the first time you talk and lets go of it a minute after you last did, unless you choose the open microphone.
- Server owners: `sv_voiceRange` sets how far voices reach (15 metres, 0 turns voice chat off), and `/mute` silences voices too. Voices go through your own server; nothing else has to be installed.
- Script authors: `pma-voice` and Qbox's `qbx_radio` run on SARE without changes: whisper, talk or shout, radio channels and phone calls.
- Script authors: a resource with JavaScript server files starts without them, and the console says so. `TriggerClientEventInternal` works.
- Fixed: sounds in the world came from the wrong side: left and right were swapped.

Version 0.83.0 — Areas on the map:
- Script authors: `AddBlipForRadius` draws a circle on the map and the radar.
- Script authors: Qbox's `qbx_diving` runs on SARE: swim out from the beach, pick corals and sell them.
- Script authors: `SetRunSprintMultiplierForPlayer` lets a player run up to 1.49 times as fast. Qbox's food, drinks and tackling (`qbx_smallresources`) work.

Version 0.82.0 — Paint and engine upgrades:
- Script authors: cars can be painted (`SetVehicleColours` with GTA's paint numbers, or any colour with `SetVehicleCustomPrimaryColour`) and read again. One paint for the whole car: the second colour is only remembered.
- Script authors: better engine, brakes, gearbox and turbo (`SetVehicleMod` 11 to 13, `ToggleVehicleMod` 18) make a car faster and stop it sooner, for everybody who drives it.
- Script authors: Qbox's `qbx_customs` runs on SARE: drive into the workshop, turn the camera with the mouse, and pay for paint and upgrades.
- Script authors: natives for neon, tinted windows, wheels, tyre smoke and doors no longer stop a script. They do nothing yet, and F8 says so once.
- Script authors: scripts hear the mouse wheel (`IsControlJustReleased(0, 14)` down, 15 up).
- Script authors: `CHAR_LENGTH`, `GREATEST`, `LEAST`, `IF`, `RAND` and `CURDATE` work in SQL.

Version 0.81.0 — Cars and props that scripts put in the world:
- Script authors: `CreateVehicle` in a client script makes a car that only that player sees, for showrooms and car lots, with a plate, a lock and paint (`SetVehicleCustomPrimaryColour`). Cars that everybody sees are still made by the server.
- Script authors: `CreateObject` in a client script shows a prop, if it has the name of one of the map's own.
- Script authors: the player's mark on the map: `SetNewWaypoint`, `SetWaypointOff`, `IsWaypointActive` and `GetFirstBlipInfoId(8)`.
- Script authors: client scripts can read a car's paint (`GetVehicleCustomPrimaryColour`).
- Script authors: Qbox's `qbx_vehiclesales` and `qbx_streetraces` run on SARE: sell your car to other players on a lot, and race for money.
- Script authors: `LEFT(text, 50)` works in SQL.
- Fixed: when the server moved a car with its driver far away, the map there never loaded and the car could not drive on.

Version 0.80.0 — Fuel, the car wash and ox_target:
- Script authors: `ox_target` runs on SARE: hold Left Alt, look at a place, a car or a person, and click what you want to do.
- Script authors: `ox_fuel`, `qbx_carwash` and `qbx_storerobbery` run on SARE: fill up and pay at the pump, wash the car, and pick the lock of a shop's till.
- Script authors: cars use fuel when a script calls `SetFuelConsumptionState(true)`, the engine stops when the tank is empty, and cars get dirty as they drive (`GetVehicleDirtLevel`).
- Script authors: rays through the world with `StartShapeTestLosProbe`, `GetShapeTestResultIncludingMaterial` and `HasEntityClearLosToEntity`. They meet the ground, buildings, cars and people.
- Script authors: GTA's help texts and notifications are shown (`BeginTextCommandDisplayHelp`, `BeginTextCommandThefeedPost` and their relatives), with the names of the player's own keys.
- Script authors: `require 'glm'` with the most used functions, `vector(...)`, `/* */` comments in Lua, `SetCursorLocation`, `UI.cancelProgress()`, and rectangles that follow `SetDrawOrigin`.
- Script authors: an empty table reaches a web page as `[]`, as in FiveM.
- Fixed: a script's `+` command ends when its key is let go, also when a web page has taken the keyboard in the meantime.

Version 0.79.0 — Qbox's admin menu:
- Script authors: Qbox's `qbx_adminmenu` runs on SARE: fly through walls, see names and places of all players, help or kick them, bring out a car, and change the weather and the clock.
- Script authors: a script's camera can follow the mouse (`GetDisabledControlNormal` with controls 1 and 2) and tell which way it looks (`GetCamMatrix`).
- Script authors: names above players' heads with `CreateFakeMpGamerTag` and its relatives. `GetBlipSprite` is new.

Version 0.78.0 — The police, and scripts for qb-core:
- Script authors: Qbox's `qbx_police` runs on SARE: go on duty, handcuff, lead somebody away, put them in the car, jail them, write fines, take fingerprints, impound cars and watch the cameras.
- Script authors: scripts that begin with `exports['qb-core']:GetCoreObject()` start with Qbox. An export that a resource answers for another name (`__cfx_export_...`) is found, on the server and in the game.
- Script authors: client scripts can hang their own player on another player (`AttachEntityToEntity`), and seat them in somebody's car (`TaskWarpPedIntoVehicle`, `SetPedIntoVehicle` with a passenger seat). If nobody is at the wheel yet, the player waits beside the car.
- Script authors: seat belts. With `setr game_enableFlyThroughWindscreen true`, a crash faster than a script's `SetFlyThroughWindscreenParams` throws the player out of the car and hurts them. Qbox's `qbx_seatbelt` runs without changes to its code.
- Script authors: a server object can look like one of the world's props too, not only like its objects: `CreateObject('road_cone', ...)` in Port Meridian.
- Script authors: `onServerResourceStart` comes a moment after the start, as in FiveM, so a resource that server.cfg starts later hears about the ones before it.
- Script authors: `AddBlipForEntity`, `GetEntityHeightAboveGround` and `GetControlNormal` are new.

Version 0.77.0 — Injuries, death and the hospital:
- A dead player falls to the ground and stays there until somebody helps or the server brings them back, instead of standing. Everybody on the server sees it.
- Script authors: Qbox's `qbx_medical` and `qbx_ambulancejob` run on SARE: bleed, go down, call for help, wake up in a hospital bed, check in at the reception, and work with the ambulance.
- Script authors: armour is there (`SetPedArmour`, `GetPedArmour`) and takes the hits before health does.
- Script authors: with `set sv_clientHealth true` on the server, client scripts may change their own player's health, armour and invincibility, as in FiveM. It is off by default, because a cheater could use it too.
- Script authors: `gameEventTriggered` tells client scripts who hurt the player and with what.
- When a script's form opens, you can type in its first field at once.
- Script authors: client scripts can read `sv_maxclients`, for scoreboards.
- Script authors: a script reads back at once where it moved or turned the player, and the player stays visible in front of a script's camera.

Version 0.76.0 — Qbox's HUD:
- Script authors: Qbox's `qbx_hud` runs on SARE without changes to its code: hunger, thirst, voice, speed and fuel beside the map, a compass with street names at the top, and its settings on I.
- Script authors: `SetResourceKvp`, `GetResourceKvpString` and their relatives work in client scripts. The values stay on the player's computer, apart for each server and resource.
- Script authors: `GetStreetNameAtCoord` answers with the streets that a script gives with SARE's own `SetStreetNames`, and `DisplaySpeedometer(false)` hides SARE's speedometer for a HUD that has one.
- Script authors: in resources with `game 'gta5'`, health is as in FiveM: 200 is full, 100 is empty and 0 is dead. Other resources still see 0 to 100.
- More keys can be chosen for a server's scripts, such as I, F3 to F10, Caps Lock and the number pad.
- Fixed: on a slow computer a web page could fall many seconds behind the game. The game now always shows its newest picture.

Version 0.75.0 — Work as a mechanic:
- Script authors: Qbox's `qbx_mechanicjob` runs on SARE without changes to its code: drive a car onto the lift, see what is worn, and repair it with parts from the stash.
- Script authors: the server can move and hold a car that somebody drives: `SetEntityCoords` and `SetEntityHeading` take the driver along, and `FreezeEntityPosition` works in server scripts for vehicles and players.
- Script authors: client scripts can write in the chat themselves (`TriggerEvent('chat:addMessage', ...)`), and a message's `template` is used, without its HTML.
- Script authors: `IsThisModelABike`, `IsThisModelABoat` and their relatives are there. They say no, because SARE only has cars so far.
- Fixed: after a long teleport by a server the game loaded the area three times, with "Loading the area…" on the screen and the world going away and coming back. It loads once now.

Version 0.74.0 — ox_inventory works:
- `ox_inventory`, the inventory most FiveM servers know, runs on SARE without changes to its code: open it with Tab, drag things around, drop them and pick them up, use them, buy in shops, and put them in the boot (K) or the glove box of a car. Weapons as items do not work yet, so leave weapon shops out.
- Script authors: `setr` in server.cfg reaches the game's scripts (`GetConvar`, `GetConvarInt`, `GetConvarBool`), and lists such as `setr name ["a", "b"]` can stand without quotes around them, over several lines too.
- Script authors: a web page can call its script before the script is ready. The request waits for its `RegisterNUICallback` for up to 10 seconds after the resource has started.
- Script authors: `defer`, `AddTextEntry`, `GetModelDimensions`, `GetControlInstructionalButton`, `ox_libs { ... }` in the manifest and about 90 small FiveM functions are new. `CreateThread` starts on the next frame, as in FiveM.
- Script authors: `MySQL.prepare` returns the new id or the number of changed rows, as oxmysql does. `os.nanotime` and `os.microtime` are new.
- Script errors in the game are also written to SARE's log file, not only to the F8 console.

Version 0.73.0 — Passengers, and Qbox's first jobs:
- Script authors: people made by a client script (`CreatePed`) now stand in the world. They walk where you send them, get into a car and out again, and wear ordinary clothes when SARE lacks their model.
- Script authors: Qbox's taxi, bus, garbage and trucker jobs (`qbx_taxijob`, `qbx_busjob`, `qbx_garbagejob`, `qbx_truckerjob`) and `qbx_radialmenu` run without changes to their code; only the places in their config are new.
- Script authors: `DeleteVehicle` and `DeleteEntity` work in client scripts for the vehicle a player drives or drove last. `GetVehiclePedIsIn(ped, true)`, `IsAnyVehicleNearPoint` and `CalculateTravelDistanceBetweenPoints` are new. Props are not drawn yet.
- Tow trucks can carry a car: `AttachEntityToEntity` and `DetachEntity` hang one vehicle on another for everyone on the server, from the server's scripts or from the game of whoever drives the truck. Nobody can drive a car away while it is being towed. Qbox's `qbx_towjob` uses this and runs without changes to its code.
- Script authors: rays (`StartShapeTestRay`, `StartShapeTestCapsule`, `CastRayPointToPoint`, `GetShapeTestResult`) find vehicles and people. They pass through the world for now.

Version 0.72.0 — Qbox's vehicle scripts work:
- Script authors: Qbox's own `qbx_vehicleshop`, `qbx_garages`, `qbx_vehiclekeys`, `qbx_vehicles` and `qbx_management` run on SARE without changes to their code; only the places in their config are new. Buy, test drive or finance a car, lock it, park it, and get it back from the impound lot.
- Script authors: vectors stay vectors in events, exports and state bags, and `type(v)` is `'vector3'` in resources with `game 'gta5'`. Threads have a number and can be stopped with `TerminateThread`.
- Script authors: a game can set state bags on its own player and the vehicle it drives, when the server has `set sv_stateBagStrictMode false`.
- Script authors: more MySQL works as it is: `CREATE TABLE` with `AUTO_INCREMENT` and `ENGINE`, `SHOW COLUMNS`, `information_schema`, `INSERT IGNORE` and `DATE_SUB`.

Version 0.71.0 — Choose your keys, and more FiveM scripts work:
- Choose the keys of a server's scripts yourself: open Controls in the menu, click a key and press the new one. SARE remembers it, so your inventory can be on Tab on every server that uses the same script.
- Script authors: over 100 more FiveM functions work in the game: cameras (`CreateCam`, `RenderScriptCams`), markers and text (`DrawMarker`, `DrawRect`, `DrawText`), black screen (`DoScreenFadeOut`), `FreezeEntityPosition`, `DisableControlAction`, `DisplayRadar`, the clock, health and small sums such as `GetOffsetFromEntityInWorldCoords`.
- Script authors: server vehicles have a number plate, a lock, an engine, fuel and damage that every script can read and change, with FiveM's names. Players cannot get into a locked car.
- Script authors: sounds, animations and props made by the client are not there yet. Calls to them do no harm, and the F8 console says once which one does nothing. See `docs/client-scripts.md`.

Version 0.70.0 — Web screens from FiveM scripts:
- Servers can use scripts with their own web UI (`ui_page`, NUI), such as inventories, phones and HUDs made for FiveM. The first time you join such a server, SARE asks to download a small browser (Electron, about 120 MB, once). Say no and you still play, without those screens.
- Your files stay yours: the pages run in a closed browser that reaches only the server's own scripts and a few sites for fonts and libraries. Hold Esc to leave any screen.
- Script authors: `SendNUIMessage`, `SetNuiFocus`, `SetNuiFocusKeepInput`, `RegisterNUICallback` and `RegisterNuiCallbackType` work, and pages run unchanged. The rest of the script still needs functions that SARE has. `docs/sarebox-for-fivem-developers.md` lists what is different.

Version 0.69.0 — Easier to build worlds in SARE Studio:
- Studio shows how much graphics memory your world needs, at the bottom of the window. If the world gets too heavy for players' PCs, Studio warns you while you build and before you share it, and says what to do. Workspace › Memory lists the models that take the most; click one to go to it.
- VS Code suggests what a `player` can do in `world.on('join', ...)` and the other events, in JavaScript and Lua. It showed nothing there before.
- Fixed: "Version", "Author" and "Licence" were broken in two in the Publish to Discover window.

Version 0.68.0 — Easier to run a server:
- Server owners: the server tells you which address players use, and checks from the internet whether they get in. If not, it says which port to open. See it in the server window, or under Invite players in the admin panel, with a Copy button.
- Server owners: the admin panel is ready from the first start. Your browser opens a page where you make your account, so there is no password to put in server.cfg first. It still answers only on the server's own computer. `set adminpanel_endpoint "off"` turns it off.
- Fixed: honest players were reported for cheating when they had just joined, went through a door to a place far away, or had a computer that loaded slowly after a teleport. On servers with `sv_movementChecks enforce` a door could send them back.

Version 0.67.0 — Easier for everyone:
- Joining a friend is one box and one button. Open Servers, paste the address or join code, press Join. No port, no world to choose and no San Andreas folder: SARE asks the server which world it plays in and gets it for you.
- Players without San Andreas can join every server that has its own SARE world. The Connect button stayed grey for them before.
- When something goes wrong, SARE says what happened, what to do, and has a button for it: the server is off, your SARE is too old, the server is too old, the server needs San Andreas, or the graphics card ran out of memory.
- If SARE cannot update itself, a line at the top says so and gets the installer for you.
- First start: type your name, then choose Play a world, Join a friend or Build my own.
- Discover shows worlds you can get at the top, and long descriptions no longer squeeze the Install button.
- "Jump back in" shows the server's real name.
- Fixed: SARE Client thought the game was closed after it moved to a server's world, so it could start an update while you played.
- The windows are called SARE Client and SARE. The old name "San Andreas Rust Edition" and the line of technical numbers are gone; turn on the FPS counter under Settings › Interface.
- Full servers: Join the queue from the server list.

Version 0.66.0 — Characters and gangs in SARE Box:
- Script authors: `PlayerData` has `charinfo` (first name, last name, birthdate, gender) and `gang`, with `SetCharInfo`, `SetGang` and `CreateGangs`. Names from before move over by themselves; a script that read `metadata.identity` must read `charinfo`.
- Admins: `/setgang <id> <gang> [grade]`.
- Server owners: copy `[sarebox]` and `[sare-rp]` from the new server ZIP over yours, both together, or run the installer with `--update-scripts` on a rented server.

Version 0.65.2:
- Fixed: SARE Studio stopped with "Out of Memory" when you opened a big world such as Port Meridian. Pictures that many models share are now loaded once, so the city takes a fraction of the graphics memory and opens much faster.

Version 0.65.1:
- Fixed: SARE Client can update itself again. Since 26 December every update stopped with "Unexpected or duplicate ZIP path". Clients from before this version can update to it as usual.
- The Music Stage template comes without its example song and video for now. Put your own in its `music` folder.

Version 0.65.0 — Closer to FiveM for script authors:
- Script authors: more scripts written for FiveM run without changes, on the server and in the game. A script file can call `Wait` at its top level, exports and callbacks can `Wait` before they answer, and promises have `next` and a `state`.
- Script authors: common MySQL queries work on SARE's database: `ON DUPLICATE KEY UPDATE`, `NOW()`, `UNIX_TIMESTAMP()`, `JSON_VALUE` and `JSON_UNQUOTE`. See `docs/database.md`.
- Script authors and server owners: FiveM scripts with their own web UI (NUI) are not supported unless you make a SARE version of their screens. The server console and the F8 console now say so by name instead of failing with an unclear error. `docs/sarebox-for-fivem-developers.md` shows how to convert one.
- Script authors, in the game: `msgpack`, `joaat`, `GetResourceMetadata` and `debug.getinfo` (file and line only). `source` is 65535 in events from the server, as in FiveM; it was empty before.
- Script authors: `IsControlJustPressed(0, 38)` and the other `IsControl…` functions work, so "press E" is written as in FiveM.
- Script authors: a menu with `canClose = false` stays open until the player picks something, and `onExit` runs when a menu is closed.
- Fixed: `GetPlayerIdentifiers` was empty in `playerDropped`, so a script could not tell which account had left.

Version 0.64.0 — SARE Box for FiveM developers:
- Script authors: SARE Box has the exports you know from Qbox, on the server (`exports.sarebox:AddMoney(source, 'bank', 100)`, `HasGroup`, `GetQBPlayers`, `CreateJobs`, `GetDutyCountJob` and more) and in the game (`GetPlayerData`, `HasGroup`, `Notify`). `docs/sarebox-for-fivem-developers.md` shows names, events and fields side by side, and what is different.
- Script authors: tables keep their number keys through exports, callbacks and local events, as in FiveM: `exports.sarebox:GetJob('police').grades[0]` works. A script that read `grades['0']` needs `grades[0]` now.
- Script authors: `provide` works for exports in client scripts too, and jobs can have a `type` and `offDutyPay`.
- Server owners: copy `[sarebox]` and `[sare-rp]` from the new server ZIP over yours to get these exports; the automatic update does not replace `server-data/resources`.

Version 0.63.1 — SARE RP cars and city guide:
- Fixed: your car could not be taken out. On Port Meridian and Fjordvik, cars appeared at another map's coordinates, often under the ground, and the first pick in the garage sent the car away instead of bringing it. Buying a car or taking it out now puts you at the wheel, and the garage brings a car you left elsewhere in the city.
- Fixed: "Loading the area…" never ended when a server moved you far away in a SARE world.
- Fixed: you come back where you logged off. New characters start at one of the map's spawn points.
- Your parked car is a blue dot on the map, and "[F] Drive your Compact" shows when you are close enough. Drive to the garage's parking spot and press H to put it away.
- New: a city guide for new players. It opens after you make your character and is in the F1 menu: where to buy a car, get a job, cash, food and clothes, with the distance and a yellow dot that shows the way.
- Script authors: `exports.sarebox_core:AddMenuOption` adds a line to the F1 player menu.
- Server owners: most of this is in `server-data/resources`, which the automatic update does not replace. Copy `[managers]`, `[sarebox]` and `[sare-rp]` from the new server ZIP over yours, and keep your own config changes.

Version 0.63.0 — Server update:
- Server owners: a new admin panel in the browser, built into the server. A dashboard with up to 7 days of history, a live console, players, reports and bans, resources with the reason when one does not start, settings and server.cfg with checks before saving, and it works on a phone. Give each helper their own account and role; the audit log shows who did what. The old password still signs you in the first time. See docs/server-hosting.md.
- Server owners: a script that hangs is stopped instead of freezing the server (`sv_scriptTimeout`). `resmon` shows which resources use time and memory, and `profiler` records every script call.
- Script authors: `PerformHttpRequest` for Discord webhooks and other web services, events up to 256 KiB (was 4 KiB), and `dependency '/sare:0.63'` for resources that need a newer server.
- Fixed: many script messages at once could end a player's connection. Update the game as well as the server for this one and for large events.
- Fixed: a player who joined while the server was starting could get a script without the library it needs.
- The console, and `playerDropped` in scripts, now say why a player left: left, lost connection, kicked or banned.

Version 0.62.1:
- Linux: the game and the server start again on Ubuntu 24.04. Recent builds only ran on the very newest ones.
- Server owners: one script sets up a public server on a rented Ubuntu 24.04 machine, with the Port Meridian world, a firewall and nightly backups. See docs/vps.md. Not tried yet on a real rented server.

Version 0.62.0 — Multiplayer 2.0:
- Smoother online play. Movement travels over a faster channel (UDP) next to the old one, so one lost packet no longer holds up everything behind it, and other players, cars and moving objects glide instead of stutter on Wi-Fi and mobile connections. Where UDP is blocked, SARE uses the old way by itself.
- Lost your connection for a moment? SARE keeps your place for 30 seconds and picks up where you were, with everything you missed. The chat shows when the line breaks and when you are back.
- Bigger servers: up to 128 players (`sv_maxclients`). Each player gets what is near and what changed, which is 30 to 70 times less data in a town and 3 to 14 times less in a crowd.
- Moving objects made by a server are drawn smoothly in SARE worlds, and you can stand on a moving platform and ride along. Server objects also show in the right place; they could end up far outside the world before.
- Server owners: open UDP as well as TCP on the game port (7777) for the smoother connection. New settings: `sv_reconnectGrace` and `sv_movementChecks enforce`, which puts speed hackers back instead of only reporting them. `/ping`-style scripts get real numbers from `GetPlayerPing`.
- Creators: objects players can use with E, checked by the server so only one player opens the chest (`SetEntityInteraction`), objects players can pick up and move (`NetworkRequestControlOfEntity`), and objects that move by themselves (`SetEntityVelocity`). Try `/netdemo` in the new `sare_networking` example. See docs/server-hosting.md.
- Older games and servers still work with this version, without the new parts.

Version 0.61.0 — SARE Studio update:
- Video screens (first version): walk up to the big screen on Meridian Square in Port Meridian, press E and paste a YouTube or Twitch link to watch it on the screen in the world. The first time, SARE downloads a small video player (about 120 MB). In multiplayer, everyone sees the same video at the same moment, also players who join later. Press C for the concert view: the camera moves in front of the screen, with you and the crowd along the bottom. Servers choose who may change the video (`sv_videoScreens`). Creators make a screen by calling a material `VIDEO_SCREEN`.
- Music with lights: put songs in a world's `music` folder and its video screens play those, while lamps, panels and light beams follow the bass, mids and treble. In multiplayer everyone hears and sees the same. Try the new Music Stage template: press E at the stage. For creators: name materials `MUSIC_BASS`, `MUSIC_LOW`, `MUSIC_HIGH` or `MUSIC_TREBLE`, or choose *Follows music* on a lamp in Studio. Add `visuals.mp4` to the folder to show your own video on the screen during the songs. While nothing plays, the lights go through a slow show of their own. A world with its own songs does not take YouTube or Twitch links; other worlds still do.
- Lighter drawing in SARE worlds. Big towns like Port Meridian show the simpler version of buildings from 450 m away instead of 700 m, and SARE draws the nearest things first, so it does less work on walls you cannot see. Collision, trees and street furniture reach as far as before.
- New: make interiors in Blender. The free SARE Interiors add-on (`SARE-Interiors-Blender.zip`, Blender 4.2 or newer) builds rooms with doors, windows, lamps and collision, and exports one ZIP you can share or sell. Drop the ZIP on SARE Studio and place it: the doors open and the lamps glow. See docs/blender-interiors.md.
- Cars you pick in the car menu show up again in SARE worlds. They were there and could be driven, but were invisible.
- Mac: worlds start again when the renderer was set to Vulkan, which a Mac does not have ("Failed to create surface for any enabled backend"). SARE now goes back to Automatic (Metal) by itself, and settings only show the renderers your computer can use.
- SARE Studio: clearer dialogs. New world shows the folder it will use, Open world lists each world once with its folder, and the controls (F1) are grouped with key caps. Esc or a click outside cancels a dialog, and keys like Delete no longer change the world behind an open dialog.
- SARE Studio: calmer, clearer panels. One set of icons, buttons that look like buttons, and gold only on the active tools. The ribbon is lower and keeps its height when you change tab, so there is more room for the world. In the Explorer, show and lock wait at the right edge until you point at a row, and stay visible on hidden or locked objects. Part shapes have their own Shapes button.
- In game: chat and what server scripts show (notifications, key hints, progress, menus and forms) match the new HUD. They no longer cover each other: chat is at the top left, notifications sit under the clock and key hints above the speed. Long script menus scroll instead of running off the screen, and yes/no questions are switches.
- In game: a new look for the HUD, the pause menu and the title screen, matching SARE Client. The status card is smaller, key hints and speed are easy to read over bright streets, and the area's name shows once. The Controls page is readable again (its text used to break every few letters), on/off settings are switches, and worlds of their own no longer show places from the original state. With a controller, LB and RB switch tabs in the pause menu, and A now always picks the highlighted entry.
- SARE Client: a tidier look on every page. Settings, Help, Mods and Servers are rebuilt with clear groups, switches and short explanations, every page has the same header, and Home has a shelf of templates for making your own world. Settings now has your player name (Profile › Change name used to lead nowhere), and the pages fit narrow windows.
- Security: the JavaScript engine that runs world scripts is updated (QuickJS via rquickjs 0.15), which closes known memory bugs a harmful world could have used. Update before you play worlds from people you do not know. Scripts work as before.
- SARE Client: real cover pictures. SARE Testbed, Gameplay Sample, Obstacle Course and Racing Track now show a picture of the actual world (captured in SARE) on Home, in Library and in Create, instead of a coloured placeholder.
- Discover: credit for creators. Every world shows *by <name>*; click the name to see all of that creator's worlds. Worlds published from SARE Studio get a seal, because they are tied to the creator's SARE ID, so nobody can put their world on your page by using your name. Profile › Published to Discover lists the worlds you published.
- Mods › Download cache now also lists the worlds you downloaded from servers, with their size, and *Delete downloaded server worlds* frees the space (they download again when you join that server).
- Discover: one-click Play. A shared world you do not have yet now has a big Play button that downloads it, installs it and starts it, with a progress bar (MiB of MiB) while it downloads. Install only is still there, Update & play updates an older copy, and installed worlds play straight from Discover.
- SARE Studio: scripts are written in VS Code now, with hot reload and autocomplete. 💻 VS Code on the Home ribbon (or clicking a script) opens the world in VS Code with the whole script API as autocomplete (install the recommended Lua extension for Lua). Save a script there and Studio takes it at once. Studio's own small script editor is gone. During a playtest the scripts restart with your change without leaving the game, so you stay where you are and opened doors stay open. ⟳ Restart scripts in the playtest banner runs them again from the top.
- World scripts are now real files: every script is saved as its own `.lua` or `.js` file in the world's `scripts/` folder instead of inside `layout.json`, so you can edit them in VS Code or any editor. Old worlds still play and move their scripts into files the next time you save them in SARE Studio. Servers and joining players get the script files with the world. Worlds saved this way need this SARE version or newer.
- Discover › Featured: a shelf at the top of Discover with worlds people picked by hand after playing them, so good worlds are easy to find and filler stays off the front page. Featured worlds install with one click like the rest. Maintainers pick them in `community/worlds.json` (see community/README.md).
- SARE Studio: building materials. Pick Apartment, Apartment + shops, Brick apartment, Brick + shops, Office glass, Flats, Warehouse or Wooden house for a Block part and it becomes a building: windows in whole bays and floors at any size, shop fronts in the ground floor and a flat roof. Worlds made of thousands of parts now draw in a few batches per material, so big Studio cities stay fast on weak PCs. A new Water material makes a part a lake, harbour or pool players swim in.
- Bigger worlds: models that share an image file now share it in memory too, `FAR_` stand-ins and `GROUND_` scenery work inside Studio layouts so a city keeps its skyline from across the map, world fog can be set below 1 for clearer air, and a world can have up to 4096 files (was 1024) when it is shared, installed or downloaded from a server.
- Props with levels of detail keep the right pictures when a far level uses fewer of them, and props share textures with the rest of the world. Trailer recording can make vertical clips (`--trailer-size 1080x1920`, `--trailer-fps 30`).
- New RP map: **SARE RP Port Meridian**, a made-up sunny coast city of about 1.9 × 1.9 km for 20 to 48 players, built as a SARE Studio world you can open and change. Police station with cells, hospital, City Hall, a bank with a vault, a parking garage you can drive up, car dealer, shops, beach club, mechanics, courier depot, taxi office, two fuel stations and a fire station all have interiors, and the SARE RP jobs use them. Start a server with the `sare-rp-meridian` template.
- New RP map: **SARE RP Fjordvik**, a made-up Norwegian harbour town of about 1.3 × 1.1 km for about 20 players, built as a SARE Studio world you can open and change. It has a downtown with shops and offices, a town square, a harbour with a swimmable fjord, flats, an industrial area and hills with Norwegian wooden houses, a white wooden church, a harbour hotel and a lighthouse (made with Meshy). The bank, shops, City Hall, police station (with cells), hospital, mechanic, courier depot, car dealer, garage, taxi rank and gas station have interiors and are wired to the SARE RP jobs. Start a server with the `sare-rp-fjordvik` template. It replaces the Oslo test map. Small worlds now also show placed props at a cheaper level of detail far away.
- World scripts in JavaScript: choose JavaScript examples under *+ Add script* and write world behaviour in JavaScript as well as Lua. JavaScript uses QuickJS, shares the same world API and native functions as Lua (`world.find`, `door.moveTo`, `world.on`), supports `await wait(seconds)`, and stores the language choice per script. The script editor includes JavaScript highlighting, syntax checks and examples. Both languages can run in the same world.
- Build Mode: a new 3D viewport toolbar for tools, World/Local space, Pivot, Snap, grid, Focus and Home, plus an axis gizmo you can click to look along an axis. Pivot mode (P) lets you move or rotate a model's pivot without moving its contents. Press F1 to open the full controls list, including the new shortcuts.
- SARE Studio: test on a bad connection. Test › Server has a new *Connection* menu (📶): Perfect, Good home internet, Wi-Fi far from the router, Mobile 4G, Bad connection, or your own ping, jitter, packet loss and bandwidth. The player windows get that connection to the test server, and it changes at once while the test runs. The idea comes from lightyear's link conditioner (MIT OR Apache-2.0), written anew for SARE.
- SARE Studio: Test › Server › Network (📈) shows live graphs while a test runs: ping through the test connection, data down and up, lost packets, and each player connection's totals.
- SARE Studio: your own vehicles. Workspace › Vehicles imports a `.glb` car, truck or van into the world, checks it (size, wheels, which way it faces, paint) and says what to fix. Give each one a name, colour, top speed, acceleration, brakes, grip, steering and front, rear or all-wheel drive, pick which one F9 brings, or remove it (with Undo). Playtest (F6) uses them right away, without saving: F9 brings the first one. Saved worlds play with them, servers spawn them by model name, and joining players download them with the world.
- Servers can now bring their own vehicles to SARE worlds. A server resource lists glTF cars, trucks or vans under `addon_vehicles` in `resource.json` (the same fields as a world's `vehicles`); players download them when they join, find them in the car menu and scripts spawn them with `CreateVehicle("model", ...)` or `/car model`. Before, servers on SARE worlds could only use the world's own cars. Example: `server-data/resources/[examples]/sare_addon_vehicles`; see docs/native-mods.md.
- Servers: a built-in SQL database for roleplay data (players, money, jobs, inventories, owned cars). It is one SQLite file next to server.cfg, so there is nothing to install. Scripts use the oxmysql API that FiveM resources already use (`@oxmysql/lib/MySQL.lua`, `exports.oxmysql`), and a resource's `migrations/*.sql` files create its tables when it starts. MySQL/MariaDB is not supported yet. See docs/database.md.
- SARE Box and SARE RP Town now save characters (money, job, inventory, looks, cars) in the server database instead of `kvp/sarebox_core.json`. Existing servers lose nothing: on the first start the characters are copied over automatically, and the old KVP file stays as a backup.
- SARE RP Town: owned cars are saved in their own `player_vehicles` table (plate, model, colour, garage, in or out), in the same layout as QBCore. Cars bought before are moved there automatically. Premium Motors can sell custom glTF cars from a resource's `addon_vehicles` by their model name.
- Two new templates in Create: **Obstacle Course** (jump across coloured platforms over lava to a gold finish; touch the lava and you are back at the start; checkpoints time each run) and **Racing Track** (an oval road loop on a big field with timed checkpoints for cars and race results). Both are built from SARE's own shapes, CC0, made by `tools/make-studio-templates.py`.
- SARE Studio: File › Open world now shows your recent worlds first, and *Browse for a world folder…* opens a world from anywhere on your PC (it tells you if the folder is not a world).
- Worlds start empty. SARE's own worlds (every Studio world, content packs, Testbed) no longer drop a car next to the player at the start or when joining a server; F9 or the car menu still brings your car. San Andreas is unchanged.
- Build Mode is now called SARE Studio everywhere you see it: the editor, its window title (with * for unsaved changes), Back to Studio in playtest, and Edit in Studio in SARE Client.
- Every world now has a real player character. Worlds without their own characters (every new Studio world, Gameplay Sample, SARE Testbed) used a blocky stand-in; they now use SARE's default character: male and female bodies with hair, tops, trousers and shoes to pick and colour, and idle, walk, run, sit and fall animations (the CC0 set from SARE RP Town, built into SARE). Worlds can still bring their own `characters.glb`.
- SARE Studio: share your world. Workspace › Sharing has Author, Version and Licence (CC0, CC-BY, CC-BY-SA, CC-BY-NC, MIT or All rights reserved), *Use this view as cover* saves the viewport without panels as the world's card picture, and *Export world* packs the world into one ZIP with its SHA-256 and the ready-made entry for Discover's `community/worlds.json`. Export checks the world first and lists what to fix: no licence, author or cover, gameplay problems, missing models.
- Windows installer: download `SARE-Setup.exe`, double-click and click Install. SARE goes into `%LOCALAPPDATA%\SARE` without an administrator prompt, gets a desktop and Start menu shortcut, shows up in Settings › Apps for uninstalling, and keeps updating itself like before. Uninstalling keeps your own worlds and mods. Library › Content folder and the new Mods › Open mods folder button open the folders where content packs and mods go. The ZIPs are still there for Linux, macOS and anyone who prefers them. See docs/windows-installer.md.
- The launcher is now SARE Client, step 1: a sidebar (Home, Discover, Library, Servers, Friends, Messages, Profile, Create, Mods, Settings, Help) and a header with search and your player name. Library and Discover show every world on this PC as cards with Play (and Edit for Build Mode worlds); San Andreas is one of them. Create makes a new world and lists the worlds you can edit. Friends, Messages and Profile are honest about what is missing: SARE has no accounts yet, so there is no friends list or messaging. New look: Inter type, Phosphor icons and image-first world tiles; a content pack can ship its own `cover.png`, and Example Town and SARE RP Town now have one. Home shows a featured world and shelves, and every tile opens the world's own page with Play, Edit in Build Mode and its details. The bundled examples (Example Town, Gameplay Sample, SARE RP Town) are now templates in Create: pick one, or Blank world, and it is copied into a new world of your own and opened in Build Mode.
- SARE Client: a public server list. Servers now shows the community server list from the SARE repository (`community/servers.json`) with each server's live name, players, world and ping, asked straight from the server. Servers that do not answer are shown as Offline. Server owners add theirs with a pull request; the old relay browser still works next to it.
- Joining a server that plays on its own world now downloads that world for you (checked file by file, kept beside the mod cache, never in your own content folder) and restarts SARE in it. Before, you had to copy the world's folder by hand. Servers and players who host in a content pack share it automatically.
- Build Mode: setting the spawn is easier. *Set spawn* (Test ribbon, or Workspace in Properties) now waits for a click: click the ground or any object and players start there, facing the way the camera looks (right-click or Esc cancels). Or grab the green Spawn flag in the viewport and drag it where you want it. When the world has a Spawn point object, that object is what moves, since it decides where players start; before, *Set spawn* changed a spawn nobody used. Workspace says which Spawn point is in charge and can select it.
- Playing a world: R and falling off the edge now put you back at the world's spawn point (also in playtest), instead of a fixed spot or falling forever.
- Discover › From the community: install worlds other players share with one click. The list lives in the SARE repository (`community/worlds.json`); each world is checked against its SHA-256 before it is unpacked into your content folder, and a world of your own is never replaced.
- Friends: your own friend code (no account, no password), add friends by code, and see which friends are online, what they play and join their server. You only show up for friends who added you back, and servers never see the code. Online status needs a SARE directory; `sa-directory` is new and anyone can run one (docs/sare-directory.md). The official one runs at `https://sare-directory.onrender.com` and is used by default. `sa-directory` also runs on Render's free plan from the repository's `render.yaml`, or anywhere Docker runs.
- Build Mode: attributes and tags. Give any object or group values of your own (number, text, true/false, vector) and tags in its Properties. Scripts read and change them with `object:get`/`object:set`, check tags with `object:hasTag` and find every tagged object with `world.tagged`. A group's attributes and tags apply to everything inside it. Type `#tag` in the Explorer filter to find tagged objects.
- Build Mode: Test › Publish. Put the saved world on a SARE server folder and make it the world players join (server.cfg is updated); restart the server to play it.
- Build Mode: Test › Server. Start the world (saved or not) on a server on this computer with 1 to 4 player windows joined to it; the server's and players' messages show in Output, and Stop closes them all.
- Build Mode: physics. Untick *Anchored* on a part and it falls when the world is played, landing on the ground, objects or other parts (loose blocks stack). It falls the same for everyone on a server.
- Build Mode: command bar. A Lua line under Output runs against the world you are editing, with the world script API plus `selection()`: hide every lamp, paint the selection, set attributes, make copies. Each command is one undo step; Up and Down recall earlier ones.
- Build Mode: arranging. The arrow keys nudge the selection one grid step (Page Up/Down up and down). Model › Arrange lines the selection up with the last object selected (sides, middles, bottoms, tops) or spaces three or more evenly.
- SARE Studio: parked vehicles. Toolbox › Gameplay › Parked vehicle (or *+ Parked vehicle* on any object) puts one of the world's vehicles there, facing the arrow, with its own colour if you like. On a server the server creates it, so everyone sees the same vehicle and anyone can get in and drive; try it with Test › Server. Playtest and offline play do not show them yet.

Version 0.60.0:
- Build Mode: My Models. Save a model to My Models from its Properties (or right-click in the Explorer) and place it again from the Toolbox as often as you like. Copies stay linked: change one and press *Save to all copies*, and every copy gets the change while keeping its own place. *Revert* throws away a copy's changes and *Unlink* makes it an ordinary model. Saved models live in the world's `models/` folder; copies play like any other objects.

Version 0.59.0:
- Build Mode: models. *Group* (Ctrl+G) now makes the selection a model with a pivot of its own: move or turn the model and everything in it comes along, turning about the pivot. A click on any part of a model selects the whole model, Alt+click the object inside. Properties show the pivot's position and rotation and *Centre pivot*; untick *Model* to make a group a plain folder again. Objects keep their place when they move into or out of a model, and copies of a model are models too. Worlds without models still open in older SARE versions.

Version 0.58.0:
- Build Mode: build with parts. *Part* on the Home ribbon (or the Toolbox's new Parts category) places a block, ball, cylinder, wedge or corner wedge. Give it a size in metres, any colour (or one of 16 quick swatches), a material (Plastic, Smooth, Concrete, Wood, Brick, Tiles, Metal or Glass) and transparency in Properties. The Scale tool resizes a part from one side, like pulling out a wall. Select several parts to colour them all at once. Parts are solid when played, also on servers, and scripts can colour, move and copy them.

Version 0.57.0:
- Build Mode scripts can make copies of objects: `object:clone()` makes a copy where the object is, or at a position you give, and `copy:destroy()` removes it again. Drop crates, spawn targets, build a row of lamps or a pile of boxes while the world plays. Copies are solid, can be shown, hidden, moved and coloured like any object, and every player on a server sees the same ones. A world can have up to 200 copies at once, and they go away when the world starts again.
- New script example: Crate dropper. In the sample world, the bell now leaves a copy of the signal crate each time it rings.

Version 0.56.0:
- Build Mode: give your world a look. Lighting → Look has Classic, Natural, Vivid, Cinematic, Sunset, Cold night, Dreamy and Noir, and *Adjust the look* fine-tunes exposure, contrast, colour, warmth, glow and dark corners. Every player sees the world in its look, on top of their own picture settings, so it costs nothing extra on slower PCs.
- Lamps in Build Mode worlds now really light their surroundings at night: walls, ground, cars and people near a lamp catch its warm (or any colour's) light, softly fading out, instead of only a painted pool on the ground. Lamps on objects that scripts move or hide go along.
- New graphics setting, Lamp lighting (on by default): turn it off on a slower graphics card to get the painted pools back. The light editor graphics turn it off too.

Version 0.55.0:
- Build Mode: world scripts. Give any object (or the whole world) a Lua script and make your world do what you want: doors with timers, lifts, sliding doors, spinning things, scores, welcome messages, race results, day and night switches. Scripts react to trigger zones, E, checkpoints, finishes and players joining or leaving, and they show, hide and move objects, send messages, teleport players and set the time and weather.
- Moving objects carry their collision along, and players standing on one ride with it.
- Scripts can colour objects (`object.color = rgb(1, 0.2, 0.1)`): traffic lights, team colours, a button that lights up. Everyone sees the same colours.
- Scripts can put text on screen for one player or everyone (`player:hud`, `world.hud`): scores, timers, rounds. Everyone's lines reach players who join later too.
- *Script* on the Home ribbon adds a script and opens the new script editor: Lua is coloured and checked as you type (the line with an error is underlined), with examples to start from and a short API help. The Explorer lists scripts under their objects and on its Scripts page; print and errors show in Output while you play.
- Scripts run the same in Play (F5), from the launcher and on servers. A server runs them once per world instance, so every player sees the same doors and lifts, also players who join later; messages and teleports stay personal.
- Scripts are sandboxed: no files or programs, 16 MiB of memory, and a script that runs too long without wait() is stopped (even if it tries to catch that), so a broken script cannot freeze the game or a server.
- Gameplay Sample has a bell that hides a crate for a moment, a lift that goes up and down, and race results for the checkpoint course.

Version 0.54.0:
- Build Mode has a new layout that works like the building editors many creators already know: a ribbon with Home, Model, Test and View tabs, the Toolbox on the left, the Explorer (with Workspace and Lighting) above the Properties on the right, and Output at the bottom. Insert a Part with one click, copy, cut and paste objects, and use Ctrl+1 to Ctrl+4 for the tools and F5 to play. Docks can be closed and opened again from the View tab.
- Servers: `world_reset [instance]` in the console (and `ResetWorldInstance` for scripts) puts a Build Mode world instance back as it starts: doors, hour and weather.
- Build Mode: interactions can work from a vehicle (tick *Works from a vehicle*): drivers press E there. Teleports now take a driver's car along (damage and all) when it fits at the destination. Servers check it too.
- Build Mode terrain: paint it with Grass, Dirt, Sand, Rock or Snow (the new Paint brush, softly blended), and cut holes for cave and tunnel entrances (the Hole brush). Painting over a hole fills it. Holes are open when played, also on servers.
- Build Mode: roads along points. Place *Road along points* (Roads), drag its points in the world or click to draw more, and it follows a smooth curve with lines and kerbs, climbing to each point's height. Click its first point (or tick *Closed loop*) to join the end to the start for a ring road or track. It is solid when played, also on servers.
- Build Mode: Import on the ribbon (and File → Import model) opens your system's file picker for .glb models.
- Build Mode: a selected group, or several selected objects, now turns and scales as one with the gizmo, about the middle of the selection, instead of every object turning in place.
- Build Mode runs on slower computers: the new Light editor graphics (View → Performance) draw without shadows, reflections or bloom, at two thirds resolution and at most 30 FPS, which draws less than half the pixels, half as often, without the shadow pass, and used clearly less CPU on our test PC (testing on slower hardware is still pending). It turns on by itself on integrated graphics; playtesting keeps your own graphics settings. Traffic and pedestrians no longer run while you edit.
- Build Mode: worlds can now have gameplay. Select any object and give it a behaviour in the Properties panel: a trigger zone, an interaction (press E), a checkpoint or a spawn point. Behaviours run actions: show a message, teleport the player, show, hide or toggle an object, and set the time or the weather.
- New Gameplay category in the Toolbox: a door that opens with E, a door to another place, a teleport pad, a destination point, a spawn point, a trigger zone, an interaction point and checkpoints that number themselves. Drop one in and it works.
- Checkpoints make a timed course: the first starts the clock, the last shows your time.
- The viewport shows every zone with a label and where teleports lead. The new Collision view outlines solid objects in cyan and objects without collision in red.
- World settings have a weather (clear, cloudy, rain, fog), and worlds played from the launcher now use the world's time of day and weather too.
- Playtest runs it all: walk into zones, press E at doors, and go back to the editor with F6 as before.
- New sample world, Gameplay Sample (content/gameplay-sample), with every behaviour in one place. No game files needed.
- Everything also works when the world is played from the launcher, including doors that open and close.
- Multiplayer worlds: host a Build Mode world (`sets content_pack <id>` with the pack in the server's `content/` folder) and the server runs its gameplay for everyone. A door one player opens is open for all, also for players who join later; time and weather are shared; messages, teleports and checkpoint times stay personal. The server checks that a player really stands at what they use, and each instance (routing bucket) has its own doors.
- Lights: give any object a light (colour, glow size, ground light radius) that glows from dusk to dawn like SARE's street lamps; lamp posts come with one. World settings add fog density, sky colour and brightness. Lights do not light other objects yet.
- Terrain: place Terrain 64 m and shape it with the new Sculpt tool (T): raise, lower, smooth and flatten with a brush, one undo step per stroke. It is solid and plays everywhere, also on servers.
- Explorer: drag objects to reorder them and to move them in and out of groups. With several objects selected, show, hide, lock, switch collision, reset or drop them all at once. Teleports without a destination offer "New destination here".
- Server scripts: new events `sare:zoneEnter`, `sare:zoneLeave`, `sare:objectUsed`, `sare:checkpoint` and `sare:raceFinished`, and natives `SetWorldObjectVisible`, `IsWorldObjectVisible`, `GetWorldObjectByName`, `SetWorldHour` and `SetWorldWeather`.

Version 0.53.0:
- RP servers: police, EMS, mechanic and taxi are now each their own resource (sare_job_police, sare_job_ems, sare_job_mechanic, sare_job_taxi) with their own config.lua: the job and grades, `Config.Locations` as `vector4(...)`, gear, work vehicle and rules like fines and jail time. Change one job without touching the others.
- sare_rp_jobs is now the shared job tools: City Hall job centre, `/911` and `/call`, bills, duty menus, locker gear and the F2 menu. Any job, also your own, adds its calls, bills and F2 actions with exports (`AddService`, `AllowBills`, `AddJobAction`, `DutyMenu`, `Gear`).
- `/call` lists the services the running jobs offer.

Version 0.52.0:
- New for creators: sa-mcp, a bridge for AI assistants. Add it to Claude Desktop, Claude Code, Cursor or any app that supports MCP, and the assistant can build Build Mode worlds (place, move and delete objects, set the spawn) and write Lua resources for your server. It only touches your content and resources folders, checks Lua for syntax errors before saving, and gives the assistant SARE's guides and the exact list of Lua functions SARE has. For now, build it with `cargo build --release -p sa-mcp`; see docs/ai-creators.md.
- The launcher's updater accepts sa-mcp in future client packages.

Version 0.51.0:
- RP servers: a custom job is now one resource folder, the FiveM way. `exports.sarebox:AddJob` adds the job (like QBCore), `exports.sare_rp_core:AddPlace` puts its points on the map with an `onUse` function for the H key, and `AddOpenJob` lists it at City Hall. No core files to edit.
- SARE RP Town has a new example job, Courier: go on duty at the warehouse, load a package, deliver it to a house and get paid. `python tools/new-resource.py <name> --type rp-job` copies it as the start of your own job.
- Build Mode: Copy position in the Inspector copies the selected object's spot as `vector4(x, y, z, heading)` in world coordinates, ready to paste into a job's `Config.Locations`. `/coords` on RP servers prints the same.
- Players keep a custom job when its resource starts after they joined, or after `restart sarebox_core`.

Version 0.50.3:
- Build Mode uses far less of your PC. The editor used to redraw the whole world as fast as the screen allowed, even when nothing moved. It now draws at most 60 frames a second while you work, slows to 2 frames a second when you stop, and to 1 when SARE is in the background or minimised. Clicks and keys still answer at once. Playtest (F6) runs like the game, with your normal frame rate settings. In our test with nothing happening on screen, Build Mode used about 14 times less CPU.

Version 0.50.2:
- Servers on a content pack now take players there. A server with `sets content_pack <id>` in server.cfg (the SARE RP Town template has it) tells joining players its world, and SARE restarts itself in that pack and joins, even if you started on San Andreas. If the pack is missing, SARE says which one to copy into content/.
- A player hosting from the game while in a content pack tells joiners the same way.

Version 0.50.1:
- Fixed: SARE stopped while loading San Andreas with "ENEX record: interior portal has invalid heading". The original map files store some door headings as several full turns (LAn.ipl, SFe.ipl and more); they now load, and one odd entrance can no longer stop the whole map. This broke free roam, joining and hosting with the San Andreas installation.
- Fixed: joining or hosting while playing a content pack (for example SARE RP Town) failed, because multiplayer still tried to load San Andreas files. The session now runs in the content pack you are in.
- Fixed: Direct connect to 0.0.0.0:7777 (the address a server listens on) never connected. It now means this computer, like 127.0.0.1.
- Interior names shown when entering a door are the real names from the map file.
- Multiplayer errors (could not prepare, could not start, disconnected) are now written to sare-runtime.log too.

Version 0.50.0:
- Build Mode: File → New world (Ctrl+N) and File → Open world (Ctrl+O) right inside the editor, no trip back to the launcher. SARE restarts on the other world in a few seconds, and asks first if you have unsaved changes.

Version 0.49.0:
- Build Mode: the Asset Browser shows a picture of every model, so you can see what you are placing. Pictures are made on your PC, also for your own .glb files.
- Build Mode: drag a model from the Asset Browser straight into the world.
- Build Mode: placing keeps going, so a row of trees or walls is one click each. Right-click or Esc stops.
- Build Mode: drag .glb models from your file explorer onto the SARE window to add them to your world. Importing the same model twice no longer fails, and a different model with the same file name gets a numbered name.
- Fixed: Build Mode started from the launcher hid and locked the mouse pointer, so the editor could not be used. The editor now always keeps the mouse free (only Playtest takes it).
- The creator handbook (docs/MODDING.md) now starts worlds with Build Mode, no Blender needed.

Version 0.48.0:
- New: Build Mode, a world editor inside SARE. Make a world with no game files: on the launcher's Home page type a name and press Create world, or press Edit next to any content pack.
- Place built-in shapes (ground, roads, walls, stairs, ramps, houses, trees, crates and more), models from any content pack, or your own .glb files (File, Import model).
- Move, rotate and scale with gizmos or exact numbers, with grid and angle snapping. Undo and redo everything.
- World Outliner: rename, group, hide, lock and search objects. Inspector: transform, visibility, collision, spawn point and time of day.
- Save writes a normal content pack (content.json + layout.json), so the world plays from the launcher and can be shared as a folder. Unsaved work is autosaved and offered back after a crash.
- Playtest (F6) walks the world right away and F6 brings you back to the editor, with nothing lost.
- Command line: sa-runtime --build <pack id or folder> or --build new:<Name>. Guide: docs/build-mode.md.

Build Mode was tested with automated tests and on a software renderer (Linux, virtual screen); not yet on Windows GPUs.

Version 0.47.1:
- The client download now includes the content packs (content/sare-rp-town and content/example-town), so SARE RP Town runs straight from the ZIP. Start it from the launcher's home page, or join an RP server by picking World: SARE RP Town on the Servers page.
- Fixed: SARE RP Town's map was not drawn (empty grey world). Two parts of the map shared one texture and the second one failed to upload. If the map ever fails to load now, a red message says so on screen.
- sa-runtime writes sare-runtime.log beside itself: the content pack, every model it loaded or skipped (with the reason) and the triangle counts.
- Launcher log times are readable (UTC), and an unreachable relay is logged once in plain words instead of on every retry.
- Older launchers cannot install this update automatically (they do not know the new content folder). Download this ZIP once by hand; later updates work again.

The world fix was checked on a software renderer (Linux); not yet on Windows GPUs.

Version 0.47.0:
- New server template: SARE RP Town (sv_template sare-rp), a roleplay server on its own map. No GTA files needed.
- The map, content/sare-rp-town, is made in Blender by a script: police station with cells, hospital, bank and ATMs, 24/7 shop, gas station, City Hall, car dealer, mechanic, public garage, taxi depot, houses and apartments.
- RP scripts on top of SARE Box: character IDs, bank and ATMs, inventory and shops, police (duty, fines, cuffs, search, jail), EMS, taxi and mechanic jobs, /911 dispatch, bills, a car dealer and garage, /me /do /ooc and more, and admin tools.
- Players join with: sa-runtime --content sare-rp-town --join <address>:7777. See server-data/resources/[sare-rp]/README.md.
- Content packs can have customisable characters: male and female bodies, skin, hair style and colour, top, trousers and shoes. RP Town has a look creator on first join and a clothes shop. Everyone sees your look.
- Content packs can have their own cars. RP Town has nine: compact, sedan, pickup, SUV, sports car, police, ambulance, taxi and tow truck, with paint colours.
- Server cars can now be driven: press F next to one. The server decides who may drive it (owners, on-duty jobs), and everyone sees it move. The dealer asks for a colour.

The RP scripts, characters and cars passed automated tests and a headless check. Not tried yet with real players on a VPS or on a real screen.

Version 0.46.0:
- Mods: props and buildings can now be .glb files straight from Blender, no RenderWare tools needed. Use "model": "bench.glb" in mod.json. Textures come inside the file, and COL_/NOCOL_ object names choose what is solid, just like content packs.
- Servers can share .glb mod files with players.
- New creator handbook (docs/MODDING.md) with tutorials, and starter templates: tools/new-resource.py --type prop makes a working .glb prop, --type world a working world.

Version 0.45.0:
- Play without GTA San Andreas: Home → Play SARE Testbed opens a small built-in test world where you can walk, jump and drive SARE Kart (F9). No game files are needed or read.
- Content packs: make your own world in Blender, export it as .glb and put it in the new content/ folder. The launcher shows a button for every pack, and it runs without San Andreas too. Copy content/example-town from GitHub to try one, and read docs/content-packs.md to make your own.
- Mods: classic GTA SA mods (DFF/TXD/COL/IFP, IDE, IPL and ENEX doors) can be converted with tools/import-gta-sa.py, and custom map doors open with E.
- Servers: routing buckets (separate instances of the world) and script-created vehicles, peds and objects with FiveM-style functions such as CreateVehicle and DeleteEntity.

The content packs and the testbed passed automated tests and a rendered check on Linux. They still need a try on a real Windows PC.

Version 0.44.1:
- Fixed a crash during police chases when a police car backing up drove back onto the road.

Version 0.44.0:
- Police: patrol cars from your own install (LSPD, SFPD, LVPD and the country sheriff) now drive around among the traffic. Crimes they see give you wanted stars: shooting, punching or killing people, wrecking cars, stealing cars and anything you do to the police. Really bad crimes get reported even when no cop sees them.
- With stars, police cars come after you with flashing lights and sirens. More stars send more cars, up to four. Up close the officers get out and run at you. If one grabs you on foot, or while your car is standing still, you are BUSTED and wake up outside the nearest police station.
- Stay out of every cop's sight and your stars flash, then drop one at a time.
- Online, other players see your police cars with their lights on, and the player list shows who is wanted.
- Turn it off in Settings → Gameplay → Police.

The police passed automated tests. The chase, the station spots and the siren still need a check on a real install.

Version 0.43.0:
- Tyre smoke: burnouts and hard drifts now leave clouds of tyre smoke that rise and drift away.
- 3D car physics: a car stuck on its side or roof can be rocked back onto its wheels. Hold A or D (or push the stick) while it lies still.

Version 0.42.1:
- 3D car physics: cars drive up kerbs, steps and the small edges between road pieces again instead of stopping as if at a wall, and they have the grip to climb steep hills.

Version 0.42.0:
- New SARE look: a plain SARE logo and title font replace the old gothic "SA" icon and lettering in the launcher and menus. The launcher's About page now says SARE is an unofficial fan project and needs your own copy of the game.
- The launcher and server updaters are ready for the project's new GitHub name (SARE). Updates keep working before and after the rename.

Version 0.41.0:
- New experimental 3D car physics (Settings → Gameplay → Car physics → 3D). Your car is now a full body on four springs. It rolls down hills and slows on climbs, slides along walls and bounces off instead of stopping dead, leans and dives on its suspension, and can tip over and land on its roof. Classic stays the default while we tune it, so please try 3D and tell us how it feels.

Version 0.40.1:
- MTA maps: scaled objects no longer get scaled collision. MTA only scales how an object looks, so maps that blow up small props into big decoration (bushes, plants, rocks) no longer leave giant invisible walls. Objects at scale 0, which MTA maps use as invisible walls and floors, are solid again.

Version 0.40.0:
- MTA map pickups: nitro, repair and vehicle change pickups from MTA race maps now work. Drive through one to take it. Nitro fills a 10 second tank that burns while you hold fire or left Ctrl, repair fixes your car, and vehicle change swaps your car for the map's chosen model without stopping. Works in single player and on servers.

Pickups passed automated tests. Pickup markers and the nitro feel still need a check on a real install.

Version 0.39.1:
- MTA map objects marked `collisions="false"` (decoration you are meant to drive through) no longer act as invisible walls.

Version 0.39.0:
- MTA maps get their own models: SARE reads the model replacements in an MTA map's scripts as text (it never runs them), so custom roads, ramps and props show up instead of the original objects.
- Scaled MTA objects now appear at their size, and broken or invisible objects are skipped one by one instead of stopping the whole map.
- `/spawns` in chat lists the spawn points of loaded MTA maps, and `/spawns 1` takes you there. Many MTA maps are built out at sea, away from the normal roads.

Tested against a real MTA DM map (10,566 objects, 31 script models, 6 spawn points) in automated tests. In-game look and rotations still need a check on a real install.

Version 0.38.0:
- MTA:SA maps: unzip a downloaded MTA map resource (the folder with `meta.xml`) into `mods/` and it loads on the next start, no conversion needed. Its objects are placed, and its `removeWorldObject` entries remove the original buildings they name. Native resources can also list `.map` files with `"mta_maps"`. Works in single player, and servers share the map file with joining players like other resource files. Vehicles, spawn points, markers, object scale and Lua scripts in MTA maps are not loaded yet.
- The launcher now creates the `mods/` folder next to itself if it is missing.

MTA map loading passed automated tests. Object rotations still need a check against a real MTA map on a real install.

Version 0.37.0:
- Air control: in mid-air, the Up/Down arrows (or numpad 8/2) tip the car's nose down or up, A/D turn it, and Space + A/D roll it. On a controller, use the left stick, and LB + stick to roll.
- Burnouts: hold W + S (RT + LT on a controller) while standing still. The wheels spin, the engine revs and the car leaves tyre marks. Steer to pivot on the spot, and let go of the brake to launch.

Version 0.36.1:
- Lighter, quicker car handling: the wheels turn faster, cars keep more steering at speed, grip is higher and bodies turn in sooner, so driving is closer to the original game's easy feel. Nose-heavy cars such as the Taxi now run wide at full lock instead of spinning.

Version 0.36.0:
- New clean-room car handling read from your own handling.cfg: each car's top speed, pull, engine lag, grip, drive layout, brake balance and weight now shape how it drives. Rear-drive muscle cars step out under power, trucks and the Rhino are slow to answer, supercars stay planted, handbrake turns swing harder, and steering into a slide catches it. Steering also turns a car a little in mid-air.

The new handling passed automated driving tests. It still needs a feel check on a real install.

Version 0.35.1:
- Cars drive with SARE's own handling model again. The vehicle code added on 25 October was withdrawn because it was built from decompiled game code, which SARE does not use. Per-car handling is still read from your own handling.cfg. A new clean-room handling model follows in the next update.

Version 0.35.0:
- Optional temporal anti-aliasing (Graphics menu, off by default): smoother edges and less shimmer, and the groundwork for FSR 3 and DLSS.
- Trailer camera: `--trailer` flies ten scripted shots across the map; `--trailer-record <folder>` saves them as 60 FPS MP4 clips through ffmpeg. See `docs/trailer.md`.

Temporal anti-aliasing passed a GPU shader test on a software renderer; in-game image quality and the trailer shots still need checking on a real install.

Version 0.34.1:
- Joining or hosting a session while the first map area is still loading no longer drops that session's collision and water.
- Faster area streaming: a texture shared by solid and transparent surfaces is decoded once instead of twice.
- World streaming from 19 October: the first area loads in the background, identical textures upload once, and curbs, short stairs and small drops are easier to walk over.

See `docs/review-2026-10-19.md`. GPU and original-map gameplay checks for these fixes are still pending.

Version 0.34.0:
- A consistent native interface across the launcher, main menu, pause menus and gameplay HUD.
- Original sunset artwork, clearer navigation and compact clock, ammo and session status.
- Responsive pause tabs and title actions, with zone notices kept clear of the speedometer.
- Built-in interface text is in English. Custom local launcher artwork remains supported.

See `docs/native-ui-refresh.md` for actual native previews and validation limits.

Version 0.33.2:
- Missing texture dictionaries no longer remove otherwise valid world models and collision.
- Transparent surfaces no longer disable depth writes or fallback collision for opaque surfaces sharing the same texture.

See `docs/bug-audit-2026-10-18.md` for the reproduced cases, tests and Ponytail Review.
Original-map and GPU verification remain pending.

Version 0.33.1:
- Fixed on-foot movement getting blocked by walkable slopes and ramp-to-flat seams.
- Prevented overlapping detail and coarser terrain models in nested IPL LOD chains.

Regression tests cover generated slopes, real head-clearance blockers and overlapping
terrain levels. The reported original-map locations still need in-game verification;
this is not a claim that every collision or texture-flicker issue is resolved.

Players: download the Windows, Linux, Apple Silicon macOS or Intel macOS ZIP and extract
into a separate writable folder.
Run `sa-launcher.exe` (Linux/macOS: `./sa-launcher`). Your own original PC San Andreas
installation is required; no original game assets are included.

This launcher checks for tested client updates automatically. Updates wait until
the game closes, verify package/file hashes and keep user settings, saves, cache,
local mods and the original game installation. Automatic updates can be disabled
under Settings → Client updates. Development repo builds continue to use Git/Cargo.

These are experimental community builds, not signed commercial releases.

Server hosts: download `SARE-server-windows.zip` or `SARE-server-linux.zip`, a
FiveM-style dedicated server with binaries in `server/` and your configuration in
`server-data/`. Started with start-server.cmd/.sh it updates itself from new
releases while no players are online. See docs/server-package.md.

SARE Box servers: player licenses are now signed per server (`server.key`).
Copy `server-data/resources/[sarebox]/` from the new server ZIP over yours,
then re-add admins with their new license (`/id`). Old characters move to the
new licenses with `sarebox_migrate`; see docs/sarebox.md. Players need this
client version to keep a saved character.

Map and radar work like GTA V: the radar is a rectangle in the bottom-left
corner that zooms out the faster you drive and keeps you low, so more of the
road ahead shows. The pause map (M) can be dragged and zoomed, has a legend,
and right-click places a waypoint with a GPS route along the roads. Server
scripts can place blips with GPS routes; the SARE Box taxi job uses them.

macOS packages are unsigned executables without an app bundle or notarization.
