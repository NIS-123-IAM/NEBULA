class_name NotebookScreen
extends CanvasLayer
## The notebook (N): what the player knows, as the server sends it, in two
## sections: Clues (facts found) and Statements (what people said, and who).
##
## Entries the player hasn't seen in the notebook yet are marked "new". Which
## ones were seen is screen state, not game truth: it is kept in the user
## settings by entry id, and cleared when a new game starts. Entry ids are
## unique to each game, so another save's entries all count as new.

signal closed

const SEEN_PATH := "user://notebook.cfg"
const MAX_SEEN := 1000
const PAPER := Color(0.87, 0.83, 0.73)
const INK := Color(0.16, 0.13, 0.1)
const FADED_INK := Color(0.36, 0.31, 0.25)
const HEADING_INK := Color(0.45, 0.16, 0.12)

## Where seen entries are kept; tests point this at a temporary file.
var seen_path := SEEN_PATH

var _root: ColorRect
var _scroll: ScrollContainer
var _objective: Label
var _clues: VBoxContainer
var _statements: VBoxContainer
var _close: Button
var _objective_text := ""
var _entries: Array = []
var _seen: Dictionary = {}
var _new_ids: Array = []


func _ready() -> void:
	layer = 12
	visible = false
	for arg in OS.get_cmdline_user_args():
		if arg.begins_with("--notebook-file="):
			seen_path = arg.trim_prefix("--notebook-file=")
	_load_seen()
	_build()


## The latest notebook from the server. Shown entries are redrawn at once.
func set_entries(objective: String, entries: Array) -> void:
	_objective_text = objective
	_entries = entries
	if visible:
		_render()


func open() -> void:
	# What is new is worked out as the notebook opens; from now on it is seen.
	_new_ids = []
	for entry in _entries:
		if not _seen.has(str(entry.get("id", ""))):
			_new_ids.append(str(entry.get("id", "")))
	_render()
	visible = true
	_scroll.scroll_vertical = 0
	_close.grab_focus()
	for id in _new_ids:
		_seen[id] = true
	_save_seen()


func close() -> void:
	if not visible:
		return
	visible = false
	_close.release_focus()
	closed.emit()


func toggle() -> void:
	if visible:
		close()
	else:
		open()


func is_open() -> bool:
	return visible


## A new game: nothing has been seen in it yet.
func forget_seen() -> void:
	_seen = {}
	_save_seen()


## For the tests: the shown sections, as {title: [{name, text, source, new}]}.
func sections() -> Dictionary:
	return {"Clues": _rows(_clues), "Statements": _rows(_statements)}


func objective_text() -> String:
	return _objective.text


func _rows(box: VBoxContainer) -> Array:
	var rows := []
	for child in box.get_children():
		if child.has_meta("entry"):
			rows.append(child.get_meta("entry"))
	return rows


func _render() -> void:
	_objective.text = _objective_text
	for box in [_clues, _statements]:
		for child in box.get_children():
			box.remove_child(child)
			child.queue_free()
	for entry in _entries:
		var statement: bool = entry.get("kind", "clue") == "statement"
		(_statements if statement else _clues).add_child(_entry_card(entry, statement))
	for box in [_clues, _statements]:
		if box.get_child_count() == 0:
			box.add_child(_ink_label("Nothing yet.", 16, FADED_INK))


func _entry_card(entry: Dictionary, statement: bool) -> Control:
	var id := str(entry.get("id", ""))
	var is_new := _new_ids.has(id)
	var source = entry.get("source", null)
	var card := VBoxContainer.new()
	card.add_theme_constant_override("separation", 3)
	card.set_meta("entry", {
		"name": str(entry.get("name", "")), "text": str(entry.get("text", "")),
		"source": str(source) if source != null else "", "new": is_new,
	})
	var head := HBoxContainer.new()
	head.add_theme_constant_override("separation", 10)
	card.add_child(head)
	head.add_child(_ink_label(str(entry.get("name", "")), 19, INK))
	if is_new:
		head.add_child(_new_tag())
	var body := _ink_label(str(entry.get("text", "")), 16, INK)
	body.custom_minimum_size = Vector2(600, 0)
	body.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	card.add_child(body)
	if statement and source != null:
		card.add_child(_ink_label("— " + str(source), 15, FADED_INK))
	var gap := Control.new()
	gap.custom_minimum_size = Vector2(0, 6)
	card.add_child(gap)
	return card


