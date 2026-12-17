extends SceneTree
## Headless scenarios for the walkable screen, run by tests/test_godot_smoke.py:
##
##   godot --headless --path godot --script res://tests/smoke.gd -- --port=NNNN --scenario=NAME [...]
##
## Each scenario drives the real main scene against a real test server and
## prints SMOKE OK, or SMOKE FAIL with a reason. Story words the checks need
## (a hidden place, an item to show) are passed in by the Python test.
##
## Scenarios: load, walk, refused, ridge, unlock, dialogue, newgame, offline,
## atmosphere, portraits, glance, labels, story, launcher, reuse, launchfail,
## title, ending, notebook, expressions, opening, buildpaths, aiwait, showinput,
## hudbuttons, updates, language.

const TIMEOUT_SECONDS := 40.0

var _main: Node
var _args := {}
var _elapsed := 0.0
var _step := 0
var _step_time := 0.0
var _mark := 0
var _text_mark := 0
var _mark_position := Vector2.ZERO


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
	if scenario == "launchfail":
		_launchfail()
		return false
	if scenario == "aiwait":
		_aiwait()
		return false
	if scenario == "buildpaths":
		_buildpaths()
		return true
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
	if _main.state.is_empty() or _main.loading.is_showing():
		_step_time = 0.0
		return false
	if scenario == "title":
		_title()
		return false
	if scenario == "language" and _step < 2:
		_language()
		return false
	if scenario == "updates":
		_updates()
		return false
	if _main.title.is_showing():
		# Every other scenario starts past the title: Continue if there is a save.
		_step_time = 0.0
		_main.title.press("Continue" if _main.title.continue_shown() else "New Game")
		return false
	if scenario != "ending" and _main.ending.is_showing():
		# A solved game opens on its ending screen; other scenarios look past it.
		_main.ending.hide_ending()
	if scenario != "story" and not (scenario == "hudbuttons" and _step >= 1) \
			and not (scenario == "ending" and _step >= 3) and _main.hud.story_open():
		# Every other scenario starts once the opening panel is read.
		_main.hud.close_story()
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
	for layer in _main.get_tree().get_nodes_in_group("map_layer"):
		highest = maxi(highest, layer.z_index)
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
	if node is Label or node is Button or node is WorldLabel:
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
			elif _main.labels.label("sign:" + _args["hidden_id"]) == null:
				# Labels are made on the next frame.
				if _step_time > 1.0:
					_fail("the opened place has no sign")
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


# Real input: clicks and taps sent through the viewport, as a player makes them.

## Press a control with the mouse (via=click, the default) or a finger (via=tap).
func _press(control: Control) -> void:
	if control == null:
		_fail("nothing to press")
		return
	_press_at(control.get_global_rect().get_center())


## Pick an entry of an open popup menu by its text, on its row.
func _press_menu_entry(popup: PopupMenu, text: String) -> void:
	for index in popup.item_count:
		if popup.get_item_text(index) == text:
			var row := popup.size.y / float(popup.item_count)
			_press_at(Vector2(popup.position) + Vector2(popup.size.x * 0.5, row * (index + 0.5)))
			return
	_fail("the menu has no '%s'" % text)


func _press_at(at: Vector2) -> void:
	if str(_args.get("via", "click")) == "tap":
		for pressed in [true, false]:
			var touch := InputEventScreenTouch.new()
			touch.position = at
			touch.pressed = pressed
			root.push_input(touch, true)
	else:
		var motion := InputEventMouseMotion.new()
		motion.position = at
		motion.global_position = at
		root.push_input(motion, true)
		for pressed in [true, false]:
			var click := InputEventMouseButton.new()
			click.button_index = MOUSE_BUTTON_LEFT
			click.position = at
			click.global_position = at
			click.pressed = pressed
			root.push_input(click, true)


