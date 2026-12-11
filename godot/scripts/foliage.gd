class_name Foliage
extends Node2D
## Pines and grass tufts, drawn in code and bent by the wind (sway shader).
## Each vertex's UV.y says how far it may move: 0 at the roots, 1 at the tips.

## Each tree: [base position, height, shade index].
var trees: Array = []
## Each tuft: its base position.
var tufts: Array = []


func _ready() -> void:
	material = Art.sway()


func _draw() -> void:
	for tuft in tufts:
		_draw_tuft(tuft)
	var ordered := trees.duplicate()
	ordered.sort_custom(func(a, b): return a[0].y < b[0].y)
	for tree in ordered:
		_draw_tree(tree[0], tree[1], tree[2])


func _draw_tree(base: Vector2, height: float, shade: int) -> void:
	_shape([base + Vector2(-1.6, 0), base + Vector2(1.6, 0), base + Vector2(1.2, -7), base + Vector2(-1.2, -7)],
		base, height, Art.TRUNK)
	var width := height * 0.62
	for layer in 3:
		var bottom := base.y - 4.0 - layer * height * 0.24
		var top := bottom - height * 0.46
		var half := width * (1.0 - layer * 0.24) / 2.0
		var dark := PackedVector2Array([
			Vector2(base.x - half - 1.0, bottom + 1.0), Vector2(base.x - half * 0.3, bottom - 1.0),
			Vector2(base.x, bottom + 1.5), Vector2(base.x + half * 0.35, bottom - 0.5),
			Vector2(base.x + half + 1.0, bottom + 1.0), Vector2(base.x, top - 1.2)])
		_shape(dark, base, height, Art.OUTLINE)
		var fill := PackedVector2Array([
			Vector2(base.x - half, bottom), Vector2(base.x - half * 0.3, bottom - 1.8),
			Vector2(base.x, bottom + 0.5), Vector2(base.x + half * 0.35, bottom - 1.5),
			Vector2(base.x + half, bottom), Vector2(base.x, top)])
		_shape(fill, base, height, Art.TREE[(shade + layer) % 3])
		# Wet needles catching the sky on one side.
		var shine := PackedVector2Array([Vector2(base.x - half * 0.85, bottom - 0.5), Vector2(base.x - half * 0.3, bottom - 2.2),
			Vector2(base.x - 0.4, top + 2.0)])
		_shape(shine, base, height, Art.TREE[2].lightened(0.12))


func _draw_tuft(base: Vector2) -> void:
	var color: Color = Art.GRASS[1].lightened(0.08)
	for i in 3:
		var x := base.x - 1.6 + i * 1.6
		var lean := (i - 1) * 1.4
		draw_polygon(PackedVector2Array([Vector2(x - 0.6, base.y), Vector2(x + 0.6, base.y), Vector2(x + lean, base.y - 4.5 - (i % 2) * 1.5)]),
			PackedColorArray([color.darkened(0.25), color.darkened(0.25), color]),
			PackedVector2Array([Vector2(0, 0), Vector2(0, 0), Vector2(0, 0.6)]))


func _shape(points: Array, base: Vector2, height: float, color: Color) -> void:
	var packed := PackedVector2Array(points)
	var uv := PackedVector2Array()
	for p in packed:
		uv.append(Vector2(0, clampf((base.y - p.y) / height, 0.0, 1.0)))
	draw_polygon(packed, PackedColorArray([color]), uv)
