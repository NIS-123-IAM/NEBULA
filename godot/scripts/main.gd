extends Control
## The NEBULA main screen. Presentation only: Python owns all game truth.
##
## Every click and typed line goes to the Python server, and the screen is
## redrawn from the state it sends back. No rules, story or knowledge live here.

const OFFLINE_HELP := "Start it from the NEBULA folder with:\n\n    python server.py\n\nthen press Retry."
const PLAYER_COLOR := Color(0.6, 0.8, 1.0)
const NOTE_COLOR := Color(0.65, 0.65, 0.65)
const ERROR_COLOR := Color(1.0, 0.55, 0.45)

## The last state the server sent. Read by the headless smoke test.
var state: Dictionary = {}

var client: BridgeClient
var map_view: MapView

var _objective: Label
var _status: Label
var _location: Label
var _people: VBoxContainer
var _clues: Label
var _look: Button
var _investigate: Button
var _new_game: Button
var _confirm_row: HBoxContainer
var _log: RichTextLabel
var _text_box: LineEdit
var _send: Button
var _offline: PanelContainer
var _offline_text: Label


func _ready() -> void:
	client = BridgeClient.new()
	client.base_url = _server_url()
	add_child(client)
	client.replied.connect(_on_replied)
	client.unreachable.connect(_on_unreachable)
	_build()
	_start()


func _server_url() -> String:
	# Run with "-- --port=NNNN" to use another port, as with python server.py --port NNNN.
	for arg in OS.get_cmdline_user_args():
		if arg.begins_with("--port="):
			return "http://127.0.0.1:%d" % int(arg.trim_prefix("--port="))
	return BridgeClient.DEFAULT_URL


func _start() -> void:
	_offline.visible = false
	_set_status("Connecting to the game…")
	client.get_json("/intro")


# Sending what the player did.

func _send_action(kind: String, target: Variant, echo: String) -> void:
	if client.busy:
		return
	_echo(echo)
	client.post_json("/action", {"kind": kind, "target": target})
	_set_busy(true)


func _on_location_clicked(location_id: String) -> void:
	_send_action("move", location_id, "Travel to " + _location_name(location_id))


func _on_talk_pressed(character_id: String, character_name: String) -> void:
	_send_action("talk", character_id, "Talk to " + character_name)


func _on_text_submitted(_text: String = "") -> void:
	var text := _text_box.text.strip_edges()
	if text.is_empty() or client.busy:
		return
	_text_box.clear()
	_echo(text)
	client.post_json("/say", {"text": text})
	_set_busy(true)


func _on_new_game_pressed() -> void:
	if client.busy:
		return
	_echo("New game")
	client.post_json("/new-game", {})
	_set_busy(true)


func _on_new_game_answer(answer: String) -> void:
	if client.busy:
		return
	_echo(answer.capitalize())
	client.post_json("/new-game/answer", {"answer": answer})
	_set_busy(true)


# Showing what the server replied.

func _on_replied(_path: String, ok: bool, _status_code: int, data: Dictionary) -> void:
	_set_busy(false)
	if not ok:
		_note(str(data.get("error", "The game refused that request.")), ERROR_COLOR)
		_set_status("Connected")
		return
	if data.get("new_game", false):
		_log.clear()
	var text: String = data.get("text", "")
	if not text.strip_edges().is_empty():
		_write(text.strip_edges())
	if data.has("state"):
		_apply_state(data["state"])


func _on_unreachable(message: String) -> void:
	_set_busy(false)
	_offline_text.text = message + "\n\n" + OFFLINE_HELP
	_offline.visible = true
	_set_status("Not connected")


func _apply_state(new_state: Dictionary) -> void:
	state = new_state
	_objective.text = str(state.get("objective", ""))
	var here: Dictionary = state.get("location", {})
	_location.text = "You are at: " + str(here.get("name", "?"))
	map_view.set_locations(state.get("locations", []))

	for child in _people.get_children():
		child.queue_free()
	var people: Array = state.get("characters_here", [])
	if people.is_empty():
		var nobody := Label.new()
		nobody.text = "Nobody is here."
		nobody.add_theme_color_override("font_color", NOTE_COLOR)
		_people.add_child(nobody)
	for person in people:
		var button := Button.new()
		var person_id: String = person.get("id", "")
		var person_name: String = person.get("name", person_id)
		button.text = "Talk to " + person_name
		button.name = "Talk_" + person_id
		button.pressed.connect(_on_talk_pressed.bind(person_id, person_name))
		_people.add_child(button)

	var clue_lines: Array = []
	for clue in state.get("clues", []):
		clue_lines.append("• " + str(clue.get("text", "")))
	_clues.text = "\n".join(clue_lines) if not clue_lines.is_empty() else "Nothing yet."

	_confirm_row.visible = state.get("awaiting", null) == "new_game"
	var status := "Case solved" if state.get("case_solved", false) else "Connected"
	if not state.get("ai_available", false):
		status += " (local AI off: simple commands only)"
	_set_status(status)
	_set_busy(false)


func _location_name(location_id: String) -> String:
	for place in state.get("locations", []):
		if place.get("id", "") == location_id:
			return str(place.get("name", location_id))
	return location_id


# Log helpers. Server text is added as plain text, never as markup.

func _write(text: String) -> void:
	_log.add_text(text)
	_log.newline()
	_log.newline()


func _echo(text: String) -> void:
	_note("> " + text, PLAYER_COLOR)