## Opens a conversation with E, then shows an item through the Show menu.
## Args: person, item_name (as the notebook names it), via=click|tap.
func _showinput() -> void:
	var hud = _main.hud
	match _step:
		0:
			if _open_dialogue_with(_args["person"]):
				_next()
		1:
			if _step_time < 0.3:
				return
			_key(KEY_E)
			_next()
		2:
			if not hud.dialogue_open:
				if _step_time > 3.0:
					_fail("E did not open the dialogue")
				return
			if hud.show_button().disabled:
				_fail("Show is disabled although the notebook has: %s" % [_main.state.get("notebook", [])])
				return
			if not str(_args["item_name"]) in hud.show_item_names():
				_fail("Show does not offer '%s': %s" % [_args["item_name"], hud.show_item_names()])
				return
			_press(hud.show_button())
			_next()
		3:
			if not hud.show_button().get_popup().visible:
				_fail("pressing Show did not open its menu")
				return
			_text_mark = hud.dialogue_text().length()
			_press_menu_entry(hud.show_button().get_popup(), str(_args["item_name"]))
			_next()
		4:
			if _step_time < 0.2:
				return
			var text: String = hud.dialogue_text()
			if not ("[You show: %s]" % _args["item_name"]) in text:
				_fail("picking the item did nothing: " + text)
			elif hud.show_button().get_popup().visible:
				_fail("the Show menu stayed open")
			elif text.length() <= _text_mark + len("[You show: %s]" % _args["item_name"]) + 4:
				_fail("no reply to showing it")
			else:
				print("SHOWN REPLY=" + text.substr(_text_mark).replace("\n", " | "))
				_pass()


## Every other HUD button, pressed by click or tap: Story (and Begin), Notebook,
## Hint, Menu (and Resume), and Say in a conversation. Args: person, via.
func _hudbuttons() -> void:
	var hud = _main.hud
	if _step_time < 0.25 and _step > 0:
		return
	match _step:
		0:
			if _step_time < 0.5:
				return
			_press(hud.find_button("Story"))
			_next()
		1:
			if not hud.story_open():
				_fail("Story did not open the story panel")
				return
			_press(hud.find_button(hud.story_button_text()))
			_next()
		2:
			if hud.story_open():
				_fail("the story panel's button did not close it")
				return
			_press(hud.find_button("Notebook (N)"))
			_next()
		3:
			if not _main.notebook.is_open():
				_fail("Notebook did not open the notebook")
				return
			_main.notebook.close()
			_mark = hud.message_text().length()
			_press(hud.find_button("Hint (H)"))
			_next()
		4:
			if hud.message_text().length() <= _mark:
				_fail("Hint showed nothing")
				return
			_press(hud.find_button("Menu (Esc)"))
			_next()
		5:
			if not hud.is_paused():
				_fail("Menu did not open the pause menu")
				return
			_press(hud.find_button("Resume"))
			_next()
		6:
			if hud.is_paused():
				_fail("Resume did not close the pause menu")
				return
			if _open_dialogue_with(_args["person"]):
				_next()
		7:
			_key(KEY_E)
			_next()
		8:
			if not hud.dialogue_open:
				if _step_time > 3.0:
					_fail("E did not open the dialogue")
				return
			_text_mark = hud.dialogue_text().length()
			hud._dialogue_input.text = "Have you seen Dr. Voss?"
			_press(hud.find_button("Say"))
			_next()
		9:
			var text: String = hud.dialogue_text()
			if not "You: Have you seen Dr. Voss?" in text:
				_fail("Say did not send the line: " + text)
			elif text.length() <= _text_mark + len("You: Have you seen Dr. Voss?") + 4:
				_fail("no reply to Say")
			else:
				_press(hud.find_button("Close (Esc)"))
				_next()
		10:
			if hud.dialogue_open:
				_fail("Close did not close the dialogue")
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
			elif not "kept as" in _main.hud.story_text():
				_fail("the backup is not mentioned")
			else:
				_pass()


