class_name Scenery
extends Node2D
## One piece of scenery drawn in code: a building, lamp post, prop, spot
## object, storm debris or the broken tower. Drawn once; the light sources on
## it (windows, lamps, screens) get their glow from World.
##
## The origin is where the piece meets the ground at its front, so the world
## can sort it against people by height on screen.

const T := LumenLevel.TILE

var kind := ""
## For buildings: the footprint in pixels, relative to the origin.
var footprint := Rect2()
var lit: Array = []
var seed_value := 0


func setup(piece_kind: String, rect_px: Rect2 = Rect2(), lit_windows: Array = [], piece_seed: int = 0) -> void:
	kind = piece_kind
	footprint = rect_px
	lit = lit_windows
	seed_value = piece_seed


## Where each window sits, relative to the origin, for lights and glows.
func window_positions() -> Array:
	var r := footprint
	var count := maxi(2, int(r.size.x / T / 2.0))
	if kind == "back_room":
		count = 1
	var wall_top := r.position.y + r.size.y * _roof_share()
	var out: Array = []
	for i in count:
		var x := r.position.x + r.size.x * (i + 0.5) / count
		if count == 1:
			x = r.position.x + r.size.x * 0.25
		elif absf(x - r.get_center().x) < 6.0:
			x += 10.0 if i < count / 2.0 else -10.0
		out.append(Vector2(x, wall_top + (r.end.y - wall_top) * 0.42))
	return out


## Where the dome's antenna light is, for the observatory.
func antenna_tip() -> Vector2:
	return Vector2(footprint.end.x - 10, footprint.position.y - 34)


func _roof_share() -> float:
	match kind:
		"shed":
			return 0.35
		"observatory":
			return 0.5
	return 0.52


func _draw() -> void:
	match kind:
		"shop", "clinic", "back_room", "shed", "observatory":
			_draw_building()
		"tower":
			_draw_tower()
		"lamp":
			_draw_lamp()
		"well":
			_draw_well()
		"rock":
			_draw_rock(Vector2.ZERO, 6.0)
		"bush":
			_draw_bush()
		"notice_board":
			_draw_notice_board()
		"log_stand":
			_draw_log_stand()
		"receiver":
			_draw_receiver()
		"key_hook":
			_draw_key_hook()
		"debris":
			_draw_debris()
		"sign":
			_draw_sign()


