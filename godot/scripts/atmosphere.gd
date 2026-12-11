class_name Atmosphere
extends Node2D
## The storm around the player: night darkness, rain with splashes, drifting
## fog (thickest on the ridge), lightning with delayed thunder, and the sound
## of rain and wind. Presentation only.
##
## The darkness level follows the brightness setting. With "reduce flashing"
## on, lightning is one soft, slow glow instead of sharp bright flashes.

const RAIN_SOUND := "res://assets/sounds/rain_loop.ogg"
const WIND_SOUND := "res://assets/sounds/wind_loop.wav"
const THUNDER_SOUND := "res://assets/sounds/rain_thunder.ogg"
# The rain and wind loop through their import settings (.import files).
## The thunderclap in the thunder recording starts at about 20 s.
const THUNDER_FROM := 19.0
const FLASH_COLOR := Color(0.8, 0.86, 1.0)
## Lightning: [peak, rise seconds, fall seconds] per pulse.
const PULSES := [[0.55, 0.04, 0.12], [0.35, 0.05, 0.5]]
const SOFT_PULSES := [[0.1, 0.4, 1.0]]

var brightness := 0.4
var reduce_flashing := false
var darkness: CanvasModulate
var rain: CPUParticles2D
var splashes: CPUParticles2D
var fog: Patch
var flash: ColorRect
## Read by the tests: the strongest flash of the last lightning and its pulse count.
var last_flash_peak := 0.0
var last_pulse_count := 0

var _rain_layer: CanvasLayer
var _rain_sound: AudioStreamPlayer
var _wind_sound: AudioStreamPlayer
var _thunder: AudioStreamPlayer
var _flash_tween: Tween
var _thunder_tween: Tween
var _next_strike := 9.0
var _time := 0.0


## Build the storm over the given map, with the ridge (in pixels) foggiest.
func setup(bounds: Rect2, ridge: Rect2) -> void:
	darkness = CanvasModulate.new()
	darkness.name = "Darkness"
	add_child(darkness)
	set_brightness(brightness)

	fog = Patch.rect(bounds.grow(64.0), Art.shader_material("res://shaders/fog.gdshader", {
		"density": 0.14, "ridge_density": 0.55,
		"ridge_rect": Vector4(ridge.position.x, ridge.position.y, ridge.size.x, ridge.size.y)}), 50)
	fog.name = "Fog"
	add_child(fog)

	_rain_layer = CanvasLayer.new()
	_rain_layer.name = "Rain"
	_rain_layer.layer = 2
	_rain_layer.follow_viewport_enabled = true
	add_child(_rain_layer)
	rain = _rain_particles()
	_rain_layer.add_child(rain)
	splashes = _splash_particles()
	_rain_layer.add_child(splashes)

	var flash_layer := CanvasLayer.new()
	flash_layer.name = "Lightning"
	flash_layer.layer = 5
	add_child(flash_layer)
	flash = ColorRect.new()
	flash.color = Color(FLASH_COLOR, 0.0)
	flash.mouse_filter = Control.MOUSE_FILTER_IGNORE
	flash.set_anchors_preset(Control.PRESET_FULL_RECT)
	flash_layer.add_child(flash)

	_rain_sound = _sound(RAIN_SOUND, -4.0)
	_wind_sound = _sound(WIND_SOUND, -12.0)
	_thunder = _sound(THUNDER_SOUND, 0.0)
	# Headless runs (the tests) have no sound output.
	if DisplayServer.get_name() != "headless":
		_rain_sound.play()
		_wind_sound.play()


## True when the rain, wind and thunder sounds are loaded.
func sounds_ready() -> bool:
	return _rain_sound.stream != null and _wind_sound.stream != null and _thunder.stream != null


## Stop every sound, before the game closes.
func silence() -> void:
	for player in [_rain_sound, _wind_sound, _thunder]:
		if player != null:
			player.stop()


## 0 is the darkest night, 1 the lightest; the world stays readable at 0.
func set_brightness(value: float) -> void:
	brightness = clampf(value, 0.0, 1.0)
	if darkness != null:
		darkness.color = Art.NIGHT.lerp(Art.DUSK, brightness)


