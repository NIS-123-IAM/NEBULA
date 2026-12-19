extends Node2D
## NEBULA: the walkable Lumen screen. Presentation only: Python owns all game truth.
##
## The player walks freely; when their feet cross into another place, the
## screen asks the Python server to move there and shows its answer. Talking,
## showing evidence and using spots are sent the same way. Nothing here decides
## what is allowed or true: the screen is redrawn from the state the server sends.

const REACH := 22.0
const RETRY_DISTANCE := 24.0
const SETTINGS_PATH := "user://settings.cfg"
const DEFAULT_BRIGHTNESS := 0.4
const DEFAULT_VOLUME := 0.8
const NOTE_COLOR := Color(0.75, 0.78, 0.85)
const HINT_COLOR := Color(1.0, 0.88, 0.5)
const ERROR_COLOR := Color(1.0, 0.6, 0.5)
## The only pages the Download button may open.
const RELEASES_PAGE := "https://github.com/NIS-123-IAM/NEBULA/releases"
## How often to ask again while the server is still checking for a newer release (once a second).
const UPDATE_POLLS := 15

## The last state the server sent.
var state: Dictionary = {}
var client: BridgeClient
## A second line to the server for the update check alone, so it never holds up play.
var update_client: BridgeClient
var world: World
var player: Player
var hud: Hud
var atmosphere: Atmosphere
var labels: WorldLabels
var launcher: Launcher
var loading: LoadingScreen
var title: TitleScreen
var ending: EndingScreen
var notebook: NotebookScreen

## Counters read by the headless tests.
var moves_sent := 0
var refusals := 0
## Pages the Download button opened. Headless runs record them without opening a browser.
var opened_links: Array[String] = []

var _pending: Dictionary = {}
var _last_safe := Vector2.ZERO
var _refused_target := ""
var _refused_at := Vector2.ZERO
var _focus: Node2D = null
## The objective and opening story from the server, for the Story button.
var _story := ""
## The last title screen reply, and the slow camera over the town behind it.
var _title_data: Dictionary = {}
var _title_camera: Camera2D
var _title_time := 0.0
## The update check setting, and this run's check.
var _check_updates := true
var _update_asked := false
var _update_polls := 0
## The player's language, and whether the state on screen is still in the old one.
var _language := "en"
var _language_stale := false
## The settings file; the tests pass their own with "-- --settings-file=PATH".
var settings_path := SETTINGS_PATH