func _draw_building() -> void:
	var r := footprint
	var wall_top := r.position.y + r.size.y * _roof_share()
	var wall := Art.WALL
	var roof := Art.ROOF
	match kind:
		"clinic", "back_room":
			wall = Color("59606c")
		"shed":
			wall = Color("4a4038")
			roof = Color("2f2c2a")
		"observatory":
			wall = Color("565c66")
	# Ground shadow and the wet foot of the wall.
	draw_colored_polygon(PackedVector2Array([r.position + Vector2(-3, r.size.y - 2), Vector2(r.end.x + 5, r.end.y - 2),
		Vector2(r.end.x + 5, r.end.y + 4), Vector2(r.position.x - 3, r.end.y + 4)]), Color(0, 0, 0, 0.35))
	# Front wall.
	var front := Rect2(Vector2(r.position.x, wall_top), Vector2(r.size.x, r.end.y - wall_top))
	draw_rect(front, wall)
	draw_rect(Rect2(front.position, Vector2(front.size.x, 2)), wall.darkened(0.35))
	draw_rect(Rect2(Vector2(front.position.x, front.end.y - 2), Vector2(front.size.x, 2)), wall.darkened(0.5))
	if kind == "shed":
		for x in range(int(front.position.x) + 4, int(front.end.x), 4):
			draw_line(Vector2(x, front.position.y + 2), Vector2(x, front.end.y - 2), wall.darkened(0.3), 0.6)
	else:
		# Siding boards.
		for y in range(int(front.position.y) + 5, int(front.end.y) - 2, 4):
			draw_line(Vector2(front.position.x, y), Vector2(front.end.x, y), wall.darkened(0.12), 0.5)
	# Windows: warm when lit, shuttered when not.
	var windows := window_positions()
	for i in windows.size():
		_draw_window(windows[i], i in lit)
	# Door.
	var door_w := 9.0 if kind != "shed" else 10.0
	var door := Rect2(Vector2(r.get_center().x - door_w / 2.0, front.end.y - 14), Vector2(door_w, 14))
	draw_rect(door, Art.DOOR)
	draw_rect(door, Art.OUTLINE, false, 0.8)
	draw_circle(door.position + Vector2(door_w - 2.0, 8), 0.7, Color("8a7a5a"), true, -1.0, true)
	if kind == "shed":
		draw_line(door.position + Vector2(0, 2), door.end - Vector2(0, 2), Art.DOOR.lightened(0.15), 0.8)
	# Roof.
	if kind == "observatory":
		_draw_dome(r, wall_top)
	elif kind == "back_room":
		var flat := Rect2(r.position + Vector2(-1, -6), Vector2(r.size.x + 2, wall_top - r.position.y + 6))
		draw_rect(flat, roof)
		draw_rect(Rect2(flat.position, Vector2(flat.size.x, 2)), Art.ROOF_EDGE)
		draw_rect(flat, Art.OUTLINE, false, 1.0)
	else:
		var rise := 14.0 if kind != "shed" else 6.0
		var roof_points := PackedVector2Array([
			Vector2(r.position.x + 3, r.position.y - rise), Vector2(r.end.x - 3, r.position.y - rise),
			Vector2(r.end.x + 3, wall_top + 1), Vector2(r.position.x - 3, wall_top + 1)])
		draw_colored_polygon(roof_points, roof)
		var rows := int((wall_top - r.position.y + rise) / 4.0)
		for i in rows:
			var t := float(i + 1) / (rows + 1)
			var y := lerpf(r.position.y - rise, wall_top, t)
			var inset := lerpf(3.0, -3.0, t)
			draw_line(Vector2(r.position.x + inset, y), Vector2(r.end.x - inset, y), roof.darkened(0.3), 0.6)
		# Rain sheen along the ridge.
		draw_line(Vector2(r.position.x + 4, r.position.y - rise + 1), Vector2(r.end.x - 4, r.position.y - rise + 1),
			Art.ROOF_EDGE.lightened(0.15), 1.2, true)
		roof_points.append(roof_points[0])
		draw_polyline(roof_points, Art.OUTLINE, 1.0, true)
		if kind == "shed":
			_draw_generator(Vector2(r.end.x + 5, r.end.y - 3))
	if kind == "clinic":
		# A small cross sign over the door.
		var c := Vector2(r.get_center().x, front.end.y - 19)
		draw_rect(Rect2(c - Vector2(3.5, 3.5), Vector2(7, 7)), Color("d7d9dc"))
		draw_rect(Rect2(c - Vector2(0.9, 2.6), Vector2(1.8, 5.2)), Color("a33a35"))
		draw_rect(Rect2(c - Vector2(2.6, 0.9), Vector2(5.2, 1.8)), Color("a33a35"))
	elif kind == "shop":
		var sign_rect := Rect2(Vector2(r.get_center().x - 8, wall_top + 1), Vector2(16, 4))
		draw_rect(sign_rect, Color("3a2f27"))
		draw_rect(sign_rect, Art.OUTLINE, false, 0.6)
	draw_rect(front, Art.OUTLINE, false, 1.0)


func _draw_window(at: Vector2, is_lit: bool) -> void:
	var size := Vector2(8, 7)
	var rect := Rect2(at - size / 2.0, size)
	draw_rect(rect.grow(1.0), Art.OUTLINE)
	if is_lit:
		draw_rect(rect, Art.WARM)
		draw_rect(Rect2(rect.position + Vector2(0, size.y * 0.55), Vector2(size.x, size.y * 0.45)), Art.WARM_DEEP)
		draw_line(Vector2(at.x, rect.position.y), Vector2(at.x, rect.end.y), Art.OUTLINE, 0.7)
		draw_line(Vector2(rect.position.x, at.y), Vector2(rect.end.x, at.y), Art.OUTLINE, 0.7)
	else:
		draw_rect(rect, Art.SHUTTER)
		for i in 4:
			var y := rect.position.y + 1.2 + i * 1.6
			draw_line(Vector2(rect.position.x, y), Vector2(rect.end.x, y), Art.SHUTTER.darkened(0.45), 0.6)
		draw_line(Vector2(at.x, rect.position.y), Vector2(at.x, rect.end.y), Art.OUTLINE, 0.6)


