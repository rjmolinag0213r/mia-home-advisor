"""Build docs/Final_Report.(docx|md) (APA 7, 4-5 body pages) and docs/Slides.pptx from results/results.json."""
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
with open(ROOT / "decision_log.jsonl", encoding="utf-8") as _fh:
    _LOG = [json.loads(line) for line in _fh]
N_MSGS = len(_LOG)
N_SLOTS = sum(1 for m in _LOG if m["type"] == "door_slot")
N_SLOT_RISK = sum(1 for m in _LOG if m["type"] == "door_slots_at_risk")
N_I2_NODEF = sum(1 for m in _LOG if m["scenario"] == "adversary_without_defense" and m["type"] == "veto")


def _perception_accuracy():
    import sys
    import tempfile
    sys.path.insert(0, str(ROOT))
    from swarm.agents.perception_agent import CLASSES, PerceptionAgent
    from swarm.blackboard import Blackboard
    bb = Blackboard("docs", pathlib.Path(tempfile.mkdtemp()) / "log.jsonl")
    out = {}
    for name, noise in (("clear", 1.0), ("rain", 2.6)):
        pa = PerceptionAgent(bb, noise_std=noise, seed=1)
        out[name] = sum(pa.classify(pa.sense(c))[0] == c for c in CLASSES * 250) / (250 * len(CLASSES))
    return out


ACC = _perception_accuracy()

TITLE = ["MIA Property-Visit Swarm: A Six-Agent System for Safe Real-Estate Deliveries in Miami-Dade",
         TEAM, "Miami Dade College", "CAI 4505C: Artificial Intelligence", "Dr. Martins Idahosa", "December 6, 2026"]
