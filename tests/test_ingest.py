import os
os.environ["MIA_OFFLINE"] = "1"  # unit tests never call the real LLM / Google API
import tempfile
import unittest
from pathlib import Path

from ingest import chunk_tag, fetch, normalize

STATUTE_HTML = """<html><body><nav>Home | Search</nav><div>Last updated: October 1, 2026</div>
<div>The 2026 Florida Statutes</div>
<div><span>475.01 Definitions.—</span><div>(1) As used in this part, "broker" means a person who acts for another.</div></div>
<div><span>475.278 Authorized brokerage relationships.—</span><div>(1) TYPES.—A licensee may act as a transaction broker.</div>
<div>(2) SINGLE AGENT.—A single agent owes loyalty.</div></div></body></html>"""


class NormalizeTest(unittest.TestCase):
    def text(self, html=STATUTE_HTML):
        return normalize.normalize_text(normalize.html_to_text(html))

    def test_cosmetic_changes_keep_the_hash(self):
        changed = STATUTE_HTML.replace("October 1", "October 20").replace("Home | Search", "Menu")
        self.assertNotIn("Last updated", self.text())
        self.assertEqual(normalize.text_hash(self.text()), normalize.text_hash(self.text(changed)))

    def test_split_law_by_section(self):
        units = normalize.split_law(self.text())
        self.assertEqual([u["path"] for u in units], ["475.01", "475.278"])
        self.assertEqual(units[1]["title"], "Authorized brokerage relationships")

    def test_long_section_splits_by_subsection(self):
        body = "\n".join(f"({n}) " + "word " * 300 for n in range(1, 4))
        units = normalize.split_law("475.25 Discipline.—\n" + body)
        self.assertEqual([u["path"] for u in units], ["475.25(1)", "475.25(2)", "475.25(3)"])

    def test_rule_heading(self):
        units = normalize.split_law("61J2-10.025 Advertising.\n(1) All advertising must identify the brokerage.")
        self.assertEqual(units[0]["path"], "61J2-10.025")

    def test_parse_as_of(self):
        self.assertEqual(normalize.parse_as_of("The 2026 Florida Statutes"), "2026")
        self.assertEqual(normalize.parse_as_of("Report for September 2026"), "2026-09")
        self.assertEqual(normalize.parse_as_of("Rates as of October 22, 2026"), "2026-10-22")


class ChunkTest(unittest.TestCase):
    def test_chunks_carry_breadcrumb_and_metadata(self):
        source = {"id": "fl_statute_475", "name": "Ch. 475", "url": "https://example.test", "tier": 1, "category": "law",
                  "geo": "florida", "chunking": "by_subsection", "license": "public_domain", "numeric": False, "type": "html"}
        full, units, _ = fetch.extract(source, STATUTE_HTML.encode())
        chunks = chunk_tag.make_chunks(source, units, {"fetched_at": "2026-10-24T03:00:00Z"}, full, "none")
        self.assertEqual(chunks[1]["chunk_id"], "fl_statute_475::475.278::0")
        self.assertTrue(chunks[1]["text"].startswith("F.S. 475.278 — Authorized brokerage relationships"))
        self.assertEqual((chunks[1]["as_of"], chunks[1]["as_of_source"]), ("2026", "parsed"))


class RssTest(unittest.TestCase):
    def test_items_parsed_and_summary_capped(self):
        xml = (b"<rss><channel><item><title>Condo sales rise</title><description>&lt;p&gt;" + b"x" * 900
               + b"&lt;/p&gt;</description><link>https://example.test/a</link>"
               b"<pubDate>Thu, 22 Oct 2026 10:00:00 GMT</pubDate></item></channel></rss>")
        item = fetch.parse_rss(xml)[0]
        self.assertEqual(len(item["summary"]), fetch.RSS_SUMMARY_MAX)
        self.assertEqual((item["title"], item["published"]), ("Condo sales rise", "2026-10-22"))


class LocalCopyTest(unittest.TestCase):
    def test_local_path_is_read_instead_of_the_network(self):
        with tempfile.TemporaryDirectory() as tmp:
            page = Path(tmp) / "page.html"
            page.write_text(STATUTE_HTML, encoding="utf-8")
            source = {"id": "s", "name": "S", "url": "https://blocked.example.test", "type": "html",
                      "license": "public_domain", "chunking": "by_subsection", "local_path": str(page)}
            record, _, units = fetch.fetch_source(source, tmp)
        self.assertEqual((record["http_status"], record["content_type"], len(units)), (200, "text/html", 2))


if __name__ == "__main__":
    unittest.main()
