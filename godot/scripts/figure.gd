class_name Figure
extends Node2D
## A person drawn in code: smooth shapes with a dark outline, in four facing
## directions, with a walk cycle (bob, legs and arms swinging) and an idle
## animation. How a figure looks comes from a style in the level file.
##
## The origin is the figure's centre; the feet stand at FEET_Y.

const FEET_Y := 6.0
const SKIN := Color("c9a189")
const TROUSERS := Color("272b35")
const BOOTS := Color("16171b")
const LIMB := 2.4

var style: Dictionary = {}
## Which way the figure faces: one of the four axis directions.
var facing := Vector2.DOWN
var moving := false
## A world point the "fidget" idle glances at now and then; INF for none.
var glance_target := Vector2.INF

var _time := 0.0
var _walk := 0.0
var _glance_left := 0.0
var _next_glance := 2.5
var _rest_facing := Vector2.DOWN


func setup(look: Dictionary, phase: float = 0.0) -> void:
	style = look
	_time = phase
	_next_glance = 2.5 + phase


## Turn toward a direction, snapped to the nearest of the four.
func face(direction: Vector2) -> void:
	if direction.length() < 0.01:
		return
	var snapped := Vector2(signf(direction.x), 0) if absf(direction.x) > absf(direction.y) else Vector2(0, signf(direction.y))
	_rest_facing = snapped
	if _glance_left <= 0.0:
		facing = snapped


## Where the figure's leading hand is, for a lantern light to follow.
func hand_position() -> Vector2:
	return _hands()[1]


## True while the figure is glancing at its glance target.
func glancing() -> bool:
	return _glance_left > 0.0


func _process(delta: float) -> void:
	_time += delta
	if moving:
		_walk += delta * 11.0
	else:
		_walk = 0.0
	if style.get("idle", "") == "fidget" and glance_target != Vector2.INF and not moving:
		if _glance_left > 0.0:
			_glance_left -= delta
			if _glance_left <= 0.0:
				facing = _rest_facing
		elif _time > _next_glance:
			_glance_left = 1.1
			_next_glance = _time + 3.5 + fmod(_time * 7.31, 2.5)
			var toward := glance_target - global_position
			facing = Vector2(signf(toward.x), 0) if absf(toward.x) > absf(toward.y) else Vector2(0, signf(toward.y))
	queue_redraw()


func _draw() -> void:
	draw_colored_polygon(Art.ellipse(Vector2(0, FEET_Y), Vector2(5.5, 2.0), 16), Color(0, 0, 0, 0.4))
	if style.get("pose", "") == "sitting":
		_draw_sitting()
		return
	var swing := sin(_walk) if moving else 0.0
	var lift := -absf(sin(_walk)) * 1.1 if moving else _idle_lift()
	var side := facing.x != 0.0
	var flip := -1.0 if facing.x < 0.0 else 1.0
	var hem := 3.0 if style.get("long_coat", false) else 0.5
	var top := -10.0 + lift + float(style.get("hunch", 0.0)) * 0.6
	var sway := _idle_sway()

	if facing == Vector2.UP:
		_draw_accessory(true)
	if side:
		_draw_arm(false, swing, lift, flip)
	_draw_legs(swing, lift, side, flip)
	_draw_body(top + sway.y, hem + lift, side, sway.x)
	if not side:
		_draw_arm(false, swing, lift, flip)
	_draw_arm(true, swing, lift, flip)
	_draw_head(lift + sway.y, side, flip, sway.x)
	if facing != Vector2.UP:
		_draw_accessory(false)


func _idle_lift() -> float:
	match style.get("idle", ""):
		"breathe":
			return sin(_time * 1.6) * 0.35
		"fidget":
			return -absf(sin(_time * 5.0)) * 0.3
	return 0.0


func _idle_sway() -> Vector2:
	if moving:
		return Vector2.ZERO
	if style.get("idle", "") == "fidget":
		return Vector2(sin(_time * 2.3) * 0.6, 0.0)
	return Vector2.ZERO