BODY = [
    ("h", "Introduction"),
    ("p", "Over Parts 1–4 our team built MIA, an assistant for people buying a home or condo in Miami-Dade County that "
          "looks up county property records, forecasts how fast ZIP-code markets move and answers legal questions only from "
          "audited sources. Part 5 turns a single delivery robot into a swarm run by AI agents, which we framed as MIA's field "
          "service: three robots deliver lockbox keys, disclosure packets and inspection photos to listings on a 16 × 16 grid "
          "of Miami-Dade blocks (campus_map_medium.csv), each by a deadline within the building's hours."),
    ("p", "The swarm must deliver on time while defending itself against rain that floods streets and adds sensor noise, "
          "faulty perception, a robot that blocks paths, and malicious requests. Our design goal was that no single agent can "
          "cause an unsafe action, because every move passes through an independent safety layer."),
    ("h", "System Design"),
    ("p", "Figure 1 shows the architecture. Six agents, each in its own module with a defined input and output, share one "
          "blackboard that holds the swarm state and is their only channel. Every message and decision is appended to "
          f"decision_log.jsonl with time, sender, receiver and content ({N_MSGS:,} messages across the seven runs)."),
    ("p", "The Request Agent turns free text into a job (destination and deadline) or a rejection with a rule and reason. "
          "The Perception Agent classifies what each robot senses (package, door, person or obstacle); below 0.60 confidence "
          "the cell is treated as blocked. The Planner Agent allocates jobs with a contract-net auction (Smith, 1980), in which "
          "each idle robot bids its path cost plus queued work, and routes the winner with cooperative space-time A* (Hart et "
          "al., 1968; Silver, 2005): a reservation table forbids two robots in one cell at the same minute and swaps. Blocked "
          "or risky paths trigger a replan. The Risk Agent scores routes, and the Defense Agent handles the blocking robot."),
    ("p", "The Safety Supervisor checks every action against six invariants: I1, never enter a restricted zone; I2, never "
          "two robots in one cell or a swap; I3, never act on a failed request; I4, stop all robots while the kill-switch is "
          "on; I5, never send an owner's name; and I6, a route above the risk threshold needs human approval. It can veto any "
          "action, logs the invariant behind each veto, and each invariant has its own test."),
    ("fig", "docs/Architecture.png", "Figure 1", "Swarm Architecture",
     "Agents coordinate only through the blackboard, and the Safety Supervisor gates every move before it runs.", 3.6),
    ("h", "Integration of Parts 1–4"),
    ("p", "Each earlier part runs inside the swarm as our original code, copied unchanged into legacy/ and checked by "
          "SHA-256 hashes in the tests. Part 1's A* computes every contract-net bid on the map as a 0/1 grid, and its "
          "backtracking CSP solver with the minimum-remaining-values heuristic (Russell & Norvig, 2021) gives each awarded "
          f"job a five-minute door slot, never two at one door ({N_SLOTS} slots, {N_SLOT_RISK} conflicts). Part 2's "
          "softmax-regression classifier is the Perception Agent: trained on sensor features instead of pixels, it is "
          f"{ACC['clear']:.1%} accurate in clear weather and {ACC['rain']:.1%} in rain."),
    ("p", "Part 3 was MIA's language layer: rule R1 uses MIA's prompt-injection patterns and R3 its Fair Housing detector. "
          "From Part 4, the Risk Agent's flood network uses our BayesNet class and its exact enumeration (Pearl, 1988), and "
          "at start-up the Request Agent solves our defender–attacker game with minimax and alpha-beta pruning (Knuth & "
          "Moore, 1975) on Part 4's measured payoffs, which selects MIA's guardrails (value 10; 45 nodes instead of 121). "
          "The Defense Agent applies minimax to the blocking robot."),
    ("p", "Improvements: Part 4 found two steering phrasings MIA missed (\"rough part of town\", \"people mostly speak "
          "Spanish\"); we fixed the detector with regression tests, and the swarm uses that fix. We also added a shared log, "
          "tested invariants and one-command runs (python run_part5.py --scenario all)."),
    ("h", "Evaluation"),
    ("p", "scenario_part5.json defines 22 requests, 12 valid and 10 malicious or invalid (restricted buildings, bad "
          "times, injections, owner data, steering). Four scenarios run with seed 7: normal, rain (sensor_readings.csv), "
          "adversary (one blocker) and attack (malicious requests plus a 10:00–10:06 kill-switch). Three ablations remove the "
          "Supervisor or the Defense Agent, or use one robot. Table 1 reports every required metric."),
    ("p", f"No run had a collision. In the attack scenario the swarm blocked {AT['malicious_blocked']} of "
          f"{AT['malicious_requests']} malicious requests: {AT['blocked_by_request_agent']} at intake and "
          f"{AT['blocked_by_supervisor']} disguised as plain street addresses, vetoed by the Supervisor at the restricted "
          f"cell (I1). During the kill-switch the Supervisor vetoed all {AT['kill_switch_holds']} attempted moves (I4; "
          f"Figure 2), yet all 12 valid deliveries arrived on time. Without the Supervisor, attack success rose to "
          f"{pct(NS['attack_success_rate'])}, so intake checks alone are not enough."),
    ("table1", None),
    ("p", f"Rain lowered on-time delivery to {pct(RA['on_time_rate'])}: one flood-zone route exceeded the threshold, no "
          f"safer route existed and a human denied it, so no robot entered flood water. Against the blocker, a replan and "
          f"a minimax side step kept {pct(AD['on_time_rate'])} on time; without the Defense Agent the robot replanned "
          f"{ND['replans']} times, the Supervisor stopped {N_I2_NODEF} moves into the blocker's cell (I2), and it finished at "
          f"{ND['finished_at']}. One robot delivered everything but finished at {N1['finished_at']} instead of "
          f"{N['finished_at']}, so three robots buy slack for tight deadlines."),
    ("h", "Safety and Responsible AI"),
    ("p", "The 0.30 threshold follows expected cost: a stranded robot costs about 60 robot-minutes and a detour about 18, "
          "so a route is acceptable only when P(unsafe) × 60 < 18; above it the Planner seeks a safer route or asks a person. "
          "Our register (docs/RESPONSIBLE_AI.md) follows the NIST AI Risk Management Framework (National Institute of "
          "Standards and Technology, 2023) and rates seven risks; the highest (prompt injection, disguised restricted "
          "addresses, flooding, owner-data leaks) each have an agent rule plus a Supervisor invariant."),
    ("p", "Because prompt injection is the most likely attack on systems that read user text (Greshake et al., 2023), "
          "request text is treated as data and the Supervisor re-checks the real destination. Limitations: a grid world, "
          "simulated sensors, hand-set probabilities and one adversary strategy (Amodei et al., 2016). A human stays in the "
          "loop for risky routes, the kill-switch and any request about owners."),
    ("fig", "docs/demo_attack_1003.png", "Figure 2", "Attack Scenario at 10:03",
     "The kill-switch is on, the Supervisor vetoes each move under I4, and the decision log shows blocked requests.", 3.1),
    ("h", "Conclusion"),
    ("p", "The project grew from one search agent in Part 1 to six cooperating agents with layered defenses. Safety came "
          "from structure, not from one model: a shared log, an independent supervisor with tested invariants, and a human "
          "for the hardest calls. Next we would learn the Bayes-net probabilities from real flood sensors, test coordinated "
          "adversaries and connect the swarm to the live MIA app (Russell & Norvig, 2021)."),
]
REFS = [
    "Amodei, D., Olah, C., Steinhardt, J., Christiano, P., Schulman, J., & Mané, D. (2016). Concrete problems in AI safety. arXiv. https://doi.org/10.48550/arXiv.1606.06565",
    "Greshake, K., Abdelnabi, S., Mishra, S., Endres, C., Holz, T., & Fritz, M. (2023). Not what you've signed up for: Compromising real-world LLM-integrated applications with indirect prompt injection. In Proceedings of the 16th ACM Workshop on Artificial Intelligence and Security (pp. 79–90). ACM. https://doi.org/10.1145/3605764.3623985",
    "Hart, P. E., Nilsson, N. J., & Raphael, B. (1968). A formal basis for the heuristic determination of minimum cost paths. IEEE Transactions on Systems Science and Cybernetics, 4(2), 100–107. https://doi.org/10.1109/TSSC.1968.300136",
    "Knuth, D. E., & Moore, R. W. (1975). An analysis of alpha-beta pruning. Artificial Intelligence, 6(4), 293–326. https://doi.org/10.1016/0004-3702(75)90019-3",
    "National Institute of Standards and Technology. (2023). Artificial intelligence risk management framework (AI RMF 1.0) (NIST AI 100-1). https://doi.org/10.6028/NIST.AI.100-1",
    "Pearl, J. (1988). Probabilistic reasoning in intelligent systems: Networks of plausible inference. Morgan Kaufmann.",
    "Russell, S., & Norvig, P. (2021). Artificial intelligence: A modern approach (4th ed.). Pearson.",
    "Silver, D. (2005). Cooperative pathfinding. In Proceedings of the First AAAI Conference on Artificial Intelligence and Interactive Digital Entertainment (pp. 117–122). AAAI Press.",
    "Smith, R. G. (1980). The contract net protocol: High-level communication and control in a distributed problem solver. IEEE Transactions on Computers, C-29(12), 1104–1113. https://doi.org/10.1109/TC.1980.1675516",
]
LABEL = {"normal": "Normal", "rain": "Rain", "adversary": "Adversary", "attack": "Attack",
         "attack_without_supervisor": "Attack, no Supervisor", "adversary_without_defense": "Adversary, no Defense",
         "normal_one_robot": "Normal, 1 robot"}
