"""Movement validation for every location in game/content.py.

Validation must not depend on how a move was requested: typed text, an AI
proposal, or a direct engine Action (as Godot player controls will send) must
all get the same world-rule answer.
"""

import unittest

from tests.content_sets import OPEN_AT_START, open_connections_at_start
from game.ai.contracts import ActionProposal, Interpretation
from game.content import LOCATIONS
from game.engine import apply_action, process_action, shortest_route, validate_action
from game.models import Action, GameState
from game.state import new_game_state


class FakeManager:
    def __init__(self, result: Interpretation) -> None:
        self.result = result

    def interpret(self, request) -> Interpretation:
        return self.result


def state_at(location_id: str) -> GameState:
    state = new_game_state()
    state.player_location = location_id
    return state


def world_snapshot(state: GameState) -> dict:
    """All saved world state except the attempted-action log."""
    data = state.to_dict()
    data.pop("action_history")
    return data


def unconnected_pairs() -> list[tuple[str, str]]:
    return [
        (origin, target)
        for origin in OPEN_AT_START
        for target in OPEN_AT_START
        if target != origin and target not in open_connections_at_start(origin)
    ]


class AlreadyAtLocationTests(unittest.TestCase):
    def test_validation_rejects_current_location_for_every_location(self) -> None:
        for location_id, location in LOCATIONS.items():
            with self.subTest(location=location_id):
                state = state_at(location_id)
                validation = validate_action(Action("", "move", location_id), state)
                self.assertFalse(validation.allowed)
                self.assertEqual(validation.reason, f"You're already at {location['name']}.")

    def test_typed_move_to_current_location_is_rejected_and_recorded(self) -> None:
        for location_id, location in LOCATIONS.items():
            for wording in (location["name"], *location["aliases"]):
                with self.subTest(location=location_id, wording=wording):
                    state = state_at(location_id)
                    before = world_snapshot(state)
                    record = process_action(f"go to {wording}", state)
                    self.assertFalse(record.accepted)
                    self.assertEqual(record.kind, "move")
                    self.assertEqual(record.target, location_id)
                    self.assertEqual(record.reason, f"You're already at {location['name']}.")
                    self.assertEqual(record.response, record.reason)
                    self.assertEqual(world_snapshot(state), before)
                    self.assertEqual(state.action_history, [record])

    def test_ai_proposed_move_to_current_location_is_rejected(self) -> None:
        for location_id, location in LOCATIONS.items():
            with self.subTest(location=location_id):
                state = state_at(location_id)
                before = world_snapshot(state)
                manager = FakeManager(Interpretation("action", "move", location_id))
                record = process_action("take me somewhere", state, manager)
                self.assertFalse(record.accepted)
                self.assertEqual(record.reason, f"You're already at {location['name']}.")
                self.assertEqual(world_snapshot(state), before)
                self.assertEqual(state.action_history, [record])

    def test_direct_engine_move_to_current_location_changes_nothing(self) -> None:
        for location_id in LOCATIONS:
            with self.subTest(location=location_id):
                state = state_at(location_id)
                before = world_snapshot(state)
                apply_action(Action("", "move", location_id), state)
                self.assertEqual(world_snapshot(state), before)


class RouteTests(unittest.TestCase):
    def test_every_connected_location_is_reachable_from_every_location(self) -> None:
        for origin in OPEN_AT_START:
            for target in open_connections_at_start(origin):
                with self.subTest(origin=origin, target=target):
                    state = state_at(origin)
                    record = process_action(f"go to {LOCATIONS[target]['name']}", state)
                    self.assertTrue(record.accepted, record.reason)
                    self.assertEqual(state.player_location, target)
                    self.assertEqual(record.response, f"You travel to {LOCATIONS[target]['name']}.")
                    self.assertEqual(state.event_history.snapshot()[-1].event_type, "player_moved")

                    direct = state_at(origin)
                    apply_action(Action("", "move", target), direct)
                    self.assertEqual(direct.player_location, target)

    def test_unconnected_location_still_has_no_direct_route(self) -> None:
        pairs = unconnected_pairs()
        self.assertTrue(pairs, "content should contain at least one unconnected pair")
        for origin, target in pairs:
            with self.subTest(origin=origin, target=target):
                state = state_at(origin)
                before = world_snapshot(state)
                record = process_action(f"go to {LOCATIONS[target]['name']}", state)
                self.assertFalse(record.accepted)
                # Part H1: an open place that isn't next door gets its shortest route.
                route = shortest_route(origin, target, state)
                stops = ", then ".join(LOCATIONS[place]["name"] for place in route[:-1])
                self.assertEqual(
                    record.reason,
                    f"There is no direct route to {LOCATIONS[target]['name']} from "
                    f"{LOCATIONS[origin]['name']}. To reach the {LOCATIONS[target]['name']}, "
                    f"go to {stops}.",
                )
                self.assertEqual(world_snapshot(state), before)

    def test_nonexistent_destination_is_still_rejected(self) -> None:
        for origin in LOCATIONS:
            with self.subTest(origin=origin):
                state = state_at(origin)
                before = world_snapshot(state)
                validation = validate_action(Action("", "move", "atlantis"), state)
                self.assertFalse(validation.allowed)
                self.assertIn("couldn't identify a destination", validation.reason)
                record = process_action("go to Atlantis", state)
                self.assertFalse(record.accepted)
                self.assertEqual(world_snapshot(state), before)


class CompoundCurrentLocationTests(unittest.TestCase):
    def test_typed_compound_starting_with_current_location_changes_nothing(self) -> None:
        for location_id, location in LOCATIONS.items():
            with self.subTest(location=location_id):
                state = state_at(location_id)
                before = world_snapshot(state)
                record = process_action(f"visit the {location['name']} and look around", state)
                self.assertFalse(record.accepted)
                self.assertEqual(record.reason, f"You're already at {location['name']}.")
                self.assertEqual(world_snapshot(state), before)
                self.assertEqual(state.action_history, [record])

    def test_ai_compound_starting_with_current_location_changes_nothing(self) -> None:
        for location_id, location in LOCATIONS.items():
            with self.subTest(location=location_id):
                state = state_at(location_id)
                before = world_snapshot(state)
                manager = FakeManager(Interpretation(
                    "action",
                    "move",
                    location_id,
                    actions=(ActionProposal("move", location_id), ActionProposal("investigate")),
                ))
                record = process_action(
                    f"I want to secretly enter the {location['name']} and search for clues.",
                    state,
                    manager,
                )
                self.assertFalse(record.accepted)
                self.assertEqual(record.kind, "sequence")
                self.assertEqual(record.reason, f"You're already at {location['name']}.")
                self.assertEqual(world_snapshot(state), before)
                self.assertEqual(state.discovered_clues, [])
                self.assertEqual(state.action_history, [record])


if __name__ == "__main__":
    unittest.main()
