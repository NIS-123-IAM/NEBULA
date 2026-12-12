class_name WorldLabel
extends Control
## A small name tag shown over something in the world: a spot, a person or a
## place sign. Drawn on its own layer, so the night darkness never dims it, with
## a dark backing and an outline so it reads in the rain.
##
## A highlighted tag (what E would use) gets a gold edge and an "E" key cap; a
## done tag (the server says the spot was used) is dimmed with a check mark.

const FONT_SIZE := 15
const PAD := Vector2(8, 4)
const KEY_WIDTH := 18.0
const CHECK_WIDTH := 14.0
const TEXT := Color(0.94, 0.95, 0.98)
const DONE_TEXT := Color(0.66, 0.7, 0.76)
const SIGN_TEXT := Color(1.0, 0.9, 0.7)
const GOLD := Color(1.0, 0.82, 0.4)

var text := ""
## "spot", "person", "figure" or "sign".
var kind := ""
var done := false
var highlight := false
## Where the tag fades to: 1 when shown, 0 when hidden.
var target_alpha := 0.0
## How far the tag has faded in, 0 to 1.
var alpha := 0.0


func _init() -> void:
	mouse_filter = Control.MOUSE_FILTER_IGNORE
	modulate.a = 0.0


## Update what the tag says; redraws only when something changed.
func set_look(new_text: String, new_kind: String, is_done: bool, is_highlight: bool) -> void:
	if new_text == text and new_kind == kind and is_done == done and is_highlight == highlight:
		return
	text = new_text
	kind = new_kind
	done = is_done
	highlight = is_highlight
	var font := get_theme_default_font()
	var text_size := font.get_string_size(text, HORIZONTAL_ALIGNMENT_LEFT, -1, FONT_SIZE)
	var extra := (KEY_WIDTH if highlight else 0.0) + (CHECK_WIDTH if done else 0.0)
	size = Vector2(text_size.x + extra + PAD.x * 2.0, font.get_height(FONT_SIZE) + PAD.y * 2.0)
	queue_redraw()


func _draw() -> void:
	var font := get_theme_default_font()
	var box := StyleBoxFlat.new()
	box.bg_color = Color(0.04, 0.05, 0.08, 0.72)
	box.set_corner_radius_all(6)
	box.border_color = GOLD if highlight else Color(1, 1, 1, 0.14)
	box.set_border_width_all(2 if highlight else 1)
	draw_style_box(box, Rect2(Vector2.ZERO, size))
	var x := PAD.x
	var middle := size.y / 2.0
	if highlight:
		var cap := Rect2(Vector2(x, middle - 7.5), Vector2(14, 15))
		draw_rect(cap, GOLD)
		draw_string(font, Vector2(cap.position.x + 3.0, middle + font.get_ascent(11) / 2.0 - 1.0), "E",
			HORIZONTAL_ALIGNMENT_LEFT, -1, 11, Color(0.08, 0.07, 0.05))
		x += KEY_WIDTH
	if done:
		draw_polyline(PackedVector2Array([Vector2(x + 1, middle), Vector2(x + 4.5, middle + 4),
			Vector2(x + 11, middle - 4.5)]), Color(0.55, 0.85, 0.6), 2.0, true)
		x += CHECK_WIDTH
	var color := TEXT
	if kind == "sign":
		color = SIGN_TEXT
	elif done:
		color = DONE_TEXT
	elif highlight:
		color = GOLD
	var baseline := Vector2(x, middle + (font.get_ascent(FONT_SIZE) - font.get_descent(FONT_SIZE)) / 2.0)
	draw_string_outline(font, baseline, text, HORIZONTAL_ALIGNMENT_LEFT, -1, FONT_SIZE, 4, Color(0, 0, 0, 0.9))
	draw_string(font, baseline, text, HORIZONTAL_ALIGNMENT_LEFT, -1, FONT_SIZE, color)