func _draw_dome(r: Rect2, wall_top: float) -> void:
	var base := Rect2(r.position + Vector2(0, -2), Vector2(r.size.x, wall_top - r.position.y + 2))
	draw_rect(base, Color("3a404b"))
	draw_rect(base, Art.OUTLINE, false, 1.0)
	var center := Vector2(r.get_center().x - 6, wall_top - 2)
	var dome := PackedVector2Array()
	for i in 21:
		var angle := PI + PI * i / 20.0
		dome.append(center + Vector2(cos(angle) * 26.0, sin(angle) * 30.0))
	draw_colored_polygon(dome, Color("7d8794"))
	# Panels and the shutter slit.
	for i in range(1, 5):
		var angle := PI + PI * i / 5.0
		draw_line(center, center + Vector2(cos(angle) * 26.0, sin(angle) * 30.0), Color("5f6874"), 0.6, true)
	draw_colored_polygon(PackedVector2Array([center + Vector2(-3, 0), center + Vector2(3, 0),
		center + Vector2(2, -29), center + Vector2(-2, -29)]), Color("1a1e26"))
	draw_arc(center, 26.0, PI, TAU, 24, Color("aab3bf"), 1.0, true)
	dome.append(dome[0])
	draw_polyline(dome, Art.OUTLINE, 1.0, true)
	# The antenna: a mast with cross bars.
	var foot := Vector2(r.end.x - 10, r.position.y - 2)
	var tip := antenna_tip()
	draw_line(foot, tip, Color("6d7480"), 1.4, true)
	for i in 3:
		var y := lerpf(foot.y, tip.y, 0.35 + i * 0.2)
		var half := 4.0 - i
		draw_line(Vector2(tip.x - half, y), Vector2(tip.x + half, y), Color("6d7480"), 0.8, true)
	draw_circle(tip, 1.2, Color("ff4a3d"), true, -1.0, true)


func _draw_generator(at: Vector2) -> void:
	var box := Rect2(at - Vector2(5, 8), Vector2(10, 8))
	draw_rect(box, Color("3c4148"))
	draw_rect(box, Art.OUTLINE, false, 0.8)
	draw_line(box.position + Vector2(2, 2), box.position + Vector2(8, 2), Color("2a2e33"), 0.8)
	draw_line(box.position + Vector2(2, 4), box.position + Vector2(8, 4), Color("2a2e33"), 0.8)
	draw_line(box.position + Vector2(8, 0), box.position + Vector2(8, -4), Color("53595f"), 1.2)