## Hand positions (back hand, leading hand), with the walk swing.
func _hands() -> Array:
	var swing := sin(_walk) if moving else 0.0
	var lift := -absf(sin(_walk)) * 1.1 if moving else _idle_lift()
	var flip := -1.0 if facing.x < 0.0 else 1.0
	if facing.x != 0.0:
		return [Vector2(-swing * 2.5 * flip, -1.5 + lift), Vector2(swing * 2.5 * flip + flip, -1.5 + lift)]
	var raise := _radio_raise()
	var left := Vector2(-5.4, -2.0 + lift + swing * 1.4).lerp(Vector2(-3.2, -12.0), raise)
	var right := Vector2(5.4, -2.0 + lift - swing * 1.4)
	return [left, right]


## 0..1: how far the "radio" idle has raised the radio to the face.
func _radio_raise() -> float:
	if moving or style.get("idle", "") != "radio" or facing != Vector2.DOWN:
		return 0.0
	var t := fmod(_time, 7.0)
	return clampf(minf(t - 4.0, 6.5 - t) * 3.0, 0.0, 1.0)


func _draw_legs(swing: float, lift: float, side: bool, flip: float) -> void:
	var hip := -0.5 + lift
	if side:
		var near := Vector2(swing * 2.6 * flip, FEET_Y - 0.6)
		var far := Vector2(-swing * 2.6 * flip, FEET_Y - 0.6)
		_limb(Vector2(0, hip), far, TROUSERS.darkened(0.3))
		_boot(far, flip)
		_limb(Vector2(0, hip), near, TROUSERS)
		_boot(near, flip)
	else:
		var left := Vector2(-1.8, FEET_Y - 0.6 - maxf(swing, 0.0) * 1.6)
		var right := Vector2(1.8, FEET_Y - 0.6 - maxf(-swing, 0.0) * 1.6)
		for foot in [left, right]:
			_limb(Vector2(foot.x * 0.8, hip), foot, TROUSERS)
			_boot(foot, 0.0)


func _boot(at: Vector2, flip: float) -> void:
	draw_colored_polygon(Art.ellipse(at + Vector2(flip * 0.8, 0.3), Vector2(1.9 if flip != 0.0 else 1.5, 1.1), 10), BOOTS)


func _draw_body(top: float, hem: float, side: bool, shift: float) -> void:
	var coat: Color = style.get("coat", Color.GRAY)
	var dark: Color = style.get("coat_dark", coat.darkened(0.3))
	var w := 3.6 if side else 4.6
	var points := PackedVector2Array([
		Vector2(-w + 0.8 + shift, top), Vector2(w - 0.8 + shift, top),
		Vector2(w + shift, top + 1.4), Vector2(w + 0.6, hem), Vector2(-w - 0.6, hem), Vector2(-w + shift, top + 1.4),
	])
	draw_colored_polygon(points, coat)
	# Shade the side away from the light, and a seam down the front.
	draw_colored_polygon(PackedVector2Array([
		Vector2(w * 0.25 + shift, top), Vector2(w - 0.8 + shift, top), Vector2(w + shift, top + 1.4),
		Vector2(w + 0.6, hem), Vector2(w * 0.35, hem)]), dark)
	if not side:
		draw_line(Vector2(shift * 0.5, top + 2.0), Vector2(0, hem), dark.darkened(0.25), 0.6, true)
	if style.get("accessory", "") == "wrench" and facing != Vector2.UP:
		# Overall straps.
		draw_line(Vector2(-2.0 + shift, top), Vector2(-1.6, top + 4.5), dark.darkened(0.3), 0.8, true)
		draw_line(Vector2(2.0 + shift, top), Vector2(1.6, top + 4.5), dark.darkened(0.3), 0.8, true)
	if style.get("accessory", "") == "radio" and facing != Vector2.UP:
		# A rain shine on the coat.
		draw_line(Vector2(-w + 1.6 + shift, top + 2.0), Vector2(-w + 1.0, hem - 1.0), coat.lightened(0.35), 0.7, true)
	points.append(points[0])
	draw_polyline(points, Art.OUTLINE, 0.8, true)


