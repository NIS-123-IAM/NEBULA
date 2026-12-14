"""U1 Part D: the update notice. Python finds a newer release; it never downloads anything."""

import json
import tempfile
import threading
import unittest
import urllib.request
from pathlib import Path
from unittest import mock

from game.bridge import GameBridge
from game.state import new_game_state
from game.updates import (
    RELEASES_API, RELEASES_URL, USER_AGENT, UpdateCheck, fetch_releases, is_newer, newest_release,
    parse_version, safe_release_url,
)
from game.version import VERSION
from tests.test_bridge import BridgeTestCase

TAG_URL = RELEASES_URL + "/tag/v0.3.0-b3"


class VersionTests(unittest.TestCase):
    def test_versions_compare_in_release_order(self) -> None:
        order = ["0.1.0-b1", "0.2.0-b2", "0.2.0-b10", "0.2.0", "0.2.1-b1", "0.2.1", "1.0.0"]
        keys = [parse_version(v) for v in order]
        self.assertEqual(keys, sorted(keys))
        self.assertEqual(len(set(keys)), len(keys))
        self.assertEqual(parse_version("v0.2.0-b2"), parse_version("0.2.0-b2"))

    def test_odd_versions_are_not_versions(self) -> None:
        for odd in ("", "latest", "0.2", "0.2.0-rc1", "0.2.0-b", "1.2.3.4", "0.2.0 b2", None, 3, ["0.2.0"]):
            self.assertIsNone(parse_version(odd), odd)
            self.assertFalse(is_newer(odd), odd)

    def test_only_a_later_version_is_newer(self) -> None:
        self.assertTrue(is_newer("0.2.0-b3", "0.2.0-b2"))
        self.assertTrue(is_newer("0.2.0", "0.2.0-b2"))
        self.assertFalse(is_newer("0.2.0-b2", "0.2.0-b2"))
        self.assertFalse(is_newer("0.1.0-b1", "0.2.0-b2"))
        self.assertTrue(is_newer("99.0.0"))
        self.assertFalse(is_newer(VERSION))


class LinkTests(unittest.TestCase):
    def test_releases_pages_are_allowed(self) -> None:
        for url in (RELEASES_URL, TAG_URL, RELEASES_URL + "/latest"):
            self.assertEqual(safe_release_url(url), url)

    def test_anything_else_is_refused(self) -> None:
        for url in (
            "http://github.com/NIS-123-IAM/NEBULA/releases",
            "https://github.com.evil.example/NIS-123-IAM/NEBULA/releases",
            "https://evil.example/NIS-123-IAM/NEBULA/releases",
            "https://github.com/someone-else/NEBULA/releases",
            "https://github.com/NIS-123-IAM/NEBULA/releasesX",
            "https://github.com/NIS-123-IAM/NEBULA/releases/download/v1/NEBULA-Setup.exe?x=1",
            "https://github.com/NIS-123-IAM/NEBULA/releases/../../evil/repo",
            "https://github.com/NIS-123-IAM/NEBULA/releases/%2e%2e/evil",
            "https://github.com/NIS-123-IAM/NEBULA/releases#top",
            "https://user@github.com/NIS-123-IAM/NEBULA/releases",
            "https://github.com:8443/NIS-123-IAM/NEBULA/releases",
            "https://github.com/NIS-123-IAM/NEBULA/releases/tag/v1 evil",
            "https://github.com/NIS-123-IAM/NEBULA/releases\\..\\x",
            "javascript:alert(1)", "", None, 5,
        ):
            self.assertIsNone(safe_release_url(url), url)


class NewestReleaseTests(unittest.TestCase):
    def test_the_newest_published_release_above_ours_wins(self) -> None:
        releases = [
            {"tag_name": "v0.3.0-b3", "html_url": TAG_URL},
            {"tag_name": "v0.4.0-b4", "html_url": RELEASES_URL + "/tag/v0.4.0-b4", "draft": True},
            {"tag_name": "v0.2.0-b2", "html_url": RELEASES_URL + "/tag/v0.2.0-b2"},
            {"tag_name": "nightly", "html_url": RELEASES_URL},
            "junk", None,
        ]
        self.assertEqual(newest_release(releases, "0.2.0-b2"), {"version": "0.3.0-b3", "url": TAG_URL})

    def test_a_playtest_release_counts(self) -> None:
        releases = [{"tag_name": "v0.3.0-b3", "html_url": TAG_URL, "prerelease": True}]
        self.assertEqual(newest_release(releases, "0.2.0-b2")["version"], "0.3.0-b3")

    def test_nothing_newer_means_no_notice(self) -> None:
        self.assertIsNone(newest_release([{"tag_name": "v0.2.0-b2"}, {"tag_name": "v0.1.0-b1"}], "0.2.0-b2"))
        self.assertIsNone(newest_release([], "0.2.0-b2"))
        self.assertIsNone(newest_release({"message": "rate limited"}, "0.2.0-b2"))

    def test_a_strange_link_becomes_the_releases_page(self) -> None:
        found = newest_release([{"tag_name": "v1.0.0", "html_url": "https://evil.example/x"}], "0.2.0-b2")
        self.assertEqual(found["url"], RELEASES_URL)