func _ready() -> void:
	_register_inputs()
	world = World.new()
	world.name = "World"
	world.y_sort_enabled = true
	add_child(world)
	player = Player.new()
	player.name = "Player"
	world.add_child(player)
	player.setup(LumenLevel.PLAYER_STYLE, world.bounds_pixels(), world.glow_layer)
	atmosphere = Atmosphere.new()
	atmosphere.name = "Atmosphere"
	add_child(atmosphere)
	atmosphere.setup(world.bounds_pixels(), LumenLevel.ridge_pixels())

	labels = WorldLabels.new()
	labels.name = "Labels"
	add_child(labels)
	hud = Hud.new()
	hud.name = "Hud"
	add_child(hud)
	hud.story_pressed.connect(func() -> void:
		if _story != "":
			hud.show_story(_story, "Close"))
	hud.joystick.moved.connect(func(direction: Vector2) -> void: player.joystick = direction)
	hud.interact_pressed.connect(interact)
	hud.hint_pressed.connect(ask_hint)
	hud.dialogue_said.connect(_on_dialogue_said)
	hud.dialogue_showed.connect(_on_dialogue_showed)
	hud.new_game_pressed.connect(func() -> void: _request("new_game_ask", "/new-game", {}))
	hud.new_game_answered.connect(func(answer: String) -> void:
		_request("new_game_answer", "/new-game/answer", {"answer": answer}))
	hud.quit_pressed.connect(quit_game)
	get_tree().auto_accept_quit = false
	hud.retry_pressed.connect(boot)
	hud.touch_setting_changed.connect(_save_touch_setting)
	hud.brightness_changed.connect(_set_brightness)
	hud.volume_changed.connect(_set_volume)
	hud.reduce_flashing_changed.connect(_set_reduce_flashing)
	hud.language_changed.connect(_set_language)

	title = TitleScreen.new()
	title.name = "Title"
	add_child(title)
	title.continue_pressed.connect(func() -> void: _request("continue", "/continue", {}))
	title.new_game_pressed.connect(_title_new_game)
	title.new_game_answered.connect(func(answer: String) -> void:
		_request("new_game_answer", "/new-game/answer", {"answer": answer}))
	title.quit_pressed.connect(quit_game)
	title.touch_setting_changed.connect(_save_touch_setting)
	title.brightness_changed.connect(_set_brightness)
	title.volume_changed.connect(_set_volume)
	title.reduce_flashing_changed.connect(_set_reduce_flashing)
	title.language_changed.connect(_set_language)
	title.update_check_changed.connect(_set_update_check)
	title.download_pressed.connect(open_download)
	title.python_path_changed.connect(func(path: String) -> void:
		if path != launcher.python_path:
			launcher.save_python_path(path))
	notebook = NotebookScreen.new()
	notebook.name = "Notebook"
	add_child(notebook)
	hud.notebook_pressed.connect(func() -> void:
		if not _blocked() or notebook.is_open():
			notebook.toggle())

	ending = EndingScreen.new()
	ending.name = "Ending"
	add_child(ending)
	ending.play_again_pressed.connect(func() -> void: _request("play_again", "/new-game", {}))
	ending.back_to_title_pressed.connect(func() -> void:
		ending.hide_ending()
		show_title())
	ending.closed.connect(func() -> void:
		if not title.is_showing():
			hud.visible = true
			labels.visible = true)

	_title_camera = Camera2D.new()
	_title_camera.name = "TitleCamera"
	_title_camera.zoom = Vector2(2.2, 2.2)
	var limits := world.bounds_pixels()
	_title_camera.limit_left = int(limits.position.x)
	_title_camera.limit_top = int(limits.position.y)
	_title_camera.limit_right = int(limits.end.x)
	_title_camera.limit_bottom = int(limits.end.y)
	world.add_child(_title_camera)
	for arg in OS.get_cmdline_user_args():
		if arg.begins_with("--settings-file="):
			settings_path = arg.trim_prefix("--settings-file=")
	_load_settings()
	for arg in OS.get_cmdline_user_args():
		if arg.begins_with("--portraits="):
			hud.portrait_dir = arg.trim_prefix("--portraits=")
	ending.portrait_dir = hud.portrait_dir

	client = BridgeClient.new()
	add_child(client)
	client.replied.connect(_on_replied)
	client.unreachable.connect(_on_unreachable)
	client.language = _language
	update_client = BridgeClient.new()
	update_client.name = "UpdateClient"
	add_child(update_client)
	# Offline, refused or odd replies just mean no notice: nothing else changes.
	update_client.replied.connect(_on_update_reply)

	loading = LoadingScreen.new()
	loading.name = "Loading"
	add_child(loading)
	loading.retry_pressed.connect(func(python: String) -> void:
		if python.strip_edges() != launcher.python_path:
			launcher.save_python_path(python)
		boot())
	loading.quit_pressed.connect(quit_game)
	launcher = Launcher.new()
	launcher.name = "Launcher"
	add_child(launcher)
	launcher.progress.connect(loading.set_progress)
	launcher.download.connect(loading.set_download)
	launcher.launched.connect(_on_launched)
	launcher.failed.connect(_on_launch_failed)
	boot()


func _exit_tree() -> void:
	Art.release()


## Close the game: let the sounds stop first, so nothing is left playing, and
## stop the server only if this game started it.
func quit_game() -> void:
	atmosphere.silence()
	await launcher.stop()
	await get_tree().create_timer(0.15).timeout
	get_tree().quit()


func _notification(what: int) -> void:
	if what == NOTIFICATION_WM_CLOSE_REQUEST:
		quit_game()


## Find the Python server, or start it, then begin. Run with "-- --port=NNNN"
## to use a server started by hand on another port.
func boot() -> void:
	hud.hide_offline()
	hud.set_status("Starting…")
	# The game's buttons appear once play begins.
	hud.visible = false
	loading.show_waiting()
	launcher.start()


func _on_launched(url: String, ai: bool, _owned: bool) -> void:
	client.base_url = url
	update_client.base_url = url
	loading.show_ai(ai)
	show_title()


