from pathlib import Path
import socket
import sys
import unittest
from unittest.mock import patch

from seed import annual_linktext, linktext


def text(raw):
    return linktext.entry_text({"raw": raw, "text": "unused", "links": []})[0]


class SentenceLinkTests(unittest.TestCase):
    def setUp(self):
        network = patch.object(socket.socket, "connect", side_effect=AssertionError("offline"))
        network.start()
        self.addCleanup(network.stop)

    def test_words_written_as_links_stay_in_the_sentence(self):
        cases = {
            "* Both hold a [http://a press conference] to [http://b announce it] on Monday.":
                "Both hold a press conference to announce it on Monday.",
            "* The report is online [http://a as a large PDF]": "The report is online as a large PDF",
            "* The filing is available on [http://a NPR.org ]": "The filing is available on NPR.org",
            "* [http://a Theresa Riggi] stabs her children.": "Theresa Riggi stabs her children.",
            "* Done (x). [http://a Later examination] of the evidence agrees.":
                "Done (x). Later examination of the evidence agrees.",
            "* First day of [http://a the Church (LDS)] [http://b 177th Conference]":
                "First day of the Church (LDS) 177th Conference",
            "* A man launches [http://a news.va], and posts.": "A man launches news.va, and posts.",
        }
        for raw, expected in cases.items():
            with self.subTest(raw=raw):
                self.assertEqual(expected, text(raw))

    def test_source_names_remain_citations(self):
        for raw in (
            "* Twenty die. [http://a BBC]",
            "* Twenty die. [http://a (BBC News)]",
            "* Twenty die ([http://a Reuters], [http://b AP]).",
            "* Jailed for ten years in Morocco [http://a BBC]",
            "* A patch exists [http://a Hexblog.com]. It works.",
            "* Twenty die. [http://a BBC] and [http://b IUPAC]",
            '* Twenty die. [http://a "Bus crash kills twenty"]',
            "* The singer dies at 78 [http://a singer dies (Contactmusic)]",
            "* Twenty die.<ref>[http://a A report]</ref>",
        ):
            with self.subTest(raw=raw):
                self.assertEqual((raw[2:], []), linktext.restore(raw[2:]))

    def test_templates_and_restored_labels_render_together(self):
        raw = "* A {{convert|3|km}} wall gets [http://a a new gate] today."
        self.assertEqual("A 3 km wall gets a new gate today.", text(raw))


class ProfileTests(unittest.TestCase):
    def test_successor_leaves_earlier_profiles_and_publication_toolchain_alone(self):
        from seed import annual_continuations

        self.assertEqual("annual-series-1.6", annual_linktext._engine.VERSION)
        self.assertEqual("annual-series-1.5", annual_continuations.VERSION)
        self.assertEqual("annual-series-1.5", annual_continuations._engine.VERSION)
        unverified = annual_linktext._labels._base
        self.assertEqual("annual-series-1.3", unverified.VERSION)
        for name in ("seed/linktext.py", "seed/plaintext.py", "seed/annual_linktext.py"):
            self.assertIn(name, annual_linktext._engine.INPUTS)
            self.assertNotIn("seed/linktext.py", annual_continuations._engine.INPUTS)


if __name__ == "__main__":
    unittest.main()
