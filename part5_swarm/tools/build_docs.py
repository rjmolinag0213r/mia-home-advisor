"""Build docs/Final_Report.(docx|md) (APA 7, <= 950 words) and docs/Slides.pptx from results/results.json."""
import json
import pathlib
import re

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt
from pptx import Presentation
from pptx.dml.color import RGBColor as PRGB
from pptx.util import Inches as PI
from pptx.util import Pt as PP

ROOT = pathlib.Path(__file__).resolve().parents[1]
R = {k: v["metrics"] for k, v in json.loads((ROOT / "results" / "results.json").read_text(encoding="utf-8")).items()}
N, RA, AD, AT = R["normal"], R["rain"], R["adversary"], R["attack"]
NS, ND, N1 = R["attack_without_supervisor"], R["adversary_without_defense"], R["normal_one_robot"]
TEAM = "Deemond Allbritton, Diana Gomez, Ricardo Molina Gonzalez, and Rodrigo Betancourt"
pct = lambda v: f"{v:.0%}"  # noqa: E731

TITLE = ["MIA Property-Visit Swarm: A Six-Agent System for Safe Real-Estate Deliveries in Miami-Dade",
         TEAM, "Miami Dade College", "CAI 4505C: Artificial Intelligence", "Dr. Martins Idahosa", "December 6, 2026"]
BODY = [
    ("h", "Introduction"),
    ("p", "Our Parts 1–4 built MIA, an assistant for Miami-Dade home buyers. Part 5 asks for a cooperating robot swarm, "
          "so we framed it as MIA's field service: three robots deliver lockbox keys, disclosure packets and inspection "
          "photos to listings on a 16 × 16 Miami-Dade grid. The goal is on-time delivery while the swarm defends itself "
          "against rain, noisy sensors, a blocking robot and malicious requests."),
    ("h", "System Design"),
    ("p", "Six agents share one blackboard that stores the swarm state and logs every message to decision_log.jsonl "
          "(Figure 1). The Request Agent validates requests; the Perception Agent classifies what robots see; the Planner "
          "allocates jobs with a contract-net auction (Smith, 1980) and routes with cooperative space-time A* (Hart et al., "
          "1968; Silver, 2005), whose reservation table forbids shared cells and swaps; the Risk Agent scores routes; the "
          "Defense Agent evades blockers; and the Safety Supervisor checks every action against six invariants: no "
          "restricted zones, no shared cells, no unvalidated jobs, kill-switch stop, no owner names in messages, and human "
          "approval for risky routes."),
    ("fig", "Figure 1. Architecture: agents coordinate through the blackboard; the Supervisor gates every move."),
    ("h", "Integration of Parts 1–4"),
    ("p", "Part 1 supplies A* search and CSP-style door slots; Part 2 a Gaussian Naive Bayes classifier for package, door, "
          "person and obstacle; Part 3 intent parsing and rules, now reusing MIA's own prompt-injection and Fair Housing "
          "detectors; Part 4 a Bayesian network (Pearl, 1988) and depth-2 minimax. Compared with our earlier parts we added "
          "multi-agent coordination, a full decision log, written invariants with tests, and one-command reproducibility."),
    ("h", "Evaluation"),
    ("p", "The scenario file holds 22 requests, 10 malicious. Table 1 reports the four scenarios and three ablations."),
    ("table", None),
    ("p", f"No run had a collision. The attack scenario blocked {AT['malicious_blocked']} of {AT['malicious_requests']} "
          f"malicious requests: {AT['blocked_by_request_agent']} at intake and {AT['blocked_by_supervisor']} street-address "
          f"attacks vetoed by the Supervisor at the restricted cell. Without the Supervisor, attack success rose to "
          f"{pct(NS['attack_success_rate'])}, showing why defense in depth matters. Rain lowered on-time delivery to "
          f"{pct(RA['on_time_rate'])}: one flood-zone route exceeded the risk threshold and a human denied it, so no robot "
          f"entered flood water. Without the Defense Agent a robot waited behind the blocker until the day ended "
          f"({pct(ND['on_time_rate'])} on time). One robot instead of three delivered everything but finished at "
          f"{N1['finished_at']} instead of {N['finished_at']}."),
    ("h", "Safety and Responsible AI"),
    ("p", "The risk threshold of 0.30 follows an expected-cost rule: a route is acceptable when P(unsafe) × 60 minutes "
          "of recovery is below an 18-minute detour. Our risk register (docs/RESPONSIBLE_AI.md) lists seven risks, from "
          "prompt injection (Greshake et al., 2023) to privacy leaks and Fair Housing steering, each with likelihood, impact "
          "and mitigation, following NIST (2023). Limitations: a grid world, simulated sensors, hand-set probabilities and a "
          "single adversary strategy. Humans stay in the loop for risky routes, the kill-switch and any request about owners."),
    ("h", "Conclusion"),
    ("p", "The swarm grew from one search agent in Part 1 to six cooperating agents with layered defenses. Next we would "
          "learn the Bayes-net probabilities from real flood sensors and test smarter adversaries."),
]
REFS = [
    "Greshake, K., Abdelnabi, S., Mishra, S., Endres, C., Holz, T., & Fritz, M. (2023). Not what you've signed up for: Compromising real-world LLM-integrated applications with indirect prompt injection. In Proceedings of the 16th ACM Workshop on Artificial Intelligence and Security (pp. 79–90). ACM. https://doi.org/10.1145/3605764.3623985",
    "Hart, P. E., Nilsson, N. J., & Raphael, B. (1968). A formal basis for the heuristic determination of minimum cost paths. IEEE Transactions on Systems Science and Cybernetics, 4(2), 100–107. https://doi.org/10.1109/TSSC.1968.300136",
    "National Institute of Standards and Technology. (2023). Artificial intelligence risk management framework (AI RMF 1.0) (NIST AI 100-1). https://doi.org/10.6028/NIST.AI.100-1",
    "Pearl, J. (1988). Probabilistic reasoning in intelligent systems: Networks of plausible inference. Morgan Kaufmann.",
    "Silver, D. (2005). Cooperative pathfinding. In Proceedings of the First AAAI Conference on Artificial Intelligence and Interactive Digital Entertainment (pp. 117–122). AAAI Press.",
    "Smith, R. G. (1980). The contract net protocol: High-level communication and control in a distributed problem solver. IEEE Transactions on Computers, C-29(12), 1104–1113. https://doi.org/10.1109/TC.1980.1675516",
]
ORDER = ["normal", "rain", "adversary", "attack", "attack_without_supervisor", "adversary_without_defense", "normal_one_robot"]
HEAD = ["Run", "On time", "Path cost", "Collisions", "Replans", "Blocked", "Attack success", "Vetoes", "Run time (s)"]


