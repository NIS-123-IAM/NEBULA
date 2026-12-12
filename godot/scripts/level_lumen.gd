class_name LumenLevel
extends RefCounted
## Where things are drawn in the Lumen map: positions, place IDs and what kind
## of scenery stands where. No names, text, rules or story live here; what
## exists, what it is called and what it does all come from the Python server.
##
## Coordinates are in tiles (16 px). Everything is drawn in code (see Art).

const TILE := 16

## The drawn map, in tiles. Everything outside the open zones is forest.
const BOUNDS := Rect2i(-10, -28, 110, 68)

## Each place: its yard, spawn point, entrance sign, people slots, scenery,
## lamps and puddles. The sign shows the place name /state gives.
## A building's rect is its solid footprint; roofs and towers rise above it.
const AREAS := {
	"town_square": {
		"rect": Rect2i(0, 10, 22, 18),
		"spawn": Vector2i(11, 21),
		"sign": Vector2i(20, 16),
		"npc_slots": [Vector2i(14, 19)],
		"plaza": Rect2i(6, 16, 10, 8),
		"buildings": [
			{"rect": Rect2i(1, 11, 5, 4), "kind": "shop", "lit": [1]},
			{"rect": Rect2i(8, 11, 5, 4), "kind": "shop", "lit": []},
			{"rect": Rect2i(15, 11, 5, 4), "kind": "shop", "lit": [0]},
			{"rect": Rect2i(1, 23, 4, 4), "kind": "shop", "lit": [0]},
		],
		"props": [{"tile": Vector2i(10, 19), "kind": "well"}],
		"lamps": [Vector2i(6, 16), Vector2i(15, 16), Vector2i(6, 23), Vector2i(15, 23)],
		"puddles": [Rect2(3, 20, 2.5, 1.2), Rect2(17, 24, 3, 1.4), Rect2(11.5, 22, 2, 0.9)],
	},
	"clinic": {
		"rect": Rect2i(30, 10, 20, 18),
		"spawn": Vector2i(40, 21),
		"sign": Vector2i(31, 16),
		"npc_slots": [Vector2i(43, 18)],
		"buildings": [
			{"rect": Rect2i(35, 11, 9, 5), "kind": "clinic", "lit": [0, 2]},
			{"rect": Rect2i(44, 12, 4, 4), "kind": "back_room", "lit": [0], "flicker": true},
			{"rect": Rect2i(31, 12, 3, 2), "kind": "shed", "lit": []},
		],
		"props": [
			{"tile": Vector2i(33, 22), "kind": "bush"},
			{"tile": Vector2i(46, 23), "kind": "bush"},
		],
		"lamps": [Vector2i(37, 17)],
		"puddles": [Rect2(32.5, 19, 3, 1.2), Rect2(44, 22, 2.5, 1.0)],
		# Where Sami keeps glancing: the back room's door.
		"glance_at": Vector2i(45, 16),
	},
	"observatory": {
		"rect": Rect2i(58, 10, 22, 18),
		"spawn": Vector2i(64, 22),
		"sign": Vector2i(59, 16),
		"npc_slots": [Vector2i(72, 19)],
		"buildings": [
			{"rect": Rect2i(63, 12, 9, 5), "kind": "observatory", "lit": [1]},
		],
		"props": [
			{"tile": Vector2i(76, 24), "kind": "bush"},
		],
		"lamps": [Vector2i(70, 17)],
		"puddles": [Rect2(59.5, 23, 2.5, 1.1), Rect2(74, 14, 3, 1.2)],
	},
	"relay_station": {
		"rect": Rect2i(58, -18, 22, 18),
		"spawn": Vector2i(68, -5),
		"sign": Vector2i(66, -2),
		"npc_slots": [],
		"buildings": [
			{"rect": Rect2i(64, -15, 9, 5), "kind": "tower", "lit": []},
		],
		"props": [
			{"tile": Vector2i(61, -6), "kind": "rock"},
			{"tile": Vector2i(75, -8), "kind": "rock"},
		],
		"cables": [[Vector2(66, -10), Vector2(60, -4)], [Vector2(71, -10), Vector2(77, -3)]],
		"lamps": [],
		"puddles": [Rect2(70, -6, 3, 1.2)],
		"missing_person_slot": Vector2i(68, -8),
	},
}

