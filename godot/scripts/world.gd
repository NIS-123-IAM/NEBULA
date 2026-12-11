class_name World
extends Node2D
## The walkable map of Lumen, drawn from the level file and the server's /state.
##
## Only places /state lists as open are walkable and drawn; anything else is
## forest, and storm debris blocks a road to a place that isn't open. The world
## reports which place the player stands in; it never decides if a move is allowed.

const TOWN_SHEET := "res://assets/kenney_tiny_town/tilemap_packed.png"
const DUNGEON_SHEET := "res://assets/kenney_tiny_dungeon/tilemap_packed.png"
const SHEETS := {"town": 0, "dungeon": 1}
const COLUMNS := 12

var open_areas: Array = []

var _ground: TileMapLayer
var _objects: TileMapLayer
var _walls: StaticBody2D
var _people: Node2D
var _spots: Node2D
var _zone_of := {}  # Vector2i tile -> place ID, for open places only
var _debris_shown := false
var _textures := {}


func _ready() -> void:
	var tile_set := TileSet.new()
	tile_set.tile_size = Vector2i(LumenLevel.TILE, LumenLevel.TILE)
	for sheet in SHEETS:
		var source := TileSetAtlasSource.new()
		source.texture = _sheet(sheet)
		source.texture_region_size = Vector2i(LumenLevel.TILE, LumenLevel.TILE)
		for index in COLUMNS * 11:
			source.create_tile(_atlas(index))
		tile_set.add_source(source, SHEETS[sheet])
	# The map layers stay under everything: the world sorts people by their
	# height on screen, and these layers sit at y = 0 in the middle of the map.
	_ground = TileMapLayer.new()
	_ground.tile_set = tile_set
	_ground.z_index = -2
	add_child(_ground)
	_objects = TileMapLayer.new()
	_objects.tile_set = tile_set
	_objects.z_index = -1
	add_child(_objects)
	_walls = StaticBody2D.new()
	_walls.name = "Walls"
	add_child(_walls)
	_spots = Node2D.new()
	_spots.name = "Spots"
	_spots.y_sort_enabled = true
	add_child(_spots)
	_people = Node2D.new()
	_people.name = "People"
	_people.y_sort_enabled = true
	add_child(_people)


## Redraw the map for the places /state lists as open.
func rebuild(open_ids: Array) -> void:
	open_areas = open_ids.duplicate()
	_ground.clear()
	_objects.clear()
	for child in _walls.get_children():
		child.queue_free()

	_zone_of.clear()
	for area_id in open_areas:
		if LumenLevel.AREAS.has(area_id):
			_mark_zone(LumenLevel.AREAS[area_id]["rect"], area_id)
	for path in LumenLevel.PATHS:
		for zone in path["zones"]:
			if zone[0] in open_areas:
				_mark_zone(zone[1], zone[0])

	var blocked := {}
	var bounds: Rect2i = LumenLevel.BOUNDS
	for y in range(bounds.position.y, bounds.end.y):
		for x in range(bounds.position.x, bounds.end.x):
			var tile := Vector2i(x, y)
			_ground.set_cell(tile, 0, _atlas(_pick(LumenLevel.GRASS, tile)))
			if not _zone_of.has(tile):
				blocked[tile] = true
	for path in LumenLevel.PATHS:
		for zone in path["zones"]:
			_fill(_ground, zone[1], LumenLevel.PATH, LumenLevel.PATH_ALT)
	for area_id in open_areas:
		var area: Dictionary = LumenLevel.AREAS.get(area_id, {})
		if area.has("plaza"):
			_fill(_ground, area["plaza"], LumenLevel.PLAZA, LumenLevel.PLAZA)
		for building in area.get("buildings", []):
			_draw_building(building, blocked)
		for prop in area.get("props", []):
			_objects.set_cell(prop["tile"], SHEETS[prop["sheet"]], _atlas(prop["index"]))
			if prop["solid"]:
				blocked[prop["tile"]] = true

	_debris_shown = not (LumenLevel.DEBRIS["blocks"] in open_areas)
	var debris_tiles: Array = LumenLevel.DEBRIS["tiles"]
	for tile in blocked:
		if _debris_shown and tile in debris_tiles:
			continue
		if not _zone_of.has(tile) and not _is_building(tile):
			_objects.set_cell(tile, 0, _atlas(_pick(LumenLevel.TREES, tile)))
	if _debris_shown:
		var art: Array = LumenLevel.DEBRIS["art"]
		for i in debris_tiles.size():
			var piece: Array = art[i % art.size()]
			_objects.set_cell(debris_tiles[i], SHEETS[piece[0]], _atlas(piece[1]))
	_build_walls(blocked)