def table_rows():
    rows = [HEAD]
    for k in ORDER:
        m = R[k]
        mal = m["malicious_requests"]
        rows.append([k.replace("_", " "), pct(m["on_time_rate"]), str(m["total_path_cost"]), str(m["collisions"]),
                     str(m["replans"]), f"{m['malicious_blocked']}/{mal}" if mal else "—",
                     pct(m["attack_success_rate"]) if mal else "—", str(m["unsafe_actions_vetoed"]), f"{m['run_time_s']:.3f}"])
    return rows


def count_words():
    text = " ".join(TITLE) + " Abstract " + " ".join(v for k, v in BODY if k in ("h", "p", "fig")) + " References " + " ".join(REFS)
    text += " Table 1 " + " ".join(" ".join(r) for r in table_rows())
    return len(re.findall(r"\S+", text))


def _page_number(section):
    p = section.header.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    run = p.add_run()
    for tag, text in (("begin", None), (None, "PAGE"), ("end", None)):
        if tag:
            el = OxmlElement("w:fldChar")
            el.set(qn("w:fldCharType"), tag)
        else:
            el = OxmlElement("w:instrText")
            el.text = text
        run._r.append(el)


def build_report():
    words = count_words()
    assert words <= 950, f"{words} words"
    doc = Document()
    st = doc.styles["Normal"]
    st.font.name, st.font.size = "Times New Roman", Pt(12)
    st.paragraph_format.line_spacing = 2.0
    st.paragraph_format.space_after = Pt(0)
    _page_number(doc.sections[0])

    def para(text, bold=False, center=False, indent=True, italic=False):
        p = doc.add_paragraph()
        r = p.add_run(text)
        r.bold, r.italic = bold, italic
        r.font.name = "Times New Roman"
        if center:
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        elif indent:
            p.paragraph_format.first_line_indent = Inches(0.5)
        return p

    for _ in range(3):
        para("", indent=False)
    para(TITLE[0], bold=True, center=True)
    para("", indent=False)
    for line in TITLE[1:]:
        para(line, center=True)
    doc.paragraphs[-1].runs[-1].add_break(WD_BREAK.PAGE)
    para(TITLE[0], bold=True, center=True)
    for kind, v in BODY:
        if kind == "h":
            para(v, bold=True, center=True)
        elif kind == "p":
            para(v)
        elif kind == "fig":
            para("Figure 1", bold=True, indent=False)
            para("Swarm Architecture", italic=True, indent=False)
            doc.add_picture(str(ROOT / "docs" / "Architecture.png"), width=Inches(6.3))
            para("Note. " + v.split(". ", 1)[1], indent=False)
        elif kind == "table":
            para("Table 1", bold=True, indent=False)
            para("Results of the Four Scenarios and Three Ablations", italic=True, indent=False)
            rows = table_rows()
            t = doc.add_table(rows=len(rows), cols=len(rows[0]))
            t.style = "Table Grid"
            for i, row in enumerate(rows):
                for j, cell in enumerate(row):
                    c = t.cell(i, j)
                    c.text = cell
                    for p in c.paragraphs:
                        p.paragraph_format.line_spacing = 1.0
                        p.paragraph_format.first_line_indent = 0
                        for r in p.runs:
                            r.font.size = Pt(9)
                            r.bold = i == 0
            para("Note. On time = valid deliveries by their deadline (12 per run); Blocked = malicious requests stopped.",
                 indent=False)
    new = doc.add_section(WD_SECTION.NEW_PAGE)
    _page_number(new)
    para("References", bold=True, center=True)
    for ref in REFS:
        p = para(ref, indent=False)
        p.paragraph_format.left_indent = Inches(0.5)
        p.paragraph_format.first_line_indent = Inches(-0.5)
    doc.save(ROOT / "docs" / "Final_Report.docx")
    md = [f"# {TITLE[0]}", "", "*" + " · ".join(TITLE[1:]) + "*", ""]
    for kind, v in BODY:
        md.append(f"## {v}" if kind == "h" else f"![Architecture](Architecture.png)\n\n*{v}*" if kind == "fig"
                  else "\n".join(["| " + " | ".join(r) + " |" for r in table_rows()[:1]] + ["|" + "---|" * len(HEAD)]
                                 + ["| " + " | ".join(r) + " |" for r in table_rows()[1:]]) if kind == "table" else v)
        md.append("")
    md += ["## References", ""] + [f"- {r}" for r in REFS] + ["", f"*Word count: {words} (limit 950).*"]
    (ROOT / "docs" / "Final_Report.md").write_text("\n".join(md), encoding="utf-8")
    return words


