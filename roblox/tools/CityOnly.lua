--[[ CityOnly: run in Roblox Studio's Command Bar (press Stop first).

     Shows what is in Workspace, and moves everything that is not part of the city
     (not City_1..4, Clouds, Life, the spawn, the camera or the terrain) into
     ServerStorage > NotCity. Nothing is deleted: to bring something back, drag it
     from ServerStorage > NotCity back into Workspace, or press Ctrl+Z right after. ]]

if game:GetService("RunService"):IsRunning() then
	warn("CityOnly: the game is playing. Press Stop first, then run this again.")
	return
end

local KEEP = { City_1 = true, City_2 = true, City_3 = true, City_4 = true, Clouds = true, Life = true, CitySpawn = true }

local function partsIn(inst)
	if inst:IsA("BasePart") then return 1 end
	local n = 0
	for _, d in ipairs(inst:GetDescendants()) do
		if d:IsA("BasePart") then n += 1 end
	end
	return n
end

local store = game:GetService("ServerStorage"):FindFirstChild("NotCity") or Instance.new("Folder")
store.Name = "NotCity"
store.Parent = game:GetService("ServerStorage")

print("CityOnly: what is in Workspace")
local moved = 0
for _, child in ipairs(workspace:GetChildren()) do
	local keep = KEEP[child.Name] or child:IsA("Terrain") or child:IsA("Camera")
	local parts = partsIn(child)
	if keep then
		print(string.format("  keep  %s (%s, %d parts)", child.Name, child.ClassName, parts))
	elseif parts == 0 then
		print(string.format("  keep  %s (%s, no parts)", child.Name, child.ClassName))
	else
		print(string.format("  MOVED %s (%s, %d parts) -> ServerStorage.NotCity", child.Name, child.ClassName, parts))
		child.Parent = store
		moved += 1
	end
end
print(string.format("CityOnly done: moved %d things out of the city.", moved))