func area_at(world_position: Vector2) -> String:
	return _zone_of.get(LumenLevel.to_tile(world_position), "")


func spawn_point(area_id: String) -> Vector2:
	var area: Dictionary = LumenLevel.AREAS.get(area_id, {})
	return LumenLevel.to_world(area.get("spawn", Vector2i.ZERO))


func has_area(area_id: String) -> bool:
	return area_id in open_areas


func debris_present() -> bool:
	return _debris_shown


func bounds_pixels() -> Rect2:
	var bounds: Rect2i = LumenLevel.BOUNDS
	return Rect2(Vector2(bounds.position * LumenLevel.TILE), Vector2(bounds.size * LumenLevel.TILE))


## People from /state, at their place's slots. Voss appears only when /state says so.
func set_people(characters: Array, missing_person: Variant) -> void:
	for child in _people.get_children():
		child.queue_free()
	var used := {}
	for person in characters:
		var place: String = person.get("location", "")
		if not has_area(place):
			continue
		var slots: Array = LumenLevel.AREAS[place].get("npc_slots", [])
		var slot_index: int = used.get(place, 0)
		if slot_index >= slots.size():
			continue
		used[place] = slot_index + 1
		var person_id: String = person.get("id", "")
		var art: int = LumenLevel.PEOPLE_ART.get(person_id, LumenLevel.DEFAULT_PERSON)
		_add_interactable(_people, "person", person_id, str(person.get("name", "")), "talk", place,
			slots[slot_index], "dungeon", art, false)
	if missing_person is Dictionary and has_area(missing_person.get("location", "")):
		var area: Dictionary = LumenLevel.AREAS[missing_person["location"]]
		if area.has("missing_person_slot"):
			_add_interactable(_people, "figure", "", str(missing_person.get("name", "")), "", missing_person["location"],
				area["missing_person_slot"], "dungeon", LumenLevel.MISSING_PERSON_ART, false)


## Spots from /state's open places, drawn where the level puts them.
func set_spots(locations: Array) -> void:
	for child in _spots.get_children():
		child.queue_free()
	for place in locations:
		for spot in place.get("spots", []):
			var art: Dictionary = LumenLevel.SPOTS.get(spot.get("id", ""), {})
			if art.is_empty():
				continue
			_add_interactable(_spots, "spot", spot["id"], str(spot.get("label", "")), str(spot.get("action", "")),
				place.get("id", ""), art["tile"], art["sheet"], art["index"], spot.get("found", false))


## Everything the player can use, nearest first, within reach of a point.
func interactables_near(world_position: Vector2, reach: float) -> Array:
	var found: Array = []
	for group in [_people, _spots]:
		for node in group.get_children():
			if node.is_queued_for_deletion() or node.get_meta("action", "") == "":
				continue
			var distance: float = node.position.distance_to(world_position)
			if distance <= reach:
				found.append({"node": node, "distance": distance})
	found.sort_custom(func(a, b): return a["distance"] < b["distance"])
	return found.map(func(entry): return entry["node"])


func person_node(person_id: String) -> Node2D:
	for node in _people.get_children():
		if node.get_meta("id", "") == person_id and not node.is_queued_for_deletion():
			return node
	return null


func sprite(sheet: String, index: int) -> AtlasTexture:
	var key := "%s:%d" % [sheet, index]
	if not _textures.has(key):
		var texture := AtlasTexture.new()
		texture.atlas = _sheet(sheet)
		texture.region = Rect2(Vector2(_atlas(index) * LumenLevel.TILE), Vector2(LumenLevel.TILE, LumenLevel.TILE))
		_textures[key] = texture
	return _textures[key]