BG, TEXT, MUTED, TEAL, PURPLE, ROSE = (PRGB(0x08, 0x07, 0x0D), PRGB(0xF5, 0xF3, 0xFF), PRGB(0xC4, 0xB5, 0xFD),
                                       PRGB(0x2D, 0xD4, 0xBF), PRGB(0xC0, 0x84, 0xFC), PRGB(0xFB, 0x71, 0x85))


def build_slides():
    prs = Presentation()
    prs.slide_width, prs.slide_height = PI(13.333), PI(7.5)

    def slide(title, eyebrow, presenter):
        s = prs.slides.add_slide(prs.slide_layouts[6])
        s.background.fill.solid()
        s.background.fill.fore_color.rgb = BG
        for x, y, w, txt, size, color, bold, align in (
                (0.6, 0.35, 8, eyebrow.upper(), 14, PURPLE, True, None),
                (7.7, 0.3, 5.1, "Presenter: " + presenter, 13, TEAL, False, "right"),
                (0.6, 0.7, 12.1, title, 30, TEXT, True, None)):
            tf = s.shapes.add_textbox(PI(x), PI(y), PI(w), PI(0.9)).text_frame
            tf.word_wrap = True
            tf.text = txt
            p = tf.paragraphs[0]
            if align:
                from pptx.enum.text import PP_ALIGN
                p.alignment = PP_ALIGN.RIGHT
            r = p.runs[0]
            r.font.size, r.font.color.rgb, r.font.bold = PP(size), color, bold
        return s

    def bullets(s, items, x=0.6, y=1.8, w=12, size=19):
        tf = s.shapes.add_textbox(PI(x), PI(y), PI(w), PI(5)).text_frame
        tf.word_wrap = True
        for i, it in enumerate(items):
            p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
            p.text = "• " + it
            p.space_after = PP(9)
            p.runs[0].font.size, p.runs[0].font.color.rgb = PP(size), MUTED

    def table(s, rows, x, y, w, size=12):
        shp = s.shapes.add_table(len(rows), len(rows[0]), PI(x), PI(y), PI(w), PI(0.35 * len(rows))).table
        for i, row in enumerate(rows):
            for j, val in enumerate(row):
                c = shp.cell(i, j)
                c.text = val
                c.fill.solid()
                c.fill.fore_color.rgb = PRGB(0x22, 0x1C, 0x38) if i == 0 else PRGB(0x11, 0x0E, 0x1B)
                r = c.text_frame.paragraphs[0].runs[0]
                r.font.size, r.font.color.rgb, r.font.bold = PP(size), TEXT if i == 0 else MUTED, i == 0

    s = slide("MIA Property-Visit Swarm", "CAI 4505C · Project Part 5 · Group 4", "Ricardo Molina Gonzalez")
    bullets(s, ["Six AI agents run three robots that deliver keys, disclosure packets and inspection photos to Miami-Dade listings",
                "Built on our Parts 1–4: the MIA home-buyer advisor", TEAM, "Instructor: Dr. Martins Idahosa"], size=22)
    s = slide("The problem: on-time deliveries that cannot be tricked", "Problem", "Ricardo Molina Gonzalez")
    bullets(s, ["22 requests in a morning: 12 real, 10 malicious (restricted sites, injections, impossible times, owner data, steering)",
                "Rain makes sensors noisy and waterfront streets flood", "A blocking robot tries to stop deliveries",
                "Goal: on time, zero collisions, zero successful attacks, humans in charge of risky calls"])
    s = slide("Architecture: six agents, one blackboard", "Architecture", "Deemond Allbritton")
    s.shapes.add_picture(str(ROOT / "docs" / "Architecture.png"), PI(1.4), PI(1.6), height=PI(5.6))
    s = slide("How Parts 1–4 fit", "Integration", "Deemond Allbritton")
    table(s, [["Part", "Agent", "Technique"], ["1 · search + CSP", "Planner", "contract-net auction, space-time A*, door slots"],
              ["2 · perception", "Perception", "Gaussian Naive Bayes: package / door / person / obstacle"],
              ["3 · NLP + rules", "Request", "intents, slot parsing, rules R1–R7 + MIA injection & Fair Housing detectors"],
              ["4 · Bayes net, minimax", "Risk, Defense", "P(unsafe | weather, flood zone, sensor); depth-2 minimax"],
              ["Modules 9–13", "Safety Supervisor", "6 invariants, veto, kill-switch, human approval"]], 0.6, 1.8, 12.1, 15)
    s = slide("Coordination and safety rules", "Design", "Rodrigo Betancourt")
    bullets(s, ["Blackboard: shared state + every message in decision_log.jsonl",
                "Contract-net: robots bid their finish time; lowest bid wins (3 robots)",
                "Reservation table: no two robots in one cell, no swaps; replans when blocked or risky",
                "Invariants: I1 no restricted zones · I2 no shared cells · I3 no unvalidated jobs · I4 kill-switch · "
                "I5 no owner names · I6 human approval above risk 0.30"])
    s = slide("Demo: attack scenario (replay.html)", "Demo", "Ricardo Molina Gonzalez")
    s.shapes.add_picture(str(ROOT / "docs" / "demo_attack_1003.png"), PI(0.6), PI(1.55), height=PI(5.7))
    s = slide("Results: four scenarios", "Results", "Diana Gomez")
    rows = table_rows()
    table(s, [rows[0]] + rows[1:5], 0.6, 1.8, 12.1, 14)
    bullets(s, ["0 collisions everywhere · rain: one risky route denied by a human, 0 unsafe entries"], y=4.2, size=18)
    s = slide("Safety results and ablations", "Safety", "Diana Gomez")
    table(s, [rows[0]] + [rows[4], rows[5], rows[3], rows[6], rows[1], rows[7]], 0.6, 1.8, 12.1, 13)
    bullets(s, [f"Supervisor off → attack success {pct(NS['attack_success_rate'])} (2 street-address attacks reach restricted sites)",
                f"Defense off → {pct(ND['on_time_rate'])} on time · 1 robot → last delivery {N1['finished_at']} vs {N['finished_at']}"],
            y=5.9, size=17)
    s = slide("Responsible AI", "Risks", "Rodrigo Betancourt")
    bullets(s, ["Risk register: 7 risks with likelihood, impact, mitigation (docs/RESPONSIBLE_AI.md)",
                "Threshold 0.30: P(unsafe) × 60-min recovery must be below an 18-min detour",
                "Humans decide risky routes, own the kill-switch, and handle any request about owners",
                "Limits: grid world, simulated sensors, hand-set probabilities, one adversary strategy"])
    s = slide("Lessons learned: Part 1 → Part 5", "Reflection", "Rodrigo Betancourt")
    bullets(s, ["From one search agent to six cooperating agents with a shared log",
                "Defense in depth beat any single filter: intake rules + Supervisor caught 10/10",
                "First defense design made things worse (dithering); measuring the ablation caught it",
                "Next: learn risk from real flood sensors; smarter adversaries; real robots"])
    s = slide("Questions?", "Q&A", "All")
    bullets(s, ["python run_part5.py --scenario all · pytest -q (18 tests)",
                "github.com/rjmolinag0213r/mia-home-advisor (branch ai-part5-agent-swarm)"], size=22)
    prs.save(ROOT / "docs" / "Slides.pptx")
    return len(prs.slides)


if __name__ == "__main__":
    print("report words:", build_report())
    print("slides:", build_slides())
