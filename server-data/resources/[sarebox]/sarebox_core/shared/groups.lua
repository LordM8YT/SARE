-- Groups: the job and gang a player has, as { [name] = grade }.

-- Does a player with `groups` match `filter`? One name ('police'), a list of
-- names (any of them), or names with the lowest grade ({ police = 2 }).
function MatchesGroup(groups, filter)
  if type(filter) == 'string' then return groups[filter] ~= nil end
  if type(filter) ~= 'table' then return false end
  for key, value in pairs(filter) do
    if type(key) == 'number' then
      if groups[value] then return true end
    elseif groups[key] and groups[key] >= (tonumber(value) or 0) then
      return true
    end
  end
  return false
end

function GroupsOf(data)
  local groups = {}
  if data and data.job then groups[data.job.name] = data.job.grade.level end
  if data and data.gang and data.gang.name ~= 'none' then groups[data.gang.name] = data.gang.grade.level end
  return groups
end
