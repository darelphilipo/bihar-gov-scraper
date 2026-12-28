"""Unit tests for strict Bihar-only relevance classification."""

from __future__ import annotations

import unittest

from scraper.bihar_filter import BiharRelevanceFilter


class TestBiharRelevanceFilter(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.f = BiharRelevanceFilter()

    def test_central_gov_bihar_english_kept(self) -> None:
        keep, score, terms, district = self.f.evaluate(
            title="Cabinet approves new Greenfield airport project in Bihta, Patna",
            source_group="central_gov",
        )
        self.assertTrue(keep)
        self.assertGreaterEqual(score, 3)
        self.assertEqual(district, "Patna")
        self.assertTrue(any("Patna" in t for t in terms))

    def test_central_gov_bihar_hindi_kept(self) -> None:
        keep, score, terms, district = self.f.evaluate(
            title="केंद्र सरकार ने बिहार में दरभंगा एम्स के लिए नई राशि स्वीकृत की",
            source_group="central_gov",
        )
        self.assertTrue(keep)
        self.assertGreaterEqual(score, 5)
        self.assertEqual(district, "Darbhanga")

    def test_central_gov_unrelated_state_rejected(self) -> None:
        keep, score, _terms, _district = self.f.evaluate(
            title="PRESIDENT OF INDIA to visit Uttarakhand and Odisha from December 29 to January 2",
            source_group="central_gov",
        )
        self.assertFalse(keep)
        self.assertEqual(score, 0)

    def test_aurangabad_maharashtra_rejected(self) -> None:
        keep, _score, _terms, _district = self.f.evaluate(
            title="Industrial corridor expansion in Aurangabad, Maharashtra approved",
            source_group="central_gov",
        )
        self.assertFalse(keep)

    def test_aurangabad_alone_without_bihar_cue_rejected(self) -> None:
        keep, _score, _terms, _district = self.f.evaluate(
            title="New railway siding inaugurated in Aurangabad",
            source_group="central_gov",
        )
        self.assertFalse(keep)

    def test_aurangabad_with_bihar_cue_kept(self) -> None:
        keep, _score, _terms, district = self.f.evaluate(
            title="NH-19 widening package in Aurangabad, Bihar sanctioned",
            source_group="central_gov",
        )
        self.assertTrue(keep)
        self.assertEqual(district, "Aurangabad")

    def test_bihar_native_portal_always_kept(self) -> None:
        keep, score, _terms, _district = self.f.evaluate(
            title="Office Order No. 1234 regarding holiday schedule",
            source_group="bihar_departments",
        )
        self.assertTrue(keep)
        self.assertGreaterEqual(score, 5)


if __name__ == "__main__":
    unittest.main()
