"""Chat answers render as clean text, not raw markdown (ui/static/chat-format.js, run with Node).

Fix 2026-11-29: Gemini answers use ### headings, * bullets, nested lists, 1. lists, *italics* and ---
dividers; the old formatter only handled **bold** and "- " lists, so buyers saw raw # and * symbols.
The fixtures below are real answers from the live app.
"""
import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

FORMATTER = Path(__file__).resolve().parents[1] / "ui" / "static" / "chat-format.js"
NODE = shutil.which("node")

CLOSING_COSTS = (
    "When buying a condominium in Miami-Dade County, closing costs generally fall into several distinct categories. "
    "*(Note: The Florida Bar pamphlet [1] and FAR/BAR contract [2] excerpts referenced below are sample demo data).*\n\n"
    "### 1. Title and Closing Charges (Miami-Dade Regional Custom)\n"
    "* **Owner's Title Insurance Policy & Title Search:** the **buyer pays for the Owner's Policy** [2]. \n"
    "* **Settlement / Closing Fee:** Paid to the title company [1].\n\n"
    "### 2. Financing & Lender Fees (If Obtaining a Mortgage)\n"
    "If you are financing your purchase, typical lender charges include [1]:\n"
    "* **Loan Origination & Underwriting Fees:** Charged by your lender.\n"
)
MILESTONE = (
    "Under Florida Statute § 553.899(3)(a), your condominium building needs a milestone inspection if [3]:\n\n"
    "1. **Height:** The building is **three habitable stories or more in height** [3].\n"
    "2. **Age:** The building has reached **30 years of age** [3].\n\n"
    "---\n\n"
    "### Key Deadlines and Rules\n\n"
    "* **Initial Statutory Deadlines:**\n"
    "  * Buildings that reached 30 years before July 1, 2022, by December 31, 2024 [3].\n"
    "  * Buildings reaching 30 years after July 1, 2022, by December 31, 2025 [3].\n"
    "* **Local Enforcement Notice:** owners are notified within **14 days** [1].\n"
)


def render(text: str) -> str:
    script = (f"const f = require({json.dumps(str(FORMATTER))});"
              "const t = require('fs').readFileSync(0, 'utf8');"
              "process.stdout.write(f.render(t, n => '<cite>' + n + '</cite>'));")
    out = subprocess.run([NODE, "-e", script], input=text, capture_output=True, text=True, encoding="utf-8", check=True)
    return out.stdout


def visible_text(html: str) -> str:
    return re.sub(r"<[^>]+>", " ", html)


@unittest.skipUnless(NODE, "Node.js is not installed")
class TestChatFormat(unittest.TestCase):
    def test_no_raw_markdown_symbols_reach_the_buyer(self):
        for answer in (CLOSING_COSTS, MILESTONE):
            html = render(answer)
            text = visible_text(html)
            self.assertNotIn("**", text)
            self.assertNotIn("###", text)
            self.assertNotRegex(text, r"(^|\s)[*#](\s|$)")      # no stray bullet or heading markers
            self.assertNotIn("---", text)

    def test_structure_becomes_real_html(self):
        html = render(CLOSING_COSTS)
        self.assertEqual(html.count('<h4 class="msg-heading">'), 2)
        self.assertIn("<ul><li><strong>Owner&#39;s Title Insurance Policy &amp; Title Search:</strong>", html)
        self.assertIn("<em>(Note:", html)
        self.assertIn("<cite>2</cite>", html)                     # citations still become chips
        html = render(MILESTONE)
        self.assertIn("<ol><li><strong>Height:</strong>", html)
        self.assertIn('<hr class="msg-rule"/>', html)
        self.assertRegex(html, r"<li><strong>Initial Statutory Deadlines:</strong><ul><li>Buildings")   # nested list
        self.assertEqual(html.count("<ul>"), html.count("</ul>"))
        self.assertEqual(html.count("<li>"), html.count("</li>"))

    def test_model_text_cannot_inject_html_or_scripts(self):
        html = render("<script>alert(1)</script> <img src=x onerror=alert(1)> [click](javascript:alert(1)) "
                      "[Florida Bar](https://www.floridabar.org)")
        self.assertNotIn("<script", html)
        self.assertNotIn("<img", html)
        self.assertNotIn('href="javascript', html)
        self.assertIn('<a href="https://www.floridabar.org" target="_blank" rel="noopener noreferrer">Florida Bar</a>', html)

    def test_plain_answers_stay_plain_paragraphs(self):
        self.assertEqual(render("Line one.\nLine two.\n\nNew paragraph."),
                         "<p>Line one.<br/>Line two.</p><p>New paragraph.</p>")


if __name__ == "__main__":
    unittest.main()