func _atmosphere() -> void:
	match _step:
		0:
			var storm: Atmosphere = _main.atmosphere
			if _main.get_tree().get_nodes_in_group("map_layer").is_empty():
				_fail("no map layers")
			elif storm.darkness == null or storm.darkness.color.get_luminance() > 0.6:
				_fail("the world is not dark")
			elif _main.world.light_count() < 10:
				_fail("only %d lights in the world" % _main.world.light_count())
			elif _main.player.lantern == null or not _main.player.lantern.shadow_enabled:
				_fail("the player has no lantern casting shadows")
			elif not storm.rain.emitting or not storm.splashes.emitting:
				_fail("no rain")
			elif storm.fog == null or not storm.fog.is_inside_tree():
				_fail("no fog")
			elif not storm.sounds_ready():
				_fail("the storm sounds are not loaded")
			elif _main.world.person_node(_args["person"]).get_node_or_null("Figure") == null:
				_fail("people are not drawn as figures")
			else:
				_next()
		1:
			var storm: Atmosphere = _main.atmosphere
			storm.set_brightness(0.0)
			var darkest: float = storm.darkness.color.get_luminance()
			storm.set_brightness(1.0)
			if storm.darkness.color.get_luminance() <= darkest:
				_fail("brightness does not change the darkness")
				return
			storm.reduce_flashing = false
			storm.strike()
			var sharp := [storm.last_flash_peak, storm.last_pulse_count]
			storm.reduce_flashing = true
			storm.strike()
			if storm.last_flash_peak >= sharp[0] or storm.last_pulse_count != 1 or sharp[1] < 2:
				_fail("reduce flashing does not soften lightning: %s then %s" % [sharp, [storm.last_flash_peak, storm.last_pulse_count]])
			else:
				_next()
		2:
			# Let the rain, fog, lights and animations run for a moment.
			if _step_time > 1.0:
				_pass()


func _portraits() -> void:
	match _step:
		0:
			var hud: Hud = _main.hud
			var person: String = _args["person"]
			var cases := [
				[person, "nervous", person + "_nervous.png"],
				[person, "relieved", person + "_neutral.png"],
				[_args["without"], "neutral", ""],
			]
			for case in cases:
				var found: String = hud.portrait_for(case[0], case[1])
				if (case[2] == "" and found != "") or (case[2] != "" and not found.ends_with("/" + case[2])):
					_fail("portrait for %s %s is '%s'" % [case[0], case[1], found])
					return
			if _open_dialogue_with(person):
				_next()
		1:
			if _step_time < 0.3:
				return
			_main.interact()
			_next()
		2:
			if not _main.hud.dialogue_open:
				_fail("the dialogue did not open")
			elif not _main.hud.portrait_shown().ends_with("/%s_neutral.png" % _args["person"]):
				_fail("the dialogue shows portrait '%s'" % _main.hud.portrait_shown())
			else:
				_pass()


## The dialogue opens with the face the state gives, before any reply.
## Args: person, opening (the portrait file expected at once).
func _opening() -> void:
	match _step:
		0:
			if _open_dialogue_with(_args["person"]):
				_next()
		1:
			if _step_time < 0.3:
				return
			_main.interact()
			if not _main.hud.dialogue_open:
				_fail("the dialogue did not open")
			elif not _main.hud.portrait_shown().ends_with("/" + str(_args["opening"])):
				_fail("the dialogue opened with '%s'" % _main.hud.portrait_shown())
			else:
				_next()
		2:
			# The reply agrees with the opening face.
			if not _main.hud.portrait_shown().ends_with("/" + str(_args["opening"])):
				_fail("after the reply the portrait is '%s'" % _main.hud.portrait_shown())
			else:
				_pass()


## The portrait follows the expression in each reply, with the neutral
## fallback; "thinking…" shows while a reply is awaited. Args: person, show
## (a notebook entry to show them), first (the portrait file after talking),
## after (the file after showing the entry).
func _expressions() -> void:
	var hud: Hud = _main.hud
	match _step:
		0:
			if _open_dialogue_with(_args["person"]):
				_next()
		1:
			if _step_time < 0.3:
				return
			_main.interact()
			if not hud.thinking_shown():
				_fail("no thinking indicator while waiting for the first reply")
				return
			_next()
		2:
			if hud.thinking_shown():
				_fail("the thinking indicator stayed after the reply")
			elif not hud.portrait_shown().ends_with("/" + str(_args["first"])):
				_fail("after talking the portrait is '%s'" % hud.portrait_shown())
			else:
				var item := ""
				for entry in _main.state["notebook"]:
					if entry["name"] == _args["show"]:
						item = entry["id"]
				if item == "":
					_fail("nothing called '%s' in the notebook" % _args["show"])
					return
				hud.show_in_dialogue(item)
				if not hud.thinking_shown():
					_fail("no thinking indicator while showing")
					return
				_next()
		3:
			if hud.thinking_shown():
				_fail("the thinking indicator stayed after showing")
			elif not hud.portrait_shown().ends_with("/" + str(_args["after"])):
				_fail("after showing the portrait is '%s'" % hud.portrait_shown())
			else:
				_pass()


