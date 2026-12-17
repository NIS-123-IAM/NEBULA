class_name TitleScreen
extends CanvasLayer
## The title screen over stormy Lumen: Continue, New Game, Settings, Quit.
##
## The title, whether a save exists and the new-game question all come from
## the server; this screen only shows them and reports what was pressed.

signal continue_pressed
signal new_game_pressed
signal new_game_answered(answer: String)
signal quit_pressed
signal touch_setting_changed(enabled: bool)
signal brightness_changed(value: float)
signal volume_changed(value: float)
signal reduce_flashing_changed(enabled: bool)
signal python_path_changed(path: String)
signal language_changed(code: String)
signal update_check_changed(enabled: bool)
signal download_pressed(url: String)

var _root: Control
var _title: Label
var _version: Label
var _menu: VBoxContainer
var _continue: Button
var _continue_note: Label
var _new_game: Button
var _settings_button: Button
var _quit: Button
var _language: Button
var _settings_language: Button
var _language_code := "en"
var _confirm: PanelContainer
var _confirm_text: Label
var _yes: Button
var _no: Button
var _settings: PanelContainer
var _touch_toggle: CheckButton
var _brightness: HSlider
var _volume: HSlider
var _flashing_toggle: CheckButton
var _update_toggle: CheckButton
var _update_row: HBoxContainer
var _update_text: Label
var _download: Button
var _update_url := ""
var _update_version := ""
var _python: LineEdit
var _python_row: HBoxContainer
var _back: Button


func _ready() -> void:
	layer = 15
	visible = false
	_build()


## Show the title as the server described it.
func show_title(data: Dictionary) -> void:
	visible = true
	_title.text = str(data.get("title", ""))
	# The version comes from Python, like everything else the title shows.
	var version := str(data.get("version", ""))
	_version.text = "v" + version if version != "" else ""
	var can_continue: bool = data.get("save_exists", false)
	_continue.visible = can_continue
	var place = data.get("place", null)
	_continue_note.text = str(place) if can_continue and place != null else ""
	_continue_note.visible = _continue_note.text != ""
	_confirm.visible = false
	_settings.visible = false
	_menu.visible = true
	_update_row.visible = _update_url != ""
	set_busy(false)
	_link_menu()
	(_continue if can_continue else _new_game).grab_focus()


func hide_title() -> void:
	visible = false
	for button in [_continue, _new_game, _settings_button, _language, _quit, _yes, _no, _back]:
		button.release_focus()


func is_showing() -> bool:
	return visible


func continue_shown() -> bool:
	return _continue.visible


func version_text() -> String:
	return _version.text


## Show which language is chosen, in the menu and in Settings.
func set_language(code: String) -> void:
	_language_code = code
	_language.text = tr("Language: %s") % Ui.language_name(code)
	_settings_language.text = _language.text
	if _update_url != "":
		_update_text.text = tr("Version %s is available.") % _update_version


func language_text() -> String:
	return _language.text


func _next_language() -> void:
	language_changed.emit(Ui.next_language(_language_code))


## A newer release, as the server found it. The link was checked by the server
## and is only ever a GitHub releases page; nothing is downloaded here.
func show_update(version: String, url: String) -> void:
	_update_url = url
	_update_version = version
	_update_text.text = tr("Version %s is available.") % version
	_update_row.visible = visible and _menu.visible
	_link_menu()


func hide_update() -> void:
	_update_url = ""
	_update_text.text = ""
	_update_row.visible = false
	_link_menu()


func update_text() -> String:
	return _update_text.text if _update_row.visible else ""


func title_text() -> String:
	return _title.text


## The server's new-game question, with Yes and No.
func ask_new_game(question: String) -> void:
	_confirm_text.text = question
	_menu.visible = false
	_update_row.visible = false
	_confirm.visible = true
	_no.grab_focus()


func confirm_open() -> bool:
	return visible and _confirm.visible


func confirm_text() -> String:
	return _confirm_text.text


func close_confirm() -> void:
	_confirm.visible = false
	_menu.visible = true
	_update_row.visible = _update_url != ""
	_new_game.grab_focus()


func settings_open() -> bool:
	return visible and _settings.visible


func focused_button() -> String:
	var owner := _root.get_viewport().gui_get_focus_owner() if _root.is_inside_tree() else null
	return owner.text if owner is Button else ""


func set_busy(busy: bool) -> void:
	for button in [_continue, _new_game, _settings_button, _language, _settings_language, _yes, _no]:
		button.disabled = busy


## A build brings its own Python, so its settings have no Python path.
func show_python_setting(shown: bool) -> void:
	_python_row.visible = shown


func python_setting_shown() -> bool:
	return _python_row.visible