func _note(text: String, color: Color) -> void:
	_log.push_color(color)
	_log.add_text(text)
	_log.pop()
	_log.newline()


func _set_status(text: String) -> void:
	_status.text = text


func _set_busy(busy: bool) -> void:
	for button in [_look, _investigate, _new_game, _send]:
		button.disabled = busy
	for child in _people.get_children():
		if child is Button:
			child.disabled = busy
	for child in _confirm_row.get_children():
		if child is Button:
			child.disabled = busy
	map_view.set_disabled(busy)
	_text_box.editable = not busy
	if busy:
		_set_status("…")


# Building the screen. Placeholder art: plain panels, boxes and labels.

func _build() -> void:
	var background := ColorRect.new()
	background.color = Color(0.12, 0.13, 0.17)
	background.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	add_child(background)

	var margin := MarginContainer.new()
	margin.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	for side in ["left", "right", "top", "bottom"]:
		margin.add_theme_constant_override("margin_" + side, 12)
	add_child(margin)

	var page := VBoxContainer.new()
	page.add_theme_constant_override("separation", 8)
	margin.add_child(page)

	var header := HBoxContainer.new()
	page.add_child(header)
	var title := Label.new()
	title.text = "NEBULA: Lumen"
	title.add_theme_font_size_override("font_size", 22)
	header.add_child(title)
	_objective = Label.new()
	_objective.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_objective.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_objective.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	header.add_child(_objective)
	_status = Label.new()
	_status.add_theme_color_override("font_color", NOTE_COLOR)
	header.add_child(_status)

	var middle := HBoxContainer.new()
	middle.size_flags_vertical = Control.SIZE_EXPAND_FILL
	middle.size_flags_stretch_ratio = 1.2
	middle.add_theme_constant_override("separation", 12)
	page.add_child(middle)

	map_view = MapView.new()
	map_view.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	map_view.size_flags_vertical = Control.SIZE_EXPAND_FILL
	map_view.custom_minimum_size = Vector2(500, 260)
	map_view.location_clicked.connect(_on_location_clicked)
	middle.add_child(map_view)

	var side := VBoxContainer.new()
	side.custom_minimum_size = Vector2(330, 0)
	side.add_theme_constant_override("separation", 8)
	middle.add_child(side)

	_location = Label.new()
	_location.add_theme_font_size_override("font_size", 18)
	_location.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	side.add_child(_location)

	var actions := HBoxContainer.new()
	side.add_child(actions)
	_look = _button("Look around", func() -> void: _send_action("look", null, "Look around"))
	_investigate = _button("Investigate", func() -> void: _send_action("investigate", null, "Investigate"))
	actions.add_child(_look)
	actions.add_child(_investigate)

	side.add_child(_heading("People here"))
	_people = VBoxContainer.new()
	side.add_child(_people)

	side.add_child(_heading("Clues"))
	var clue_scroll := ScrollContainer.new()
	clue_scroll.size_flags_vertical = Control.SIZE_EXPAND_FILL
	clue_scroll.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	side.add_child(clue_scroll)
	_clues = Label.new()
	_clues.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	_clues.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_clues.text = "Nothing yet."
	clue_scroll.add_child(_clues)

	_new_game = _button("New game", _on_new_game_pressed)
	side.add_child(_new_game)
	_confirm_row = HBoxContainer.new()
	_confirm_row.visible = false
	side.add_child(_confirm_row)
	var confirm_label := Label.new()
	confirm_label.text = "Start a new game?"
	_confirm_row.add_child(confirm_label)
	_confirm_row.add_child(_button("Yes", _on_new_game_answer.bind("yes")))
	_confirm_row.add_child(_button("No", _on_new_game_answer.bind("no")))

	_log = RichTextLabel.new()
	_log.size_flags_vertical = Control.SIZE_EXPAND_FILL
	_log.scroll_following = true
	_log.selection_enabled = true
	_log.bbcode_enabled = false
	_log.custom_minimum_size = Vector2(0, 220)
	page.add_child(_log)

	var input_row := HBoxContainer.new()
	page.add_child(input_row)
	_text_box = LineEdit.new()
	_text_box.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_text_box.placeholder_text = "Speak to someone, e.g. \"Mara, what did you see?\", or type 'hint' or 'help'"
	_text_box.text_submitted.connect(_on_text_submitted)
	input_row.add_child(_text_box)
	_send = _button("Send", _on_text_submitted)
	input_row.add_child(_send)

	_offline = PanelContainer.new()
	_offline.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	_offline.visible = false
	var shade := StyleBoxFlat.new()
	shade.bg_color = Color(0.05, 0.05, 0.08, 0.94)
	_offline.add_theme_stylebox_override("panel", shade)
	add_child(_offline)
	var center := CenterContainer.new()
	_offline.add_child(center)
	var box := VBoxContainer.new()
	box.add_theme_constant_override("separation", 16)
	center.add_child(box)
	_offline_text = Label.new()
	_offline_text.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	box.add_child(_offline_text)
	var retry := _button("Retry", _start)
	retry.name = "Retry"
	box.add_child(retry)


func _button(text: String, action: Callable) -> Button:
	var button := Button.new()
	button.text = text
	button.pressed.connect(action)
	return button


func _heading(text: String) -> Label:
	var label := Label.new()
	label.text = text
	label.add_theme_color_override("font_color", NOTE_COLOR)
	return label
