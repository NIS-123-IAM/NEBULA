"""The license files a playtest build ships (licenses/), and "Built with Llama"."""

import re
import unittest
from pathlib import Path

from game.credits import BUILT_WITH, credits

LICENSES = Path(__file__).resolve().parent.parent / "licenses"


def words(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


class LicenseFileTests(unittest.TestCase):
    def test_the_llama_license_and_its_use_policy_are_shipped(self) -> None:
        text = (LICENSES / "LLAMA-3.2-LICENSE.txt").read_text(encoding="utf-8")
        self.assertIn("LLAMA 3.2 COMMUNITY LICENSE AGREEMENT", text)
        self.assertIn("Acceptable Use Policy", text)

    def test_the_notice_file_holds_the_exact_attribution_the_license_asks_for(self) -> None:
        license_text = words((LICENSES / "LLAMA-3.2-LICENSE.txt").read_text(encoding="utf-8"))
        required = re.search(r"“(Llama 3\.2 is licensed under .*?Reserved\.)”", license_text).group(1)
        notice = words((LICENSES / "NOTICE.txt").read_text(encoding="utf-8"))
        self.assertEqual(notice, required)

    def test_ollamas_mit_license_is_shipped(self) -> None:
        text = (LICENSES / "OLLAMA-LICENSE.txt").read_text(encoding="utf-8")
        self.assertTrue(text.startswith("MIT License"))
        self.assertIn("Copyright (c) Ollama", text)

    def test_built_with_llama_is_in_the_ending_credits(self) -> None:
        self.assertEqual(BUILT_WITH, "Built with Llama")
        self.assertEqual(credits()["built_with"], BUILT_WITH)
        license_text = (LICENSES / "LLAMA-3.2-LICENSE.txt").read_text(encoding="utf-8")
        self.assertIn(f"“{BUILT_WITH}”", license_text)


if __name__ == "__main__":
    unittest.main()