## The title screen, over the town as the server describes it.
func show_title() -> void:
	_pending = {}
	_request("title", "/title", {}, true)


func _title_new_game() -> void:
	if _title_data.get("save_exists", false):
		# The server asks first, and keeps the old save as a backup.
		_request("title_new_game", "/new-game", {})
	else:
		_request("intro", "/intro", {}, true)


func _enter_title(data: Dictionary) -> void:
	_title_data = data
	hud.close_dialogue()
	hud.close_story()
	notebook.close()
	hud.set_paused(false)
	hud.visible = false
	labels.visible = false
	player.visible = false
	_title_time = 0.0
	_title_camera.global_position = player.global_position
	_title_camera.make_current()
	title.set_settings(hud.touch_controls(), hud.settings()["brightness"], hud.settings()["volume"],
		hud.settings()["reduce_flashing"], launcher.python_path, _check_updates)
	title.show_python_setting(launcher.build_dir == "")
	title.show_title(data)
	_ask_updates()


func _leave_title() -> void:
	if not title.is_showing():
		return
	title.hide_title()
	hud.visible = true
	labels.visible = true
	player.visible = true
	for child in player.get_children():
		if child is Camera2D:
			child.make_current()
			child.reset_smoothing()


func _on_launch_failed(kind: String, message: String, details: String) -> void:
	if kind == "no_server":
		# Starting a server is off (tests, or run by hand): ask for it to be started.
		loading.hide_screen()
		hud.visible = true
		hud.show_offline(message)
		hud.set_status("Not connected")
		return
	hud.set_status("Not connected")
	loading.show_failure(kind, message, details, launcher.python_path, launcher.build_dir != "")


# Walking between places.

func _physics_process(_delta: float) -> void:
	player.frozen = _blocked()
	if state.is_empty() or hud.offline_visible() or title.is_showing():
		hud.set_prompt("")
		return
	var here: String = state["location"]["id"]
	var at := world.area_at(player.feet())
	if at == here:
		_last_safe = player.global_position
	elif at != "":
		var retrying := at == _refused_target and player.feet().distance_to(_refused_at) < RETRY_DISTANCE
		if _pending.is_empty() and not client.busy and not retrying:
			_send_move(at)
		elif _pending.get("kind", "") != "move":
			# Not asking right now: stay on this side of the edge.
			player.place_at(_last_safe)
	world.update_facing(player.feet())
	_update_focus()


func _send_move(target: String) -> void:
	moves_sent += 1
	_request("move", "/action", {"kind": "move", "target": target, "via": "walk"}, false, {"target": target})


func _refuse_move(target: String) -> void:
	refusals += 1
	_refused_target = target
	player.place_at(_last_safe)
	_refused_at = player.feet()


func _blocked() -> bool:
	return (not _pending.is_empty() or state.is_empty() or hud.dialogue_open or hud.is_paused()
		or hud.offline_visible() or notebook.is_open() or ending.is_showing() or hud.story_open()
		or loading.is_showing() or title.is_showing())


# Using people and spots.

func _update_focus() -> void:
	_focus = null
	if not _blocked():
		for node in world.interactables_near(player.feet(), REACH):
			if node.get_meta("place", "") == state["location"]["id"]:
				_focus = node
				break
	if _focus == null:
		hud.set_prompt("")
	elif _focus.get_meta("kind") == "person":
		hud.set_prompt(tr("E: Talk to") + " " + str(_focus.get_meta("label")))
	else:
		hud.set_prompt("E: " + str(_focus.get_meta("label")))


## Use whatever is in reach: talk to a person, or use a spot.
func interact() -> void:
	if _blocked() or _focus == null:
		return
	var item_id: String = _focus.get_meta("id")
	if _focus.get_meta("kind") == "person":
		hud.open_dialogue(item_id, str(_focus.get_meta("label")), _current_expression(item_id),
			_is_woman(item_id))
		_request("talk", "/action", {"kind": "talk", "target": item_id, "via": "interact"})
	else:
		_request("spot", "/action", {"kind": _focus.get_meta("action"), "via": "interact"})


func ask_hint() -> void:
	_request("hint", "/hint", {})


func _on_dialogue_said(text: String) -> void:
	_request("say", "/talk", {"character_id": hud.dialogue_person, "text": text})


