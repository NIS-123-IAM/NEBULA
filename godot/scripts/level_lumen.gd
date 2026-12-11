class_name LumenLevel
extends RefCounted
## Where things are drawn in the Lumen map: positions, place IDs and tile
## choices only. No names, text, rules or story live here; what exists, what it
## is called and what it does all come from the Python server's /state.
##
## Coordinates are in tiles (16 px). Tile numbers index the 12-column packed
## Kenney sheets listed in ASSETS.md.

const TILE := 16

## The drawn map, in tiles. Everything outside the open zones is forest.
const BOUNDS := Rect2i(-10, -28, 110, 68)

## Each place: its main yard, spawn point, people slots and buildings.
const AREAS := {
	"town_square": {
		"rect": Rect2i(0, 10, 22, 18),
		"spawn": Vector2i(11, 21),
		"npc_slots": [Vector2i(14, 19)],
		"plaza": Rect2i(6, 16, 10, 8),
		"buildings": [
			{"rect": Rect2i(1, 11, 5, 4), "roof": "red", "wall": "wood"},
			{"rect": Rect2i(8, 11, 5, 4), "roof": "grey", "wall": "wood"},
			{"rect": Rect2i(15, 11, 5, 4), "roof": "red", "wall": "wood"},
			{"rect": Rect2i(1, 23, 4, 4), "roof": "grey", "wall": "stone"},
		],
		"props": [{"tile": Vector2i(10, 19), "sheet": "town", "index": 104, "solid": true}],
	},
	"clinic": {
		"rect": Rect2i(30, 10, 20, 18),
		"spawn": Vector2i(40, 21),
		"npc_slots": [Vector2i(43, 18)],
		"buildings": [
			{"rect": Rect2i(35, 11, 9, 5), "roof": "red", "wall": "stone"},
		],
		"props": [
			{"tile": Vector2i(33, 22), "sheet": "town", "index": 5, "solid": true},
			{"tile": Vector2i(46, 23), "sheet": "town", "index": 5, "solid": true},
		],
	},
	"observatory": {
		"rect": Rect2i(58, 10, 22, 18),
		"spawn": Vector2i(64, 22),
		"npc_slots": [Vector2i(72, 19)],
		"buildings": [
			{"rect": Rect2i(63, 12, 9, 5), "roof": "grey", "wall": "stone"},
		],
		"props": [
			{"tile": Vector2i(76, 24), "sheet": "town", "index": 29, "solid": false},
		],
	},
	"relay_station": {
		"rect": Rect2i(58, -18, 22, 18),
		"spawn": Vector2i(68, -5),
		"npc_slots": [],
		"buildings": [
			{"rect": Rect2i(64, -15, 9, 5), "roof": "grey", "wall": "stone"},
		],
		"props": [
			{"tile": Vector2i(61, -6), "sheet": "town", "index": 106, "solid": true},
			{"tile": Vector2i(75, -8), "sheet": "town", "index": 43, "solid": true},
		],
		"missing_person_slot": Vector2i(68, -8),
	},
}

## Roads between places. Each half belongs to the place on its side, so the
## player's place changes at the middle of the road.
const PATHS := [
	{"zones": [["town_square", Rect2i(22, 17, 4, 4)], ["clinic", Rect2i(26, 17, 4, 4)]]},
	{"zones": [["clinic", Rect2i(50, 17, 4, 4)], ["observatory", Rect2i(54, 17, 4, 4)]]},
	{"zones": [["observatory", Rect2i(67, 5, 4, 5)], ["relay_station", Rect2i(67, 0, 4, 5)]]},
]

## Storm debris across the ridge path. Drawn while the place it leads to is
## not open; the path beyond is not walkable until then either.
const DEBRIS := {
	"blocks": "relay_station",
	"tiles": [
		Vector2i(67, 4), Vector2i(68, 4), Vector2i(69, 4), Vector2i(70, 4),
		Vector2i(67, 3), Vector2i(68, 3), Vector2i(69, 3), Vector2i(70, 3),
	],
	"art": [["town", 106], ["town", 43], ["town", 43], ["town", 106]],
}

## Objects the player can use, by spot ID from /state, and their art.
const SPOTS := {
	"square_notice": {"tile": Vector2i(7, 15), "sheet": "town", "index": 83},
	"clinic_log": {"tile": Vector2i(38, 17), "sheet": "dungeon", "index": 66},
	"observatory_signal": {"tile": Vector2i(61, 19), "sheet": "town", "index": 57},
	"belled_key_ring": {"tile": Vector2i(65, 17), "sheet": "town", "index": 117},
}

## Character art by ID; anyone else gets DEFAULT_PERSON.
const PEOPLE_ART := {
	"mara_vale": 99,
	"sami_reed": 98,
	"orin_bell": 84,
}
const DEFAULT_PERSON := 86
const MISSING_PERSON_ART := 111
const PLAYER_ART := 88

## Ground and building tiles (Tiny Town sheet).
const GRASS := [0, 0, 0, 0, 0, 0, 0, 0, 1, 1, 0, 2]
const TREES := [16, 16, 16, 5, 15, 16, 3, 16, 27]
const PATH := 40
const PATH_ALT := 41
const PLAZA := 43
const ROOFS := {
	"red": {"top": [52, 53, 54], "bottom": [64, 65, 66]},
	"grey": {"top": [48, 49, 50], "bottom": [60, 61, 62]},
}
const WALLS := {
	"wood": {"left": 72, "middle": 73, "door": 74, "right": 75},
	"stone": {"left": 76, "middle": 77, "door": 78, "right": 79},
}


static func to_world(tile: Vector2i) -> Vector2:
	return Vector2(tile * TILE) + Vector2(TILE, TILE) / 2.0


static func to_tile(world: Vector2) -> Vector2i:
	return Vector2i(floori(world.x / TILE), floori(world.y / TILE))
