class_name BridgeClient
extends Node
## Talks to the NEBULA Python server over loopback.
##
## Holds no game state and makes no game decisions: it sends what the player
## did and hands back exactly what the server replied.

## A reply arrived. ok is true for HTTP 200; data is the JSON object sent back.
signal replied(path: String, ok: bool, status: int, data: Dictionary)
## The server could not be reached, or sent something that isn't JSON.
signal unreachable(message: String)

const DEFAULT_URL := "http://127.0.0.1:8765"
## Waiting to connect longer than this means the server isn't running. (A slow
## AI reply comes after connecting, so the long request timeout still applies.)
const CONNECT_TIMEOUT_SECONDS := 3.0

var base_url := DEFAULT_URL
var busy := false
## The language the server answers in ("en" or "hi"): the player's choice, sent with every request.
var language := "en"

var _http: HTTPRequest
var _path := ""
var _connecting_for := 0.0


func _ready() -> void:
	_http = HTTPRequest.new()
	# A character's AI line, or loading the model, can take a while.
	_http.timeout = 300.0
	add_child(_http)
	_http.request_completed.connect(_on_request_completed)


func get_json(path: String) -> bool:
	return _send(path, HTTPClient.METHOD_GET, "")


func post_json(path: String, body: Dictionary) -> bool:
	return _send(path, HTTPClient.METHOD_POST, JSON.stringify(body))


func _send(path: String, method: int, body: String) -> bool:
	if busy:
		return false
	var headers := PackedStringArray(["Content-Type: application/json", "Accept: application/json",
		"X-Nebula-Language: " + language])
	var error := _http.request(base_url + path, headers, method, body)
	if error != OK:
		unreachable.emit("Could not send the request to %s (error %d)." % [base_url, error])
		return false
	busy = true
	_path = path
	_connecting_for = 0.0
	return true


func _process(delta: float) -> void:
	if not busy:
		return
	var status := _http.get_http_client_status()
	if status == HTTPClient.STATUS_RESOLVING or status == HTTPClient.STATUS_CONNECTING:
		_connecting_for += delta
		if _connecting_for > CONNECT_TIMEOUT_SECONDS:
			_http.cancel_request()
			busy = false
			unreachable.emit("Can't reach the NEBULA server at %s." % base_url)


func _on_request_completed(result: int, status: int, _headers: PackedStringArray, body: PackedByteArray) -> void:
	busy = false
	if result != HTTPRequest.RESULT_SUCCESS:
		unreachable.emit("Can't reach the NEBULA server at %s." % base_url)
		return
	var parsed: Variant = JSON.parse_string(body.get_string_from_utf8())
	if typeof(parsed) != TYPE_DICTIONARY:
		unreachable.emit("The server at %s sent a reply the game couldn't read (HTTP %d)." % [base_url, status])
		return
	replied.emit(_path, status == 200, status, parsed)
