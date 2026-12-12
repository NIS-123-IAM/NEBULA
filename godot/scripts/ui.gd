class_name Ui
extends RefCounted
## Small builders shared by the full screens (loading, title, ending, notebook).

const NOTE_COLOR := Color(0.75, 0.77, 0.82)
const GOLD := Color(1.0, 0.86, 0.5)
const ERROR_COLOR := Color(1.0, 0.62, 0.52)


static func panel(color: Color, margin: float = 18.0) -> PanelContainer:
	var box := PanelContainer.new()
	var style := StyleBoxFlat.new()
	style.bg_color = color
	style.set_corner_radius_all(10)
	style.set_content_margin_all(margin)
	style.border_color = Color(1, 1, 1, 0.15)
	style.set_border_width_all(1)
	box.add_theme_stylebox_override("panel", style)
	return box


## A button that also answers a tap: touches don't press buttons in this project.
static func button(text: String, action: Callable, width: float = 200.0) -> Button:
	var made := Button.new()
	made.text = text
	made.custom_minimum_size = Vector2(width, 44)
	made.add_theme_font_size_override("font_size", 20)
	made.pressed.connect(action)
	made.gui_input.connect(func(event: InputEvent) -> void:
		if event is InputEventScreenTouch and event.pressed and not made.disabled and made.is_visible_in_tree():
			action.call())
	return made


static func label(text: String, size: int, color: Color = Color.WHITE, width: float = 0.0) -> Label:
	var made := Label.new()
	made.text = text
	made.add_theme_font_size_override("font_size", size)
	made.add_theme_color_override("font_color", color)
	made.add_theme_color_override("font_outline_color", Color(0, 0, 0, 0.8))
	made.add_theme_constant_override("outline_size", 4)
	if width > 0.0:
		made.custom_minimum_size = Vector2(width, 0)
		made.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	return made


## A portrait file: <id>_<expression>.png if it exists, else <id>_neutral.png,
## else "" for no portrait.
static func portrait_path(folder: String, id: String, expression: String) -> String:
	for file_name in ["%s_%s.png" % [id, expression], "%s_neutral.png" % id]:
		var path := folder.path_join(file_name)
		if ResourceLoader.exists(path) or FileAccess.file_exists(path):
			return path
	return ""


## An imported texture, or a PNG loaded straight from disk (test portraits).
static func load_picture(path: String) -> Texture2D:
	if path == "":
		return null
	if ResourceLoader.exists(path):
		return load(path) as Texture2D
	var image := Image.load_from_file(ProjectSettings.globalize_path(path))
	return ImageTexture.create_from_image(image) if image != null else null


static func full_rect(color: Color) -> ColorRect:
	var rect := ColorRect.new()
	rect.color = color
	rect.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	rect.mouse_filter = Control.MOUSE_FILTER_STOP
	return rect


static func centered(parent: Control) -> CenterContainer:
	var center := CenterContainer.new()
	center.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	center.mouse_filter = Control.MOUSE_FILTER_IGNORE
	parent.add_child(center)
	return center


## Let arrows move between buttons in a column, wrapping round.
static func link_column(buttons: Array) -> void:
	var shown := buttons.filter(func(b: Control) -> bool: return b.visible)
	for i in shown.size():
		var here: Control = shown[i]
		here.focus_neighbor_top = here.get_path_to(shown[(i - 1 + shown.size()) % shown.size()])
		here.focus_neighbor_bottom = here.get_path_to(shown[(i + 1) % shown.size()])
		here.focus_neighbor_left = NodePath("")
		here.focus_neighbor_right = NodePath("")
