import unittest

from dl_generator.psd_scanner import DEFAULT_SIDE_ALIASES, _is_side_named


class ScannerMatcherTests(unittest.TestCase):
    def test_matches_typo_reverce(self) -> None:
        self.assertTrue(_is_side_named("Reverce Side", "back", DEFAULT_SIDE_ALIASES))

    def test_matches_front(self) -> None:
        self.assertTrue(_is_side_named("Front Side", "front", DEFAULT_SIDE_ALIASES))


if __name__ == "__main__":
    unittest.main()