func _on_dialogue_showed(item_id: String) -> void:
	_request("show", "/show", {"character_id": hud.dialogue_person, "item_id": item_id})


# Requests and replies.

func _request(kind: String, path: String, body: Dictionary, is_get: bool = false, extra: Dictionary = {}) -> bool:
	if client.busy:
		return false
	var sent := client.get_json(path) if is_get else client.post_json(path, body)
	if sent:
		if kind in ["talk", "say", "show"] and hud.dialogue_open:
			hud.set_thinking(true)
		_pending = extra.duplicate()
		_pending["kind"] = kind
		hud.set_busy(true)
		title.set_busy(true)
		ending.set_busy(true)
	return sent


func _on_replied(_path: String, ok: bool, _status: int, data: Dictionary) -> void:
	var pending := _pending
	_pending = {}
	hud.set_busy(false)
	hud.set_thinking(false)
	title.set_busy(false)
	ending.set_busy(false)
	var kind: String = pending.get("kind", "")
	if not ok:
		hud.show_message(str(data.get("error", "The game refused that request.")), ERROR_COLOR)
		if kind == "move":
			_refuse_move(pending["target"])
		_show_status()
		return

	var text: String = str(data.get("text", ""))
	if data.get("new_game", false):
		notebook.forget_seen()
		ending.hide_ending()
		hud.set_paused(false)
		hud.close_dialogue()
		_apply_state(data["state"], true)
		_show_opening(data)
		_describe_place()
		return

	var was_solved: bool = state.get("case_solved", false)
	match kind:
		"language":
			# The same game in the other language: nothing moved or happened.
			_story = str(data.get("story", _story))
			_apply_state(data["state"], false)
			return
		"title":
			_hide_loading()
			_apply_state(data["state"], true)
			_enter_title(data)
			return
		"intro", "continue":
			_hide_loading()
			_apply_state(data["state"], true)
			_show_opening(data)
			_describe_place()
			if state.has("ending"):
				# A solved game opens on its ending screen.
				_show_ending()
			return
		"play_again":
			# Play again is the answer: start over (the old save is kept as a backup).
			_apply_state(data["state"], false)
			if state.get("awaiting", null) == "new_game":
				_request("new_game_answer", "/new-game/answer", {"answer": "yes"})
			return
		"title_new_game":
			_apply_state(data["state"], false)
			if state.get("awaiting", null) == "new_game":
				title.ask_new_game(text)
			return
		"move":
			_apply_state(data["state"], false)
			hud.show_message(text)
			if state["location"]["id"] == pending["target"]:
				_refused_target = ""
				_describe_place()
				hud.banner(str(state["location"]["name"]))
			else:
				_refuse_move(pending["target"])
		"talk", "say", "show":
			_apply_state(data["state"], false)
			_show_expression(data.get("expression", null))
			if hud.dialogue_open:
				hud.dialogue_line(text)
			else:
				hud.show_message(text)
		"hint":
			_apply_state(data["state"], false)
			hud.show_message(text, HINT_COLOR)
		"new_game_ask", "new_game_answer":
			_apply_state(data["state"], false)
			hud.set_confirming_new_game(state.get("awaiting", null) == "new_game")
			if kind == "new_game_answer":
				if title.is_showing():
					title.close_confirm()
				hud.show_message(text)
		_:
			_apply_state(data["state"], false)
			hud.show_message(text)
	if state.get("case_solved", false) and not was_solved and state.has("ending"):
		_show_ending()


## How the server says someone looks right now, before anything is said.
func _current_expression(person_id: String) -> String:
	for person in state.get("characters", []):
		if person.get("id", "") == person_id:
			return str(person.get("expression", "neutral"))
	return "neutral"


func _is_woman(person_id: String) -> bool:
	return state.get("characters", []).any(func(person: Dictionary) -> bool:
		return person.get("id", "") == person_id and person.get("gender", "") == "female")


## The face the server says the character in the dialogue now shows.
func _show_expression(expression) -> void:
	if typeof(expression) != TYPE_DICTIONARY or not hud.dialogue_open:
		return
	var person := str(expression.get("character_id", ""))
	if person == hud.dialogue_person:
		hud.set_portrait(person, str(expression.get("expression", "neutral")))


func _show_ending() -> void:
	hud.close_dialogue()
	hud.close_story()
	hud.visible = false
	labels.visible = false
	ending.show_ending(state["ending"])


