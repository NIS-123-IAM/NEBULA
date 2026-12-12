class_name Patch
extends Node2D
## A filled shape for a shader to colour: ground, puddles, fog. Its UVs are
## passed to the shader as given, so a shader can use them as it likes.

var points := PackedVector2Array()
var uvs := PackedVector2Array()
var color := Color.WHITE


static func rect(area: Rect2, shader_material: Material, z: int = 0) -> Patch:
	var patch := Patch.new()
	patch.points = PackedVector2Array([area.position, Vector2(area.end.x, area.position.y), area.end,
		Vector2(area.position.x, area.end.y)])
	patch.uvs = PackedVector2Array([Vector2(0, 0), Vector2(1, 0), Vector2(1, 1), Vector2(0, 1)])
	patch.material = shader_material
	patch.z_index = z
	return patch


## An ellipse filling a rect, with UVs from -1 to 1 across it.
static func ellipse(area: Rect2, shader_material: Material) -> Patch:
	var patch := Patch.new()
	var center := area.get_center()
	var radii := area.size / 2.0
	for i in 24:
		var angle := TAU * i / 24.0
		var unit := Vector2(cos(angle), sin(angle))
		patch.points.append(center + unit * radii)
		patch.uvs.append(unit)
	patch.material = shader_material
	return patch


func _draw() -> void:
	draw_polygon(points, PackedColorArray([color]), uvs)
