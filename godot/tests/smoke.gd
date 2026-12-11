extends SceneTree
## Headless scenarios for the walkable screen, run by tests/test_godot_smoke.py:
##
##   godot --headless --path godot --script res://tests/smoke.gd -- --port=NNNN --scenario=NAME [...]
##
## Each scenario drives the real main scene against a real test server and
## prints SMOKE OK, or SMOKE FAIL with a reason. Story words the checks need
## (a hidden place, an item to show) are passed in by the Python test.
##
## Scenarios: load, walk, refused, ridge, unlock, dialogue, newgame, offline.

const TIMEOUT_SECONDS := 40.0

var _main: Node
var _args := {}
var _elapsed := 0.0
var _step := 0
var _step_time := 0.0
var _mark := 0
var _text_mark := 0


func _initialize() -> void:
	for arg in OS.get_cmdline_user_args():
		var parts: PackedStringArray = arg.trim_prefix("--").split("=", true, 1)
		_args[parts[0]] = parts[1] if parts.size() > 1 else "true"
	_main = load("res://scenes/main.tscn").instantiate()
	root.add_child(_main)


func _physics_process(delta: float) -> bool:
	_elapsed += delta
	_step_time += delta
	if _elapsed > TIMEOUT_SECONDS:
		_fail("timed out in step %d" % _step)
		return true
	if _main.client.busy:
		return false
	var scenario: String = _args.get("scenario", "load")
	if scenario == "offline":
		if _main.hud.offline_visible():
			if "python server.py" in _main.hud.offline_text():
				_pass()
			else:
				_fail("the offline message lacks the start command")
		return false
	if _main.hud.offline_visible():
		_fail("server unreachable: " + _main.hud.offline_text())
		return true
	if _main.state.is_empty():
		return false
	call("_" + scenario)
	return false


func _next() -> void:
	_step += 1
	_step_time = 0.0


func _here() -> String:
	return _main.state["location"]["id"]


func _player_area() -> String:
	return _main.world.area_at(_main.player.feet())


func _go(direction: Vector2) -> void:
	_main.player.scripted_direction = direction


func _place(tile: Vector2i) -> void:
	_main.player.place_at(LumenLevel.to_world(tile))


func _tile_arg(name: String) -> Vector2i:
	var parts: PackedStringArray = str(_args[name]).split(",")
	return Vector2i(int(parts[0]), int(parts[1]))


func _max_map_z() -> int:
	var highest := -1000
	for child in _main.world.get_children():
		if child is TileMapLayer:
			highest = maxi(highest, child.z_index)
	return highest


# Scenarios.

func _load() -> void:
	if _main.player.z_index <= _max_map_z():
		_fail("the player would be drawn under the map")
	elif _player_area() != _here():
		_fail("player spawned in '%s', server says '%s'" % [_player_area(), _here()])
	elif not _main.world.has_area(_here()):
		_fail("the current place is not drawn")
	else:
		_pass()


func _walk_scenario_start() -> void:
	_place(_tile_arg("from"))
	_mark = _main.moves_sent
	_go(Vector2.RIGHT if _args.get("direction", "right") == "right" else Vector2.DOWN)
	_next()


func _walk() -> void:
	match _step:
		0:
			_walk_scenario_start()
		1:
			if _here() == _args["to"]:
				_go(Vector2.ZERO)
				_next()
			elif _step_time > 12.0:
				_fail("never reached " + _args["to"])
		2:
			if _step_time < 0.3:
				return
			if _player_area() != _args["to"]:
				_fail("player is in '%s' after the move" % _player_area())
			elif _main.moves_sent - _mark != 1 or _main.refusals != 0:
				_fail("expected one accepted move, sent %d, refused %d" % [_main.moves_sent - _mark, _main.refusals])
			elif not _args["to_name"] in _main.hud.message_text():
				_fail("the message area lacks the travel reply")
			else:
				_pass()


func _refused() -> void:
	match _step:
		0:
			_place(_tile_arg("from"))
			_go(Vector2.DOWN)
			_next()
		1:
			if _main.refusals > 0:
				_next()
			elif _step_time > 12.0:
				_fail("no move was refused")
		2:
			# Keep pushing: the player must stay put and not resend the move.
			if _step_time < 1.5:
				return
			_go(Vector2.ZERO)
			if _main.moves_sent != 1:
				_fail("the refused move was sent %d times" % _main.moves_sent)
			elif _player_area() != _here():
				_fail("player left '%s' for '%s'" % [_here(), _player_area()])
			elif not _args["reply"] in _main.hud.message_text():
				_fail("the refusal was not shown")
			else:
				_pass()