## The opening (or where a saved game resumes), from the server, in the centred panel.
func _show_opening(data: Dictionary) -> void:
	_leave_title()
	_story = str(data.get("story", ""))
	var resumed: bool = data.get("resumed", false)
	hud.show_story(str(data.get("opening", data.get("text", ""))), "Close" if resumed else "Begin")


func _process(delta: float) -> void:
	if _language_stale and not client.busy and not loading.is_showing():
		_language_stale = not _request("language", "/state", {}, true)
	if title.is_showing():
		# A slow drift over the town, behind the title.
		_title_time += delta
		var here := world.spawn_point(str(state.get("location", {}).get("id", "")))
		_title_camera.global_position = here + Vector2(sin(_title_time * 0.06) * 140.0, -20.0 + cos(_title_time * 0.045) * 36.0)
	elif not state.is_empty():
		labels.update_labels(world, player.feet(), _focus, delta)


## Keep the AI status readable for a moment, then show the game.
func _hide_loading() -> void:
	if not loading.is_showing():
		return
	await get_tree().create_timer(0.8).timeout
	loading.hide_screen()


func _on_unreachable(message: String) -> void:
	_pending = {}
	hud.set_busy(false)
	hud.set_thinking(false)
	hud.close_dialogue()
	loading.hide_screen()
	_leave_title()
	hud.visible = true
	if launcher.launching_allowed:
		# Retry starts the server again; its last lines say why it stopped.
		var tail := "\n".join(launcher.lines.slice(-6))
		hud.show_offline("The NEBULA server stopped answering.", false, tail)
	else:
		hud.show_offline(message)
	hud.set_status("Not connected")


func _apply_state(new_state: Dictionary, respawn: bool) -> void:
	state = new_state
	var open_ids: Array = []
	for place in state.get("locations", []):
		open_ids.append(place.get("id", ""))
	if open_ids != world.open_areas:
		world.rebuild(open_ids)
	world.set_people(state.get("characters", []), state.get("missing_person", null))
	world.set_spots(state.get("locations", []))
	world.set_signs(state.get("locations", []))
	notebook.set_entries(str(state.get("objective", "")), state.get("notebook", []))
	hud.set_show_items(state.get("notebook", []))
	hud.set_area(str(state["location"]["name"]))
	var here: String = state["location"]["id"]
	if respawn or world.area_at(player.feet()) != here:
		# Python says where the player is; the exact spot in it is only drawn.
		player.place_at(world.spawn_point(here))
		_last_safe = player.global_position
	_show_status()


func _describe_place() -> void:
	for place in state.get("locations", []):
		if place.get("current", false):
			hud.show_message(str(place.get("description", "")), NOTE_COLOR)


func _show_status() -> void:
	if state.is_empty():
		return
	var status := tr("Case solved") if state.get("case_solved", false) else ""
	if not state.get("ai_available", false):
		status += (" · " if status != "" else "") + tr("local AI off")
	hud.set_status(status)


# Keys, settings.

func _unhandled_input(event: InputEvent) -> void:
	if loading.is_showing() or title.is_showing() or ending.is_showing():
		return
	if hud.story_open():
		if (event.is_action_pressed("ui_accept") or event.is_action_pressed("interact")
				or event.is_action_pressed("pause")):
			hud.close_story()
			get_viewport().set_input_as_handled()
		return
	if event.is_action_pressed("pause"):
		if hud.dialogue_open:
			hud.close_dialogue()
		else:
			hud.set_paused(not hud.is_paused())
		get_viewport().set_input_as_handled()
		return
	if hud.dialogue_open or hud.is_paused() or hud.offline_visible():
		return
	if event.is_action_pressed("interact"):
		interact()
		get_viewport().set_input_as_handled()
	elif event.is_action_pressed("notebook"):
		notebook.open()
		get_viewport().set_input_as_handled()
	elif event.is_action_pressed("hint"):
		ask_hint()
		get_viewport().set_input_as_handled()


func _register_inputs() -> void:
	_add_action("move_left", [KEY_A, KEY_LEFT])
	_add_action("move_right", [KEY_D, KEY_RIGHT])
	_add_action("move_up", [KEY_W, KEY_UP])
	_add_action("move_down", [KEY_S, KEY_DOWN])
	_add_action("interact", [KEY_E, KEY_SPACE])
	_add_action("pause", [KEY_ESCAPE])
	_add_action("notebook", [KEY_N])
	_add_action("hint", [KEY_H])


