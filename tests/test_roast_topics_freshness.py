"""
tests/test_roast_topics_freshness.py - Regression test suite for live roast topics freshness and deduplication.
"""

import unittest
from tools.trending_roast_topics import (
    format_headline_to_telugu_roast,
    normalize_topic_for_dedup,
    fetch_live_trending_roast_topics,
)


class TestRoastTopicsFreshness(unittest.TestCase):

    def test_blacklist_filters_outdated_contestants_and_noise(self):
        """Verify that past season contestants, glamour galleries, and non-cinema news are rejected."""
        noisy_headlines = [
            "Bigg Boss Telugu 10: శివ్ బిగ్‌బాస్ టైటిల్ గెలవాలని.. మోకాళ్లపై తిరుమల శ్రీవారి కొండ ఎక్కిన ప్రియాంక.....",
            "క్యూట్‌గా దీపిక పిల్లి.. బుల్లిగౌనులో కిరాక్ సీత.. అందంగా సిరి పోజులు",
            "Ball Tampering: సాండ్‌పేపర్‌ వివాదంలో అసలు నిజం బయటకు రాదా? ప్యాట్ కమిన్స్‌కు బెన్ స్టోక్స్ మద్దతు",
            "రామాయణ సినిమాకి ఆస్కార్ నామినేషన్ దక్కే అవకాశం",
            "శోభా శెట్టి బిగ్ బాస్ 7 ఎక్స్పీరియన్స్",
            "డిమాన్ పవన్, రీతూ చౌదరి వివాదం",
        ]
        for h in noisy_headlines:
            fmt = format_headline_to_telugu_roast(h)
            self.assertIsNone(fmt, f"Expected '{h}' to be filtered out by blacklist, but got: {fmt}")

    def test_genuine_week_12_headlines_pass(self):
        """Verify that genuine Season 10 Week 12 events pass classification."""
        valid_headlines = [
            "బిగ్ బాస్ 10: 12వ వారం నామినేషన్స్‌లో వర్షిణి ముఖంపై కాఫీ పోసిన సుధీర్",
            "Bigg Boss Telugu 10: ముకేష్ పూల్ టాస్క్‌లో దేబ్జాని బట్టలు పడేసిన గొడవ.. త్రిగుణ్ ఫైర్",
            "Bigg Boss Telugu 10 Week 12 Voting: ఓటింగ్‌లో టాప్‌లో త్రిగుణ్, ముకేష్.. డేంజర్ జోన్‌లో నరేష్",
        ]
        for h in valid_headlines:
            fmt = format_headline_to_telugu_roast(h)
            self.assertIsNotNone(fmt, f"Expected '{h}' to pass, but got None")
            self.assertEqual(fmt["category"], "bb10")

    def test_topic_stem_normalization_dedup(self):
        """Verify that prefix variations of the same event normalize to the identical stem."""
        t1 = "బిగ్ బాస్ 10 తాజా రచ్చ రోస్ట్: శివ్ బిగ్‌బాస్ టైటిల్ గెలవాలని మోకాళ్లపై తిరుమల కొండ ఎక్కిన ప్రియాంక"
        t2 = "బిగ్ బాస్ 10 లైవ్ రచ్చ రోస్ట్: శివ్ బిగ్‌బాస్ టైటిల్ గెలవాలని మోకాళ్లపై తిరుమల కొండ ఎక్కిన ప్రియాంక"
        norm1 = normalize_topic_for_dedup(t1)
        norm2 = normalize_topic_for_dedup(t2)
        self.assertEqual(norm1, norm2)
        self.assertIn("తిరుమల", norm1)
        self.assertIn("ప్రియాంక", norm1)


if __name__ == "__main__":
    unittest.main()
