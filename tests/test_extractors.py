"""Offline extractor tests using Scrapling Selector responses."""

from __future__ import annotations

import unittest

from scrapling.parser import Selector

from scraper.extractors import (
    discover_bihar_districts,
    extract_for_source,
    parse_date_iso,
)


class _DummyPage:
    def __init__(self, html: str, url: str) -> None:
        self.url = url
        self.body = html.encode("utf-8")
        self._sel = Selector(html)

    def css(self, query: str):
        return self._sel.css(query)


class TestExtractors(unittest.TestCase):
    def test_parse_date_iso(self) -> None:
        self.assertEqual(parse_date_iso("25/12/2026"), "2026-12-25")
        self.assertEqual(parse_date_iso("28-Dec-2026"), "2026-12-28")
        self.assertEqual(parse_date_iso("18/24-Dec-26/EIP/file.pdf"), "2026-12-24")
        self.assertEqual(parse_date_iso("POSTING ORDER NO. 778 DATED 13.05.2026_ENT SURGEON"), "2026-05-13")
        self.assertEqual(parse_date_iso("no date here"), "")

    def test_s3waas_table_extraction(self) -> None:
        html = """
        <table><tbody>
          <tr>
            <td>Mining Branch, Patna (Letter no.- 4991)</td>
            <td>Notice</td>
            <td>29/12/2026</td>
            <td><a href="https://cdn.s3waas.gov.in/uploads/2026/12/sample.pdf">View (3 MB)</a></td>
          </tr>
        </tbody></table>
        """
        page = _DummyPage(html, "https://patna.nic.in/notice_category/public-notice/")
        src = {
            "id": "dist_patna_public_notice",
            "name": "Patna District",
            "group": "bihar_districts",
            "extractor": "s3waas_table",
            "url": page.url,
            "district": "Patna",
        }
        recs = extract_for_source(page, src, max_items=10)
        self.assertEqual(len(recs), 1)
        self.assertEqual(recs[0].published_date, "2026-12-29")
        self.assertEqual(recs[0].file_ext, "pdf")
        self.assertEqual(recs[0].district, "Patna")

    def test_cm_press_release_extraction(self) -> None:
        html = """
        <table>
          <tr><th>Date</th><th>Description</th><th>View</th></tr>
          <tr>
            <td>28-Dec-2026</td>
            <td>बिहार में नई औद्योगिक नीति को स्वीकृति मिली</td>
            <td><a href="downloadrelease.aspx?id=11644">Download</a></td>
          </tr>
        </table>
        """
        page = _DummyPage(html, "https://cm.bihar.gov.in/users/preessrelease.aspx")
        src = {
            "id": "bihar_cm_press",
            "name": "CM Secretariat",
            "group": "bihar_apex",
            "extractor": "cm_press_release",
            "url": page.url,
        }
        recs = extract_for_source(page, src, max_items=10)
        self.assertEqual(len(recs), 1)
        self.assertEqual(recs[0].published_date, "2026-12-28")
        self.assertEqual(recs[0].language, "hi")
        self.assertIn("downloadrelease.aspx?id=11644", recs[0].url)

    def test_bihar_cms_downloadfile_extraction_without_network(self) -> None:
        html = """
        <html><head></head><body>
          <a href="javascript:void(0);"
             onclick="downloadFile('18/24-Dec-26/EIP/EIP_ANNOUNCEMENT/HOME_PAGE/123/order.pdf','CitizenHome.html?Download');">
             Education Department Order regarding High Court CWJC
          </a>
        </body></html>
        """
        page = _DummyPage(html, "https://state.bihar.gov.in/educationbihar/CitizenHome.html")
        src = {
            "id": "bihar_education",
            "name": "Education Dept",
            "group": "bihar_departments",
            "extractor": "bihar_cms",
            "url": page.url,
        }
        recs = extract_for_source(page, src, max_items=10, max_cms_resolves=0)
        self.assertEqual(len(recs), 1)
        self.assertEqual(recs[0].published_date, "2026-12-24")
        self.assertEqual(recs[0].file_ext, "pdf")
        self.assertIn("order.pdf", recs[0].url)

    def test_pib_index_extraction(self) -> None:
        html = """
        <div>
          <a href="/PressReleaseDetail.aspx?PRID=2356289">New railway line approved for Darbhanga, Bihar</a>
          <a href="/PressReleaseDetail.aspx?PRID=2356290">Maritime summit opens in Kochi</a>
        </div>
        """
        page = _DummyPage(html, "https://www.pib.gov.in/indexd.aspx?reg=3&lang=1")
        src = {
            "id": "pib_india_en",
            "name": "PIB India",
            "group": "central_gov",
            "extractor": "pib_index",
            "url": page.url,
        }
        recs = extract_for_source(page, src, max_items=10)
        self.assertEqual(len(recs), 2)
        self.assertTrue(recs[0].url.startswith("https://www.pib.gov.in/PressReleaseDetail.aspx"))

    def test_district_discovery_fallback(self) -> None:
        fallback = [{"name": "Patna", "url": "https://patna.nic.in"}]
        self.assertEqual(discover_bihar_districts(None, fallback), fallback)


if __name__ == "__main__":
    unittest.main()
