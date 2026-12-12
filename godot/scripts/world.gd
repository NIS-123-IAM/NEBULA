class_name World
extends Node2D
## The walkable map of Lumen, drawn from the level file and the server's /state.
##
## Only places /state lists as open are walkable and drawn; anything else is
## forest, and storm debris blocks a road to a place that isn't open. The world
## reports which place the player stands in; it never decides if a move is allowed.
##
## Everything is drawn in code (see Art). Ground and deep forest sit in map
## layers under everything; buildings, trees by the roads, lamps, spots and
## people are sorted by their height on screen. Glows for light sources go on
## a layer above the darkness, so they shine.

const T := LumenLevel.TILE
const SOLID_PROPS := ["well", "rock", "bush"]
const LAMP_LIGHT := Color(1.0, 0.7, 0.38)
const WINDOW_LIGHT := Color(1.0, 0.66, 0.32)
const SPOT_GLOW := Color(1.0, 0.86, 0.55)
const FILL_LIGHT := Color(0.7, 0.78, 0.95)

var open_areas: Array = []
## Glows for light sources, above the darkness and the fog.
var glow_layer: CanvasLayer

var _ground: Node2D
var _forest: Node2D
var _scenery: Node2D
var _lights: Node2D
var _occluders: Node2D
var _walls: StaticBody2D
var _people: Node2D
var _spots: Node2D
var _signs: Node2D
var _static_glows: Node2D
var _spot_glows: Node2D
var _zone_of := {}  # Vector2i tile -> place ID, for open places only
var _building_tiles := {}
var _debris_shown := false
var _flickers: Array = []  # [light, glow, base energy, base alpha]
var _pulses: Array = []  # [glow, base alpha, phase, light or null, base energy]
var _blinks: Array = []  # glows that blink on and off
var _time := 0.0
var _ground_materials := {}


func _ready() -> void:
	_ground = _layer("Ground", -2)
	_forest = _layer("Forest", -1)
	_lights = Node2D.new()
	_lights.name = "Lights"
	add_child(_lights)
	_occluders = Node2D.new()
	_occluders.name = "Occluders"
	add_child(_occluders)
	_walls = StaticBody2D.new()
	_walls.name = "Walls"
	add_child(_walls)
	_scenery = _sorted("Scenery")
	_spots = _sorted("Spots")
	_signs = _sorted("Signs")
	_people = _sorted("People")
	glow_layer = CanvasLayer.new()
	glow_layer.name = "Glows"
	glow_layer.layer = 1
	glow_layer.follow_viewport_enabled = true
	add_child(glow_layer)
	_static_glows = Node2D.new()
	glow_layer.add_child(_static_glows)
	_spot_glows = Node2D.new()
	glow_layer.add_child(_spot_glows)


## A map layer: drawn under everything that is sorted by height.
func _layer(layer_name: String, z: int) -> Node2D:
	var node := Node2D.new()
	node.name = layer_name
	node.z_index = z
	node.add_to_group("map_layer")
	add_child(node)
	return node


func _sorted(group_name: String) -> Node2D:
	var node := Node2D.new()
	node.name = group_name
	node.y_sort_enabled = true
	add_child(node)
	return node