class FetchTests(unittest.TestCase):
    def test_only_the_release_list_is_asked_for_with_a_short_timeout(self) -> None:
        reply = mock.MagicMock()
        reply.__enter__.return_value.read.return_value = b"[]"
        with mock.patch.object(urllib.request, "urlopen", return_value=reply) as urlopen:
            self.assertEqual(fetch_releases(), [])
        request = urlopen.call_args.args[0]
        self.assertEqual(request.full_url, RELEASES_API)
        self.assertEqual(request.get_method(), "GET")
        self.assertEqual(request.get_header("User-agent"), USER_AGENT)
        self.assertLessEqual(urlopen.call_args.kwargs["timeout"], 3.0)
        self.assertTrue(RELEASES_API.startswith("https://api.github.com/repos/NIS-123-IAM/NEBULA/releases"))

    def test_a_huge_reply_is_refused(self) -> None:
        reply = mock.MagicMock()
        reply.__enter__.return_value.read.return_value = b" " * (512 * 1024 + 1)
        with mock.patch.object(urllib.request, "urlopen", return_value=reply):
            with self.assertRaises(ValueError):
                fetch_releases()

    def test_a_test_feed_file_is_read_instead_of_github(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            feed = Path(temp_dir) / "releases.json"
            feed.write_text(json.dumps([{"tag_name": "v9.0.0"}]), encoding="utf-8")
            with mock.patch.object(urllib.request, "urlopen") as urlopen:
                self.assertEqual(fetch_releases(str(feed)), [{"tag_name": "v9.0.0"}])
            urlopen.assert_not_called()


class UpdateCheckTests(unittest.TestCase):
    def test_off_until_started(self) -> None:
        calls = []
        check = UpdateCheck(lambda: calls.append(1) or [])
        self.assertEqual(check.status(), {"state": "off", "available": False})
        self.assertEqual(calls, [])

    def test_a_newer_release_is_reported(self) -> None:
        check = UpdateCheck(lambda: [{"tag_name": "v0.3.0-b3", "html_url": TAG_URL}], current="0.2.0-b2")
        check.start()
        check.wait(5)
        self.assertEqual(check.status(), {"state": "done", "available": True, "version": "0.3.0-b3", "url": TAG_URL})

    def test_offline_or_broken_answers_end_quietly(self) -> None:
        def offline():
            raise OSError("no network")
        for fetch in (offline, lambda: json.loads("not json"), lambda: None, lambda: 42):
            check = UpdateCheck(fetch)
            check.start()
            check.wait(5)
            self.assertEqual(check.status(), {"state": "done", "available": False})

    def test_the_check_runs_once_in_the_background(self) -> None:
        release = threading.Event()
        calls = []

        def slow():
            calls.append(1)
            release.wait(5)
            return []
        check = UpdateCheck(slow)
        check.start()
        check.start()
        # Still waiting on the network: the caller is answered at once.
        self.assertEqual(check.status()["state"], "checking")
        release.set()
        check.wait(5)
        check.start()
        self.assertEqual(calls, [1])
        self.assertEqual(check.status()["state"], "done")

    def test_a_missing_test_feed_is_just_no_update(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            with mock.patch.dict("os.environ", {"NEBULA_RELEASES_FEED": str(Path(temp_dir) / "none.json")}):
                check = UpdateCheck()
            with mock.patch.object(urllib.request, "urlopen") as urlopen:
                check.start()
                check.wait(5)
            urlopen.assert_not_called()
        self.assertEqual(check.status(), {"state": "done", "available": False})


class BridgeUpdateTests(BridgeTestCase):
    def test_the_screen_asks_and_gets_the_answer(self) -> None:
        check = UpdateCheck(lambda: [{"tag_name": "v99.0.0", "html_url": RELEASES_URL}])
        self.start_server(GameBridge(new_game_state(), self.save_path, updates=check))
        status, data = self.request("POST", "/updates", {"check": True})
        self.assertEqual(status, 200)
        self.assertIn(data["state"], ("checking", "done"))
        check.wait(5)
        status, data = self.request("POST", "/updates", {"check": True})
        self.assertEqual(data, {"state": "done", "available": True, "version": "99.0.0", "url": RELEASES_URL})
        # Asking changed nothing in the game.
        self.assertEqual(self.bridge.state.action_history, [])
        self.assertFalse(self.save_path.exists())

    def test_the_setting_off_never_starts_a_check(self) -> None:
        calls = []
        check = UpdateCheck(lambda: calls.append(1) or [])
        self.start_server(GameBridge(new_game_state(), self.save_path, updates=check))
        for body in ({"check": False}, {}, {"check": "yes"}, {"check": 1}):
            status, data = self.request("POST", "/updates", body)
            self.assertEqual((status, data), (200, {"state": "off", "available": False}))
        self.assertEqual(calls, [])

    def test_without_a_check_there_is_never_a_notice(self) -> None:
        self.start_server(GameBridge(new_game_state(), self.save_path))
        self.assertEqual(self.request("POST", "/updates", {"check": True})[1], {"state": "off", "available": False})
        self.assertEqual(self.request("GET", "/updates")[0], 405)


if __name__ == "__main__":
    unittest.main()
