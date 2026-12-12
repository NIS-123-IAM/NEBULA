class_name EndingScreen
extends CanvasLayer
## The full ending screen: "Case solved", the ending, a summary of how the case
## went and the credits. Every word and number comes from the server's
## "ending" block; this screen only lays them out.

signal play_again_pressed
signal back_to_title_pressed
signal closed

## After this long, the screen scrolls slowly down to the credits.
const ROLL_DELAY := 5.0
const ROLL_SPEED := 28.0

## Where portraits are looked for; tests point this at a temporary folder.
var portrait_dir := Hud.PORTRAIT_DIR

var _root: ColorRect
var _scroll: ScrollContainer
var _portrait: TextureRect
var _portrait_path := ""
var _title: Label
var _text: Label
var _summary: VBoxContainer
var _credits: VBoxContainer
var _play_again: Button
var _back: Button
var _tween: Tween
var _roll: Tween
var _shown_at := 0


func _ready() -> void:
	layer = 16
	visible = false
	_build()


func show_ending(ending: Dictionary) -> void:
	var portrait: Dictionary = ending.get("portrait", {})
	_portrait_path = Ui.portrait_path(portrait_dir, str(portrait.get("id", "")), str(portrait.get("expression", "neutral"))) if not portrait.is_empty() else ""
	_portrait.texture = Ui.load_picture(_portrait_path)
	if _portrait.texture == null:
		_portrait_path = ""
	_portrait.visible = _portrait.texture != null
	_title.text = str(ending.get("title", ""))
	# Each line from the server is its own paragraph.
	var lines := Array(str(ending.get("text", "")).split("\n")).filter(func(line: String) -> bool: return line.strip_edges() != "")
	_text.text = "\n\n".join(lines)
	_fill(_summary, [])
	var first := true
	for line in ending.get("summary", []):
		var row := Ui.label(str(line), 20, Ui.GOLD if first else Color.WHITE, 680)
		row.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
		_summary.add_child(row)
		first = false
	_fill(_credits, [])
	var credits: Dictionary = ending.get("credits", {})
	_add_credit(str(credits.get("team", "")), 24, Color.WHITE)
	_add_credit(str(credits.get("made_with", "")), 17, Ui.NOTE_COLOR)
	if str(credits.get("built_with", "")) != "":
		_add_credit(str(credits["built_with"]), 20, Ui.GOLD)
	if not credits.get("sounds", []).is_empty():
		var gap := Control.new()
		gap.custom_minimum_size = Vector2(0, 10)
		_credits.add_child(gap)
		_add_credit("Sounds", 18, Color.WHITE)
	for sound in credits.get("sounds", []):
		_add_credit("“%s” by %s (%s)" % [sound.get("title", ""), sound.get("author", ""), sound.get("license", "")], 16, Ui.NOTE_COLOR)
		_add_credit(str(sound.get("url", "")), 13, Color(0.55, 0.6, 0.7))
	visible = true
	_scroll.scroll_vertical = 0
	_root.modulate.a = 0.0
	if _tween:
		_tween.kill()
	_tween = create_tween()
	_tween.tween_property(_root, "modulate:a", 1.0, 0.8)
	_play_again.grab_focus()
	_shown_at += 1
	_roll_to_credits(_shown_at)


## Like a credits roll: a slow scroll down, stopped by any scrolling of the player's own.
func _roll_to_credits(showing: int) -> void:
	await get_tree().create_timer(ROLL_DELAY).timeout
	if not visible or showing != _shown_at:
		return
	var bar := _scroll.get_v_scroll_bar()
	var bottom := bar.max_value - bar.page
	if bottom <= _scroll.scroll_vertical:
		return
	_roll = create_tween()
	_roll.tween_property(_scroll, "scroll_vertical", int(bottom), (bottom - _scroll.scroll_vertical) / ROLL_SPEED)


func hide_ending() -> void:
	if not visible:
		return
	visible = false
	_stop_roll()
	_play_again.release_focus()
	_back.release_focus()
	closed.emit()


func _stop_roll() -> void:
	if _roll:
		_roll.kill()
		_roll = null