func _add_interactable(parent: Node2D, kind: String, item_id: String, label: String, action: String,
		place: String, tile: Vector2i, sheet: String, art: int, found: bool) -> void:
	var node := Node2D.new()
	node.name = "%s_%s" % [kind.capitalize(), item_id if item_id != "" else "figure"]
	node.position = LumenLevel.to_world(tile)
	node.set_meta("kind", kind)
	node.set_meta("id", item_id)
	node.set_meta("label", label)
	node.set_meta("action", action)
	node.set_meta("place", place)
	var picture := Sprite2D.new()
	picture.texture = sprite(sheet, art)
	if found:
		picture.modulate = Color(0.75, 0.75, 0.75)
	node.add_child(picture)
	var body := StaticBody2D.new()
	var shape := CollisionShape2D.new()
	var circle := CircleShape2D.new()
	circle.radius = 6.0
	shape.shape = circle
	shape.position = Vector2(0, 3)
	body.add_child(shape)
	node.add_child(body)
	parent.add_child(node)


func _mark_zone(rect: Rect2i, area_id: String) -> void:
	for y in range(rect.position.y, rect.end.y):
		for x in range(rect.position.x, rect.end.x):
			_zone_of[Vector2i(x, y)] = area_id


func _fill(layer: TileMapLayer, rect: Rect2i, index: int, alt: int) -> void:
	for y in range(rect.position.y, rect.end.y):
		for x in range(rect.position.x, rect.end.x):
			var tile := Vector2i(x, y)
			layer.set_cell(tile, 0, _atlas(index if (x * 7 + y * 3) % 5 else alt))


func _draw_building(building: Dictionary, blocked: Dictionary) -> void:
	var rect: Rect2i = building["rect"]
	var roof: Dictionary = LumenLevel.ROOFS[building["roof"]]
	var wall: Dictionary = LumenLevel.WALLS[building["wall"]]
	var roof_rows := 2
	var door_x := rect.position.x + rect.size.x / 2
	for row in rect.size.y:
		for column in rect.size.x:
			var tile := rect.position + Vector2i(column, row)
			var edge := 0 if column == 0 else (2 if column == rect.size.x - 1 else 1)
			var index: int
			if row < roof_rows:
				index = (roof["bottom"] if row == roof_rows - 1 else roof["top"])[edge]
			elif row == rect.size.y - 1 and tile.x == door_x:
				index = wall["door"]
			else:
				index = [wall["left"], wall["middle"], wall["right"]][edge]
			_objects.set_cell(tile, 0, _atlas(index))
			blocked[tile] = true
			_zone_of.erase(tile)


func _is_building(tile: Vector2i) -> bool:
	return _objects.get_cell_source_id(tile) != -1


## Collision boxes for blocked tiles next to walkable ones, merged in rows.
func _build_walls(blocked: Dictionary) -> void:
	var edge := {}
	for tile in blocked:
		for step in [Vector2i.LEFT, Vector2i.RIGHT, Vector2i.UP, Vector2i.DOWN,
				Vector2i(1, 1), Vector2i(-1, 1), Vector2i(1, -1), Vector2i(-1, -1)]:
			if _zone_of.has(tile + step):
				edge[tile] = true
				break
	var rows := {}
	for tile in edge:
		if not rows.has(tile.y):
			rows[tile.y] = []
		rows[tile.y].append(tile.x)
	for y in rows:
		var xs: Array = rows[y]
		xs.sort()
		var start: int = xs[0]
		var previous: int = xs[0]
		for i in range(1, xs.size() + 1):
			if i < xs.size() and xs[i] == previous + 1:
				previous = xs[i]
				continue
			_add_wall(Rect2i(start, y, previous - start + 1, 1))
			if i < xs.size():
				start = xs[i]
				previous = xs[i]


func _add_wall(rect: Rect2i) -> void:
	var shape := CollisionShape2D.new()
	var box := RectangleShape2D.new()
	box.size = Vector2(rect.size * LumenLevel.TILE)
	shape.shape = box
	shape.position = Vector2(rect.position * LumenLevel.TILE) + box.size / 2.0
	_walls.add_child(shape)


func _pick(choices: Array, tile: Vector2i) -> int:
	# A fixed scatter per tile, so the map looks the same every time.
	var mix := (tile.x * 374761393 + tile.y * 668265263) & 0x7fffffff
	mix = ((mix ^ (mix >> 13)) * 1274126177) & 0x7fffffff
	return choices[mix % choices.size()]


func _atlas(index: int) -> Vector2i:
	return Vector2i(index % COLUMNS, index / COLUMNS)


func _sheet(sheet: String) -> Texture2D:
	return load(TOWN_SHEET if sheet == "town" else DUNGEON_SHEET)