func _draw_arm(leading: bool, _swing: float, lift: float, flip: float) -> void:
	var hands := _hands()
	var hand: Vector2 = hands[1] if leading else hands[0]
	var coat: Color = style.get("coat", Color.GRAY)
	var shoulder := Vector2(0, -8.5 + lift)
	if facing.x == 0.0:
		shoulder.x = 4.2 if leading else -4.2
	else:
		shoulder.x = 0.4 * flip
	var color := coat if leading or facing.x == 0.0 else coat.darkened(0.35)
	_limb(shoulder, hand, color)
	draw_circle(hand, 1.1, SKIN.darkened(0.1 if leading else 0.35), true, -1.0, true)


func _draw_head(lift: float, side: bool, flip: float, shift: float) -> void:
	var hunch := float(style.get("hunch", 0.0))
	var center := Vector2(shift + (flip * hunch * 0.5 if side else 0.0), -13.4 + lift + hunch * 0.9)
	var hair: Color = style.get("hair", Color.BLACK)
	draw_circle(center, 3.9, Art.OUTLINE, true, -1.0, true)
	draw_circle(center, 3.4, SKIN, true, -1.0, true)
	var hair_style: String = style.get("hair_style", "short")
	if facing == Vector2.UP:
		draw_circle(center, 3.4, hair, true, -1.0, true)
	elif hair_style == "receding":
		draw_arc(center, 2.6, PI * 0.95, PI * 1.25, 8, hair, 1.6, true)
		draw_arc(center, 2.6, PI * 1.75, PI * 2.05, 8, hair, 1.6, true)
	else:
		# Front: the top half. Side: the top and the back of the head.
		var cap := PackedVector2Array()
		var from := PI
		var to := TAU
		if side and flip > 0:
			from = PI * 0.55
			to = PI * 1.9
		elif side:
			from = -PI * 0.9
			to = PI * 0.45
		for i in 13:
			var angle := lerpf(from, to, i / 12.0)
			cap.append(center + Vector2(cos(angle), sin(angle)) * 3.6)
		cap.append(center + Vector2(0, -0.6))
		draw_colored_polygon(cap, hair)
		if hair_style == "messy":
			for i in 3:
				var tip := center + Vector2(-2.0 + i * 2.0, -4.3 - (i % 2) * 0.6)
				draw_line(center + Vector2(-1.5 + i * 1.5, -2.8), tip, hair, 1.0, true)
	if facing == Vector2.UP:
		return
	var eye := Color("16130f")
	var glasses: bool = style.get("accessory", "") == "glasses"
	if side:
		var at := center + Vector2(1.7 * flip, 0.3)
		draw_circle(at, 0.45, eye, true, -1.0, true)
		if glasses:
			draw_arc(at, 1.1, 0, TAU, 12, Color("c9ccd1"), 0.45, true)
	else:
		for x in [-1.3, 1.3]:
			var at := center + Vector2(x, 0.4)
			draw_circle(at, 0.45, eye, true, -1.0, true)
			if glasses:
				draw_arc(at, 1.1, 0, TAU, 12, Color("c9ccd1"), 0.45, true)
		if glasses:
			draw_line(center + Vector2(-0.2, 0.3), center + Vector2(0.2, 0.3), Color("c9ccd1"), 0.4, true)


func _draw_accessory(behind: bool) -> void:
	var accessory: String = style.get("accessory", "")
	var hands := _hands()
	var lead: Vector2 = hands[1]
	match accessory:
		"lantern":
			var at := lead + Vector2(0, 2.4)
			draw_arc(at + Vector2(0, -1.6), 1.3, PI, TAU, 8, Art.OUTLINE, 0.6, true)
			draw_rect(Rect2(at - Vector2(1.6, 1.6), Vector2(3.2, 3.6)), Art.OUTLINE)
			draw_rect(Rect2(at - Vector2(1.0, 1.0), Vector2(2.0, 2.4)), Art.WARM if not behind else Art.WARM_DEEP.darkened(0.3))
		"radio":
			var at: Vector2 = hands[0]
			draw_rect(Rect2(at - Vector2(1.2, 2.2), Vector2(2.4, 3.6)), Color("1f2226"))
			draw_line(at + Vector2(0.7, -2.2), at + Vector2(1.2, -5.0), Color("1f2226"), 0.5, true)
			var blink := Color("ff5a4a") if fmod(_time, 1.4) < 0.25 else Color("5a2a26")
			draw_circle(at + Vector2(-0.4, -1.2), 0.45, blink, true, -1.0, true)
		"wrench":
			var tip := lead + Vector2(0.6, 4.2)
			draw_line(lead, tip, Color("8d939c"), 1.0, true)
			draw_arc(tip, 1.1, -0.4, PI + 0.4, 8, Color("8d939c"), 0.8, true)


