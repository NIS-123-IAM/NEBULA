class_name MapView
extends Control
## Draws the places the server says are open, the lines between them, and the
## current place. Placeholder art: coloured boxes and labels.
##
## Knows no place by name or ID. Clicking any place just reports it; the server
## decides whether the move is possible.

signal location_clicked(location_id: String)

const BOX_SIZE := Vector2(170, 56)
const LINE_COLOR := Color(0.55, 0.6, 0.7)
const PLACE_COLOR := Color(0.2, 0.26, 0.36)
const CURRENT_COLOR := Color(0.85, 0.62, 0.2)
const NEXT_DOOR_COLOR := Color(0.24, 0.4, 0.52)

var locations: Array = []
var _buttons := {}
var _layout := {}


func _ready() -> void:
	resized.connect(_place_buttons)


## Show the open places exactly as the server listed them.
func set_locations(new_locations: Array) -> void:
	locations = new_locations
	for button in _buttons.values():
		button.queue_free()
	_buttons.clear()
	_layout = _compute_layout()
	var current_links: Array = []
	for place in locations:
		if place.get("current", false):
			current_links = place.get("connections", [])
	for place in locations:
		var button := Button.new()
		var place_id: String = place.get("id", "")
		button.text = place.get("name", place_id)
		button.name = "Place_" + place_id
		button.custom_minimum_size = BOX_SIZE
		button.size = BOX_SIZE
		button.tooltip_text = "Travel here"
		var color := PLACE_COLOR
		if place.get("current", false):
			color = CURRENT_COLOR
			button.tooltip_text = "You are here"
		elif place_id in current_links:
			color = NEXT_DOOR_COLOR
		_style(button, color, place.get("current", false))
		button.pressed.connect(func() -> void: location_clicked.emit(place_id))
		add_child(button)
		_buttons[place_id] = button
	_place_buttons()


func set_disabled(disabled: bool) -> void:
	for button in _buttons.values():
		button.disabled = disabled


func place_count() -> int:
	return _buttons.size()


## Columns by steps from the first listed place; rows by order within a column.
## A newly opened place is further along, so the others don't move.
func _compute_layout() -> Dictionary:
	var by_id := {}
	for place in locations:
		by_id[place.get("id", "")] = place
	var depth := {}
	var order: Array = []
	for start in by_id.keys():
		if depth.has(start):
			continue
		var base := 0
		for value in depth.values():
			base = maxi(base, value + 1)
		depth[start] = base
		var queue: Array = [start]
		while not queue.is_empty():
			var here: String = queue.pop_front()
			order.append(here)
			for next in by_id[here].get("connections", []):
				if by_id.has(next) and not depth.has(next):
					depth[next] = depth[here] + 1
					queue.append(next)
	var columns := {}
	for place_id in order:
		var column: int = depth[place_id]
		if not columns.has(column):
			columns[column] = []
		columns[column].append(place_id)
	var layout := {}
	var column_count: int = columns.size()
	for column in columns.keys():
		var ids: Array = columns[column]
		for row in ids.size():
			# Fractions of the map area; a gentle zig-zag keeps a chain readable.
			var x: float = (column + 0.5) / max(column_count, 1)
			var y: float = (row + 0.5) / ids.size()
			if ids.size() == 1:
				y = 0.42 if column % 2 == 0 else 0.58
			layout[ids[row]] = Vector2(x, y)
	return layout


func _center(place_id: String) -> Vector2:
	var fraction: Vector2 = _layout.get(place_id, Vector2(0.5, 0.5))
	var margin := BOX_SIZE * 0.6
	var area := size - margin * 2
	return margin + Vector2(fraction.x * area.x, fraction.y * area.y)


func _place_buttons() -> void:
	for place_id in _buttons.keys():
		_buttons[place_id].position = _center(place_id) - BOX_SIZE / 2
	queue_redraw()


func _draw() -> void:
	draw_rect(Rect2(Vector2.ZERO, size), Color(0.09, 0.1, 0.14))
	var drawn := {}
	for place in locations:
		var from_id: String = place.get("id", "")
		for to_id in place.get("connections", []):
			if not _buttons.has(to_id):
				continue
			var key := [from_id, to_id]
			key.sort()
			if drawn.has(str(key)):
				continue
			drawn[str(key)] = true
			draw_line(_center(from_id), _center(to_id), LINE_COLOR, 3.0, true)


func _style(button: Button, color: Color, current: bool) -> void:
	for state_name in ["normal", "hover", "pressed", "disabled", "focus"]:
		var box := StyleBoxFlat.new()
		box.bg_color = color
		if state_name == "hover":
			box.bg_color = color.lightened(0.15)
		elif state_name == "pressed":
			box.bg_color = color.darkened(0.15)
		elif state_name == "focus":
			box.draw_center = false
		box.set_corner_radius_all(8)
		box.set_border_width_all(3 if current else 1)
		box.border_color = Color.WHITE if current else color.lightened(0.3)
		button.add_theme_stylebox_override(state_name, box)
	button.add_theme_color_override("font_color", Color.BLACK if current else Color.WHITE)
	button.add_theme_color_override("font_hover_color", Color.BLACK if current else Color.WHITE)