func _glance() -> void:
	# A fidgeting person keeps glancing toward their place's glance point.
	var person: Node2D = _main.world.person_node(_args["person"])
	if person == null:
		_fail("no one with ID " + _args["person"])
		return
	var figure: Figure = person.get_node("Figure")
	if figure.glancing():
		var toward: Vector2 = figure.glance_target - person.position
		if figure.facing.dot(toward) > 0.0:
			_pass()
		else:
			_fail("glanced %s, away from %s" % [figure.facing, toward])
	elif _step_time > 12.0:
		_fail("never glanced")


func _labels() -> void:
	var key: String = "spot:" + _args["spot"]
	match _step:
		0:
			# Before the unlock: nothing for the locked place, a sign for each open one.
			# (Labels are made on the first drawn frame after the state arrives.)
			if _main.labels.entries().is_empty():
				return
			for entry in _main.labels.entries():
				if entry["place"] == _args["hidden_id"] or entry["text"] == _args["hidden_name"]:
					_fail("a label for the locked place: %s" % entry)
					return
			var signs: Array = _main.labels.entries().filter(func(e): return e["kind"] == "sign")
			if signs.size() != _main.state["locations"].size():
				_fail("%d signs for %d open places" % [signs.size(), _main.state["locations"].size()])
			elif _main.labels.label(key) == null:
				_fail("no label for " + key)
			elif _main.labels.label("person:" + _args["person"]) == null:
				_fail("no label for " + _args["person"])
			else:
				_place(LumenLevel.SPOTS[_args["spot"]]["tile"] + Vector2i(6, 6))
				_next()
		1:
			if _step_time < 1.0:
				return
			var tag: WorldLabel = _main.labels.label(key)
			if tag.alpha > 0.01 or tag.visible:
				_fail("the label shows while far away (%.2f)" % tag.alpha)
				return
			var spot: Node2D = null
			for node in _main.world.label_targets():
				if node.get_meta("id", "") == _args["spot"]:
					spot = node
			_main.player.place_at(spot.position + Vector2(0, 12))
			_next()
		2:
			if _step_time < 1.0:
				return
			var tag: WorldLabel = _main.labels.label(key)
			if tag.alpha < 0.99 or not tag.visible:
				_fail("the label is not shown up close (%.2f)" % tag.alpha)
			elif not tag.highlight:
				_fail("the label in reach is not highlighted")
			elif tag.done or tag.text != _args["spot_name"]:
				_fail("the label is '%s', done %s" % [tag.text, tag.done])
			else:
				_main.interact()
				_next()
		3:
			if _step_time < 0.5:
				return
			var tag: WorldLabel = _main.labels.label(key)
			if not tag.done:
				_fail("the used spot is not shown as done")
			else:
				_place(LumenLevel.SPOTS[_args["spot"]]["tile"] + Vector2i(6, 6))
				_next()
		4:
			if _step_time < 1.0:
				return
			var tag: WorldLabel = _main.labels.label(key)
			if tag.alpha > 0.01:
				_fail("the label stays after walking away (%.2f)" % tag.alpha)
			else:
				_pass()