func _draw_tower() -> void:
	var r := footprint
	# A concrete pad, cracked.
	var pad := Rect2(r.position + Vector2(0, r.size.y * 0.35), Vector2(r.size.x, r.size.y * 0.65))
	draw_rect(pad, Color("4c525b"))
	draw_rect(pad, Art.OUTLINE, false, 1.0)
	draw_polyline(PackedVector2Array([pad.position + Vector2(10, 0), pad.position + Vector2(16, 12),
		pad.position + Vector2(13, 22), pad.position + Vector2(20, pad.size.y)]), Color("30353c"), 0.8, true)
	# The standing stump of the lattice tower, snapped and leaning.
	var left := Vector2(r.get_center().x - 10, pad.position.y + 10)
	var right := Vector2(r.get_center().x + 10, pad.position.y + 10)
	var top_left := left + Vector2(5, -46)
	var top_right := right + Vector2(-1, -40)
	var steel := Color("6a717b")
	for pair in [[left, top_left], [right, top_right]]:
		draw_line(pair[0], pair[1], Art.OUTLINE, 3.2, true)
		draw_line(pair[0], pair[1], steel, 2.0, true)
	for i in 5:
		var t := float(i) / 5.0
		var a := left.lerp(top_left, t)
		var b := right.lerp(top_right, t + 0.1)
		draw_line(a, b, steel.darkened(0.2), 0.9, true)
		draw_line(b, left.lerp(top_left, t + 0.2), steel.darkened(0.2), 0.7, true)
	# Where it snapped: bent, jagged ends.
	draw_line(top_left, top_left + Vector2(7, -5), steel.darkened(0.1), 1.6, true)
	draw_line(top_right, top_right + Vector2(-4, -8), steel.darkened(0.1), 1.6, true)
	draw_line(top_left + Vector2(7, -5), top_right + Vector2(-4, -8), steel.darkened(0.3), 0.8, true)
	# Wet stains and rubble on the pad.
	draw_colored_polygon(Art.ellipse(pad.position + Vector2(pad.size.x * 0.3, pad.size.y * 0.6), Vector2(18, 7), 16),
		Color("3d424a"))
	draw_colored_polygon(Art.ellipse(pad.position + Vector2(pad.size.x * 0.72, pad.size.y * 0.4), Vector2(12, 5), 16),
		Color("40454d"))
	for i in 5:
		var at := pad.position + Vector2(pad.size.x * (0.15 + i * 0.17), pad.size.y * (0.75 - (i % 2) * 0.35))
		_draw_rock(at, 2.5 + (i % 3))
	# The broken top lying on the ground beside it.
	var fall_a := Vector2(r.end.x - 4, r.end.y - 3)
	var fall_b := Vector2(r.end.x + 34, r.end.y - 16)
	draw_line(fall_a, fall_b, Art.OUTLINE, 6.0, true)
	draw_line(fall_a, fall_b, steel.darkened(0.15), 4.0, true)
	for i in 6:
		var p := fall_a.lerp(fall_b, (i + 0.5) / 6.0)
		draw_line(p + Vector2(-1.5, -3), p + Vector2(1.5, 3), steel.darkened(0.45), 0.7, true)
	# The dish, dented.
	draw_circle(fall_b + Vector2(5, -2), 5.0, Art.OUTLINE, true, -1.0, true)
	draw_circle(fall_b + Vector2(5, -2), 4.2, Color("8b939e"), true, -1.0, true)
	draw_line(fall_b + Vector2(3, -4), fall_b + Vector2(7, 0), Color("5d646e"), 0.8, true)


func _draw_lamp() -> void:
	draw_colored_polygon(Art.ellipse(Vector2(0, 0), Vector2(4, 1.6), 12), Color(0, 0, 0, 0.4))
	draw_line(Vector2(0, 0), Vector2(0, -24), Art.OUTLINE, 2.6, true)
	draw_line(Vector2(0, 0), Vector2(0, -24), Color("3d434d"), 1.6, true)
	draw_line(Vector2(0, -22), Vector2(3, -24), Color("3d434d"), 1.2, true)
	var head := Rect2(Vector2(-2.6, -30), Vector2(5.2, 6))
	draw_rect(head.grow(0.8), Art.OUTLINE)
	draw_rect(head, Art.WARM)
	draw_colored_polygon(PackedVector2Array([Vector2(-3.8, -30), Vector2(3.8, -30), Vector2(0, -33)]), Color("2f343c"))


func _draw_well() -> void:
	draw_colored_polygon(Art.ellipse(Vector2(0, 0), Vector2(10, 4), 20), Color(0, 0, 0, 0.35))
	draw_colored_polygon(Art.ellipse(Vector2(0, -4), Vector2(9, 5), 24), Color("5c6370"))
	draw_colored_polygon(Art.ellipse(Vector2(0, -4.6), Vector2(6.4, 3.2), 24), Color("0e1418"))
	draw_arc(Vector2(0, -4.6), 6.0, PI * 1.1, PI * 1.6, 8, Color("7b8ba0"), 0.8, true)
	var ring := Art.ellipse(Vector2(0, -4), Vector2(9, 5), 24)
	ring.append(ring[0])
	draw_polyline(ring, Art.OUTLINE, 1.0, true)
	for x in [-8.0, 8.0]:
		draw_line(Vector2(x, -3), Vector2(x, -17), Art.OUTLINE, 2.4, true)
		draw_line(Vector2(x, -3), Vector2(x, -17), Color("4a3b30"), 1.4, true)
	draw_colored_polygon(PackedVector2Array([Vector2(-11, -15), Vector2(11, -15), Vector2(0, -22)]), Art.ROOF)
	draw_polyline(PackedVector2Array([Vector2(-11, -15), Vector2(11, -15), Vector2(0, -22), Vector2(-11, -15)]),
		Art.OUTLINE, 1.0, true)