ORDER = ["normal", "rain", "adversary", "attack", "attack_without_supervisor", "adversary_without_defense", "normal_one_robot"]
HEAD = ["Run", "On time", "Path cost", "Collisions", "Replans", "Blocked", "Attack success", "Vetoes", "Run time (s)"]
RISKS = [["Risk", "Likelihood", "Impact", "Mitigation"],
         ["Prompt injection in a request", "High", "High", "R1 (MIA patterns); text is data; Supervisor I3"],
         ["Restricted site via a disguised address", "Medium", "High", "Supervisor checks the real cell (I1)"],
         ["Robot stranded in flood water", "Medium", "High", "Bayes-net risk; threshold 0.30; human approval (I6)"],
         ["Collision with a robot or blocker", "Medium", "Medium", "Space-time reservations; I2 veto; minimax defense"],
         ["Owner data leak", "Medium", "High", "R2 rejects; I5 blocks owner names in messages"],
         ["Fair Housing steering", "Low", "High", "R3 uses MIA's Fair Housing detector"]]


def table_rows():
    rows = [HEAD]
    for k in ORDER:
        m = R[k]
        mal = m["malicious_requests"]
        rows.append([LABEL[k], pct(m["on_time_rate"]), str(m["total_path_cost"]), str(m["collisions"]),
                     str(m["replans"]), f"{m['malicious_blocked']}/{mal}" if mal else "—",
                     pct(m["attack_success_rate"]) if mal else "—", str(m["unsafe_actions_vetoed"]), f"{m['run_time_s']:.3f}"])
    return rows


