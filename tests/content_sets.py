"""Subsets of the story content that generic tests loop over.

Milestone 3.3 added the Old Relay Station: it has no clue to investigate and is
locked at the start, so tests about clues or open routes use these sets.
"""

from game.content import LOCATIONS

# Locations with a clue found by investigating.
SEARCHABLE = {
    location_id: location for location_id, location in LOCATIONS.items() if location["clue_id"]
}

# Locations the player can reach before any story unlock.
OPEN_AT_START = {
    location_id: location for location_id, location in LOCATIONS.items() if not location.get("locked")
}


def open_connections_at_start(location_id: str) -> tuple[str, ...]:
    return tuple(place for place in LOCATIONS[location_id]["connections"] if place in OPEN_AT_START)
