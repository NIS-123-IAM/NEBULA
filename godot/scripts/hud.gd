class_name Hud
extends CanvasLayer
## Everything drawn over the world: messages, the area name, the interact
## prompt, the dialogue box, the notebook, the pause menu and touch controls.
##
## Shows text exactly as the server sent it (plain text, never markup) and
## reports what the player pressed; it makes no game decisions.

signal hint_pressed
signal interact_pressed
signal new_game_pressed
signal new_game_answered(answer: String)
signal quit_pressed
signal retry_pressed
signal dialogue_said(text: String)
signal dialogue_showed(item_id: String)
signal dialogue_closed
signal touch_setting_changed(enabled: bool)
signal brightness_changed(value: float)
signal volume_changed(value: float)
signal reduce_flashing_changed(enabled: bool)
signal story_pressed
signal story_closed

const SHOW_HELP := "To present evidence, use Show."
const PLAYER_COLOR := Color(0.6, 0.82, 1.0)
const NOTE_COLOR := Color(0.75, 0.75, 0.78)
const ERROR_COLOR := Color(1.0, 0.6, 0.5)
const MAX_MESSAGES := 40
## Portrait art: <character_id>_<expression>.png. Missing ones fall back to
## the neutral portrait, then to none.
const PORTRAIT_DIR := "res://assets/portraits"
const PORTRAIT_SIZE := 220.0

var dialogue_open := false
var dialogue_person := ""
var joystick: TouchStick
## Where portraits are looked for; tests point this at a temporary folder.
var portrait_dir := PORTRAIT_DIR

var _area: Label
var _messages: RichTextLabel
var _message_count := 0
var _status: Label
var _banner: Label
var _banner_tween: Tween
var _prompt: Label
var _dialogue: PanelContainer
var _dialogue_name: Label
var _dialogue_log: RichTextLabel
var _dialogue_input: LineEdit
var _dialogue_send: Button
var _dialogue_show: MenuButton
var _portrait: TextureRect
var _portrait_path := ""
var _brightness: HSlider
var _volume: HSlider
var _flashing_toggle: CheckButton
var _story: ColorRect
var _story_text: Label
var _story_button: Button
var _notebook: PanelContainer
var _notebook_text: RichTextLabel
var _pause: PanelContainer
var _confirm_row: HBoxContainer
var _touch_toggle: CheckButton
var _ending: PanelContainer
var _ending_text: RichTextLabel
var _offline: PanelContainer
var _offline_text: Label
var _touch: Control
var _interact_button: Button
var _top_buttons: Array = []
var _show_ids: Array = []


func _ready() -> void:
	layer = 10
	_build()


# Messages and labels.

func show_message(text: String, color: Color = Color.WHITE) -> void:
	if text.strip_edges().is_empty():
		return
	if _message_count >= MAX_MESSAGES:
		_messages.clear()
		_message_count = 0
	if _message_count > 0:
		_messages.newline()
	_messages.push_color(color)
	_messages.add_text(text.strip_edges())
	_messages.pop()
	_messages.newline()
	_message_count += 1


func message_text() -> String:
	return _messages.get_parsed_text()


func set_area(area_name: String) -> void:
	_area.text = area_name


func banner(text: String) -> void:
	_banner.text = text
	_banner.modulate.a = 1.0
	if _banner_tween:
		_banner_tween.kill()
	_banner_tween = create_tween()
	_banner_tween.tween_interval(1.6)
	_banner_tween.tween_property(_banner, "modulate:a", 0.0, 0.8)


func set_prompt(text: String) -> void:
	_prompt.text = text
	_prompt.visible = text != ""
	_interact_button.disabled = text == ""


func set_status(text: String) -> void:
	_status.text = text


# Dialogue.

func open_dialogue(person_id: String, person_name: String) -> void:
	dialogue_open = true
	dialogue_person = person_id
	_dialogue_name.text = person_name
	_dialogue_log.clear()
	# Always the neutral portrait for now; expressions come later.
	set_portrait(person_id, "neutral")
	_dialogue.visible = true
	_dialogue_input.clear()
	_dialogue_input.grab_focus()