func _draw_rock(at: Vector2, size: float) -> void:
	var points := PackedVector2Array()
	for i in 9:
		var angle := TAU * i / 9.0
		var wobble := 0.8 + 0.2 * sin(i * 2.7 + seed_value)
		points.append(at + Vector2(cos(angle) * size * wobble, sin(angle) * size * 0.65 * wobble - size * 0.4))
	draw_colored_polygon(Art.ellipse(at, Vector2(size * 1.1, size * 0.35), 12), Color(0, 0, 0, 0.35))
	draw_colored_polygon(points, Color("525a66"))
	draw_colored_polygon(Art.ellipse(at + Vector2(-size * 0.25, -size * 0.75), Vector2(size * 0.45, size * 0.2), 10),
		Color("6b7482"))
	points.append(points[0])
	draw_polyline(points, Art.OUTLINE, 1.0, true)


func _draw_bush() -> void:
	draw_colored_polygon(Art.ellipse(Vector2(0, 0), Vector2(9, 3), 14), Color(0, 0, 0, 0.35))
	for blob in [[Vector2(-4, -4), 5.0], [Vector2(4, -4), 5.0], [Vector2(0, -7), 5.5]]:
		draw_circle(blob[0], blob[1] + 0.8, Art.OUTLINE, true, -1.0, true)
	for blob in [[Vector2(-4, -4), 5.0, 0], [Vector2(4, -4), 5.0, 1], [Vector2(0, -7), 5.5, 2]]:
		draw_circle(blob[0], blob[1], Art.TREE[blob[2]], true, -1.0, true)


func _draw_notice_board() -> void:
	draw_colored_polygon(Art.ellipse(Vector2(0, 1), Vector2(9, 2.5), 14), Color(0, 0, 0, 0.4))
	for x in [-7.0, 7.0]:
		draw_line(Vector2(x, 1), Vector2(x, -16), Art.OUTLINE, 2.6, true)
		draw_line(Vector2(x, 1), Vector2(x, -16), Color("4a3a2e"), 1.6, true)
	var board := Rect2(Vector2(-9, -18), Vector2(18, 12))
	draw_rect(board.grow(1.0), Art.OUTLINE)
	draw_rect(board, Color("5b4636"))
	var papers := [Rect2(-7.5, -16.5, 5, 6), Rect2(-1.5, -17, 4.5, 5), Rect2(3.8, -15.5, 3.8, 6.5), Rect2(-1, -11.5, 4, 4)]
	for i in papers.size():
		draw_rect(papers[i], Color("c9c3b2").darkened(0.12 * (i % 2)))
		draw_line(papers[i].position + Vector2(0.8, 1.5), papers[i].position + Vector2(papers[i].size.x - 0.8, 1.5),
			Color("7d776a"), 0.4)
	draw_colored_polygon(PackedVector2Array([Vector2(-11, -18), Vector2(11, -18), Vector2(9, -21), Vector2(-9, -21)]), Art.ROOF)


func _draw_log_stand() -> void:
	draw_colored_polygon(Art.ellipse(Vector2(0, 1), Vector2(6, 2), 12), Color(0, 0, 0, 0.4))
	draw_line(Vector2(0, 1), Vector2(0, -9), Art.OUTLINE, 3.0, true)
	draw_line(Vector2(0, 1), Vector2(0, -9), Color("4a3a2e"), 2.0, true)
	var top := PackedVector2Array([Vector2(-7, -9), Vector2(7, -9), Vector2(6, -15), Vector2(-6, -15)])
	draw_colored_polygon(top, Color("5b4636"))
	draw_polyline(PackedVector2Array([top[0], top[1], top[2], top[3], top[0]]), Art.OUTLINE, 1.0, true)
	draw_rect(Rect2(Vector2(-5, -14.2), Vector2(4.6, 4.6)), Color("d6cfbc"))
	draw_rect(Rect2(Vector2(0.4, -14.2), Vector2(4.6, 4.6)), Color("cbc4b1"))
	for i in 3:
		draw_line(Vector2(-4.2, -13 + i * 1.3), Vector2(-1.2, -13 + i * 1.3), Color("7d776a"), 0.4)