func _ridge() -> void:
	match _step:
		0:
			if not _main.world.debris_present():
				_fail("no debris before the unlock")
				return
			_place(_tile_arg("from"))
			_go(Vector2.UP)
			_next()
		1:
			if _step_time < 3.0:
				return
			_go(Vector2.ZERO)
			if _main.moves_sent != 0:
				_fail("a move was sent through the debris")
			elif _player_area() != _here():
				_fail("player got past the debris into '%s'" % _player_area())
			elif _main.player.feet().y < _tile_arg("blocked_at").y * LumenLevel.TILE:
				# The first tile past the debris edge starts here; the feet must not cross it.
				_fail("player walked through the debris")
			else:
				_pass()


func _open_dialogue_with(person_id: String) -> bool:
	var person: Node2D = _main.world.person_node(person_id)
	if person == null:
		_fail("no one with ID " + person_id)
		return false
	_main.player.place_at(person.position + Vector2(-14, 4))
	return true


func _visible_texts() -> String:
	var texts: Array = [_main.hud.message_text(), _main.hud.dialogue_text()]
	_collect_texts(root, texts)
	return "\n".join(texts)


func _collect_texts(node: Node, texts: Array) -> void:
	if node is Label or node is Button:
		texts.append(node.text)
	for key in ["label"]:
		if node.has_meta(key):
			texts.append(str(node.get_meta(key)))
	for child in node.get_children():
		_collect_texts(child, texts)


func _unlock() -> void:
	match _step:
		0:
			if not _main.world.debris_present():
				_fail("no debris before the unlock")
			elif _main.world.has_area(_args["hidden_id"]):
				_fail("the hidden place is drawn before the unlock")
			elif _args["hidden_name"] in _visible_texts():
				_fail("the hidden place is named before the unlock")
			elif _open_dialogue_with(_args["person"]):
				_next()
		1:
			if _step_time < 0.3:
				return
			_main.interact()
			_next()
		2:
			if not _main.hud.dialogue_open:
				_fail("the dialogue did not open")
				return
			var item := ""
			for entry in _main.state["notebook"]:
				if entry["name"] == _args["show"]:
					item = entry["id"]
			if item == "":
				_fail("nothing called '%s' in the notebook" % _args["show"])
				return
			_main.hud.show_in_dialogue(item)
			_next()
		3:
			if _main.world.debris_present():
				_fail("the debris is still there after the unlock")
			elif not _main.world.has_area(_args["hidden_id"]):
				_fail("the opened place is not drawn")
			elif not _args["hidden_name"] in _visible_texts():
				_fail("the opened place is not named anywhere")
			else:
				_pass()


func _dialogue() -> void:
	match _step:
		0:
			if _open_dialogue_with(_args["person"]):
				_next()
		1:
			if _step_time < 0.3:
				return
			if _main.hud.dialogue_open:
				_fail("dialogue open before interacting")
				return
			_main.interact()
			_next()
		2:
			if not _main.hud.dialogue_open:
				_fail("interacting did not open the dialogue")
			elif _main.hud.dialogue_text().strip_edges() == "":
				_fail("the dialogue shows no reply")
			else:
				_text_mark = _main.hud.dialogue_text().length()
				_main.hud.say_in_dialogue("Have you seen Dr. Voss?")
				_next()
		3:
			var text: String = _main.hud.dialogue_text()
			if not "You: Have you seen Dr. Voss?" in text:
				_fail("the typed line is not shown")
			elif text.length() <= _text_mark + len("You: Have you seen Dr. Voss?") + 2:
				_fail("no reply to the typed line")
			else:
				_pass()


func _newgame() -> void:
	match _step:
		0:
			_main.hud.new_game_pressed.emit()
			_next()
		1:
			if not _main.hud.is_paused() or _main.state.get("awaiting", null) != "new_game":
				_fail("the new game question did not appear")
				return
			_main.hud.new_game_answered.emit("yes")
			_next()
		2:
			if _here() != _args["start"]:
				_fail("the new game starts in '%s'" % _here())
			elif _player_area() != _args["start"]:
				_fail("the player was not moved to the start")
			elif _main.hud.is_paused():
				_fail("the menu is still open")
			elif not "kept as" in _main.hud.message_text():
				_fail("the backup is not mentioned")
			else:
				_pass()


func _pass() -> void:
	print("SMOKE OK")
	quit(0)


func _fail(message: String) -> void:
	printerr("SMOKE FAIL: " + message)
	quit(1)