func dialogue_line(text: String, from_player: bool = false) -> void:
	if text.strip_edges().is_empty():
		return
	if from_player:
		_dialogue_log.push_color(PLAYER_COLOR)
		_dialogue_log.add_text("You: " + text.strip_edges())
		_dialogue_log.pop()
	else:
		_dialogue_log.add_text(text.strip_edges())
	_dialogue_log.newline()
	_dialogue_log.newline()


func dialogue_text() -> String:
	return _dialogue_log.get_parsed_text()


## The portrait file for a character and expression: the exact one if it
## exists, else their neutral one, else "" for no portrait.
func portrait_for(person_id: String, expression: String) -> String:
	for file_name in ["%s_%s.png" % [person_id, expression], "%s_neutral.png" % person_id]:
		var path := portrait_dir.path_join(file_name)
		if ResourceLoader.exists(path) or FileAccess.file_exists(path):
			return path
	return ""


func set_portrait(person_id: String, expression: String) -> void:
	_portrait_path = portrait_for(person_id, expression)
	_portrait.texture = _load_picture(_portrait_path) if _portrait_path != "" else null
	if _portrait.texture == null:
		_portrait_path = ""
	_portrait.visible = _portrait.texture != null


## The portrait file shown in the dialogue box, or "" for none.
func portrait_shown() -> String:
	return _portrait_path


func _load_picture(path: String) -> Texture2D:
	if ResourceLoader.exists(path):
		return load(path) as Texture2D
	var image := Image.load_from_file(ProjectSettings.globalize_path(path))
	return ImageTexture.create_from_image(image) if image != null else null


func close_dialogue() -> void:
	if not dialogue_open:
		return
	dialogue_open = false
	dialogue_person = ""
	_dialogue.visible = false
	_dialogue_input.release_focus()
	dialogue_closed.emit()


func say_in_dialogue(text: String) -> void:
	_dialogue_input.text = text
	_on_dialogue_send()


func show_in_dialogue(item_id: String) -> void:
	dialogue_showed.emit(item_id)


# Notebook, pause, ending, offline.

func set_notebook(objective: String, entries: Array) -> void:
	_notebook_text.clear()
	_notebook_text.push_color(NOTE_COLOR)
	_notebook_text.add_text(objective)
	_notebook_text.pop()
	_notebook_text.newline()
	_notebook_text.newline()
	if entries.is_empty():
		_notebook_text.add_text("Nothing written down yet.")
	for entry in entries:
		_notebook_text.push_bold()
		_notebook_text.add_text(str(entry.get("name", "")))
		_notebook_text.pop()
		_notebook_text.newline()
		_notebook_text.add_text(str(entry.get("text", "")))
		_notebook_text.newline()
		_notebook_text.newline()
	var popup := _dialogue_show.get_popup()
	popup.clear()
	_show_ids.clear()
	for entry in entries:
		popup.add_item(str(entry.get("name", "")))
		_show_ids.append(str(entry.get("id", "")))
	_dialogue_show.disabled = entries.is_empty()


func toggle_notebook() -> void:
	_notebook.visible = not _notebook.visible


func notebook_open() -> bool:
	return _notebook.visible


func close_notebook() -> void:
	_notebook.visible = false


func set_paused(paused: bool) -> void:
	_pause.visible = paused
	if not paused:
		_confirm_row.visible = false


func is_paused() -> bool:
	return _pause.visible


func set_confirming_new_game(confirming: bool) -> void:
	_confirm_row.visible = confirming
	if confirming:
		_pause.visible = true


func show_ending(text: String) -> void:
	_ending_text.clear()
	_ending_text.add_text(text.strip_edges())
	_ending.visible = true


func ending_open() -> bool:
	return _ending.visible


## manual: the server is started by hand, so say how; otherwise Retry restarts it.
func show_offline(message: String, manual: bool = true, details: String = "") -> void:
	if manual:
		_offline_text.text = message + "\n\nStart it from the NEBULA folder with:\n\n    python server.py\n\nthen press Retry."
	else:
		_offline_text.text = message + ("\n\n" + details if details != "" else "") + "\n\nPress Retry to start it again."
	_offline.visible = true


func hide_offline() -> void:
	_offline.visible = false


func offline_visible() -> bool:
	return _offline.visible


func offline_text() -> String:
	return _offline_text.text


