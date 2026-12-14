class_name Launcher
extends Node
## Finds the NEBULA Python server, or starts one, before the game begins.
##
## 1. A server already answering (started by hand, or by a test) is used as it
##    is, and is never stopped by this game.
## 2. Otherwise server.py is started in the background on a free loopback port,
##    and its stdout is read until it reports NEBULA-READY or NEBULA-ERROR.
## 3. On quit, only the process started here is stopped: closing its stdin
##    tells it to shut down; if it is still running after a moment, that one
##    process (by its own id) is ended.
##
## In an exported build (or with --build-dir= in tests) the build folder is
## used first: its own Python in runtime/python/, the game in app/, and a save
## in the per-user folder (user://saves/), so updating the build keeps it.
## A build always starts its own server, which must have the local AI ready
## (--require-ai, with the build's runtime/ollama/): NEBULA-PROGRESS lines
## report the model download while it waits.
##
## Holds no game state: it only finds the server and reports what happened.

signal progress(line: String)
signal launched(url: String, ai: bool, owned: bool)
## The server's own words for what it is doing, and bytes done of total (0 when unknown).
signal download(status: String, completed: int, total: int)
## kind: python_missing, server_missing, build_incomplete (a build lacks its
## own files), save_locked, save_unreadable, exited, timeout, no_server
## (launching is off and nothing answered), or one the server reported, such
## as ai_start, ai_download or ai_resources. message is the server's own text.
signal failed(kind: String, message: String, details: String)

const SETTINGS_PATH := "user://settings.cfg"
const PROBE_TIMEOUT := 2.0
## A server that prints nothing for this long while starting is given up on.
## Any output (the model check prints progress) resets the wait.
const QUIET_TIMEOUT := 120.0
## Once the server reports AI progress, a long quiet spell is still normal
## (starting Ollama, checking a 2 GB download).
const AI_QUIET_TIMEOUT := 600.0
const STOP_WAIT := 3.0
const KEEP_LINES := 40

var python_path := ""
var project_path := ""
var save_path := ""
## The folder holding NEBULA.exe in an exported build; empty when run from the project.
var build_dir := ""
var probe_port := BridgeClient.DEFAULT_URL.get_slice(":", 2).to_int()
## A build looks for a running server only on a port given on the command line.
var port_given := false
var launching_allowed := true

## Set while a process started here is alive.
var pid := -1
var owned_url := ""
## The last lines the server printed, for error messages.
var lines: Array[String] = []

var _stdio: FileAccess
var _stderr: FileAccess
var _partial := {"stdio": PackedByteArray(), "stderr": PackedByteArray()}
var _waiting_for_ready := false
var _quiet_for := 0.0
var _ai_progress := false
var _probe: HTTPRequest
var _probe_url := ""


func _ready() -> void:
	_probe = HTTPRequest.new()
	_probe.timeout = PROBE_TIMEOUT
	add_child(_probe)
	_probe.request_completed.connect(_on_probe_completed)
	load_settings()


## Read the paths from the user settings, then from the command line (tests).
func load_settings() -> void:
	var config := ConfigFile.new()
	config.load(SETTINGS_PATH)
	python_path = str(config.get_value("launcher", "python", ""))
	project_path = str(config.get_value("launcher", "project", ""))
	for arg in OS.get_cmdline_user_args():
		var parts := arg.trim_prefix("--").split("=", true, 1)
		var value := parts[1] if parts.size() > 1 else ""
		match parts[0]:
			"port":
				probe_port = value.to_int()
				port_given = true
			"python": python_path = value
			"project": project_path = value
			"save-path": save_path = value
			"build-dir": build_dir = value
			"no-launch": launching_allowed = false
	if build_dir == "" and OS.has_feature("template"):
		build_dir = OS.get_executable_path().get_base_dir()
	# Headless runs are tests: they never start a server on the personal save.
	if DisplayServer.get_name() == "headless" and save_path == "":
		launching_allowed = false
	if save_path == "" and build_dir != "":
		save_path = default_save_path()


## Where an exported build keeps its save: the per-user folder, never the build folder.
func default_save_path() -> String:
	return OS.get_user_data_dir().path_join("saves").path_join("game_state.json")


func save_python_path(path: String) -> void:
	python_path = path.strip_edges()
	var config := ConfigFile.new()
	config.load(SETTINGS_PATH)
	config.set_value("launcher", "python", python_path)
	config.save(SETTINGS_PATH)


