extends SceneTree
## Headless smoke test for the main screen, run by tests/test_godot_smoke.py:
##
##   godot --headless --path godot --script res://tests/smoke.gd -- --port=NNNN [--expect-offline]
##
## Online: loads the screen against a running server, checks the map shows the
## places the server sent, clicks a connected place and a Talk button, and
## checks the screen shows the server's replies. Offline: checks the "can't
## reach the server" message appears instead of a crash. Prints SMOKE OK.

const TIMEOUT_SECONDS := 30.0

var _main: Node
var _elapsed := 0.0
var _step := "load"
var _target := ""
var _log_before := 0
var _expect_offline := false


func _initialize() -> void:
	_expect_offline = "--expect-offline" in OS.get_cmdline_user_args()
	var scene: PackedScene = load("res://scenes/main.tscn")
	_main = scene.instantiate()
	root.add_child(_main)


func _process(delta: float) -> bool:
	_elapsed += delta
	if _elapsed > TIMEOUT_SECONDS:
		_fail("timed out at step '%s'" % _step)
		return true
	if _main.client.busy:
		return false
	if _expect_offline:
		if _main._offline.visible:
			if not "python server.py" in _main._offline_text.text:
				_fail("offline message lacks the start command")
			else:
				_pass()
		return false
	if _main._offline.visible:
		_fail("server unreachable: " + _main._offline_text.text)
		return true
	var state: Dictionary = _main.state
	if state.is_empty():
		return false

	match _step:
		"load":
			var places: Array = state["locations"]
			if _main.map_view.place_count() != places.size():
				_fail("map shows %d places, server sent %d" % [_main.map_view.place_count(), places.size()])
				return true
			for place in places:
				if place["current"]:
					_target = place["connections"][0]
			_main.map_view.get_node("Place_" + _target).emit_signal("pressed")
			_step = "move"
		"move":
			if state["location"]["id"] != _target:
				_fail("did not travel to " + _target)
				return true
			if not "You travel to" in _main._log.get_parsed_text():
				_fail("the log lacks the travel reply")
				return true
			var people: Array = state["characters_here"]
			if people.is_empty():
				_pass()
				return false
			_log_before = _main._log.get_parsed_text().length()
			_main._people.get_node("Talk_" + people[0]["id"]).emit_signal("pressed")
			_step = "talk"
		"talk":
			if _main._log.get_parsed_text().length() <= _log_before:
				_fail("the log lacks the talk reply")
				return true
			_pass()
	return false


func _pass() -> void:
	print("SMOKE OK")
	quit(0)


func _fail(message: String) -> void:
	printerr("SMOKE FAIL: " + message)
	quit(1)