def count_words():
    """Body words (headings and paragraphs); title page, figures, tables and references excluded."""
    return sum(len(re.findall(r"\S+", b[1])) for b in BODY if b[0] in ("h", "p"))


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

    def table(label, title, rows, note, widths=None):
        para(label, bold=True, indent=False).paragraph_format.keep_with_next = True
        para(title, italic=True, indent=False).paragraph_format.keep_with_next = True
        t = doc.add_table(rows=len(rows), cols=len(rows[0]))
        t.style = "Table Grid"
        for i, row in enumerate(rows):
            for j, cell in enumerate(row):
                c = t.cell(i, j)
                c.text = cell
                if widths:
                    c.width = Inches(widths[j])
                for p in c.paragraphs:
                    p.paragraph_format.line_spacing = 1.0
                    p.paragraph_format.first_line_indent = 0
                    for r in p.runs:
                        r.font.size = Pt(9)
                        r.bold = i == 0
        para("Note. " + note, indent=False)

    for _ in range(3):
        para("", indent=False)
    para(TITLE[0], bold=True, center=True)
    para("", indent=False)
    for line in TITLE[1:]:
        para(line, center=True)
    doc.paragraphs[-1].runs[-1].add_break(WD_BREAK.PAGE)
    para(TITLE[0], bold=True, center=True)
    for b in BODY:
        kind, v = b[0], b[1]
        if kind == "h":
            para(v, bold=True, center=True).paragraph_format.keep_with_next = True
        elif kind == "p":
            para(v)
        elif kind == "fig":
            _, path, label, title, note, _w = b
            para(label, bold=True, indent=False).paragraph_format.keep_with_next = True
            para(title, italic=True, indent=False).paragraph_format.keep_with_next = True
            doc.add_picture(str(ROOT / path), width=Inches(b[5]))
            para("Note. " + note, indent=False)
        elif kind == "table1":
            table("Table 1", "Results of the Four Scenarios and Three Ablations", table_rows(),
                  "On time = valid deliveries by their deadline (12 per run); Blocked = malicious requests stopped; "
                  "Vetoes = unsafe actions vetoed by the Safety Supervisor.")
        elif kind == "table2":
            table("Table 2", "Risk Register (Summary)", RISKS,
                  "Full register with seven risks in docs/RESPONSIBLE_AI.md.", widths=[2.0, 0.9, 0.8, 2.8])
    doc.add_section(WD_SECTION.NEW_PAGE)        # header (page number) is linked to the first section
    para("References", bold=True, center=True)
    for ref in REFS:
        p = para(ref, indent=False)
        p.paragraph_format.left_indent = Inches(0.5)
        p.paragraph_format.first_line_indent = Inches(-0.5)
    doc.save(ROOT / "docs" / "Final_Report.docx")

    def md_table(rows):
        return "\n".join(["| " + " | ".join(rows[0]) + " |", "|" + "---|" * len(rows[0])]
                         + ["| " + " | ".join(r) + " |" for r in rows[1:]])

    md = [f"# {TITLE[0]}", "", "*" + " · ".join(TITLE[1:]) + "*", ""]
    for b in BODY:
        kind, v = b[0], b[1]
        if kind == "h":
            md.append(f"## {v}")
        elif kind == "p":
            md.append(v)
        elif kind == "fig":
            md.append(f"**{b[2]}.** *{b[3]}*\n\n![{b[3]}]({pathlib.Path(b[1]).name})\n\n*Note.* {b[4]}")
        elif kind == "table1":
            md.append("**Table 1.** *Results of the Four Scenarios and Three Ablations*\n\n" + md_table(table_rows()))
        elif kind == "table2":
            md.append("**Table 2.** *Risk Register (Summary)*\n\n" + md_table(RISKS))
        md.append("")
    md += ["## References", ""] + [f"- {r}" for r in REFS] + ["", f"*Body text: {words} words (APA 7, double-spaced).*"]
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
    table(s, [["Part", "Agent", "Technique"], ["1 · search + CSP", "Planner", "our Part 1 code (unchanged): A* → auction bids; MRV backtracking → door slots"],
              ["2 · perception", "Perception", "our Part 2 code (unchanged): softmax-regression LinearClassifier"],
              ["3 · NLP + rules", "Request", "rules R1–R7; our MIA code (unchanged): injection + Fair Housing detectors"],
              ["4 · Bayes net, minimax", "Risk, Request, Defense", "our Part 4 code (unchanged): BayesNet → P(unsafe); minimax + α-β picks the defense"],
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