func _add_action(action: String, keys: Array) -> void:
	if InputMap.has_action(action):
		return
	InputMap.add_action(action)
	for key in keys:
		var event := InputEventKey.new()
		event.physical_keycode = key
		InputMap.action_add_event(action, event)


func _load_settings() -> void:
	var config := ConfigFile.new()
	var found := config.load(settings_path) == OK
	var touch: bool = config.get_value("controls", "touch", false) if found else DisplayServer.is_touchscreen_available()
	var brightness := float(config.get_value("display", "brightness", DEFAULT_BRIGHTNESS))
	var volume := float(config.get_value("audio", "volume", DEFAULT_VOLUME))
	var reduce_flashing := bool(config.get_value("display", "reduce_flashing", false))
	_check_updates = bool(config.get_value("updates", "check", true))
	var language := str(config.get_value("interface", "language", "en"))
	_use_language(language if language == "hi" else "en")
	hud.set_touch_controls(touch)
	hud.set_settings(brightness, volume, reduce_flashing)
	atmosphere.set_brightness(brightness)
	atmosphere.reduce_flashing = reduce_flashing
	Atmosphere.set_volume(volume)


# The update notice. Python checks GitHub; the screen only shows what it found.

func _ask_updates() -> void:
	if not _check_updates or _update_asked:
		return
	_update_asked = true
	_update_polls = 0
	update_client.post_json("/updates", {"check": true})


func _on_update_reply(_path: String, ok: bool, _status: int, data: Dictionary) -> void:
	if not ok or not _check_updates:
		return
	match str(data.get("state", "")):
		"checking":
			_update_polls += 1
			if _update_polls < UPDATE_POLLS:
				get_tree().create_timer(1.0).timeout.connect(func() -> void:
					if _check_updates:
						update_client.post_json("/updates", {"check": true}))
		"done":
			var url := str(data.get("url", ""))
			if data.get("available", false) and is_releases_page(url):
				title.show_update(str(data.get("version", "")), url)


func _set_update_check(on: bool) -> void:
	_check_updates = on
	_save_setting("updates", "check", on)
	if on:
		_ask_updates()
	else:
		title.hide_update()


## Open a newer release's page in the browser: only ever a GitHub releases page.
func open_download(url: String) -> void:
	if not is_releases_page(url):
		return
	opened_links.append(url)
	if DisplayServer.get_name() != "headless":
		OS.shell_open(url)


static func is_releases_page(url: String) -> bool:
	for bad in ["..", "%", "\\", "?", "#", "@", " "]:
		if bad in url:
			return false
	return url == RELEASES_PAGE or url.begins_with(RELEASES_PAGE + "/")


## Switch language at any time. Python sends the same state again in that language;
## lines already said stay as they were said.
func _set_language(code: String) -> void:
	_use_language(code)
	_save_setting("interface", "language", code)
	_language_stale = not state.is_empty()


func _use_language(code: String) -> void:
	_language = code
	Ui.use_language(code)
	if client != null:
		client.language = code
	title.set_language(code)
	hud.set_language(code)


func _set_brightness(value: float) -> void:
	atmosphere.set_brightness(value)
	hud.set_settings(value, hud.settings()["volume"], hud.settings()["reduce_flashing"])
	_save_setting("display", "brightness", value)


func _set_volume(value: float) -> void:
	Atmosphere.set_volume(value)
	hud.set_settings(hud.settings()["brightness"], value, hud.settings()["reduce_flashing"])
	_save_setting("audio", "volume", value)


func _set_reduce_flashing(on: bool) -> void:
	atmosphere.reduce_flashing = on
	hud.set_settings(hud.settings()["brightness"], hud.settings()["volume"], on)
	_save_setting("display", "reduce_flashing", on)


func _save_touch_setting(enabled: bool) -> void:
	hud.set_touch_controls(enabled)
	_save_setting("controls", "touch", enabled)


func _save_setting(section: String, key: String, value: Variant) -> void:
	var config := ConfigFile.new()
	config.load(settings_path)
	config.set_value(section, key, value)
	config.save(settings_path)