## The folder holding server.py: the build's app/ folder, the setting, or the one above godot/.
func project_dir() -> String:
	if build_dir != "":
		# Never a folder outside the build: a build missing app/ says so instead.
		return build_dir.path_join("app")
	if project_path != "":
		return project_path
	return ProjectSettings.globalize_path("res://").trim_suffix("/").get_base_dir()


func owns_server() -> bool:
	return pid > 0 and OS.is_process_running(pid)


## Find or start the server. Ends with launched or failed.
func start() -> void:
	if owns_server() and owned_url != "":
		_probe_at(owned_url)
	elif build_dir != "" and not port_given:
		# A build never borrows a server started by hand: it has its own save and AI.
		_after_probe(false, false)
	else:
		_probe_at("http://127.0.0.1:%d" % probe_port)


func _probe_at(url: String) -> void:
	_probe_url = url
	_probe.cancel_request()
	if _probe.request(url + "/hello") != OK:
		_after_probe(false, false)


func _on_probe_completed(result: int, status: int, _headers: PackedStringArray, body: PackedByteArray) -> void:
	var data: Variant = JSON.parse_string(body.get_string_from_utf8()) if result == HTTPRequest.RESULT_SUCCESS else null
	var nebula: bool = status == 200 and typeof(data) == TYPE_DICTIONARY and data.get("server", "") == "NEBULA"
	_after_probe(nebula, nebula and bool(data.get("ai", false)))


func _after_probe(found: bool, ai: bool) -> void:
	if found:
		var ours := owns_server() and _probe_url == owned_url
		launched.emit(_probe_url, ai, ours)
		return
	if owns_server():
		# Ours stopped answering: replace it.
		OS.kill(pid)
		_forget_process()
	if not launching_allowed:
		failed.emit("no_server", "Can't reach the NEBULA server at %s." % _probe_url, "")
		return
	_launch()


func _launch() -> void:
	lines.clear()
	var server := project_dir().path_join("server.py")
	if not FileAccess.file_exists(server):
		failed.emit("build_incomplete" if build_dir != "" else "server_missing", "", server)
		return
	var python := find_python()
	if python == "":
		if build_dir != "":
			failed.emit("build_incomplete", "", build_dir.path_join("runtime").path_join("python"))
		else:
			failed.emit("python_missing", "", "")
		return
	var args := PackedStringArray([server, "--port", "0", "--exit-with-stdin"])
	if build_dir != "":
		# Nothing is ever written into the build folder: no Python caches beside the game.
		args.insert(0, "-B")
	if save_path != "":
		args.append_array(["--save-path", save_path])
	if build_dir != "":
		args.append_array(["--require-ai", "--ollama", bundled_ollama()])
	var info := OS.execute_with_pipe(python, args, false)
	if info.is_empty():
		failed.emit("python_missing", "", "")
		return
	pid = int(info["pid"])
	_stdio = info["stdio"]
	_stderr = info["stderr"]
	_partial = {"stdio": PackedByteArray(), "stderr": PackedByteArray()}
	_waiting_for_ready = true
	_quiet_for = 0.0
	_ai_progress = false
	progress.emit("")


## The Python to run: the build's own, else the setting if given, else python
## (or py, or python3) on PATH.
func find_python() -> String:
	var bundled := bundled_python()
	if bundled != "":
		return bundled
	if python_path != "":
		if "/" in python_path or "\\" in python_path:
			return python_path if FileAccess.file_exists(python_path) else ""
		return _on_path(python_path)
	var names := ["python", "py"] if OS.get_name() == "Windows" else ["python3", "python"]
	for name in names:
		var found := _on_path(name)
		if found != "":
			return found
	return ""


## The Python inside the build folder, if this is a build that has one.
func bundled_python() -> String:
	if build_dir == "":
		return ""
	var exe := "python.exe" if OS.get_name() == "Windows" else "bin/python3"
	var path := build_dir.path_join("runtime").path_join("python").path_join(exe)
	return path if FileAccess.file_exists(path) else ""


## The build's own Ollama (it may be missing: the server then explains that).
func bundled_ollama() -> String:
	var exe := "ollama.exe" if OS.get_name() == "Windows" else "ollama"
	return build_dir.path_join("runtime").path_join("ollama").path_join(exe)


## A program on PATH, without starting anything (a failed start logs an engine error).
func _on_path(program: String) -> String:
	var windows := OS.get_name() == "Windows"
	var separator := ";" if windows else ":"
	var names := [program]
	if windows and program.get_extension() == "":
		names = [program + ".exe", program + ".bat", program + ".cmd"]
	var stub := ""
	for folder in OS.get_environment("PATH").split(separator, false):
		for name in names:
			var candidate: String = folder.strip_edges().path_join(name)
			if FileAccess.file_exists(candidate):
				# The Microsoft Store placeholder only opens the Store; prefer a real one.
				if "WindowsApps" in candidate:
					if stub == "":
						stub = candidate
				else:
					return candidate
	return stub


