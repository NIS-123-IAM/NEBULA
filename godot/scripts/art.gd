class_name Art
extends RefCounted
## The storm-night look: palette, light textures and shared materials.
## Cold blue-grey everywhere; warm yellow and orange only for light sources.

const NIGHT := Color(0.2, 0.24, 0.34)        # darkness at the darkest brightness
const DUSK := Color(0.52, 0.57, 0.68)         # darkness at the lightest brightness
const FOREST_FLOOR := [Color("161d1f"), Color("1c2426")]
const GRASS := [Color("233229"), Color("2c3d31")]
const DIRT := [Color("4a4138"), Color("5a4f43")]
const COBBLE := [Color("3a404c"), Color("474e5b")]
const WALL := Color("434b5a")
const WALL_DARK := Color("394252")
const ROOF := Color("2b3140")
const ROOF_EDGE := Color("3b4253")
const DOOR := Color("2a2420")
const SHUTTER := Color("3e3a38")
const WARM := Color("ffc46b")
const WARM_DEEP := Color("ff9a3c")
const COLD := Color("8fd3ff")
const OUTLINE := Color("0d1015")
const TREE := [Color("17231f"), Color("1d2c27"), Color("253831")]
const TRUNK := Color("1a1512")

static var _light_texture: GradientTexture2D
static var _glow_texture: GradientTexture2D
static var _ring_texture: GradientTexture2D
static var _streak_texture: GradientTexture2D
static var _materials := {}


## A soft round light for PointLight2D.
static func light_texture() -> GradientTexture2D:
	if _light_texture == null:
		_light_texture = _radial([0.0, 0.35, 1.0], [Color(1, 1, 1, 1), Color(1, 1, 1, 0.45), Color(1, 1, 1, 0)], 256)
	return _light_texture


## A glow sprite for light sources drawn over the darkness.
static func glow_texture() -> GradientTexture2D:
	if _glow_texture == null:
		_glow_texture = _radial([0.0, 0.18, 0.5, 1.0],
			[Color(1, 1, 1, 1), Color(1, 1, 1, 0.55), Color(1, 1, 1, 0.12), Color(1, 1, 1, 0)], 128)
	return _glow_texture


## A splash ring for rain hitting the ground.
static func ring_texture() -> GradientTexture2D:
	if _ring_texture == null:
		_ring_texture = _radial([0.0, 0.55, 0.75, 1.0],
			[Color(1, 1, 1, 0), Color(1, 1, 1, 0), Color(1, 1, 1, 1), Color(1, 1, 1, 0)], 32)
	return _ring_texture


## A thin raindrop streak.
static func streak_texture() -> GradientTexture2D:
	if _streak_texture == null:
		var gradient := Gradient.new()
		gradient.set_offset(0, 0.0)
		gradient.set_color(0, Color(1, 1, 1, 0))
		gradient.set_offset(1, 1.0)
		gradient.set_color(1, Color(1, 1, 1, 1))
		_streak_texture = GradientTexture2D.new()
		_streak_texture.gradient = gradient
		_streak_texture.width = 2
		_streak_texture.height = 10
		_streak_texture.fill_from = Vector2(0.5, 0.0)
		_streak_texture.fill_to = Vector2(0.5, 1.0)
	return _streak_texture


## Let go of the cached textures and materials (when the game closes).
static func release() -> void:
	_light_texture = null
	_glow_texture = null
	_ring_texture = null
	_streak_texture = null
	_materials.clear()


static func shader_material(shader_path: String, params: Dictionary = {}) -> ShaderMaterial:
	var material := ShaderMaterial.new()
	material.shader = load(shader_path)
	for key in params:
		material.set_shader_parameter(key, params[key])
	return material


## Shared material for glows: added on top, so light sources shine.
static func additive() -> CanvasItemMaterial:
	if not _materials.has("add"):
		var material := CanvasItemMaterial.new()
		material.blend_mode = CanvasItemMaterial.BLEND_MODE_ADD
		material.light_mode = CanvasItemMaterial.LIGHT_MODE_UNSHADED
		_materials["add"] = material
	return _materials["add"]


static func sway() -> ShaderMaterial:
	if not _materials.has("sway"):
		_materials["sway"] = shader_material("res://shaders/sway.gdshader")
	return _materials["sway"]


static func point_light(color: Color, energy: float, scale: float, shadows: bool = false) -> PointLight2D:
	var light := PointLight2D.new()
	light.texture = light_texture()
	light.color = color
	light.energy = energy
	light.texture_scale = scale
	light.shadow_enabled = shadows
	if shadows:
		light.shadow_filter = Light2D.SHADOW_FILTER_PCF5
		light.shadow_filter_smooth = 2.0
		light.shadow_color = Color(0, 0, 0, 0.75)
	return light


static func glow(color: Color, size: float) -> Sprite2D:
	var sprite := Sprite2D.new()
	sprite.texture = glow_texture()
	sprite.modulate = color
	sprite.scale = Vector2.ONE * size / 128.0
	sprite.material = additive()
	return sprite


## Polygon points for an ellipse.
static func ellipse(center: Vector2, radii: Vector2, steps: int = 20) -> PackedVector2Array:
	var points := PackedVector2Array()
	for i in steps:
		var angle := TAU * i / steps
		points.append(center + Vector2(cos(angle) * radii.x, sin(angle) * radii.y))
	return points


static func _radial(offsets: Array, colors: Array, size: int) -> GradientTexture2D:
	var gradient := Gradient.new()
	gradient.offsets = PackedFloat32Array(offsets)
	gradient.colors = PackedColorArray(colors)
	var texture := GradientTexture2D.new()
	texture.gradient = gradient
	texture.fill = GradientTexture2D.FILL_RADIAL
	texture.fill_from = Vector2(0.5, 0.5)
	texture.fill_to = Vector2(1.0, 0.5)
	texture.width = size
	texture.height = size
	return texture