func set_settings(touch: bool, brightness: float, volume: float, reduce_flashing: bool, python: String,
		check_updates: bool = true) -> void:
	_update_toggle.set_pressed_no_signal(check_updates)
	_touch_toggle.set_pressed_no_signal(touch)
	_brightness.set_value_no_signal(brightness)
	_volume.set_value_no_signal(volume)
	_flashing_toggle.set_pressed_no_signal(reduce_flashing)
	_python.text = python


## Press a menu button as a click would. For the tests.
func press(button_text: String) -> void:
	for button in [_continue, _new_game, _settings_button, _language, _quit, _yes, _no, _back, _download]:
		if button.text == button_text and button.is_visible_in_tree():
			button.pressed.emit()
			return


## Tap a menu button, as a finger would. For the tests.
func tap(button_text: String) -> void:
	for button in [_continue, _new_game, _settings_button, _language, _quit, _yes, _no, _back, _download]:
		if button.text == button_text and button.is_visible_in_tree():
			var touch := InputEventScreenTouch.new()
			touch.pressed = true
			button.gui_input.emit(touch)
			return


func _unhandled_input(event: InputEvent) -> void:
	if not visible:
		return
	if event.is_action_pressed("ui_cancel") or event.is_action_pressed("pause"):
		if _confirm.visible:
			new_game_answered.emit("no")
		elif _settings.visible:
			_close_settings()
		get_viewport().set_input_as_handled()


func _open_settings() -> void:
	_menu.visible = false
	_update_row.visible = false
	_settings.visible = true
	_back.grab_focus()


func _close_settings() -> void:
	python_path_changed.emit(_python.text.strip_edges())
	_settings.visible = false
	_menu.visible = true
	_update_row.visible = _update_url != ""
	_settings_button.grab_focus()