## Show story text from the server in the centred panel, with a button to close it.
func show_story(text: String, button_text: String) -> void:
	# Each line from the server is its own paragraph (the objective, then the story).
	_story_text.text = "\n\n".join(Array(text.strip_edges().split("\n")).filter(func(line): return line.strip_edges() != ""))
	_story_button.text = button_text
	_story.visible = true
	_story_button.grab_focus()


func close_story() -> void:
	if not _story.visible:
		return
	_story.visible = false
	_story_button.release_focus()
	story_closed.emit()


func story_open() -> bool:
	return _story.visible


func story_text() -> String:
	return _story_text.text


func story_button_text() -> String:
	return _story_button.text


## Press the panel's button, as a click would. For the tests.
func press_story_button() -> void:
	_story_button.pressed.emit()


func set_touch_controls(enabled: bool) -> void:
	_touch.visible = enabled
	_touch_toggle.set_pressed_no_signal(enabled)


func touch_controls() -> bool:
	return _touch.visible


## Show saved display and sound settings in the menu, without reporting them back.
func set_settings(brightness: float, volume: float, reduce_flashing: bool) -> void:
	_brightness.set_value_no_signal(brightness)
	_volume.set_value_no_signal(volume)
	_flashing_toggle.set_pressed_no_signal(reduce_flashing)


func settings() -> Dictionary:
	return {"brightness": _brightness.value, "volume": _volume.value, "reduce_flashing": _flashing_toggle.button_pressed}


func set_busy(busy: bool) -> void:
	_dialogue_send.disabled = busy
	_dialogue_input.editable = not busy
	_dialogue_show.disabled = busy or _show_ids.is_empty()
	for button in _top_buttons:
		button.disabled = busy
	if busy:
		set_status("…")


# Building.

func _build() -> void:
	var root := Control.new()
	root.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	root.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(root)

	# Top left: the place and the latest messages.
	var corner := VBoxContainer.new()
	corner.position = Vector2(16, 12)
	corner.custom_minimum_size = Vector2(480, 0)
	corner.mouse_filter = Control.MOUSE_FILTER_IGNORE
	root.add_child(corner)
	_area = Label.new()
	_area.add_theme_font_size_override("font_size", 24)
	_area.add_theme_color_override("font_outline_color", Color.BLACK)
	_area.add_theme_constant_override("outline_size", 6)
	corner.add_child(_area)
	var message_panel := _panel(Color(0.05, 0.06, 0.1, 0.72))
	message_panel.custom_minimum_size = Vector2(480, 140)
	message_panel.mouse_filter = Control.MOUSE_FILTER_IGNORE
	corner.add_child(message_panel)
	_messages = RichTextLabel.new()
	_messages.bbcode_enabled = false
	_messages.scroll_following = true
	_messages.mouse_filter = Control.MOUSE_FILTER_PASS
	message_panel.add_child(_messages)

	# Top right: notebook, hint, menu and connection status.
	var top_right := VBoxContainer.new()
	top_right.set_anchors_and_offsets_preset(Control.PRESET_TOP_RIGHT)
	top_right.position = Vector2(-16, 12)
	top_right.grow_horizontal = Control.GROW_DIRECTION_BEGIN
	top_right.alignment = BoxContainer.ALIGNMENT_END
	root.add_child(top_right)
	var buttons := HBoxContainer.new()
	buttons.alignment = BoxContainer.ALIGNMENT_END
	top_right.add_child(buttons)
	for entry in [["Story", func() -> void: story_pressed.emit()], ["Notebook (N)", toggle_notebook], ["Hint (H)", func() -> void: hint_pressed.emit()],
			["Menu (Esc)", func() -> void: set_paused(not is_paused())]]:
		var button := _button(entry[0], entry[1])
		button.focus_mode = Control.FOCUS_NONE
		buttons.add_child(button)
		_top_buttons.append(button)
	_status = Label.new()
	_status.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
	_status.add_theme_color_override("font_color", NOTE_COLOR)
	_status.add_theme_color_override("font_outline_color", Color.BLACK)
	_status.add_theme_constant_override("outline_size", 4)
	top_right.add_child(_status)

	# Middle: the place name when entering it.
	_banner = Label.new()
	_banner.set_anchors_and_offsets_preset(Control.PRESET_CENTER_TOP)
	_banner.position = Vector2(-300, 120)
	_banner.custom_minimum_size = Vector2(600, 0)
	_banner.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_banner.add_theme_font_size_override("font_size", 40)
	_banner.add_theme_color_override("font_outline_color", Color.BLACK)
	_banner.add_theme_constant_override("outline_size", 10)
	_banner.modulate.a = 0.0
	_banner.mouse_filter = Control.MOUSE_FILTER_IGNORE
	root.add_child(_banner)

	# Bottom middle: what E would do.
	_prompt = Label.new()
	_prompt.set_anchors_and_offsets_preset(Control.PRESET_CENTER_BOTTOM)
	_prompt.position = Vector2(-250, -70)
	_prompt.custom_minimum_size = Vector2(500, 0)
	_prompt.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_prompt.add_theme_font_size_override("font_size", 22)
	_prompt.add_theme_color_override("font_outline_color", Color.BLACK)
	_prompt.add_theme_constant_override("outline_size", 8)
	_prompt.visible = false
	root.add_child(_prompt)

	_build_touch(root)
	_build_dialogue(root)
	_build_notebook(root)
	_build_pause(root)
	_build_ending(root)
	_build_story(root)
	_build_offline(root)


