--[[ CitySetup: run once in Roblox Studio's Command Bar (View > Command Bar), after importing
     City_1 .. City_4 and Clouds with File > Import 3D.

     It puts every imported part back on its own spot and size, anchors it, adds the sea, the sky light
     and a spawn point on the road. Running it again is safe: it only moves things back into place.
     Made by build_roblox.py, do not edit the numbers by hand. ]]

local P = --PLACEMENT--

local Lighting = game:GetService("Lighting")
local missing = {}

local function findModel(name)
	local m = workspace:FindFirstChild(name, true)
	if m and m:IsA("Model") then return m end
	return nil
end

-- which piece of the city is this part? (Studio may add something to the name, like ".001")
local function partKey(part, model, parts)
	local inst = part
	while inst and inst ~= model do
		if parts[inst.Name] then return inst.Name end
		local m = string.match(inst.Name, "^(%a+_%d+)")
		if m and parts[m] then return m end
		inst = inst.Parent
	end
	return nil
end

local placed, lost = 0, {}
for _, name in ipairs({ "City_1", "City_2", "City_3", "City_4", "Clouds" }) do
	local model = findModel(name)
	local want = P[name]
	if not model then
		table.insert(missing, name)
	else
		local isCloud = name == "Clouds"
		for _, d in ipairs(model:GetDescendants()) do
			if d:IsA("BasePart") then
				d.Anchored = true
				d.CanCollide = not isCloud
				d.CanTouch = not isCloud
				d.CastShadow = not isCloud
				if isCloud then d.Transparency = 0.12 end
				-- put every part on its own exact spot and size, whatever the import did to it
				local key = partKey(d, model, want.parts)
				if key then
					local spot = want.parts[key]
					d.Size = spot[2]
					d.CFrame = CFrame.new(spot[1])
					placed += 1
					-- collision: road markings are paint, you walk over them; the ground and the
					-- buildings get their real shape instead of a rough box (the box blocked the street)
					if isCloud or string.match(key, "^Line") then
						d.CanCollide = false
						d.CanQuery = false
					else
						d.CanCollide = true
						d.CollisionFidelity = Enum.CollisionFidelity.PreciseConvexDecomposition
					end
				else
					table.insert(lost, name .. "/" .. d:GetFullName())
				end
			end
		end
		model.Parent = workspace
	end
end
print("CitySetup: put " .. placed .. " parts in place, with exact collision.")
if #lost > 0 then
	warn("CitySetup: could not tell where these go: " .. table.concat(lost, ", "))
end

-- the sea: terrain water around the city, its surface where the web version has it
local SEA_Y = P.seaLevel
workspace.Terrain:FillBlock(CFrame.new(0, SEA_Y - 8, 0), Vector3.new(2048, 16, 2048), Enum.Material.Water)
workspace.Terrain.WaterColor = P.seaColor
workspace.Terrain.WaterTransparency = 0.3
workspace.Terrain.WaterWaveSize = 0.1

-- the sky: sun from the same direction, same soft blue air
-- (the web city has the sun 45 degrees up; early afternoon gives about the same light)
Lighting.ClockTime = 14
Lighting.GeographicLatitude = 30
Lighting.Ambient = Color3.new(0.25, 0.3, 0.38)
Lighting.OutdoorAmbient = P.ambient:Lerp(Color3.new(0, 0, 0), 0.45)
Lighting.Brightness = 2.5
local atm = Lighting:FindFirstChildOfClass("Atmosphere") or Instance.new("Atmosphere", Lighting)
atm.Color = P.skyHorizon
atm.Decay = P.skyZenith
atm.Density = 0.3
atm.Haze = 1.2

-- a spawn point on road loop A, so players start in the city and not in the sea
local spawn = workspace:FindFirstChild("CitySpawn") or Instance.new("SpawnLocation")
spawn.Name = "CitySpawn"
spawn.Anchored = true
spawn.Size = Vector3.new(8, 1, 8)
spawn.Transparency = 1
spawn.CanCollide = false
spawn.Position = P.spawn
spawn.Parent = workspace

if #missing > 0 then
	warn("CitySetup: did not find " .. table.concat(missing, ", ") .. " in Workspace. Import those files and run this again.")
else
	print("CitySetup: the city is in place.")
end
