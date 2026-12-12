class_name TouchStick
extends Control
## An on-screen stick for touch screens. It also follows the mouse, so it can be
## tried on a PC with the "Show touch controls" setting.

signal moved(direction: Vector2)

const RADIUS := 70.0
const KNOB := 30.0

var direction := Vector2.ZERO
var _touch_index := -1
var _mouse_held := false


func _ready() -> void:
	custom_minimum_size = Vector2(RADIUS, RADIUS) * 2.0
	size = custom_minimum_size
	mouse_filter = Control.MOUSE_FILTER_STOP


func _gui_input(event: InputEvent) -> void:
	if event is InputEventScreenTouch:
		if event.pressed and _touch_index == -1:
			_touch_index = event.index
			_steer(event.position)
		elif not event.pressed and event.index == _touch_index:
			_release()
		accept_event()
	elif event is InputEventScreenDrag and event.index == _touch_index:
		_steer(event.position)
		accept_event()
	elif event is InputEventMouseButton and event.button_index == MOUSE_BUTTON_LEFT:
		if DisplayServer.is_touchscreen_available():
			return  # touches arrive as touch events too
		_mouse_held = event.pressed
		if event.pressed:
			_steer(event.position)
		else:
			_release()
		accept_event()
	elif event is InputEventMouseMotion and _mouse_held:
		_steer(event.position)
		accept_event()


func _steer(point: Vector2) -> void:
	var offset := point - size / 2.0
	direction = (offset / RADIUS).limit_length(1.0)
	if direction.length() < 0.15:
		direction = Vector2.ZERO
	moved.emit(direction)
	queue_redraw()


func _release() -> void:
	_touch_index = -1
	_mouse_held = false
	direction = Vector2.ZERO
	moved.emit(direction)
	queue_redraw()


func _notification(what: int) -> void:
	if what == NOTIFICATION_VISIBILITY_CHANGED and not is_visible_in_tree():
		_release()


func _draw() -> void:
	var center := size / 2.0
	draw_circle(center, RADIUS, Color(1, 1, 1, 0.12))
	draw_arc(center, RADIUS, 0.0, TAU, 48, Color(1, 1, 1, 0.45), 2.0, true)
	draw_circle(center + direction * (RADIUS - KNOB), KNOB, Color(1, 1, 1, 0.5))