func _story() -> void:
	var hud: Hud = _main.hud
	match _step:
		0:
			if not hud.story_open():
				_fail("no story panel at the start")
			elif not _args["expect"] in hud.story_text():
				_fail("the panel says '%s'" % hud.story_text())
			elif hud.story_button_text() != _args["button"]:
				_fail("the button says '%s'" % hud.story_button_text())
			else:
				_mark_position = _main.player.global_position
				_go(Vector2.RIGHT)
				_next()
		1:
			if _step_time < 0.6:
				return
			if _main.player.global_position.distance_to(_mark_position) > 0.5:
				_fail("the player moved while the story was open")
				return
			_go(Vector2.ZERO)
			hud.press_story_button()
			if hud.story_open():
				_fail("the button did not close the story")
				return
			hud.story_pressed.emit()
			_next()
		2:
			if not hud.story_open():
				_fail("the Story button did not reopen it")
			elif not _args["story"] in hud.story_text():
				_fail("the reopened panel says '%s'" % hud.story_text())
			else:
				_key(KEY_E)
				_next()
		3:
			if _step_time < 0.2:
				return
			if hud.story_open():
				_fail("E did not close the story")
				return
			hud.story_pressed.emit()
			_key(KEY_ESCAPE)
			_next()
		4:
			if _step_time < 0.2:
				return
			if hud.story_open():
				_fail("Esc did not close the story")
			elif hud.is_paused():
				_fail("Esc closing the story also opened the menu")
			else:
				_pass()


func _key(code: Key) -> void:
	for pressed in [true, false]:
		var event := InputEventKey.new()
		event.physical_keycode = code
		event.keycode = code
		event.pressed = pressed
		Input.parse_input_event(event)


# The title screen.

## Args: continue=true|false (whether a save exists), choose=Continue|New Game,
## expect (text of the panel that follows), button, question (the server's
## new-game question, when a save exists and New Game is chosen), touch=true
## (choose with a tap instead of Enter).
func _title() -> void:
	var title: TitleScreen = _main.title
	var wants_continue: bool = _args.get("continue", "false") == "true"
	match _step:
		0:
			if not title.is_showing():
				_fail("no title screen after loading")
			elif title.title_text() != str(_args["title"]):
				_fail("the title reads '%s'" % title.title_text())
			elif _args.has("version") and title.version_text() != "v" + str(_args["version"]):
				_fail("the version reads '%s'" % title.version_text())
			elif title.continue_shown() != wants_continue:
				_fail("Continue shown: %s, save exists: %s" % [title.continue_shown(), wants_continue])
			elif _main.player.visible or _main.hud.visible or _main.labels.visible:
				_fail("the player, HUD or labels show behind the title")
			elif _main.hud.story_open():
				_fail("the opening panel opened before a choice")
			elif title.focused_button() != ("Continue" if wants_continue else "New Game"):
				_fail("the first button is not focused: '%s'" % title.focused_button())
			else:
				_mark_position = _main.player.global_position
				_key(KEY_DOWN)
				_next()
		1:
			var expected_after_down := "New Game" if wants_continue else "Settings"
			if title.focused_button() != expected_after_down:
				_fail("Down focused '%s', not %s" % [title.focused_button(), expected_after_down])
				return
			_key(KEY_UP)
			_next()
		2:
			if title.focused_button() != ("Continue" if wants_continue else "New Game"):
				_fail("Up went to '%s'" % title.focused_button())
			elif _main.player.global_position != _mark_position or _main.moves_sent != 0:
				_fail("the arrows moved the player behind the title")
			else:
				# Choose with the keyboard: move to the button, then Enter.
				if _args["choose"] == "New Game" and wants_continue:
					_key(KEY_DOWN)
				_next()
		3:
			if title.focused_button() != _args["choose"]:
				_fail("expected focus on %s, got '%s'" % [_args["choose"], title.focused_button()])
				return
			if _args.get("touch", "") == "true":
				title.tap(_args["choose"])
			else:
				_key(KEY_ENTER)
			_next()
		4:
			if title.confirm_open():
				if not str(_args.get("question", "")) in title.confirm_text() or not _args.has("question"):
					_fail("unexpected question: " + title.confirm_text())
				else:
					title.press("Yes")
					_next()
			elif _main.hud.story_open():
				_next()
			elif _step_time > 5.0:
				_fail("nothing happened after choosing " + _args["choose"])
		5:
			if not _main.hud.story_open():
				if _step_time > 5.0:
					_fail("no opening panel")
				return
			if title.is_showing():
				_fail("the title is still showing")
			elif not str(_args["expect"]) in _main.hud.story_text():
				_fail("the panel says: " + _main.hud.story_text())
			elif _main.hud.story_button_text() != str(_args["button"]):
				_fail("the panel button is " + _main.hud.story_button_text())
			elif not _main.player.visible or not _main.hud.visible:
				_fail("the player or HUD did not come back")
			else:
				_pass()