func is_showing() -> bool:
	return visible


## The portrait file shown, or "" for none.
func portrait_shown() -> String:
	return _portrait_path if visible else ""


func title_text() -> String:
	return _title.text


func ending_text() -> String:
	return _text.text


func summary_text() -> String:
	return "\n".join(_summary.get_children().map(func(row: Label) -> String: return row.text))


func credits_text() -> String:
	var rows := _credits.get_children().filter(func(row: Node) -> bool: return row is Label)
	return "\n".join(rows.map(func(row: Label) -> String: return row.text))


## Press a button as a click would. For the tests.
func press(button_text: String) -> void:
	for button in [_play_again, _back]:
		if button.text == button_text:
			button.pressed.emit()


func set_busy(busy: bool) -> void:
	_play_again.disabled = busy
	_back.disabled = busy


func _unhandled_input(event: InputEvent) -> void:
	if visible and (event.is_action_pressed("ui_cancel") or event.is_action_pressed("pause")):
		# The menu is behind this screen: Esc goes back to the title instead.
		get_viewport().set_input_as_handled()


func _fill(box: VBoxContainer, _rows: Array) -> void:
	for child in box.get_children():
		box.remove_child(child)
		child.queue_free()


func _add_credit(text: String, size: int, color: Color) -> void:
	if text.strip_edges() == "":
		return
	var row := Ui.label(text, size, color, 680)
	row.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_credits.add_child(row)


func _build() -> void:
	_root = Ui.full_rect(Color(0.0, 0.0, 0.03, 0.9))
	add_child(_root)
	var margin := MarginContainer.new()
	margin.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	for side in ["left", "right", "top", "bottom"]:
		margin.add_theme_constant_override("margin_" + side, 28)
	_root.add_child(margin)
	var outer := VBoxContainer.new()
	outer.add_theme_constant_override("separation", 16)
	margin.add_child(outer)

	_scroll = ScrollContainer.new()
	_scroll.size_flags_vertical = Control.SIZE_EXPAND_FILL
	_scroll.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	_scroll.gui_input.connect(func(event: InputEvent) -> void:
		if event is InputEventMouseButton or event is InputEventScreenDrag or event is InputEventPanGesture:
			_stop_roll())
	outer.add_child(_scroll)
	var center := CenterContainer.new()
	center.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_scroll.add_child(center)
	var column := VBoxContainer.new()
	column.add_theme_constant_override("separation", 22)
	center.add_child(column)

	_portrait = TextureRect.new()
	_portrait.custom_minimum_size = Vector2(190, 190)
	_portrait.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
	_portrait.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_CENTERED
	_portrait.size_flags_horizontal = Control.SIZE_SHRINK_CENTER
	_portrait.visible = false
	column.add_child(_portrait)
	_title = Ui.label("", 52, Ui.GOLD)
	_title.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_title.add_theme_constant_override("outline_size", 8)
	column.add_child(_title)
	_text = Ui.label("", 19, Color(0.92, 0.93, 0.97), 700)
	_text.add_theme_constant_override("line_spacing", 4)
	column.add_child(_text)
	column.add_child(_divider())
	_summary = VBoxContainer.new()
	_summary.add_theme_constant_override("separation", 8)
	column.add_child(_summary)
	column.add_child(_divider())
	_credits = VBoxContainer.new()
	_credits.add_theme_constant_override("separation", 4)
	column.add_child(_credits)

	var row := HBoxContainer.new()
	row.alignment = BoxContainer.ALIGNMENT_CENTER
	row.add_theme_constant_override("separation", 20)
	outer.add_child(row)
	_play_again = Ui.button("Play again", func() -> void: play_again_pressed.emit(), 220)
	_back = Ui.button("Back to title", func() -> void: back_to_title_pressed.emit(), 220)
	row.add_child(_play_again)
	row.add_child(_back)


func _divider() -> Control:
	var line := ColorRect.new()
	line.color = Color(1, 1, 1, 0.14)
	line.custom_minimum_size = Vector2(520, 1)
	line.size_flags_horizontal = Control.SIZE_SHRINK_CENTER
	return line