## Redraw the map for the places /state lists as open.
func rebuild(open_ids: Array) -> void:
	open_areas = open_ids.duplicate()
	for holder in [_ground, _forest, _scenery, _lights, _occluders, _walls, _static_glows]:
		for child in holder.get_children():
			child.queue_free()
	_flickers.clear()
	_pulses = _pulses.filter(func(entry): return entry[0].get_parent() == _spot_glows)
	_blinks.clear()
	_building_tiles.clear()

	_zone_of.clear()
	for area_id in open_areas:
		if LumenLevel.AREAS.has(area_id):
			_mark_zone(LumenLevel.AREAS[area_id]["rect"], area_id)
	for path in LumenLevel.PATHS:
		for zone in path["zones"]:
			if zone[0] in open_areas:
				_mark_zone(zone[1], zone[0])

	_draw_ground()
	var blocked := {}
	var bounds: Rect2i = LumenLevel.BOUNDS
	for y in range(bounds.position.y, bounds.end.y):
		for x in range(bounds.position.x, bounds.end.x):
			var tile := Vector2i(x, y)
			if not _zone_of.has(tile):
				blocked[tile] = true
	for area_id in open_areas:
		var area: Dictionary = LumenLevel.AREAS.get(area_id, {})
		for building in area.get("buildings", []):
			_add_building(building, blocked)
		for prop in area.get("props", []):
			_add_scenery(prop["kind"], LumenLevel.to_world(prop["tile"]) + Vector2(0, 5))
			if prop["kind"] in SOLID_PROPS:
				blocked[prop["tile"]] = true
		for lamp in area.get("lamps", []):
			_add_lamp(lamp)
		for cable in area.get("cables", []):
			_add_cable(cable)
	for path in LumenLevel.PATHS:
		if path["zones"].any(func(zone): return zone[0] in open_areas):
			for lamp in path.get("lamps", []):
				_add_lamp(lamp)

	_debris_shown = not (LumenLevel.DEBRIS["blocks"] in open_areas)
	var debris_tiles: Array = LumenLevel.DEBRIS["tiles"]
	if _debris_shown:
		var box := Rect2i(debris_tiles[0], Vector2i.ONE)
		for tile in debris_tiles:
			box = box.expand(tile).expand(tile + Vector2i.ONE)
		var debris := _add_scenery("debris", Vector2(box.position.x * T, box.end.y * T))
		debris.footprint = Rect2(Vector2(0, -box.size.y * T), Vector2(box.size * T))
	_add_trees(blocked, debris_tiles if _debris_shown else [])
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
	return Rect2(Vector2(bounds.position * T), Vector2(bounds.size * T))


## Every light in the world, for the tests.
func light_count() -> int:
	var count := 0
	for light in _lights.get_children():
		if not light.is_queued_for_deletion():
			count += 1
	for holder in [_people, _spots]:
		for node in holder.get_children():
			if not node.is_queued_for_deletion():
				count += node.find_children("*", "PointLight2D", true, false).size()
	return count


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
		var node := _add_interactable(_people, "person", person_id, str(person.get("name", "")), "talk", place,
			slots[slot_index])
		_add_figure(node, LumenLevel.PEOPLE_STYLE.get(person_id, LumenLevel.DEFAULT_PERSON), place)
	if missing_person is Dictionary and has_area(missing_person.get("location", "")):
		var area: Dictionary = LumenLevel.AREAS[missing_person["location"]]
		if area.has("missing_person_slot"):
			var node := _add_interactable(_people, "figure", "", str(missing_person.get("name", "")), "",
				missing_person["location"], area["missing_person_slot"])
			_add_figure(node, LumenLevel.MISSING_PERSON_STYLE, missing_person["location"])


## Spots from /state's open places, drawn where the level puts them, each
## with a soft pulsing glow (dimmer once used).
func set_spots(locations: Array) -> void:
	for child in _spots.get_children():
		child.queue_free()
	for child in _spot_glows.get_children():
		child.queue_free()
	_pulses = _pulses.filter(func(entry): return entry[0].get_parent() != _spot_glows)
	for place in locations:
		for spot in place.get("spots", []):
			var look: Dictionary = LumenLevel.SPOTS.get(spot.get("id", ""), {})
			if look.is_empty():
				continue
			var found: bool = spot.get("found", false)
			var node := _add_interactable(_spots, "spot", spot["id"], str(spot.get("label", "")),
				str(spot.get("action", "")), place.get("id", ""), look["tile"])
			# Whether the spot is done comes from /state, never from the screen.
			node.set_meta("found", found)
			var piece := Scenery.new()
			piece.setup(look["kind"])
			piece.position = Vector2(0, 4)
			node.add_child(piece)
			var glow := Art.glow(SPOT_GLOW, 46.0)
			glow.position = node.position + Vector2(0, -4)
			_spot_glows.add_child(glow)
			var light: PointLight2D = null
			if look["kind"] == "receiver":
				# The receiver's screen gives off a cold light of its own.
				light = Art.point_light(Art.COLD, 0.9, 0.35)
				light.position = Vector2(0, -2)
				node.add_child(light)
				var screen := Art.glow(Art.COLD, 22.0)
				screen.position = node.position + Vector2(-2.5, -3.5)
				_spot_glows.add_child(screen)
				_pulses.append([screen, 0.8, 0.0, null, 0.0])
			_pulses.append([glow, 0.16 if found else 0.42, float(_pulses.size()), light, 0.9])