# The notebook.

func _entry(section: String, entry_name: String) -> Dictionary:
	for row in _main.notebook.sections()[section]:
		if row["name"] == entry_name:
			return row
	return {}


## Args: clue, statement, source (who said it), hidden_name, spot (an id to
## use for a new clue), spot_name (its notebook name), objective.
func _notebook() -> void:
	var book: NotebookScreen = _main.notebook
	match _step:
		0:
			_key(KEY_N)
			_next()
		1:
			if _step_time < 0.1:
				return
			if not book.is_open():
				_fail("N did not open the notebook")
				return
			var clue := _entry("Clues", _args["clue"])
			var said := _entry("Statements", _args["statement"])
			var everything := JSON.stringify(book.sections()) + book.objective_text()
			if clue.is_empty() or said.is_empty():
				_fail("missing an entry: " + JSON.stringify(book.sections()))
			elif not clue["new"] or not said["new"]:
				_fail("first look: entries should be new")
			elif said["source"] != str(_args["source"]):
				_fail("the statement is not credited to " + _args["source"])
			elif not _entry("Clues", _args["statement"]).is_empty() or not _entry("Statements", _args["clue"]).is_empty():
				_fail("an entry is in the wrong section")
			elif str(_args["hidden_name"]) in everything:
				_fail("the notebook mentions a locked place")
			elif book.objective_text() != str(_args["objective"]):
				_fail("the objective reads: " + book.objective_text())
			elif not _main.player.frozen:
				_fail("the player can walk while the notebook is open")
			else:
				_key(KEY_N)
				_next()
		2:
			if book.is_open():
				_fail("N did not close the notebook")
				return
			_key(KEY_N)
			_next()
		3:
			if not book.is_open() or _entry("Clues", _args["clue"]).get("new", true):
				_fail("second look: entries already seen are still new")
				return
			_key(KEY_ESCAPE)
			_next()
		4:
			if book.is_open() or _main.hud.is_paused():
				_fail("Esc should close the notebook and nothing else")
				return
			for node in _main.world.label_targets():
				if str(node.get_meta("id", "")) == _args["spot"]:
					_main.player.place_at(node.position + Vector2(0, 12))
			_next()
		5:
			if _step_time < 0.3:
				return
			_main.interact()
			_next()
		6:
			if _main.client.busy or _step_time < 0.3:
				return
			_main.notebook.open()
			var fresh := _entry("Clues", _args["spot_name"])
			if fresh.is_empty() or not fresh["new"]:
				_fail("the clue just found is not marked new: " + JSON.stringify(book.sections()))
			elif _entry("Clues", _args["clue"]).get("new", true):
				_fail("an old clue is marked new again")
			else:
				_pass()


# The ending screen.

## Walk from tile 'from' up into the last place to win; then check the ending
## screen (args: title, path_line, team, author) and press Play again.
func _ending() -> void:
	var screen: EndingScreen = _main.ending
	match _step:
		0:
			_place(_tile_arg("from"))
			_go(Vector2.UP)
			_next()
		1:
			if screen.is_showing():
				_go(Vector2.ZERO)
				_next()
			elif _step_time > 20.0:
				_fail("never won: in '%s'" % _here())
		2:
			if _step_time < 0.3:
				return
			var summary := screen.summary_text()
			var credits := screen.credits_text()
			if screen.title_text() != str(_args["title"]):
				_fail("the ending title reads '%s'" % screen.title_text())
			elif not str(_args["path_line"]) in summary:
				_fail("the summary lacks the path: " + summary)
			elif not "7" in summary:
				_fail("the summary lacks the evidence count: " + summary)
			elif not str(_args["team"]) in credits or not str(_args["author"]) in credits:
				_fail("the credits lack the team or a sound author: " + credits)
			elif _args.has("built_with") and not str(_args["built_with"]) in credits:
				_fail("the credits lack '%s': %s" % [_args["built_with"], credits])
			elif screen.ending_text().strip_edges() == "":
				_fail("no ending text")
			elif _args.get("voss", "none") == "none" and screen.portrait_shown() != "":
				_fail("a portrait shows without a file: " + screen.portrait_shown())
			elif _args.get("voss", "none") != "none" and not screen.portrait_shown().ends_with("/" + str(_args["voss"])):
				_fail("the ending shows portrait '%s'" % screen.portrait_shown())
			elif _main.player.frozen == false:
				_fail("the player can still walk behind the ending")
			else:
				screen.press("Play again")
				_next()
		3:
			if _main.hud.story_open() and not screen.is_showing():
				if _main.state.get("case_solved", true):
					_fail("Play again did not start a fresh game")
				elif _main.hud.story_button_text() != "Begin":
					_fail("Play again did not lead to the opening panel")
				else:
					_pass()
			elif _step_time > 8.0:
				_fail("Play again did nothing")