func _process(delta: float) -> void:
	if pid <= 0:
		return
	var got_out := _drain("stdio", _stdio)
	var got_err := _drain("stderr", _stderr)
	if OS.is_process_running(pid):
		if _waiting_for_ready:
			_quiet_for = 0.0 if got_out or got_err else _quiet_for + delta
			if _quiet_for > (AI_QUIET_TIMEOUT if _ai_progress else QUIET_TIMEOUT):
				_waiting_for_ready = false
				_fail_after_exit("timeout", "", "\n".join(lines))
		return
	# The process has ended: read what is left, then report it if it never got ready.
	_drain("stdio", _stdio)
	_drain("stderr", _stderr)
	_flush_partial()
	var code := OS.get_process_exit_code(pid)
	_forget_process()
	if not _waiting_for_ready:
		return
	_waiting_for_ready = false
	var text := "\n".join(lines)
	if code == 9009 or "Python was not found" in text:
		failed.emit("python_missing", "", text)
	else:
		failed.emit("exited", "", text)


func _drain(stream: String, pipe: FileAccess) -> bool:
	if pipe == null or not pipe.is_open():
		return false
	var chunk := pipe.get_buffer(4096)
	if chunk.is_empty():
		return false
	# Split on newline bytes, so a character cut between two reads stays whole.
	var pending: PackedByteArray = _partial[stream] + chunk
	var start := 0
	for i in pending.size():
		if pending[i] == 10:
			_take_line(pending.slice(start, i).get_string_from_utf8())
			start = i + 1
	_partial[stream] = pending.slice(start)
	return true


func _flush_partial() -> void:
	for stream in _partial:
		var rest: PackedByteArray = _partial[stream]
		if not rest.is_empty():
			_take_line(rest.get_string_from_utf8())
			_partial[stream] = PackedByteArray()


func _take_line(line: String) -> void:
	# A progress bar redraws itself with carriage returns: keep its latest state.
	var redraws := Array(line.split("\r")).map(func(part: String) -> String: return part.strip_edges())
	redraws = redraws.filter(func(part: String) -> bool: return part != "")
	line = str(redraws.back()) if not redraws.is_empty() else ""
	if line == "":
		return
	if line.begins_with("NEBULA-PROGRESS "):
		var update: Variant = JSON.parse_string(line.substr(line.find(" ") + 1))
		if _waiting_for_ready and typeof(update) == TYPE_DICTIONARY:
			_ai_progress = true
			download.emit(str(update.get("status", "")), int(update.get("completed", 0)), int(update.get("total", 0)))
		return
	if line.begins_with("NEBULA-READY ") or line.begins_with("NEBULA-ERROR "):
		if not _waiting_for_ready:
			return
		var data: Variant = JSON.parse_string(line.substr(line.find(" ") + 1))
		if typeof(data) != TYPE_DICTIONARY:
			return
		_waiting_for_ready = false
		if line.begins_with("NEBULA-READY "):
			owned_url = "http://127.0.0.1:%d" % int(data.get("port", 0))
			launched.emit(owned_url, bool(data.get("ai", false)), true)
		else:
			_fail_after_exit(str(data.get("kind", "exited")), str(data.get("message", "")), "\n".join(lines))
		return
	lines.append(line)
	if lines.size() > KEEP_LINES:
		lines.pop_front()
	if _waiting_for_ready:
		progress.emit(line)


## Report a failure once the server process has gone, so nothing is left running.
func _fail_after_exit(kind: String, message: String, details: String) -> void:
	await stop()
	failed.emit(kind, message, details)


## Stop the server started here, and only that one. Waits briefly for it to exit.
func stop() -> void:
	if pid <= 0:
		return
	var stopping := pid
	if _stdio != null and _stdio.is_open():
		# Closing the pipe ends its stdin: the server shuts down by itself.
		_stdio.close()
	var waited := 0.0
	while OS.is_process_running(stopping) and waited < STOP_WAIT and is_inside_tree():
		await get_tree().create_timer(0.05).timeout
		waited += 0.05
	if OS.is_process_running(stopping):
		OS.kill(stopping)
	_forget_process()


func _forget_process() -> void:
	if _stdio != null and _stdio.is_open():
		_stdio.close()
	if _stderr != null and _stderr.is_open():
		_stderr.close()
	_stdio = null
	_stderr = null
	pid = -1
	owned_url = ""