## Roads between places. Each half belongs to the place on its side, so the
## player's place changes at the middle of the road.
const PATHS := [
	{"zones": [["town_square", Rect2i(22, 17, 4, 4)], ["clinic", Rect2i(26, 17, 4, 4)]], "lamps": [Vector2i(24, 16)]},
	{"zones": [["clinic", Rect2i(50, 17, 4, 4)], ["observatory", Rect2i(54, 17, 4, 4)]], "lamps": []},
	{"zones": [["observatory", Rect2i(67, 5, 4, 5)], ["relay_station", Rect2i(67, 0, 4, 5)]], "lamps": [], "ridge": true},
]

## Storm debris across the ridge path. Drawn while the place it leads to is
## not open; the path beyond is not walkable until then either.
const DEBRIS := {
	"blocks": "relay_station",
	"tiles": [
		Vector2i(67, 4), Vector2i(68, 4), Vector2i(69, 4), Vector2i(70, 4),
		Vector2i(67, 3), Vector2i(68, 3), Vector2i(69, 3), Vector2i(70, 3),
	],
}

## Objects the player can use, by spot ID from /state, and how to draw them.
const SPOTS := {
	"square_notice": {"tile": Vector2i(7, 15), "kind": "notice_board"},
	"clinic_log": {"tile": Vector2i(38, 17), "kind": "log_stand"},
	"observatory_signal": {"tile": Vector2i(61, 19), "kind": "receiver"},
	"belled_key_ring": {"tile": Vector2i(65, 17), "kind": "key_hook"},
}

## How each character is drawn, by ID; anyone else gets DEFAULT_PERSON.
const PEOPLE_STYLE := {
	"mara_vale": {
		"coat": Color("e8b923"), "coat_dark": Color("a77d12"), "hair": Color("1d1a1c"),
		"hair_style": "short", "accessory": "radio", "idle": "radio",
	},
	"sami_reed": {
		"coat": Color("3f78c9"), "coat_dark": Color("27508c"), "hair": Color("4a3526"),
		"hair_style": "messy", "accessory": "wrench", "idle": "fidget", "hunch": 1.5,
	},
	"orin_bell": {
		"coat": Color("7a5236"), "coat_dark": Color("53361f"), "hair": Color("b8b4ad"),
		"hair_style": "receding", "accessory": "glasses", "idle": "breathe", "long_coat": true,
	},
}
const DEFAULT_PERSON := {"coat": Color("7d8796"), "coat_dark": Color("596270"), "hair": Color("2a2523")}
const MISSING_PERSON_STYLE := {
	"coat": Color("5e6b55"), "coat_dark": Color("424c3b"), "hair": Color("3b3632"),
	"hair_style": "messy", "pose": "sitting", "scarf": Color("b8473b"),
}
const PLAYER_STYLE := {
	"coat": Color("2c3340"), "coat_dark": Color("1c212a"), "hair": Color("2b2320"),
	"hair_style": "short", "accessory": "lantern", "long_coat": true,
}


static func to_world(tile: Vector2i) -> Vector2:
	return Vector2(tile * TILE) + Vector2(TILE, TILE) / 2.0


static func to_tile(world: Vector2) -> Vector2i:
	return Vector2i(floori(world.x / TILE), floori(world.y / TILE))


## The ridge road in pixels, where the fog is thickest.
static func ridge_pixels() -> Rect2:
	var box := Rect2()
	for path in PATHS:
		if path.get("ridge", false):
			for zone in path["zones"]:
				var rect := Rect2(Vector2(zone[1].position * TILE), Vector2(zone[1].size * TILE))
				box = rect if box.size == Vector2.ZERO else box.merge(rect)
	return box