func _draw_sitting() -> void:
	# Sitting with legs stretched out, a notebook on the lap, writing slowly.
	var coat: Color = style.get("coat", Color.GRAY)
	var dark: Color = style.get("coat_dark", coat.darkened(0.3))
	var breath := sin(_time * 1.3) * 0.3
	for x in [-1.9, 1.9]:
		_limb(Vector2(x, 0.5), Vector2(x * 1.2, FEET_Y), TROUSERS)
		_boot(Vector2(x * 1.2, FEET_Y + 0.6), 0.0)
	# The scarf tied around one ankle.
	var scarf: Color = style.get("scarf", Color("b8473b"))
	var ankle := Vector2(-2.3, FEET_Y - 1.2)
	draw_rect(Rect2(ankle - Vector2(1.6, 0.8), Vector2(3.2, 1.6)), scarf)
	draw_line(ankle + Vector2(-1.4, 0.4), ankle + Vector2(-3.2, 2.0 + sin(_time * 2.1) * 0.4), scarf, 0.9, true)
	var top := -7.5 + breath
	var body := PackedVector2Array([Vector2(-4.0, top), Vector2(4.0, top), Vector2(4.6, 1.5), Vector2(-4.6, 1.5)])
	draw_colored_polygon(body, coat)
	draw_colored_polygon(PackedVector2Array([Vector2(1.0, top), Vector2(4.0, top), Vector2(4.6, 1.5), Vector2(1.2, 1.5)]), dark)
	body.append(body[0])
	draw_polyline(body, Art.OUTLINE, 0.8, true)
	var book := Rect2(Vector2(-2.8, -1.2), Vector2(5.0, 3.2))
	draw_rect(book, Color("d8d2bf"))
	draw_rect(book, Art.OUTLINE, false, 0.5)
	for i in 3:
		draw_line(Vector2(-2.2, -0.4 + i * 0.8), Vector2(1.6, -0.4 + i * 0.8), Color("8c8576"), 0.3)
	var pen := Vector2(0.6 + sin(_time * 3.0) * 1.0, 0.4)
	_limb(Vector2(3.6, top + 1.5), pen, coat)
	draw_circle(pen, 1.0, SKIN.darkened(0.1), true, -1.0, true)
	_limb(Vector2(-3.6, top + 1.5), Vector2(-2.6, 1.0), coat.darkened(0.2))
	var head := Vector2(0, -10.8 + breath)
	draw_circle(head, 3.9, Art.OUTLINE, true, -1.0, true)
	draw_circle(head, 3.4, SKIN, true, -1.0, true)
	draw_arc(head, 2.6, PI, TAU, 10, style.get("hair", Color.BLACK), 1.8, true)
	# Looking down at the notebook.
	for x in [-1.3, 1.3]:
		draw_line(head + Vector2(x - 0.5, 1.0), head + Vector2(x + 0.5, 1.0), Color("16130f"), 0.5, true)


func _limb(from: Vector2, to: Vector2, color: Color) -> void:
	draw_line(from, to, Art.OUTLINE, LIMB + 1.0, true)
	draw_circle(to, (LIMB + 1.0) / 2.0, Art.OUTLINE, true, -1.0, true)
	draw_line(from, to, color, LIMB, true)
	draw_circle(to, LIMB / 2.0, color, true, -1.0, true)
	draw_circle(from, LIMB / 2.0, color, true, -1.0, true)
