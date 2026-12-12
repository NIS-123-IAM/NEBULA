class_name Player
extends CharacterBody2D
## The player character: walks with the keyboard, the on-screen joystick, or a
## scripted direction (used by the headless tests). The camera follows, and the
## lantern they carry lights the way.

const SPEED := 72.0
const FEET := Vector2(0, 4)
const LANTERN := Color(1.0, 0.72, 0.4)

var frozen := false
## Set by the on-screen joystick; zero when it is idle.
var joystick := Vector2.ZERO
## Set by tests to walk without input.
var scripted_direction := Vector2.ZERO
var figure: Figure
## The lantern's light, which casts shadows from buildings.
var lantern: PointLight2D

var _glow: Sprite2D
var _time := 0.0


## Set up the figure, the lantern and the camera. The lantern's glow goes on
## the given layer, above the darkness.
func setup(look: Dictionary, limits: Rect2, glow_layer: CanvasLayer = null) -> void:
	figure = Figure.new()
	figure.name = "Figure"
	figure.setup(look)
	add_child(figure)
	lantern = Art.point_light(LANTERN, 1.15, 0.95, true)
	lantern.name = "Lantern"
	add_child(lantern)
	if glow_layer != null:
		_glow = Art.glow(Art.WARM, 30.0)
		glow_layer.add_child(_glow)
	var shape := CollisionShape2D.new()
	var circle := CircleShape2D.new()
	circle.radius = 5.0
	shape.shape = circle
	shape.position = FEET
	add_child(shape)
	var camera := Camera2D.new()
	camera.zoom = Vector2(3, 3)
	camera.position_smoothing_enabled = true
	camera.position_smoothing_speed = 8.0
	camera.limit_left = int(limits.position.x)
	camera.limit_top = int(limits.position.y)
	camera.limit_right = int(limits.end.x)
	camera.limit_bottom = int(limits.end.y)
	add_child(camera)
	camera.make_current()
	_place_lantern()


## Where the player stands, for working out which place they are in.
func feet() -> Vector2:
	return global_position + FEET


func place_at(world_position: Vector2) -> void:
	global_position = world_position
	velocity = Vector2.ZERO
	for child in get_children():
		if child is Camera2D:
			child.reset_smoothing()
	_place_lantern()


func _physics_process(_delta: float) -> void:
	var direction := Vector2.ZERO
	if not frozen:
		direction = scripted_direction
		if direction == Vector2.ZERO:
			direction = Input.get_vector("move_left", "move_right", "move_up", "move_down")
		if direction == Vector2.ZERO:
			direction = joystick
	direction = direction.limit_length(1.0)
	velocity = direction * SPEED
	move_and_slide()
	if figure != null:
		figure.moving = direction.length() > 0.1
		if figure.moving:
			figure.face(direction)


func _process(delta: float) -> void:
	_time += delta
	_place_lantern()
	if lantern != null:
		# A live flame: small, uneven flicker.
		var flicker := 1.0 + 0.05 * sin(_time * 13.0) + 0.04 * sin(_time * 31.0 + 1.7)
		lantern.energy = 1.15 * flicker
		if _glow != null:
			_glow.modulate.a = 0.85 * flicker


func _place_lantern() -> void:
	if figure == null:
		return
	var hand := figure.hand_position() + Vector2(0, 2.4)
	lantern.position = hand
	if _glow != null:
		# The glow layer follows the camera, so its coordinates are world coordinates.
		_glow.position = global_position + hand
		_glow.visible = is_visible_in_tree()


func _exit_tree() -> void:
	if _glow != null and is_instance_valid(_glow):
		_glow.queue_free()
