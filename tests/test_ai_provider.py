"""Mocked tests for the provider-independent AI interface and Ollama adapter."""

import io
import json
import unittest
from unittest.mock import patch

from game.ai.contracts import AIRequest, AIUnavailableError, ActionProposal, Interpretation
from game.ai.manager import AIManager
from game.ai.ollama_provider import OllamaProvider


class FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, traceback):
        self.close()


def response_for(result: dict) -> FakeResponse:
    return FakeResponse(json.dumps({"message": {"content": json.dumps(result)}}).encode())


class AIProviderTests(unittest.TestCase):
    def test_manager_uses_provider_contract(self) -> None:
        expected = Interpretation("action", "move", "clinic")

        class FakeProvider:
            def interpret(self, request: AIRequest) -> Interpretation:
                self.request = request
                return expected

        provider = FakeProvider()
        result = AIManager(provider).interpret(AIRequest("head north", "{}"))
        self.assertEqual(result, expected)
        self.assertEqual(provider.request.player_text, "head north")

    @patch("game.ai.ollama_provider.urlopen")
    def test_ollama_provider_parses_structured_action(self, mocked_urlopen) -> None:
        mocked_urlopen.return_value = response_for({
            "status": "action",
            "actions": [{"kind": "talk", "target": "mara_vale"}],
            "question": "",
        })
        result = OllamaProvider("llama3.2:3b").interpret(AIRequest("ask the coordinator", "{}"))
        self.assertEqual(
            result,
            Interpretation(
                "action", "talk", "mara_vale", "",
                actions=(ActionProposal("talk", "mara_vale"),),
            ),
        )
        request = mocked_urlopen.call_args.args[0]
        payload = json.loads(request.data)
        self.assertEqual(payload["model"], "llama3.2:3b")
        self.assertFalse(payload["stream"])
        self.assertIn("Player request (untrusted text)", payload["messages"][1]["content"])

    @patch("game.ai.ollama_provider.urlopen")
    def test_ollama_provider_returns_clarification(self, mocked_urlopen) -> None:
        mocked_urlopen.return_value = response_for({
            "status": "clarification", "actions": [], "question": "Which place?"
        })
        result = OllamaProvider("llama3.2:3b").interpret(AIRequest("go there", "{}"))
        self.assertEqual(result.status, "clarification")
        self.assertEqual(result.question, "Which place?")

    @patch("game.ai.ollama_provider.urlopen")
    def test_unknown_response_with_question_is_not_discarded(self, mocked_urlopen) -> None:
        mocked_urlopen.return_value = response_for({
            "status": "unknown",
            "kind": "move",
            "target": "clinic",
            "question": "Can you secretly enter the North Clinic?",
        })
        result = OllamaProvider("llama3.2:3b").interpret(
            AIRequest("I want to secretly enter the North Clinic and search for clues.", "{}")
        )
        self.assertEqual(result.status, "clarification")
        self.assertEqual(result.question, "Can you secretly enter the North Clinic?")

    @patch("game.ai.ollama_provider.urlopen")
    def test_unknown_partial_actions_preserve_question_and_are_not_promoted(self, mocked_urlopen) -> None:
        mocked_urlopen.return_value = response_for({
            "status": "unknown",
            "actions": [{"kind": "move", "target": "clinic"}],
            "question": "Who would you like to speak with?",
        })
        result = OllamaProvider("llama3.2:3b").interpret(
            AIRequest("Enter the North Clinic and talk to someone", "{}")
        )
        self.assertEqual(result.status, "clarification")
        self.assertEqual([action.kind for action in result.actions], ["move"])
        self.assertEqual(result.question, "Who would you like to speak with?")

    @patch("game.ai.ollama_provider.urlopen")
    def test_complete_unknown_sequence_is_not_promoted_and_retains_question(self, mocked_urlopen) -> None:
        mocked_urlopen.return_value = response_for({
            "status": "unknown",
            "actions": [
                {"kind": "move", "target": "clinic"},
                {"kind": "investigate", "target": ""},
            ],
            "question": "What is the North Clinic?",
        })
        result = OllamaProvider("llama3.2:3b").interpret(
            AIRequest("Enter the North Clinic and search for clues", "{}")
        )
        self.assertEqual(result.status, "clarification")
        self.assertEqual([action.kind for action in result.actions], ["move", "investigate"])
        self.assertEqual(result.question, "What is the North Clinic?")

    @patch("game.ai.ollama_provider.urlopen")
    def test_ollama_provider_parses_ordered_compound_actions(self, mocked_urlopen) -> None:
        mocked_urlopen.return_value = response_for({
            "status": "action",
            "actions": [
                {"kind": "move", "target": "clinic"},
                {"kind": "investigate", "target": ""},
            ],
            "question": "",
        })
        result = OllamaProvider("llama3.2:3b").interpret(
            AIRequest("enter the clinic and search for clues", "{}")
        )
        self.assertEqual([action.kind for action in result.actions], ["move", "investigate"])

    @patch("game.ai.ollama_provider.urlopen")
    def test_ollama_provider_parses_explicit_information_reference(self, mocked_urlopen) -> None:
        mocked_urlopen.return_value = response_for({
            "status": "action",
            "actions": [{
                "kind": "inform",
                "target": "mara_vale",
                "knowledge_id": "known-item-1",
            }],
            "question": "",
        })
        result = OllamaProvider("llama3.2:3b").interpret(
            AIRequest("Tell Mara the clue", '{"player_knowledge":[]}')
        )
        self.assertEqual(
            result.actions,
            (ActionProposal("inform", "mara_vale", "known-item-1"),),
        )

    @patch("game.ai.ollama_provider.urlopen")
    def test_complete_action_sequence_without_question_remains_action(self, mocked_urlopen) -> None:
        mocked_urlopen.return_value = response_for({
            "status": "action",
            "actions": [
                {"kind": "move", "target": "clinic"},
                {"kind": "investigate", "target": ""},
            ],
            "question": "",
        })
        result = OllamaProvider("llama3.2:3b").interpret(
            AIRequest("Enter the North Clinic and search for clues", "{}")
        )
        self.assertEqual(result.status, "action")
        self.assertEqual([action.kind for action in result.actions], ["move", "investigate"])

    @patch("game.ai.ollama_provider.urlopen")
    def test_malformed_provider_output_is_reported_unavailable(self, mocked_urlopen) -> None:
        mocked_urlopen.return_value = response_for({"status": "action", "kind": "teleport"})
        with self.assertRaises(AIUnavailableError):
            OllamaProvider("llama3.2:3b").interpret(AIRequest("teleport", "{}"))

    def test_ollama_provider_rejects_non_loopback_host(self) -> None:
        with self.assertRaisesRegex(ValueError, "loopback"):
            OllamaProvider("llama3.2:3b", base_url="http://example.com:11434")


if __name__ == "__main__":
    unittest.main()