# The launcher.

## Started its own server, played against it, then stops only that process.
func _launcher() -> void:
	if _step != 0:
		return
	var launcher: Launcher = _main.launcher
	if not launcher.owns_server():
		_fail("the launcher did not start its own server")
		return
	if _main.client.base_url != launcher.owned_url or launcher.owned_url.ends_with(":%d" % launcher.probe_port):
		_fail("expected a fresh port, got %s" % _main.client.base_url)
		return
	if not str(_args.get("ai_text", "")) in _main.loading.ai_text():
		_fail("the loading screen lacked the AI status: " + _main.loading.ai_text())
		return
	_next()
	_stop_owned_server(launcher.pid)


func _stop_owned_server(pid: int) -> void:
	print("SERVER PID=%d" % pid)
	await _main.launcher.stop()
	if OS.is_process_running(pid):
		_fail("the started server is still running")
	elif _main.launcher.owns_server():
		_fail("the launcher still thinks it owns a server")
	else:
		_pass()


## A server was already running: it is used, and nothing is started.
func _reuse() -> void:
	var launcher: Launcher = _main.launcher
	if launcher.pid != -1 or launcher.owns_server():
		_fail("the launcher started a server although one was running")
	elif not _main.client.base_url.ends_with(":%d" % launcher.probe_port):
		_fail("the game is not using the running server: " + _main.client.base_url)
	else:
		_pass()


## Starting failed: the loading screen explains it in plain words.
func _launchfail() -> void:
	if not _main.loading.error_visible():
		if _main.hud.offline_visible():
			_fail("showed the manual offline panel instead: " + _main.hud.offline_text())
		return
	var text: String = _main.loading.error_text()
	if not str(_args["expect"]) in text:
		_fail("the error lacks '%s': %s" % [_args["expect"], text])
	elif _main.launcher.owns_server():
		_fail("a server is still running after the failure")
	else:
		_pass()


## A build waits for its AI: the download bar follows the server's progress
## lines, then an AI failure blocks the game with its own message.
func _aiwait() -> void:
	var loading: LoadingScreen = _main.loading
	if _step == 0:
		if loading.download_shown():
			var text := loading.download_text()
			if not "Downloading the AI model" in text or not "0.5 GB of 2.0 GB (25%)" in text:
				_fail("the download bar shows: " + text)
			elif absf(loading.download_percent() - 25.0) > 0.01:
				_fail("the bar is at %.1f%%" % loading.download_percent())
			else:
				_next()
		elif loading.error_visible():
			_fail("failed before showing the download: " + loading.error_text())
		return
	if loading.error_visible():
		var text: String = loading.error_text()
		if not str(_args["expect"]) in text:
			_fail("the error lacks '%s': %s" % [_args["expect"], text])
		elif _main.title.is_showing() or not _main.state.is_empty():
			_fail("the game went on without its AI")
		elif _main.launcher.owns_server():
			_fail("the server is still running after the failure")
		else:
			_pass()


## A build folder (--build-dir=): its own Python and app/ come first, and the
## save goes to the per-user folder, never into the build.
func _buildpaths() -> void:
	var launcher: Launcher = _main.launcher
	print("BUILD PYTHON=" + launcher.find_python())
	print("BUILD PROJECT=" + launcher.project_dir())
	print("BUILD SAVE=" + launcher.default_save_path())
	print("USER DIR=" + OS.get_user_data_dir())
	_main.title.show_python_setting(_main.launcher.build_dir == "")
	print("PYTHON SETTING=%s" % _main.title.python_setting_shown())
	_pass()


