-- SARE RP settings, shared by the server and the players' game.
-- Change prices, items and jobs here, then `restart sarebox_core` (which
-- restarts every RP resource) or restart the resource you changed.
RPConfig = {}

-- How close (metres) a player must stand to a location to use it.
RPConfig.InteractRadius = 2.5
-- Key for "use what is in front of me" (one of the keys SARE lets scripts bind).
RPConfig.InteractKey = 'H'
RPConfig.InventoryKey = 'K'
RPConfig.JobMenuKey = 'F2'

-- What each location in locations.lua is. `job` limits it to that job,
-- `duty` also to players on duty, `driving` to players in a vehicle. Job places (police station, hospital,
-- workshop, taxi depot) are in each job's own resource (sare_job_*), which
-- adds them with exports.sare_rp_core:AddPlace.
RPConfig.Places = {
  bank = { label = 'Bank', blip = 'Bank', colour = 2 },
  atms = { label = 'ATM' },
  shop_247 = { label = '24/7 shop', blip = '24/7', colour = 47 },
  shop_gas = { label = 'Gas station shop', blip = 'Gas station', colour = 47 },
  city_hall = { label = 'City Hall', blip = 'City Hall', colour = 0 },
  dealer = { label = 'Premium Motors', blip = 'Car dealer', colour = 27 },
  garage = { label = 'Public garage', blip = 'Garage', colour = 27 },
  garage_spawn = { label = 'Put your car in the garage', driving = true, radius = 6.0 },
  clothes = { label = 'Clothes shop', blip = 'Clothes', colour = 8 },
}

-- The city guide (F1 > City guide, or /guide): what a new player wants to
-- know. Picking a line with a `place` shows the way there.
RPConfig.Guide = {
  { title = 'Buy a car', place = 'dealer', text = 'Premium Motors. You start with enough in the bank for a Compact.' },
  { title = 'Take out or put away your car', place = 'garage', text = 'Public garage. Your parked car is a blue dot on the map.' },
  { title = 'Get a job', place = 'city_hall', text = 'City Hall. Then go on duty where the job is and get a work vehicle.' },
  { title = 'Get cash', place = 'atms', text = 'The nearest cash machine' },
  { title = 'Buy food and a phone', place = 'shop_247', text = '24/7 shop' },
  { title = 'Change clothes', place = 'clothes', text = 'Clothes shop' },
  { title = 'Keys', text = 'H use a place, F car, K inventory, F1 player menu, F2 job menu, T chat, M map' },
}

-- Items for the inventory and the shops. `weight` in grams.
RPConfig.MaxWeight = 30000
RPConfig.Items = {
  water = { label = 'Water', weight = 500, use = 'drinks some water' },
  coffee = { label = 'Coffee', weight = 300, use = 'sips a hot coffee' },
  sandwich = { label = 'Sandwich', weight = 300, use = 'eats a sandwich' },
  donut = { label = 'Donut', weight = 150, use = 'eats a donut' },
  bandage = { label = 'Bandage', weight = 100, use = 'wraps a bandage around the wound' },
  phone = { label = 'Phone', weight = 200, use = 'phone' },
  radio = { label = 'Radio', weight = 400, use = 'speaks into the radio' },
  repairkit = { label = 'Repair kit', weight = 2500, use = 'opens a repair kit and gets to work' },
  lockpick = { label = 'Lockpick', weight = 100, use = 'fiddles with a lockpick', illegal = true },
  handcuffs = { label = 'Handcuffs', weight = 500 },
  medkit = { label = 'Medkit', weight = 1500, use = 'opens a medkit' },
  fuelcan = { label = 'Fuel can', weight = 4000, use = 'pours fuel into the tank' },
}

-- What each shop sells, and for how much (whole dollars).
RPConfig.Shops = {
  shop_247 = {
    { item = 'water', price = 2 }, { item = 'coffee', price = 3 }, { item = 'sandwich', price = 6 },
    { item = 'donut', price = 2 }, { item = 'bandage', price = 15 }, { item = 'phone', price = 250 },
    { item = 'lockpick', price = 80 },
  },
  shop_gas = {
    { item = 'water', price = 3 }, { item = 'coffee', price = 4 }, { item = 'sandwich', price = 7 },
    { item = 'fuelcan', price = 40 }, { item = 'repairkit', price = 300 },
  },
}

-- Jobs anyone can take at City Hall. Job resources add theirs with
-- exports.sare_rp_core:AddOpenJob (Config.OpenToAll in their config.lua).
-- Police and EMS are hired by an admin: /setjob <id> police 0
RPConfig.OpenJobs = { 'unemployed' }

