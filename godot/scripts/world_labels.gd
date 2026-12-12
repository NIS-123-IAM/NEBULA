class_name WorldLabels
extends CanvasLayer
## Name tags over the world, placed on screen each frame. They sit on their
## own layer above the night darkness (so they stay readable) and below the
## HUD, and scale with the window like the rest of the interface.
##
## Spot and person tags fade in when the player is a few steps away and out
## when they leave; place signs always show. Names and whether a spot is done
## come from /state, through the world's nodes.

## A few steps: tags show within this distance of the player's feet.
const SHOW_DISTANCE := 60.0
const FADE_SPEED := 6.0
## How far above each kind of thing its tag floats, in world pixels.
const HEIGHT := {"spot": -30.0, "person": -26.0, "figure": -22.0, "sign": -21.0}
const DONE_ALPHA := 0.7

var _labels := {}  # key -> WorldLabel


func _ready() -> void:
	layer = 4


## Bring the tags in line with the world: one per spot, person and sign.
func update_labels(world: World, player_feet: Vector2, focus: Node2D, delta: float) -> void:
	var canvas := get_viewport().get_canvas_transform()
	var seen := {}
	for node in world.label_targets():
		var kind: String = node.get_meta("kind", "")
		var key := label_key(kind, str(node.get_meta("id", "")), str(node.get_meta("label", "")))
		seen[key] = true
		var label: WorldLabel = _labels.get(key)
		if label == null:
			label = WorldLabel.new()
			label.name = key.validate_node_name()
			label.set_meta("place", node.get_meta("place", ""))
			add_child(label)
			_labels[key] = label
		var done: bool = node.get_meta("found", false)
		label.set_look(str(node.get_meta("label", "")), kind, done, node == focus)
		var near: bool = node.position.distance_to(player_feet) <= SHOW_DISTANCE
		label.target_alpha = 1.0 if kind == "sign" or near else 0.0
		if done:
			label.target_alpha *= DONE_ALPHA
		label.alpha = move_toward(label.alpha, label.target_alpha, FADE_SPEED * delta)
		label.modulate.a = label.alpha
		label.visible = label.alpha > 0.01
		var anchor: Vector2 = canvas * (node.global_position + Vector2(0, HEIGHT.get(kind, -24.0)))
		label.position = (anchor - Vector2(label.size.x / 2.0, label.size.y)).round()
	for key in _labels.keys():
		if not seen.has(key):
			_labels[key].queue_free()
			_labels.erase(key)


static func label_key(kind: String, item_id: String, label: String) -> String:
	return "%s:%s" % [kind, item_id if item_id != "" else label]


## The tag with this key, or null. For the tests.
func label(key: String) -> WorldLabel:
	return _labels.get(key)


## Every tag: key, text, kind, done, alpha and place. For the tests.
func entries() -> Array:
	var out: Array = []
	for key in _labels:
		var tag: WorldLabel = _labels[key]
		out.append({"key": key, "text": tag.text, "kind": tag.kind, "done": tag.done, "alpha": tag.alpha,
			"place": tag.get_meta("place", "")})
	return out