func _new_tag() -> Control:
	var tag := PanelContainer.new()
	var style := StyleBoxFlat.new()
	style.bg_color = Color(0.72, 0.2, 0.12)
	style.set_corner_radius_all(6)
	style.content_margin_left = 7
	style.content_margin_right = 7
	style.content_margin_top = 1
	style.content_margin_bottom = 1
	tag.add_theme_stylebox_override("panel", style)
	tag.size_flags_vertical = Control.SIZE_SHRINK_CENTER
	var text := Label.new()
	text.text = "new"
	text.add_theme_font_size_override("font_size", 13)
	text.add_theme_color_override("font_color", Color(1.0, 0.95, 0.85))
	tag.add_child(text)
	return tag


func _ink_label(text: String, size: int, color: Color) -> Label:
	var label := Label.new()
	label.text = text
	label.add_theme_font_size_override("font_size", size)
	label.add_theme_color_override("font_color", color)
	return label


func _load_seen() -> void:
	var config := ConfigFile.new()
	if config.load(seen_path) != OK:
		return
	for id in config.get_value("notebook", "seen", PackedStringArray()):
		_seen[str(id)] = true


func _save_seen() -> void:
	var ids := PackedStringArray(_seen.keys())
	if ids.size() > MAX_SEEN:
		ids = ids.slice(ids.size() - MAX_SEEN)
	var config := ConfigFile.new()
	config.set_value("notebook", "seen", ids)
	config.save(seen_path)


func _unhandled_input(event: InputEvent) -> void:
	if not visible:
		return
	if event.is_action_pressed("notebook") or event.is_action_pressed("pause") or event.is_action_pressed("ui_cancel"):
		close()
		get_viewport().set_input_as_handled()


func _build() -> void:
	_root = Ui.full_rect(Color(0.0, 0.0, 0.02, 0.55))
	add_child(_root)
	_root.gui_input.connect(func(event: InputEvent) -> void:
		# A tap or click beside the page closes the notebook.
		if (event is InputEventScreenTouch or event is InputEventMouseButton) and event.pressed:
			close())
	var center := Ui.centered(_root)
	var page := PanelContainer.new()
	var style := StyleBoxFlat.new()
	style.bg_color = PAPER
	style.set_corner_radius_all(6)
	style.set_content_margin_all(28)
	style.border_color = Color(0.55, 0.47, 0.35)
	style.set_border_width_all(2)
	style.shadow_color = Color(0, 0, 0, 0.5)
	style.shadow_size = 18
	page.add_theme_stylebox_override("panel", style)
	page.custom_minimum_size = Vector2(720, 660)
	page.mouse_filter = Control.MOUSE_FILTER_STOP
	center.add_child(page)
	var column := VBoxContainer.new()
	column.add_theme_constant_override("separation", 12)
	page.add_child(column)
	column.add_child(_ink_label("Notebook", 30, INK))
	_objective = _ink_label("", 17, FADED_INK)
	_objective.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	_objective.custom_minimum_size = Vector2(640, 0)
	column.add_child(_objective)
	_scroll = ScrollContainer.new()
	_scroll.size_flags_vertical = Control.SIZE_EXPAND_FILL
	_scroll.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	column.add_child(_scroll)
	var sections := VBoxContainer.new()
	sections.add_theme_constant_override("separation", 10)
	sections.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_scroll.add_child(sections)
	_clues = _section(sections, "Clues")
	_statements = _section(sections, "Statements")
	_close = Ui.button("Close (N)", close, 180)
	_close.size_flags_horizontal = Control.SIZE_SHRINK_CENTER
	for state in ["normal", "hover", "pressed", "focus"]:
		var look := StyleBoxFlat.new()
		look.bg_color = Color(0.36, 0.26, 0.18) if state != "hover" else Color(0.44, 0.32, 0.22)
		look.set_corner_radius_all(6)
		look.set_content_margin_all(8)
		if state == "focus":
			look.draw_center = false
			look.border_color = Color(0.2, 0.12, 0.08)
			look.set_border_width_all(2)
		_close.add_theme_stylebox_override(state, look)
	_close.add_theme_color_override("font_color", PAPER)
	_close.add_theme_color_override("font_hover_color", Color.WHITE)
	_close.add_theme_color_override("font_focus_color", PAPER)
	column.add_child(_close)


func _section(parent: VBoxContainer, title: String) -> VBoxContainer:
	var heading := _ink_label(title, 22, HEADING_INK)
	parent.add_child(heading)
	var rule := ColorRect.new()
	rule.color = Color(HEADING_INK, 0.45)
	rule.custom_minimum_size = Vector2(0, 2)
	parent.add_child(rule)
	var box := VBoxContainer.new()
	box.add_theme_constant_override("separation", 4)
	parent.add_child(box)
	return box