-- Vehicles. Models are the SARE RP Town content pack's vehicles (see
-- content/sare-rp-town/content.json); with your own San Andreas copy you
-- can also use SA model names (`infernus`).
RPConfig.Dealer = {
  { model = 'compact', label = 'Compact', price = 4500 },
  { model = 'sedan', label = 'Sedan', price = 9000 },
  { model = 'pickup', label = 'Pickup', price = 14000 },
  { model = 'suv', label = 'SUV', price = 16500 },
  { model = 'sports', label = 'Sports car', price = 42000 },
}
-- Paint the dealer offers (sRGB).
RPConfig.CarColours = {
  { label = 'Midnight black', rgb = { 25, 25, 30 } }, { label = 'Arctic white', rgb = { 235, 235, 235 } },
  { label = 'Silver', rgb = { 170, 172, 178 } }, { label = 'Ocean blue', rgb = { 50, 90, 170 } },
  { label = 'Racing red', rgb = { 190, 35, 35 } }, { label = 'Forest green', rgb = { 40, 105, 60 } },
  { label = 'Sunset orange', rgb = { 230, 120, 30 } }, { label = 'Canary yellow', rgb = { 240, 200, 40 } },
  { label = 'Plum', rgb = { 105, 50, 120 } }, { label = 'Sand', rgb = { 200, 180, 140 } },
}
-- What the character creator and the clothes shop offer: the styles of SARE's
-- people (native/assets/characters/sare-default.glb), numbered from 0. Lists
-- with [0] and [1] are for the male and the female body.
RPConfig.Looks = {
  bodies = { 'Male', 'Female' },
  face = {
    [0] = { 'Adam', 'Marcus', 'Kenji', 'Walter', 'Darius', 'Wei', 'Erik', 'Samuel' },
    [1] = { 'Emma', 'Naomi', 'Yuki', 'Margaret', 'Denise', 'Lin', 'Ingrid', 'Teresa' },
  },
  hair = { 'Buzz cut', 'Short', 'Quiff', 'Long', 'Ponytail', 'Afro', 'Bun', 'Bob', 'Braid', 'Side parting',
    'Fringe', 'Blunt bob', 'Wild', 'Curled bob' },
  top = {
    [0] = { 'T-shirt', 'Long sleeve', 'Sweater', 'Tank top', 'Field jacket', 'Black suit jacket', 'Denim shirt',
      'Striped shirt', 'Navy suit jacket', 'Double-breasted jacket', 'Dinner jacket', 'Dungarees',
      'Police shirt', 'Paramedic shirt', 'Work overalls' },
    [1] = { 'T-shirt', 'Long sleeve', 'Sweater', 'Sports top', 'Field jacket', 'Black suit jacket', 'Striped shirt',
      'Dress suit', 'Suit jacket and tie', 'Shift dress', 'Tiered dress', 'Halter dress', 'Cut-out dress',
      'Camisole dress', 'Dungarees', 'Denim shirt', 'Police shirt', 'Paramedic shirt', 'Work overalls' },
  },
  pants = {
    [0] = { 'Jeans', 'Shorts', 'Chinos', 'Black suit trousers', 'Grey jeans', 'Navy suit trousers',
      'Double-breasted trousers', 'Dungarees', 'Uniform trousers', 'Paramedic trousers', 'Work overalls' },
    [1] = { 'Jeans', 'Denim shorts', 'Leggings', 'Skirt', 'Black suit trousers', 'Tight shorts',
      'Suit trousers', 'Grey jeans', 'Dungarees', 'Uniform trousers', 'Paramedic trousers', 'Work overalls' },
  },
  shoes = { 'Trainers', 'Black shoes', 'Dress shoes', 'Brown shoes', 'Blue trainers', 'Outdoor shoes', 'Barefoot' },
  -- Whole sets of clothes. The first entry is the mix-and-match look above;
  -- entry N is the character file's `<body>.outfit.N`.
  outfits = {
    [0] = { 'Own style', 'Casual', 'Police', 'Mechanic', 'Paramedic', 'Business' },
    [1] = { 'Own style', 'Casual', 'Paramedic', 'Business', 'Police', 'Mechanic' },
  },
  hairColours = {
    { label = 'Black', rgb = { 22, 20, 18 } }, { label = 'Dark brown', rgb = { 58, 40, 28 } },
    { label = 'Brown', rgb = { 100, 65, 40 } }, { label = 'Auburn', rgb = { 130, 55, 30 } },
    { label = 'Blonde', rgb = { 215, 180, 110 } }, { label = 'Grey', rgb = { 150, 150, 150 } },
    { label = 'Red', rgb = { 170, 50, 30 } }, { label = 'Blue', rgb = { 60, 90, 200 } },
    { label = 'Pink', rgb = { 220, 110, 170 } },
  },
  colours = {
    { label = 'Black', rgb = { 28, 28, 32 } }, { label = 'White', rgb = { 235, 235, 235 } },
    { label = 'Grey', rgb = { 130, 130, 135 } }, { label = 'Navy', rgb = { 35, 50, 90 } },
    { label = 'Blue', rgb = { 60, 110, 190 } }, { label = 'Denim', rgb = { 52, 62, 84 } },
    { label = 'Red', rgb = { 180, 40, 40 } }, { label = 'Green', rgb = { 50, 120, 60 } },
    { label = 'Yellow', rgb = { 230, 190, 50 } }, { label = 'Brown', rgb = { 110, 75, 45 } },
    { label = 'Khaki', rgb = { 170, 155, 110 } }, { label = 'Pink', rgb = { 220, 120, 160 } },
    { label = 'Purple', rgb = { 110, 60, 150 } }, { label = 'Orange', rgb = { 220, 120, 40 } },
  },
}

RPConfig.Prices = {
  identityChange = 250,
  advert = 50,
  clothes = 120,
}

-- Chat ranges in metres.
RPConfig.Chat = { say = 15.0, me = 20.0, shout = 35.0 }