## Master volume, 0 to 1.
static func set_volume(value: float) -> void:
	AudioServer.set_bus_mute(0, value <= 0.001)
	AudioServer.set_bus_volume_db(0, linear_to_db(maxf(value, 0.001)))


## A lightning strike now, with thunder a moment later.
func strike() -> void:
	var pulses: Array = SOFT_PULSES if reduce_flashing else PULSES
	last_pulse_count = pulses.size()
	last_flash_peak = 0.0
	if _flash_tween != null:
		_flash_tween.kill()
	_flash_tween = create_tween()
	for pulse in pulses:
		last_flash_peak = maxf(last_flash_peak, pulse[0])
		_flash_tween.tween_property(flash, "color:a", pulse[0], pulse[1])
		_flash_tween.tween_property(flash, "color:a", 0.0, pulse[2])
	get_tree().create_timer(randf_range(1.0, 3.0)).timeout.connect(_thunderclap)


func _thunderclap() -> void:
	if _thunder_tween != null:
		_thunder_tween.kill()
	if DisplayServer.get_name() == "headless" or not is_inside_tree():
		return
	_thunder.volume_db = 0.0
	_thunder.play(THUNDER_FROM)
	_thunder_tween = create_tween()
	_thunder_tween.tween_interval(4.0)
	_thunder_tween.tween_property(_thunder, "volume_db", -40.0, 3.0)
	_thunder_tween.tween_callback(_thunder.stop)


func _process(delta: float) -> void:
	_time += delta
	var camera := get_viewport().get_camera_2d()
	if camera != null and rain != null:
		var center := camera.get_screen_center_position()
		rain.position = center
		splashes.position = center
	if _time > _next_strike:
		_next_strike = _time + randf_range(14.0, 32.0)
		strike()


func _rain_particles() -> CPUParticles2D:
	var particles := CPUParticles2D.new()
	particles.name = "Drops"
	particles.amount = 360
	particles.lifetime = 0.45
	particles.preprocess = 0.5
	particles.local_coords = false
	particles.emission_shape = CPUParticles2D.EMISSION_SHAPE_RECTANGLE
	particles.emission_rect_extents = Vector2(300, 190)
	particles.direction = Vector2(0.22, 1.0)
	particles.spread = 3.0
	particles.gravity = Vector2.ZERO
	particles.initial_velocity_min = 240.0
	particles.initial_velocity_max = 300.0
	particles.particle_flag_align_y = true
	particles.texture = Art.streak_texture()
	particles.scale_amount_min = 0.6
	particles.scale_amount_max = 1.0
	particles.color = Color(0.72, 0.8, 0.95, 0.42)
	particles.color_ramp = _fade([0.0, 0.2, 0.8, 1.0], [0.0, 1.0, 1.0, 0.0])
	return particles


func _splash_particles() -> CPUParticles2D:
	var particles := CPUParticles2D.new()
	particles.name = "Splashes"
	particles.amount = 60
	particles.lifetime = 0.35
	particles.preprocess = 0.5
	particles.local_coords = false
	particles.emission_shape = CPUParticles2D.EMISSION_SHAPE_RECTANGLE
	particles.emission_rect_extents = Vector2(260, 160)
	particles.gravity = Vector2.ZERO
	particles.initial_velocity_min = 0.0
	particles.initial_velocity_max = 0.0
	particles.texture = Art.ring_texture()
	particles.scale_amount_min = 0.1
	particles.scale_amount_max = 0.18
	var grow := Curve.new()
	grow.add_point(Vector2(0.0, 0.3))
	grow.add_point(Vector2(1.0, 1.0))
	particles.scale_amount_curve = grow
	particles.color = Color(0.75, 0.82, 0.95, 0.35)
	particles.color_ramp = _fade([0.0, 1.0], [1.0, 0.0])
	return particles


func _fade(offsets: Array, alphas: Array) -> Gradient:
	var gradient := Gradient.new()
	var colors := PackedColorArray()
	for alpha in alphas:
		colors.append(Color(1, 1, 1, alpha))
	gradient.offsets = PackedFloat32Array(offsets)
	gradient.colors = colors
	return gradient


func _sound(path: String, volume: float) -> AudioStreamPlayer:
	var player := AudioStreamPlayer.new()
	player.stream = load(path)
	player.volume_db = volume
	add_child(player)
	return player
