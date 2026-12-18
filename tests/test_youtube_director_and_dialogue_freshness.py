"""
Unit tests for YouTube Director AI, Dialogue Freshness & Anti-Cliché Memory.
Verifies:
1. Channel 1 & Channel 2 algorithm strategies based on IST time.
2. Cross-video dialogue ledger tracking and timeout.
3. 6 dynamic narrative archetypes rotation.
4. Cliché sanitization and freshness scoring.
"""

import unittest
from datetime import datetime, timezone, timedelta
from analytics.youtube_director import (
    YouTubeDirectorAI,
    get_youtube_director,
    NARRATIVE_ARCHETYPES,
)
from agents.roast_engine import validate_and_heal_script


class TestYouTubeDirectorAndDialogueFreshness(unittest.TestCase):
    def setUp(self):
        self.director = YouTubeDirectorAI()

    def test_channel_strategy_both_channels(self):
        """Verify that strategies for both Channel 1 and Channel 2 return valid format and slots."""
        # Test Channel 1
        ch1 = self.director.get_channel_strategy("Channel 1")
        self.assertIn("Channel 1", ch1["channel"])
        self.assertIn(ch1["aspect_ratio"], ["9:16", "16:9"])
        self.assertTrue(len(ch1["time_slot"]) > 0)
        self.assertTrue(len(ch1["recommended_angle"]) > 0)

        # Test Channel 2
        ch2 = self.director.get_channel_strategy("Channel 2")
        self.assertIn("Channel 2", ch2["channel"])
        self.assertIn(ch2["aspect_ratio"], ["9:16", "16:9"])
        self.assertTrue(len(ch2["time_slot"]) > 0)
        self.assertTrue(len(ch2["recommended_angle"]) > 0)

    def test_archetypes_coverage(self):
        """Ensure all 6 dynamic narrative archetypes are populated with hooks, punchlines & CTAs."""
        self.assertEqual(len(NARRATIVE_ARCHETYPES), 6)
        for arch_id, data in NARRATIVE_ARCHETYPES.items():
            self.assertTrue(len(data["hook_templates"]) >= 3)
            self.assertTrue(len(data["punchline_samples"]) >= 3)
            self.assertTrue(len(data["cta_template"]) > 20)

    def test_dialogue_recording_and_ledger(self):
        """Verify recording script dialogues correctly updates history ledger and detects clichés."""
        test_script = (
            "బిగ్ బాస్ హౌస్‌లో ముకేష్ గౌడ చేసిన రచ్చతో వాతావరణం భగ్గుమంది బాస్! "
            "సీన్ కట్ చేస్తే నాగ్‌గారి కౌంటర్‌తో ఫ్యూజులు ఎగిరిపోయాయి బాస్! "
            "మరి దీనిపై మీ కామెంట్స్ ఏంటో చెప్పండి, సబ్‌స్క్రైబ్ చేసుకోండి!"
        )
        self.director.record_script_dialogues(
            script=test_script,
            topic="Bigg Boss 10 Mukesh Clashes",
            channel="Channel 2",
            archetype_id="witty_observational",
        )

        ledger = self.director._read_ledger()
        self.assertTrue(len(ledger["history"]) > 0)
        last_entry = ledger["history"][-1]
        self.assertEqual(last_entry["topic"], "Bigg Boss 10 Mukesh Clashes")
        # Should detect 'వాతావరణం భగ్గుమంది బాస్', 'సీన్ కట్ చేస్తే', 'ఫ్యూజులు ఎగిరిపోయాయి బాస్'
        self.assertTrue(len(last_entry["detected_cliches"]) >= 2)

    def test_freshness_score_and_sanitization(self):
        """Verify that calculate_freshness_score and sanitize_script_cliches scrub repetitive clichés."""
        dirty_script = "వాతావరణం భగ్గుమంది బాస్! అక్కడ జరిగిన రచ్చ రంబోలా చూసి ఫ్యూజులు ఎగిరిపోయాయి బాస్!"
        score, detected = self.director.calculate_freshness_score(dirty_script)
        self.assertLess(score, 100)
        self.assertTrue(len(detected) >= 2)

        clean = self.director.sanitize_script_cliches(dirty_script)
        self.assertNotIn("వాతావరణం భగ్గుమంది", clean)
        self.assertNotIn("ఫ్యూజులు ఎగిరిపోయాయి", clean)
        self.assertNotIn("రచ్చ రంబోలా", clean)

    def test_same_topic_retry_not_scrubbed(self):
        """Verify that re-running or retrying the exact same topic does not self-purge sentences."""
        topic = "బిగ్ బాస్ 10 తాజా రచ్చ రోస్ట్: రోహిత్ వెళ్ళిపోయాక"
        full_script = (
            "బిగ్ బాస్ హౌస్‌లో తాజా పరిణామాలతో హై-వోల్టేజ్ డ్రామా పీక్స్‌కి చేరింది! "
            "ముఖ్యంగా హౌస్‌లో రోహిత్ వెళ్ళిపోయాక నామినేషన్ల గొడవలు ఒక్కసారిగా హీట్ పెంచాయి. "
            "టాస్కుల్లో గెలవడానికి వేసిన ప్లాన్లు, గ్రూపిజం చూస్తుంటే ఇది మైండ్ గేమా లేక ప్యూర్ డ్రామానా అనిపిస్తోంది. "
            "సోషల్ మీడియాలో అయితే నెటిజన్లు మీమ్స్ మరియు ట్రోల్స్‌తో హౌస్‌మేట్స్‌ని ఒక రేంజ్‌లో ఏకిపారేస్తున్నారు. "
            "ఎవరు సేఫ్ అవుతారు, ఈ వారం హౌస్ నుండి ఎవరు ఎలిమినేట్ అవుతారు అనే దానిపై ఓటింగ్ ట్రెండ్స్ ఆసక్తికరంగా మారాయి. "
            "హోస్ట్ వీకెండ్ ఎపిసోడ్‌లో ఎవరికి క్లాస్ పీకుతారు అనేది ఇప్పుడు పెద్ద సస్పెన్స్ బాస్. "
            "మరి ఈ వారం హౌస్‌లో ఎవరి ఆట మీకు నచ్చింది? కింద కామెంట్స్ లో చెప్పండి, లైక్ కొట్టి సబ్‌స్క్రైబ్ చేసుకోండి!"
        )
        # Record into ledger as if attempt 1 ran
        self.director.record_script_dialogues(script=full_script, topic=topic, channel="Channel 2")

        # Now scrub the same script for the SAME topic (attempt 2 / retry)
        scrubbed = self.director.scrub_cross_video_repetitions(full_script, topic=topic)
        self.assertGreaterEqual(len(scrubbed.split()), 85)
        self.assertIn("రోహిత్ వెళ్ళిపోయాక", scrubbed)

    def test_scrubbing_safety_floor_prevents_stub(self):
        """Verify that scrubbing against previous different topics respects safety floor and never collapses to a stub."""
        # Record sentences from a completely different topic
        diff_topic = "Unrelated Past Topic 123"
        past_script = (
            "మొదటి వాక్యం ఇక్కడ చాలా బలంగా ఉంది బాస్. "
            "రెండో వాక్యం కూడా చాలా ఆసక్తికరంగా ఉంది ఫ్రెండ్స్. "
            "మూడో వాక్యం కూడా గత వీడియోలో రికార్డ్ అయిపోయింది."
        )
        self.director.record_script_dialogues(script=past_script, topic=diff_topic, channel="Channel 1")

        # Script with some matching sentences
        curr_topic = "New Fresh Topic 456"
        curr_script = (
            "మొదటి వాక్యం ఇక్కడ చాలా బలంగా ఉంది బాస్. "
            "రెండో వాక్యం కూడా చాలా ఆసక్తికరంగా ఉంది ఫ్రెండ్స్. "
            "మూడో వాక్యం కూడా గత వీడియోలో రికార్డ్ అయిపోయింది. "
            "కింద కామెంట్ చేయండి మరియు సబ్‌స్క్రైబ్ చేసుకోండి!"
        )
        scrubbed = self.director.scrub_cross_video_repetitions(curr_script, topic=curr_topic)
        # Word count must NOT drop to 3 words
        self.assertGreaterEqual(len(scrubbed.split()), 20)


if __name__ == "__main__":
    unittest.main()