func _pass() -> void:
	print("SMOKE OK")
	quit(0)


func _fail(message: String) -> void:
	printerr("SMOKE FAIL: " + message)
	quit(1)


## The update notice on the title: shown when the server found a newer release,
## Download opens only that releases page, and the setting turns it off.
func _updates() -> void:
	var title = _main.title
	match _step:
		0:
			if not title.is_showing():
				return
			if _args.has("off"):
				# The setting is off: wait a while and make sure nothing appears.
				if _step_time < 3.0:
					if title.update_text() != "":
						_fail("a notice appeared with the check off: " + title.update_text())
					return
				_pass()
				return
			if title.update_text() == "":
				return
			var expected := "Version %s is available." % _args["version"]
			if title.update_text() != expected:
				_fail("the notice reads '%s'" % title.update_text())
				return
			title.press("Download")
			_next()
		1:
			if _main.opened_links != [str(_args["url"])]:
				_fail("Download opened %s" % [_main.opened_links])
				return
			# Not a releases page: never opened.
			_main.open_download("https://example.com/NIS-123-IAM/NEBULA/releases")
			_main.open_download(str(_args["url"]) + "/../../evil")
			if _main.opened_links.size() != 1:
				_fail("a link outside the releases pages was opened: %s" % [_main.opened_links])
				return
			title._update_toggle.button_pressed = false
			_next()
		2:
			if title.update_text() != "":
				_fail("the notice stayed after the check was turned off")
				return
			var config := ConfigFile.new()
			config.load(str(_args["settings-file"]))
			if config.get_value("updates", "check", true) != false:
				_fail("turning the check off was not saved")
				return
			_pass()


## The language button on the title and in the pause menu: the server answers in
## the chosen language, Godot shows its labels in it, and the choice is saved.
func _language() -> void:
	var title = _main.title
	match _step:
		0:
			if not title.is_showing() or _step_time < 0.3:
				return
			if title.language_text() != "Language: English":
				_fail("the language button reads '%s'" % title.language_text())
				return
			title.press("Language: English")
			TranslationServer.get_translation_object("hi").add_message("Settings", "Settings (hi)")
			_next()
		1:
			if _step_time < 0.6:
				return
			var config := ConfigFile.new()
			config.load(str(_args["settings-file"]))
			if config.get_value("interface", "language", "en") != "hi":
				_fail("the language was not saved")
			elif str(_main.state["objective"]) != str(_args["hinglish"]):
				_fail("the server still answers '%s'" % _main.state["objective"])
			elif not "Hinglish" in title.language_text():
				_fail("the button still reads '%s'" % title.language_text())
			elif title._settings_button.atr(title._settings_button.text) != "Settings (hi)":
				_fail("the labels did not change")
			elif not _thinking_follows_the_speaker():
				_fail("'thinking' does not follow the speaker's gender")
			else:
				title.press("New Game")
				_next()
		2:
			if _step_time < 0.5:
				return
			_main.hud.set_paused(true)
			_next()
		3:
			if _step_time < 0.3:
				return
			_press(_main.hud.find_button(_main.hud.language_text()))
			_next()
		4:
			if _step_time < 0.6:
				return
			if str(_main.state["objective"]) != str(_args["english"]) or _main.hud.language_text() != "Language: English":
				_fail("the pause menu did not switch back to English")
				return
			if _main._story != str(_args["english"]) + "\n" + str(_args["opening"]):
				_fail("the Story button still has the old language")
				return
			_pass()


func _thinking_follows_the_speaker() -> bool:
	var hinglish := TranslationServer.get_translation_object("hi")
	hinglish.add_message("thinking", "soch raha hai")
	hinglish.add_message("thinking (female speaker)", "soch rahi hai")
	for person in _main.state["characters"]:
		var wanted := "soch rahi hai" if person["gender"] == "female" else "soch raha hai"
		if Ui.about("thinking", _main._is_woman(person["id"])) != wanted:
			return false
	return true