func _build() -> void:
	_root = Control.new()
	_root.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	_root.mouse_filter = Control.MOUSE_FILTER_STOP
	add_child(_root)
	# Darker at the edges, so the title reads over the storm.
	var shade := TextureRect.new()
	shade.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	shade.mouse_filter = Control.MOUSE_FILTER_IGNORE
	var gradient := Gradient.new()
	gradient.set_color(0, Color(0.0, 0.0, 0.03, 0.15))
	gradient.set_color(1, Color(0.0, 0.0, 0.03, 0.75))
	var texture := GradientTexture2D.new()
	texture.gradient = gradient
	texture.fill = GradientTexture2D.FILL_RADIAL
	texture.fill_from = Vector2(0.5, 0.45)
	texture.fill_to = Vector2(1.1, 1.1)
	shade.texture = texture
	shade.stretch_mode = TextureRect.STRETCH_SCALE
	_root.add_child(shade)

	_version = Ui.label("", 14, Ui.NOTE_COLOR)
	_version.set_anchors_and_offsets_preset(Control.PRESET_BOTTOM_RIGHT)
	_version.grow_horizontal = Control.GROW_DIRECTION_BEGIN
	_version.grow_vertical = Control.GROW_DIRECTION_BEGIN
	_version.offset_left = -220.0
	_version.offset_top = -36.0
	_version.offset_right = -18.0
	_version.offset_bottom = -12.0
	_version.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
	_root.add_child(_version)

	var center := Ui.centered(_root)
	var column := VBoxContainer.new()
	column.add_theme_constant_override("separation", 34)
	center.add_child(column)
	_title = Ui.label("", 64, Color(0.93, 0.95, 1.0))
	_title.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_title.add_theme_constant_override("outline_size", 10)
	_title.add_theme_color_override("font_outline_color", Color(0.0, 0.02, 0.06, 0.9))
	column.add_child(_title)

	_menu = VBoxContainer.new()
	_menu.add_theme_constant_override("separation", 12)
	_menu.alignment = BoxContainer.ALIGNMENT_CENTER
	column.add_child(_menu)
	_continue = _menu_button("Continue", func() -> void: continue_pressed.emit())
	_continue_note = Ui.label("", 15, Ui.NOTE_COLOR)
	_continue_note.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_menu.add_child(_continue_note)
	_new_game = _menu_button("New Game", func() -> void: new_game_pressed.emit())
	_settings_button = _menu_button("Settings", _open_settings)
	_language = _menu_button("", _next_language)
	_quit = _menu_button("Quit", func() -> void: quit_pressed.emit())

	# A newer release: its version and a button that opens its GitHub page.
	_update_row = HBoxContainer.new()
	_update_row.visible = false
	_update_row.alignment = BoxContainer.ALIGNMENT_CENTER
	_update_row.add_theme_constant_override("separation", 14)
	column.add_child(_update_row)
	_update_text = Ui.label("", 17, Color(1.0, 0.88, 0.5))
	_update_row.add_child(_update_text)
	_download = Ui.button("Download", func() -> void:
		if _update_url != "":
			download_pressed.emit(_update_url), 150)
	_update_row.add_child(_download)

	_confirm = Ui.panel(Color(0.06, 0.07, 0.11, 0.97), 24)
	_confirm.visible = false
	_confirm.size_flags_horizontal = Control.SIZE_SHRINK_CENTER
	column.add_child(_confirm)
	var confirm_box := VBoxContainer.new()
	confirm_box.add_theme_constant_override("separation", 18)
	_confirm.add_child(confirm_box)
	_confirm_text = Ui.label("", 20, Color.WHITE, 480)
	_confirm_text.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	confirm_box.add_child(_confirm_text)
	var answers := HBoxContainer.new()
	answers.alignment = BoxContainer.ALIGNMENT_CENTER
	answers.add_theme_constant_override("separation", 16)
	confirm_box.add_child(answers)
	_yes = Ui.button("Yes", func() -> void: new_game_answered.emit("yes"), 140)
	_no = Ui.button("No", func() -> void: new_game_answered.emit("no"), 140)
	answers.add_child(_yes)
	answers.add_child(_no)

	_settings = Ui.panel(Color(0.06, 0.07, 0.11, 0.97), 24)
	_settings.visible = false
	_settings.custom_minimum_size = Vector2(460, 0)
	_settings.size_flags_horizontal = Control.SIZE_SHRINK_CENTER
	column.add_child(_settings)
	var box := VBoxContainer.new()
	box.add_theme_constant_override("separation", 12)
	_settings.add_child(box)
	var heading := Ui.label("Settings", 26)
	heading.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	box.add_child(heading)
	_settings_language = Ui.button("", _next_language, 260)
	_settings_language.size_flags_horizontal = Control.SIZE_SHRINK_CENTER
	box.add_child(_settings_language)
	_brightness = _slider(box, "Brightness", func(value: float) -> void: brightness_changed.emit(value))
	_volume = _slider(box, "Volume", func(value: float) -> void: volume_changed.emit(value))
	_flashing_toggle = CheckButton.new()
	_flashing_toggle.text = "Reduce flashing"
	_flashing_toggle.toggled.connect(func(on: bool) -> void: reduce_flashing_changed.emit(on))
	box.add_child(_flashing_toggle)
	_touch_toggle = CheckButton.new()
	_touch_toggle.text = "Show touch controls"
	_touch_toggle.toggled.connect(func(on: bool) -> void: touch_setting_changed.emit(on))
	box.add_child(_touch_toggle)
	_update_toggle = CheckButton.new()
	_update_toggle.text = "Check for updates"
	_update_toggle.button_pressed = true
	_update_toggle.toggled.connect(func(on: bool) -> void: update_check_changed.emit(on))
	box.add_child(_update_toggle)
	var python_row := HBoxContainer.new()
	_python_row = python_row
	box.add_child(python_row)
	var python_label := Label.new()
	python_label.text = "Python"
	python_label.custom_minimum_size = Vector2(110, 0)
	python_row.add_child(python_label)
	_python = LineEdit.new()
	_python.placeholder_text = "python (found on PATH)"
	_python.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	python_row.add_child(_python)
	_back = Ui.button("Back", _close_settings, 160)
	_back.size_flags_horizontal = Control.SIZE_SHRINK_CENTER
	box.add_child(_back)


## Up and Down move through the menu, and to Download when a newer release is out.
func _link_menu() -> void:
	var buttons: Array = [_continue, _new_game, _settings_button, _language, _quit]
	if _update_url != "":
		buttons.append(_download)
	Ui.link_column(buttons)


func _menu_button(text: String, action: Callable) -> Button:
	var button := Ui.button(text, action, 260)
	button.size_flags_horizontal = Control.SIZE_SHRINK_CENTER
	button.custom_minimum_size = Vector2(260, 50)
	button.add_theme_font_size_override("font_size", 22)
	_menu.add_child(button)
	return button


func _slider(box: VBoxContainer, title: String, changed: Callable) -> HSlider:
	var row := HBoxContainer.new()
	box.add_child(row)
	var label := Label.new()
	label.text = title
	label.custom_minimum_size = Vector2(110, 0)
	row.add_child(label)
	var slider := HSlider.new()
	slider.min_value = 0.0
	slider.max_value = 1.0
	slider.step = 0.05
	slider.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	slider.size_flags_vertical = Control.SIZE_SHRINK_CENTER
	slider.value_changed.connect(changed)
	row.add_child(slider)
	return slider