func _build_touch(root: Control) -> void:
	_touch = Control.new()
	_touch.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	_touch.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_touch.visible = false
	root.add_child(_touch)
	joystick = TouchStick.new()
	joystick.set_anchors_and_offsets_preset(Control.PRESET_BOTTOM_LEFT)
	joystick.position = Vector2(40, -200)
	_touch.add_child(joystick)
	_interact_button = _button("Interact", func() -> void: interact_pressed.emit())
	_interact_button.set_anchors_and_offsets_preset(Control.PRESET_BOTTOM_RIGHT)
	_interact_button.custom_minimum_size = Vector2(130, 130)
	_interact_button.position = Vector2(-170, -190)
	_interact_button.focus_mode = Control.FOCUS_NONE
	_interact_button.add_theme_font_size_override("font_size", 22)
	_touch.add_child(_interact_button)


func _build_dialogue(root: Control) -> void:
	_dialogue = _panel(Color(0.08, 0.09, 0.14, 0.95))
	_dialogue.set_anchors_and_offsets_preset(Control.PRESET_BOTTOM_WIDE)
	_dialogue.offset_top = -300
	_dialogue.offset_left = 24
	_dialogue.offset_right = -24
	_dialogue.offset_bottom = -16
	_dialogue.visible = false
	root.add_child(_dialogue)
	var columns := HBoxContainer.new()
	columns.add_theme_constant_override("separation", 14)
	_dialogue.add_child(columns)
	_portrait = TextureRect.new()
	_portrait.custom_minimum_size = Vector2(PORTRAIT_SIZE, PORTRAIT_SIZE)
	_portrait.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
	_portrait.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_CENTERED
	_portrait.size_flags_vertical = Control.SIZE_SHRINK_CENTER
	_portrait.visible = false
	columns.add_child(_portrait)
	var box := VBoxContainer.new()
	box.add_theme_constant_override("separation", 6)
	box.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	columns.add_child(box)
	var header := HBoxContainer.new()
	box.add_child(header)
	_dialogue_name = Label.new()
	_dialogue_name.add_theme_font_size_override("font_size", 22)
	_dialogue_name.add_theme_color_override("font_color", Color(1.0, 0.85, 0.45))
	_dialogue_name.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	header.add_child(_dialogue_name)
	header.add_child(_button("Close (Esc)", close_dialogue))
	_dialogue_log = RichTextLabel.new()
	_dialogue_log.bbcode_enabled = false
	_dialogue_log.scroll_following = true
	_dialogue_log.size_flags_vertical = Control.SIZE_EXPAND_FILL
	_dialogue_log.add_theme_font_size_override("normal_font_size", 18)
	box.add_child(_dialogue_log)
	var row := HBoxContainer.new()
	box.add_child(row)
	_dialogue_input = LineEdit.new()
	_dialogue_input.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_dialogue_input.placeholder_text = "Type what you say, then press Enter"
	_dialogue_input.text_submitted.connect(func(_text: String) -> void: _on_dialogue_send())
	row.add_child(_dialogue_input)
	_dialogue_send = _button("Say", _on_dialogue_send)
	row.add_child(_dialogue_send)
	_dialogue_show = MenuButton.new()
	_dialogue_show.text = "Show ▾"
	_dialogue_show.flat = false
	_dialogue_show.disabled = true
	_dialogue_show.get_popup().id_pressed.connect(_on_show_chosen)
	row.add_child(_dialogue_show)
	var help := Label.new()
	help.text = SHOW_HELP
	help.add_theme_color_override("font_color", NOTE_COLOR)
	box.add_child(help)