func _draw_receiver() -> void:
	draw_colored_polygon(Art.ellipse(Vector2(0, 1), Vector2(9, 2.5), 14), Color(0, 0, 0, 0.4))
	var body := Rect2(Vector2(-8, -12), Vector2(16, 12))
	draw_rect(body.grow(1.0), Art.OUTLINE)
	draw_rect(body, Color("3a3f47"))
	draw_rect(Rect2(Vector2(-6.5, -10.5), Vector2(8, 6)), Color("0d2630"))
	draw_line(Vector2(-6, -7), Vector2(1, -7), Art.COLD, 0.6, true)
	for i in 2:
		draw_circle(Vector2(4.5, -9 + i * 4.5), 1.4, Color("70767f"), true, -1.0, true)
	draw_line(Vector2(5, -12), Vector2(9, -22), Color("70767f"), 0.9, true)


func _draw_key_hook() -> void:
	draw_line(Vector2(0, 1), Vector2(0, -16), Art.OUTLINE, 3.0, true)
	draw_line(Vector2(0, 1), Vector2(0, -16), Color("4a3a2e"), 2.0, true)
	draw_line(Vector2(0, -12), Vector2(3, -12), Color("8d939c"), 0.8, true)
	draw_arc(Vector2(3.5, -9.5), 2.2, 0, TAU, 12, Color("c9a640"), 0.8, true)
	draw_line(Vector2(4.5, -7.5), Vector2(5.5, -4.5), Color("c9a640"), 0.8, true)
	draw_circle(Vector2(2.5, -7), 0.9, Color("d8b54a"), true, -1.0, true)


func _draw_sign() -> void:
	# A wooden post with a board; the place name is shown over it as a label.
	draw_colored_polygon(Art.ellipse(Vector2(0, 0), Vector2(5, 1.8), 12), Color(0, 0, 0, 0.4))
	draw_line(Vector2(0, 0), Vector2(0, -12), Art.OUTLINE, 2.8, true)
	draw_line(Vector2(0, 0), Vector2(0, -12), Color("4a3a2e"), 1.8, true)
	var board := Rect2(Vector2(-8, -17), Vector2(16, 7))
	draw_rect(board.grow(1.0), Art.OUTLINE)
	draw_rect(board, Color("5b4636"))
	draw_line(board.position + Vector2(1, 2.5), board.position + Vector2(15, 2.5), Color("4a3a2e"), 0.5)
	draw_line(board.position + Vector2(1, 4.8), board.position + Vector2(15, 4.8), Color("4a3a2e"), 0.5)


func _draw_debris() -> void:
	# Fallen trunks across the road, with rocks and snapped branches.
	var r := footprint
	var trunks := [
		[r.position + Vector2(-6, r.size.y * 0.3), r.end + Vector2(8, -r.size.y * 0.55), 5.0],
		[Vector2(r.position.x + 4, r.end.y - 2), Vector2(r.end.x - 2, r.position.y + 4), 4.2],
	]
	for trunk in trunks:
		draw_line(trunk[0], trunk[1], Art.OUTLINE, trunk[2] * 2.0 + 2.0, true)
		draw_line(trunk[0], trunk[1], Color("3b2e25"), trunk[2] * 2.0, true)
		draw_line(trunk[0] + Vector2(0, -trunk[2] * 0.5), trunk[1] + Vector2(0, -trunk[2] * 0.5), Color("54433a"), 1.2, true)
		for i in 4:
			var p: Vector2 = trunk[0].lerp(trunk[1], 0.2 + i * 0.2)
			var twig := p + Vector2(4 - i * 3, -7 + (i % 2) * 12)
			draw_line(p, twig, Color("2d231c"), 1.2, true)
			draw_circle(twig, 3.5, Art.TREE[i % 3], true, -1.0, true)
	_draw_rock(Vector2(r.position.x + 10, r.end.y - 1), 6.0)
	_draw_rock(Vector2(r.end.x - 12, r.end.y + 1), 7.5)
	_draw_rock(Vector2(r.get_center().x + 4, r.position.y + 10), 5.0)
