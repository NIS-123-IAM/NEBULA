class_name LoadingScreen
extends CanvasLayer
## "Waking up Lumen…" while the Python server starts, and a friendly message
## with Retry if it can't. Only shows what the launcher reports.

signal retry_pressed(python_path: String)
signal quit_pressed

const AI_ON := "Local AI ready (Ollama found)"
const AI_OFF := "Local AI not found: using simple mode"

var _root: ColorRect
var _waiting: VBoxContainer
var _heading: Label
var _progress: Label
var _ai: Label
var _error: VBoxContainer
var _error_title: Label
var _error_text: Label
var _details: Label
var _python_row: HBoxContainer
var _python: LineEdit
var _retry: Button


func _ready() -> void:
	layer = 20
	_build()


func show_waiting() -> void:
	visible = true
	_waiting.visible = true
	_error.visible = false
	_heading.text = "Waking up Lumen…"
	_progress.text = ""
	_ai.text = ""


func set_progress(line: String) -> void:
	_progress.text = line


func show_ai(ai: bool) -> void:
	_ai.text = AI_ON if ai else AI_OFF
	_ai.add_theme_color_override("font_color", Ui.GOLD if ai else Ui.NOTE_COLOR)


## A launcher failure in plain words, with what to do about it.
func show_failure(kind: String, message: String, details: String, python_path: String) -> void:
	visible = true
	_waiting.visible = false
	_error.visible = true
	var ask_python := false
	match kind:
		"python_missing":
			_error_title.text = "Python wasn't found"
			_error_text.text = ("NEBULA needs Python 3 to run the game.\n"
				+ "Install it from python.org (tick \"Add python.exe to PATH\"), "
				+ "or type the full path to python.exe below, then press Retry.")
			ask_python = true
		"server_missing":
			_error_title.text = "The NEBULA game files weren't found"
			_error_text.text = "server.py should be in the folder above godot/. Looked for:"
		"save_locked":
			_error_title.text = "NEBULA is already running"
			_error_text.text = message + "\nThe terminal game and this window share one save."
		"save_unreadable":
			_error_title.text = "Your save couldn't be loaded"
			_error_text.text = message
		"timeout":
			_error_title.text = "The NEBULA server is taking too long"
			_error_text.text = "It stopped answering while starting. Its last lines:"
		_:
			_error_title.text = "The NEBULA server didn't start"
			_error_text.text = (message + "\n" if message != "" else "") + "Its last lines:"
	var tail := Array(details.split("\n")).slice(-8)
	_details.text = "\n".join(tail).strip_edges()
	_details.visible = _details.text != ""
	_python_row.visible = ask_python
	_python.text = python_path
	_retry.grab_focus()


func hide_screen() -> void:
	visible = false


func is_showing() -> bool:
	return visible


func heading_text() -> String:
	return _heading.text


func ai_text() -> String:
	return _ai.text


func error_visible() -> bool:
	return visible and _error.visible


func error_text() -> String:
	return "%s\n%s\n%s" % [_error_title.text, _error_text.text, _details.text]


func press_retry() -> void:
	_retry.pressed.emit()


func _build() -> void:
	_root = Ui.full_rect(Color(0.01, 0.015, 0.03, 0.93))
	add_child(_root)
	var center := Ui.centered(_root)
	var stack := VBoxContainer.new()
	center.add_child(stack)

	_waiting = VBoxContainer.new()
	_waiting.add_theme_constant_override("separation", 14)
	stack.add_child(_waiting)
	_heading = Ui.label("Waking up Lumen…", 34)
	_heading.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_waiting.add_child(_heading)
	_progress = Ui.label("", 15, Ui.NOTE_COLOR)
	_progress.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_progress.custom_minimum_size = Vector2(720, 0)
	_progress.text_overrun_behavior = TextServer.OVERRUN_TRIM_ELLIPSIS
	_waiting.add_child(_progress)
	_ai = Ui.label("", 18, Ui.NOTE_COLOR)
	_ai.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_waiting.add_child(_ai)

	_error = VBoxContainer.new()
	_error.add_theme_constant_override("separation", 14)
	_error.visible = false
	stack.add_child(_error)
	var card := Ui.panel(Color(0.06, 0.07, 0.11, 0.97), 24)
	_error.add_child(card)
	var box := VBoxContainer.new()
	box.add_theme_constant_override("separation", 14)
	card.add_child(box)
	_error_title = Ui.label("", 26, Ui.ERROR_COLOR)
	box.add_child(_error_title)
	_error_text = Ui.label("", 18, Color.WHITE, 660)
	box.add_child(_error_text)
	_details = Ui.label("", 14, Ui.NOTE_COLOR, 660)
	box.add_child(_details)
	_python_row = HBoxContainer.new()
	box.add_child(_python_row)
	_python_row.add_child(Ui.label("Python", 18))
	_python = LineEdit.new()
	_python.placeholder_text = "C:/Python312/python.exe"
	_python.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_python_row.add_child(_python)
	var row := HBoxContainer.new()
	row.alignment = BoxContainer.ALIGNMENT_CENTER
	row.add_theme_constant_override("separation", 16)
	box.add_child(row)
	_retry = Ui.button("Retry", func() -> void: retry_pressed.emit(_python.text), 160)
	row.add_child(_retry)
	row.add_child(Ui.button("Quit", func() -> void: quit_pressed.emit(), 160))