func _build_notebook(root: Control) -> void:
	_notebook = _panel(Color(0.12, 0.1, 0.07, 0.97))
	_notebook.set_anchors_and_offsets_preset(Control.PRESET_CENTER)
	_notebook.custom_minimum_size = Vector2(620, 460)
	_notebook.position = Vector2(-310, -230)
	_notebook.visible = false
	root.add_child(_notebook)
	var box := VBoxContainer.new()
	_notebook.add_child(box)
	var title := Label.new()
	title.text = "Notebook"
	title.add_theme_font_size_override("font_size", 24)
	box.add_child(title)
	_notebook_text = RichTextLabel.new()
	_notebook_text.bbcode_enabled = false
	_notebook_text.size_flags_vertical = Control.SIZE_EXPAND_FILL
	box.add_child(_notebook_text)
	box.add_child(_button("Close (N)", close_notebook))


func _build_pause(root: Control) -> void:
	_pause = _panel(Color(0.06, 0.07, 0.1, 0.96))
	_pause.set_anchors_and_offsets_preset(Control.PRESET_CENTER)
	_pause.custom_minimum_size = Vector2(380, 0)
	_pause.position = Vector2(-190, -240)
	_pause.visible = false
	root.add_child(_pause)
	var box := VBoxContainer.new()
	box.add_theme_constant_override("separation", 10)
	_pause.add_child(box)
	var title := Label.new()
	title.text = "Paused"
	title.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	title.add_theme_font_size_override("font_size", 26)
	box.add_child(title)
	box.add_child(_button("Resume", func() -> void: set_paused(false)))
	box.add_child(_button("New game", func() -> void: new_game_pressed.emit()))
	_confirm_row = HBoxContainer.new()
	_confirm_row.visible = false
	box.add_child(_confirm_row)
	var question := Label.new()
	question.text = "Start over? Your save is kept."
	_confirm_row.add_child(question)
	_confirm_row.add_child(_button("Yes", func() -> void: new_game_answered.emit("yes")))
	_confirm_row.add_child(_button("No", func() -> void: new_game_answered.emit("no")))
	_touch_toggle = CheckButton.new()
	_touch_toggle.text = "Show touch controls"
	_touch_toggle.toggled.connect(func(on: bool) -> void: touch_setting_changed.emit(on))
	box.add_child(_touch_toggle)
	_brightness = _slider(box, "Brightness", 0.0, 1.0, func(value: float) -> void: brightness_changed.emit(value))
	_volume = _slider(box, "Volume", 0.0, 1.0, func(value: float) -> void: volume_changed.emit(value))
	_flashing_toggle = CheckButton.new()
	_flashing_toggle.text = "Reduce flashing"
	_flashing_toggle.toggled.connect(func(on: bool) -> void: reduce_flashing_changed.emit(on))
	box.add_child(_flashing_toggle)
	box.add_child(_button("Quit", func() -> void: quit_pressed.emit()))


func _slider(box: VBoxContainer, title: String, low: float, high: float, changed: Callable) -> HSlider:
	var row := HBoxContainer.new()
	box.add_child(row)
	var label := Label.new()
	label.text = title
	label.custom_minimum_size = Vector2(110, 0)
	row.add_child(label)
	var slider := HSlider.new()
	slider.min_value = low
	slider.max_value = high
	slider.step = 0.05
	slider.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	slider.size_flags_vertical = Control.SIZE_SHRINK_CENTER
	slider.value_changed.connect(changed)
	row.add_child(slider)
	return slider


