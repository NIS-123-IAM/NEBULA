class_name Player
extends CharacterBody2D
## The player character: walks with the keyboard, the on-screen joystick, or a
## scripted direction (used by the headless tests). The camera follows.

const SPEED := 72.0
const FEET := Vector2(0, 4)

var frozen := false
## Set by the on-screen joystick; zero when it is idle.
var joystick := Vector2.ZERO
## Set by tests to walk without input.
var scripted_direction := Vector2.ZERO

var _sprite: Sprite2D
var _walk_time := 0.0


func setup(texture: Texture2D, limits: Rect2) -> void:
	_sprite = Sprite2D.new()
	_sprite.texture = texture
	add_child(_sprite)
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


## Where the player stands, for working out which place they are in.
func feet() -> Vector2:
	return global_position + FEET


func place_at(world_position: Vector2) -> void:
	global_position = world_position
	velocity = Vector2.ZERO
	for child in get_children():
		if child is Camera2D:
			child.reset_smoothing()


func _physics_process(delta: float) -> void:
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
	if direction.length() > 0.1:
		_walk_time += delta
		_sprite.position.y = -absf(sin(_walk_time * 14.0)) * 1.5
		if absf(direction.x) > 0.1:
			_sprite.flip_h = direction.x < 0
	else:
		_sprite.position.y = 0.0