## A sign at the entrance of each open place, for its name from /state.
## Places /state does not list (locked ones) get no sign.
func set_signs(locations: Array) -> void:
	for child in _signs.get_children():
		child.queue_free()
	for place in locations:
		var area: Dictionary = LumenLevel.AREAS.get(place.get("id", ""), {})
		if not area.has("sign"):
			continue
		var node := Node2D.new()
		node.name = "Sign_" + str(place["id"])
		node.position = LumenLevel.to_world(area["sign"])
		node.set_meta("kind", "sign")
		node.set_meta("id", place["id"])
		node.set_meta("label", str(place.get("name", "")))
		node.set_meta("place", place["id"])
		var post := Scenery.new()
		post.setup("sign")
		post.position = Vector2(0, 5)
		node.add_child(post)
		_signs.add_child(node)


## Everything that gets a name label: spots, people and place signs.
func label_targets() -> Array:
	var out: Array = []
	for holder in [_spots, _people, _signs]:
		for node in holder.get_children():
			if not node.is_queued_for_deletion():
				out.append(node)
	return out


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


## People turn to face the player when the player comes near.
func update_facing(player_feet: Vector2) -> void:
	for node in _people.get_children():
		var figure: Figure = node.get_node_or_null("Figure")
		if figure == null or node.is_queued_for_deletion():
			continue
		var toward: Vector2 = player_feet - node.position
		figure.face(toward if toward.length() < 48.0 else Vector2.DOWN)


func _process(delta: float) -> void:
	_time += delta
	for entry in _flickers:
		# A failing bulb: mostly on, with short dips.
		var wave := sin(_time * 23.0) * sin(_time * 3.7 + 1.2)
		var level := 1.0 if wave > -0.55 else 0.25 + 0.3 * absf(sin(_time * 41.0))
		entry[0].energy = entry[2] * level
		entry[1].modulate.a = entry[3] * level
	for entry in _pulses:
		var level := 0.75 + 0.25 * sin(_time * 2.2 + entry[2])
		entry[0].modulate.a = entry[1] * level
		if entry[3] != null:
			entry[3].energy = entry[4] * (0.85 + 0.15 * sin(_time * 2.2 + entry[2]))
	for glow in _blinks:
		glow.visible = fmod(_time, 1.6) < 0.8


# Drawing.

func _draw_ground() -> void:
	_ground.add_child(Patch.rect(bounds_pixels(), _ground_material(0)))
	for area_id in open_areas:
		var area: Dictionary = LumenLevel.AREAS.get(area_id, {})
		if area.has("rect"):
			_ground.add_child(Patch.rect(_pixels(area["rect"]).grow(-2), _ground_material(1)))
	for path in LumenLevel.PATHS:
		var box := Rect2()
		for zone in path["zones"]:
			box = _pixels(zone[1]) if box.size == Vector2.ZERO else box.merge(_pixels(zone[1]))
		_ground.add_child(Patch.rect(box.grow_individual(4, -2, 4, -2) if box.size.x > box.size.y
			else box.grow_individual(-2, 4, -2, 4), _ground_material(2)))
	for area_id in open_areas:
		var area: Dictionary = LumenLevel.AREAS.get(area_id, {})
		if area.has("plaza"):
			_ground.add_child(Patch.rect(_pixels(area["plaza"]), _ground_material(3)))
		var index := 0
		for puddle in area.get("puddles", []):
			var water := Art.shader_material("res://shaders/puddle.gdshader", {"seed": float(index) + area_id.length()})
			var rect: Rect2 = puddle
			_ground.add_child(Patch.ellipse(Rect2(rect.position * T, rect.size * T), water))
			index += 1
		# Grass tufts on the open grass, bending in the wind.
		if area.has("rect"):
			var tufts := Foliage.new()
			var rect: Rect2i = area["rect"]
			for y in range(rect.position.y, rect.end.y):
				for x in range(rect.position.x, rect.end.x):
					var tile := Vector2i(x, y)
					if area.has("plaza") and (area["plaza"] as Rect2i).has_point(tile):
						continue
					if _hash(tile) % 100 < 30:
						tufts.tufts.append(LumenLevel.to_world(tile) + Vector2(_hash(tile * 3) % 11 - 5, _hash(tile * 7) % 9 - 4))
			_forest.add_child(tufts)