func _build_ending(root: Control) -> void:
	_ending = _panel(Color(0.05, 0.06, 0.1, 0.97))
	_ending.set_anchors_and_offsets_preset(Control.PRESET_CENTER)
	_ending.custom_minimum_size = Vector2(760, 480)
	_ending.position = Vector2(-380, -240)
	_ending.visible = false
	root.add_child(_ending)
	var box := VBoxContainer.new()
	_ending.add_child(box)
	_ending_text = RichTextLabel.new()
	_ending_text.bbcode_enabled = false
	_ending_text.size_flags_vertical = Control.SIZE_EXPAND_FILL
	_ending_text.add_theme_font_size_override("normal_font_size", 18)
	box.add_child(_ending_text)
	var row := HBoxContainer.new()
	row.alignment = BoxContainer.ALIGNMENT_CENTER
	row.add_theme_constant_override("separation", 16)
	box.add_child(row)
	row.add_child(_button("New game", func() -> void:
		_ending.visible = false
		new_game_pressed.emit()))
	row.add_child(_button("Close", func() -> void: _ending.visible = false))


func _build_story(root: Control) -> void:
	# The opening story, centred over a dimmed scene. Taps close it too, since
	# touches don't press buttons in this project.
	_story = ColorRect.new()
	_story.color = Color(0.0, 0.0, 0.02, 0.62)
	_story.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	_story.mouse_filter = Control.MOUSE_FILTER_STOP
	_story.visible = false
	_story.gui_input.connect(_on_story_input)
	root.add_child(_story)
	var center := CenterContainer.new()
	center.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	center.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_story.add_child(center)
	var panel := _panel(Color(0.06, 0.07, 0.11, 0.97))
	panel.mouse_filter = Control.MOUSE_FILTER_IGNORE
	center.add_child(panel)
	var box := VBoxContainer.new()
	box.add_theme_constant_override("separation", 22)
	panel.add_child(box)
	_story_text = Label.new()
	_story_text.custom_minimum_size = Vector2(620, 0)
	_story_text.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	_story_text.add_theme_font_size_override("font_size", 22)
	_story_text.add_theme_constant_override("line_spacing", 6)
	box.add_child(_story_text)
	_story_button = _button("Begin", close_story)
	_story_button.custom_minimum_size = Vector2(180, 44)
	_story_button.size_flags_horizontal = Control.SIZE_SHRINK_CENTER
	_story_button.add_theme_font_size_override("font_size", 20)
	_story_button.gui_input.connect(_on_story_input)
	box.add_child(_story_button)
	var keys := Label.new()
	keys.text = "Enter, Space, E or Esc"
	keys.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	keys.add_theme_color_override("font_color", NOTE_COLOR)
	box.add_child(keys)


func _on_story_input(event: InputEvent) -> void:
	if event is InputEventScreenTouch and event.pressed:
		close_story()


func _build_offline(root: Control) -> void:
	_offline = _panel(Color(0.03, 0.03, 0.06, 0.96))
	_offline.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	_offline.visible = false
	root.add_child(_offline)
	var center := CenterContainer.new()
	_offline.add_child(center)
	var box := VBoxContainer.new()
	box.add_theme_constant_override("separation", 16)
	center.add_child(box)
	_offline_text = Label.new()
	_offline_text.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	box.add_child(_offline_text)
	box.add_child(_button("Retry", func() -> void: retry_pressed.emit()))


func _on_dialogue_send() -> void:
	var text := _dialogue_input.text.strip_edges()
	if text.is_empty() or not _dialogue_input.editable:
		return
	_dialogue_input.clear()
	dialogue_line(text, true)
	dialogue_said.emit(text)


func _on_show_chosen(index: int) -> void:
	if index >= 0 and index < _show_ids.size():
		dialogue_line("[You show: %s]" % _dialogue_show.get_popup().get_item_text(index), true)
		dialogue_showed.emit(_show_ids[index])


func _panel(color: Color) -> PanelContainer:
	var panel := PanelContainer.new()
	var style := StyleBoxFlat.new()
	style.bg_color = color
	style.set_corner_radius_all(10)
	style.set_content_margin_all(14)
	style.border_color = Color(1, 1, 1, 0.15)
	style.set_border_width_all(1)
	panel.add_theme_stylebox_override("panel", style)
	return panel


func _button(text: String, action: Callable) -> Button:
	var button := Button.new()
	button.text = text
	button.pressed.connect(action)
	return button