func _ground_material(kind: int) -> ShaderMaterial:
	if not _ground_materials.has(kind):
		var colors: Array = [Art.FOREST_FLOOR, Art.GRASS, Art.DIRT, Art.COBBLE][kind]
		_ground_materials[kind] = Art.shader_material("res://shaders/ground.gdshader",
			{"kind": kind, "base": colors[0], "alt": colors[1]})
	return _ground_materials[kind]


func _add_building(building: Dictionary, blocked: Dictionary) -> void:
	var rect: Rect2i = building["rect"]
	var piece := _add_scenery(building["kind"], Vector2(rect.position.x * T, rect.end.y * T))
	piece.footprint = Rect2(Vector2(0, -rect.size.y * T), Vector2(rect.size * T))
	piece.lit = building.get("lit", [])
	for y in range(rect.position.y, rect.end.y):
		for x in range(rect.position.x, rect.end.x):
			var tile := Vector2i(x, y)
			blocked[tile] = true
			_building_tiles[tile] = true
			_zone_of.erase(tile)
	# Only the player's lantern casts shadows; buildings block it.
	var occluder := LightOccluder2D.new()
	occluder.occluder = OccluderPolygon2D.new()
	occluder.occluder.polygon = PackedVector2Array([Vector2(0, 0), Vector2(rect.size.x * T, 0),
		Vector2(rect.size.x * T, rect.size.y * T * 0.5), Vector2(0, rect.size.y * T * 0.5)])
	occluder.position = Vector2(rect.position * T)
	_occluders.add_child(occluder)
	var windows: Array = piece.window_positions()
	for i in windows.size():
		if not i in piece.lit:
			continue
		var at: Vector2 = piece.position + windows[i]
		var light := Art.point_light(WINDOW_LIGHT, 0.7, 0.34)
		light.position = at + Vector2(0, 12)
		_lights.add_child(light)
		var glow := Art.glow(Art.WARM, 30.0)
		glow.position = at
		glow.modulate.a = 0.75
		_static_glows.add_child(glow)
		if building.get("flicker", false):
			_flickers.append([light, glow, light.energy, glow.modulate.a])
	if building["kind"] == "observatory":
		var beacon := Art.glow(Color(1.0, 0.3, 0.25), 14.0)
		beacon.position = piece.position + piece.antenna_tip()
		_static_glows.add_child(beacon)
		_blinks.append(beacon)


func _add_lamp(tile: Vector2i) -> void:
	var base := LumenLevel.to_world(tile) + Vector2(0, 6)
	_add_scenery("lamp", base)
	var light := Art.point_light(LAMP_LIGHT, 0.95, 0.62)
	light.position = base + Vector2(0, -14)
	_lights.add_child(light)
	var glow := Art.glow(Art.WARM, 44.0)
	glow.position = base + Vector2(0, -27)
	glow.modulate.a = 0.9
	_static_glows.add_child(glow)
	var pole := CollisionShape2D.new()
	var circle := CircleShape2D.new()
	circle.radius = 2.5
	pole.shape = circle
	pole.position = base
	_walls.add_child(pole)


func _add_cable(ends: Array) -> void:
	var a: Vector2 = ends[0] * T
	var b: Vector2 = ends[1] * T
	var sag := (b - a).orthogonal().normalized() * 7.0
	var line := Line2D.new()
	line.width = 1.6
	line.default_color = Color("15171b")
	line.antialiased = true
	for i in 13:
		var t := i / 12.0
		line.add_point(a.lerp(b, t) + sag * sin(t * PI))
	_forest.add_child(line)


func _add_scenery(kind: String, at: Vector2) -> Scenery:
	var piece := Scenery.new()
	piece.setup(kind, Rect2(), [], _hash(LumenLevel.to_tile(at)))
	piece.position = at
	_scenery.add_child(piece)
	return piece


func _add_trees(blocked: Dictionary, skip: Array) -> void:
	var chunks := {}
	for tile in blocked:
		if _zone_of.has(tile) or _building_tiles.has(tile) or tile in skip:
			continue
		var roll := _hash(tile)
		var edge := false
		for step in [Vector2i.LEFT, Vector2i.RIGHT, Vector2i.UP, Vector2i.DOWN,
				Vector2i(1, 1), Vector2i(-1, 1), Vector2i(1, -1), Vector2i(-1, -1)]:
			if _zone_of.has(tile + step):
				edge = true
				break
		if not edge and roll % 10 == 0:
			continue
		var base := LumenLevel.to_world(tile) + Vector2(roll % 9 - 4, (roll / 9) % 7 - 3)
		var tree := [base, 24.0 + (roll / 63) % 11, (roll / 7) % 3]
		if edge:
			# Trees by the open ground sort with the player.
			var single := Foliage.new()
			single.position = base
			tree[0] = Vector2.ZERO
			single.trees.append(tree)
			_scenery.add_child(single)
		else:
			# Deep forest goes in small chunks, so the renderer can skip the
			# ones off screen and light each one only by the lights near it.
			var chunk_key := Vector2i(floori(tile.x / 8.0), floori(tile.y / 4.0))
			if not chunks.has(chunk_key):
				chunks[chunk_key] = []
			chunks[chunk_key].append(tree)
	var keys := chunks.keys()
	keys.sort_custom(func(a, b): return a.y < b.y or (a.y == b.y and a.x < b.x))
	for chunk_key in keys:
		var chunk := Foliage.new()
		chunk.trees = chunks[chunk_key]
		_forest.add_child(chunk)


func _add_interactable(parent: Node2D, kind: String, item_id: String, label: String, action: String,
		place: String, tile: Vector2i) -> Node2D:
	var node := Node2D.new()
	node.name = "%s_%s" % [kind.capitalize(), item_id if item_id != "" else "figure"]
	node.position = LumenLevel.to_world(tile)
	node.set_meta("kind", kind)
	node.set_meta("id", item_id)
	node.set_meta("label", label)
	node.set_meta("action", action)
	node.set_meta("place", place)
	var body := StaticBody2D.new()
	var shape := CollisionShape2D.new()
	var circle := CircleShape2D.new()
	circle.radius = 6.0
	shape.shape = circle
	shape.position = Vector2(0, 3)
	body.add_child(shape)
	node.add_child(body)
	parent.add_child(node)
	return node


func _add_figure(node: Node2D, look: Dictionary, place: String) -> void:
	var figure := Figure.new()
	figure.name = "Figure"
	figure.setup(look, float(_hash(LumenLevel.to_tile(node.position)) % 100) / 10.0)
	var area: Dictionary = LumenLevel.AREAS.get(place, {})
	if area.has("glance_at"):
		figure.glance_target = LumenLevel.to_world(area["glance_at"])
	node.add_child(figure)
	# A faint fill light, so people read in the dark.
	var fill := Art.point_light(FILL_LIGHT, 0.45, 0.22)
	fill.position = Vector2(0, -6)
	node.add_child(fill)


func _mark_zone(rect: Rect2i, area_id: String) -> void:
	for y in range(rect.position.y, rect.end.y):
		for x in range(rect.position.x, rect.end.x):
			_zone_of[Vector2i(x, y)] = area_id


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
	box.size = Vector2(rect.size * T)
	shape.shape = box
	shape.position = Vector2(rect.position * T) + box.size / 2.0
	_walls.add_child(shape)


func _pixels(rect: Rect2i) -> Rect2:
	return Rect2(Vector2(rect.position * T), Vector2(rect.size * T))


func _hash(tile: Vector2i) -> int:
	# A fixed scatter per tile, so the map looks the same every time.
	var mix := (tile.x * 374761393 + tile.y * 668265263) & 0x7fffffff
	mix = ((mix ^ (mix >> 13)) * 1274126177) & 0x7fffffff
	return mix
