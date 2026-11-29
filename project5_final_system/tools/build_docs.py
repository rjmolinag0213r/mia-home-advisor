"""Build docs/Final_Report.(md|docx) (<= 950 words) and docs/Slides.pptx from outputs/results.json."""
import json
import pathlib
import re

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Inches, Pt
from pptx import Presentation
from pptx.dml.color import RGBColor as PRGB
from pptx.util import Inches as PI
from pptx.util import Pt as PP

ROOT = pathlib.Path(__file__).resolve().parents[1]
R = json.loads((ROOT / "outputs" / "results.json").read_text(encoding="utf-8"))
C, N, S, G, RL, GEN = R["classic"], R["neural"], R["sequential"], R["graph"], R["rl"], R["generative"]
TEAM = "Group 4: Deemond Allbritton, Diana Gomez, Ricardo Molina Gonzalez, Rodrigo Betancourt · CAI 4510C Machine Intelligence · Dr. Martins Idahosa · Project 5 · December 2026"

REPORT = [
    ("title", "MIA Market Intelligence: An Integrated Machine-Learning System for South Florida Home Buyers"),
    ("sub", TEAM),
    ("h", "1. Abstract and Goals"),
    ("p", "We integrated five course projects into one system that helps a Miami-area buyer or buy-and-renovate investor. "
          "From real Redfin ZIP-level data it answers: will this ZIP be a fast market next quarter (median days on market "
          "≤ 75)? How many days will homes take to sell? Which other ZIPs fit buyers like me? It also learns a home-tour route "
          "that avoids flood-prone blocks. One orchestrator runs every stage, one API serves them, and every metric is logged."),
    ("h", "2. Data and Preprocessing"),
    ("p", "Redfin Housing Market Tracker: 6,525 rolling three-month windows for 204 ZIPs in Miami-Dade, Broward and Palm Beach "
          "(single-family, Oct 2023–Sep 2026). Features are 10 current indicators, four 3-month changes and county. The label "
          "uses the next non-overlapping window. We split by time (train 2024, validation mid-2025, test Mar–Apr 2026) with "
          "9-month purge gaps; imputation and scaling are fitted on training rows only. The graph (239 buyers, 1,736 edges) "
          "and the 5×5 gridworld are synthetic toy inputs, labeled as such."),
    ("h", "3. Methods"),
    ("p", "Classic: Logistic Regression, Random Forest and Ridge behind one fit/predict/proba adapter. Neural: an MLP with MC "
          "Dropout (30 passes) and temperature scaling. Sequential: LSTM and Transformer forecasters (12 months in, 3 out), "
          "with MC Dropout and split-conformal intervals; at L = 12, quadratic attention costs only 144 pairs. Generative: a "
          "VAE-style latent sampler (probabilistic PCA, a linear VAE) with a likelihood filter and per-class cap, tested at "
          "0/10/25% synthetic rows. Graph: Common Neighbors, Jaccard and Adamic–Adar link prediction. RL: tabular Q-learning "
          "(γ = 0.95, decaying ε and α). The orchestrator runs the DAG; FastAPI exposes four endpoints. Training used an "
          "NVIDIA RTX 5070 Ti."),
    ("h", "4. Results"),
    ("table", [["Component", "Key test result"],
               ["Logistic Regression", f"AUC {C['logistic_regression']['roc_auc']:.3f}, F1 {C['logistic_regression']['f1_macro']:.3f}"],
               ["Random Forest", f"AUC {C['random_forest']['roc_auc']:.3f}, F1 {C['random_forest']['f1_macro']:.3f}"],
               ["MLP + temperature", f"AUC {N['roc_auc']:.3f}, F1 {N['f1_macro']:.3f}, ECE {N['ece_raw']:.3f}→{N['ece']:.3f}"],
               ["Transformer forecast", f"MAE {S['transformer']['mae']:.1f} days, MASE {S['transformer']['mase']:.2f} "
                                        f"(naive {S['naive_last_value']['mase']:.2f})"],
               ["Augmentation 10% / 25%", f"ΔAUC {GEN['0.1']['delta_auc_vs_0']:+.3f} / {GEN['0.25']['delta_auc_vs_0']:+.3f}"],
               ["Adamic–Adar", f"Hit@5 {G['adamic_adar']['hit_at_k']:.3f} vs popularity {G['popularity']['hit_at_k']:.3f}"],
               ["Q-learning", f"optimal return reached at episode {RL['convergence_episode']}"]]),
    ("p", "The MLP gave the best accuracy, F1 and calibration; the Random Forest had a slightly higher AUC. Conformal widening "
          f"raised forecast-interval coverage from {S['transformer']['interval_coverage']:.2f} to "
          f"{S['transformer']['conformal_coverage']:.2f} (target 0.80). Neighborhood scorers found three times more held-out "
          "ZIPs than popularity. Q-learning was sensitive to α₀: 0.1 needed 271–478 episodes; 0.5–0.9 needed 12–123. "
          "Synthetic augmentation lowered AUC, a negative result we keep."),
    ("h", "5. MLOps and Ethics"),
    ("p", "Every run appends rows to outputs/run_log.csv: run id, UTC time, git commit, SHA-256 of data and config, seed, "
          "component, metric, latency, parameters and notes (232 rows, 78 runs). A PSI drift check, pinned dependencies, "
          "YAML configs, seed 42, a GitHub Actions workflow (ruff + 13 pytest tests) and six model cards complete the setup."),
    ("p", "Bias: Redfin covers ZIPs with enough sales, so thin markets are under-represented; strong 2024→2026 drift can "
          "mislead; synthetic rows can copy old patterns. Privacy: only aggregate ZIP data; synthetic rows and buyers are "
          "flagged and cannot be re-identified. Fair Housing: recommendations are framed as \"buyers with similar budgets\", "
          "never by who lives there. Safety: low-confidence predictions are sent to human review."),
    ("h", "6. Discussion and Limitations"),
    ("p", "Gains over the classic baseline are modest; drift matters more than model choice, so regular retraining and the "
          "drift check matter most. Monthly medians are noisy and series are short. The graph and gridworld are toys; real use "
          "would need real interaction data, flood maps and review."),
    ("h", "Appendix"),
    ("p", "Seed 42 · configs/*.yaml · run: python src/integration/orchestrate.py --stages all · full run log: "
          "outputs/run_log.csv · tables: docs/results_tables.md."),
    ("h", "References"),
    ("ref", "Gal, Y., & Ghahramani, Z. (2016). Dropout as a Bayesian approximation. ICML, 1050–1059."),
    ("ref", "Guo, C., Pleiss, G., Sun, Y., & Weinberger, K. Q. (2017). On calibration of modern neural networks. ICML, 1321–1330."),
    ("ref", "Hyndman, R. J., & Koehler, A. B. (2006). Another look at measures of forecast accuracy. International Journal of Forecasting, 22(4), 679–688."),
    ("ref", "Liben-Nowell, D., & Kleinberg, J. (2007). The link-prediction problem for social networks. JASIST, 58(7), 1019–1031."),
    ("ref", "Mitchell, M., et al. (2019). Model cards for model reporting. FAT* '19, 220–229."),
    ("ref", "Tipping, M. E., & Bishop, C. M. (1999). Probabilistic principal component analysis. JRSS B, 61(3), 611–622."),
]


def words(blocks):
    n = 0
    for kind, v in blocks:
        text = " ".join(" ".join(r) for r in v) if kind == "table" else v
        n += len(re.findall(r"\S+", text))
    return n


def build_report():
    total = words(REPORT)
    assert total <= 950, f"report is {total} words"
    md = []
    doc = Document()
    st = doc.styles["Normal"]
    st.font.name, st.font.size = "Calibri", Pt(11)
    for kind, v in REPORT:
        if kind == "title":
            md.append(f"# {v}")
            p = doc.add_heading(v, 0)
        elif kind == "sub":
            md.append(f"*{v}*")
            doc.add_paragraph(v).runs[0].italic = True
        elif kind == "h":
            md.append(f"\n## {v}")
            doc.add_heading(v, 1)
            if v.startswith("3."):
                doc.add_picture(str(ROOT / "docs" / "System_Diagram.png"), width=Inches(6.3))
                cap = doc.add_paragraph("Figure 1. System diagram (Data → Augment → Supervised → Sequential → Graph → RL; MLOps sidecar).")
                cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
                cap.runs[0].font.size = Pt(9)
        elif kind == "p":
            md.append(v)
            doc.add_paragraph(v)
        elif kind == "table":
            md.append("\n| " + " | ".join(v[0]) + " |\n|" + "---|" * len(v[0]))
            md += ["| " + " | ".join(r) + " |" for r in v[1:]]
            t = doc.add_table(rows=len(v), cols=len(v[0]))
            t.style = "Light Grid Accent 1"
            for i, row in enumerate(v):
                for j, cell in enumerate(row):
                    t.cell(i, j).text = cell
        elif kind == "ref":
            md.append(f"- {v}")
            p = doc.add_paragraph(v)
            p.paragraph_format.left_indent = Inches(0.5)
            p.paragraph_format.first_line_indent = Inches(-0.5)
    for name in ("rl_return_curve.png",):
        pass
    doc.save(ROOT / "docs" / "Final_Report.docx")
    (ROOT / "docs" / "Final_Report.md").write_text("\n\n".join(md) + f"\n\n*Word count: {total} (limit 950).*\n", encoding="utf-8")
    return total


BG, TEXT, MUTED, TEAL, PURPLE = PRGB(0x08, 0x07, 0x0D), PRGB(0xF5, 0xF3, 0xFF), PRGB(0xC4, 0xB5, 0xFD), PRGB(0x2D, 0xD4, 0xBF), PRGB(0xC0, 0x84, 0xFC)


def build_slides():
    prs = Presentation()
    prs.slide_width, prs.slide_height = PI(13.333), PI(7.5)
    blank = prs.slide_layouts[6]
    art = ROOT / "outputs" / "artifacts"

    def slide(title, eyebrow):
        s = prs.slides.add_slide(blank)
        s.background.fill.solid()
        s.background.fill.fore_color.rgb = BG
        tb = s.shapes.add_textbox(PI(0.6), PI(0.35), PI(12), PI(0.4)).text_frame
        tb.text = eyebrow.upper()
        tb.paragraphs[0].runs[0].font.size, tb.paragraphs[0].runs[0].font.color.rgb = PP(14), PURPLE
        tb.paragraphs[0].runs[0].font.bold = True
        tt = s.shapes.add_textbox(PI(0.6), PI(0.7), PI(12.1), PI(0.9)).text_frame
        tt.word_wrap = True
        tt.text = title
        r = tt.paragraphs[0].runs[0]
        r.font.size, r.font.bold, r.font.color.rgb = PP(30 if len(title) < 60 else 26), True, TEXT
        return s

    def bullets(s, items, x=0.6, y=1.8, w=6.0, h=5.0, size=18):
        tf = s.shapes.add_textbox(PI(x), PI(y), PI(w), PI(h)).text_frame
        tf.word_wrap = True
        for i, it in enumerate(items):
            p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
            p.text = "• " + it
            p.space_after = PP(8)
            for run in p.runs:
                run.font.size, run.font.color.rgb = PP(size), MUTED

    def pic(s, path, x, y, w=None, h=None):
        kw = {}
        if w:
            kw["width"] = PI(w)
        if h:
            kw["height"] = PI(h)
        s.shapes.add_picture(str(path), PI(x), PI(y), **kw)

    s = slide("MIA Market Intelligence: one ML system for Miami-area buyers", "Problem & data")
    bullets(s, ["Will a ZIP be a fast market next quarter (median days on market ≤ 75)?",
                "How many days will homes take to sell? Which ZIPs fit buyers like me?",
                "Real Redfin ZIP data: 6,525 windows, 204 ZIPs, Oct 2023–Sep 2026",
                "Time split with 9-month gaps: train 2024 · validate mid-2025 · test Mar–Apr 2026",
                "Synthetic toy inputs (clearly labeled): buyer→ZIP graph, 5×5 tour grid", TEAM], w=12)
    s = slide("Architecture", "Architecture & orchestration 1/2")
    pic(s, ROOT / "docs" / "System_Diagram.png", 1.2, 1.6, h=5.6)
    s = slide("One command runs the DAG; one API serves it", "Architecture & orchestration 2/2")
    bullets(s, ["orchestrate.py --stages all: config + seed → data → augment → classic → neural → sequential → graph → RL",
                "Every stage appends metrics to outputs/run_log.csv and saves models",
                "FastAPI: POST /predict/tabular · /recommend/{id} · /forecast/ts · GET /policy/gridworld",
                "Same calls as a CLI for the live demo; trained on an RTX 5070 Ti, runs on CPU too"], w=12)
    s = slide("Supervised and sequential results", "Results 1/2")
    bullets(s, [f"MLP + temperature: AUC {N['roc_auc']:.3f}, F1 {N['f1_macro']:.3f}, ECE {N['ece']:.3f} (best F1 + calibration)",
                f"Random Forest AUC {C['random_forest']['roc_auc']:.3f}; Logistic Regression {C['logistic_regression']['roc_auc']:.3f}",
                f"Transformer MASE {S['transformer']['mase']:.2f} vs naive {S['naive_last_value']['mase']:.2f}; LSTM {S['lstm']['mase']:.2f}",
                f"Interval coverage {S['transformer']['interval_coverage']:.2f} → {S['transformer']['conformal_coverage']:.2f} with conformal",
                f"Augmentation 10% / 25%: ΔAUC {GEN['0.1']['delta_auc_vs_0']:+.3f} / {GEN['0.25']['delta_auc_vs_0']:+.3f} (did not help)"], w=6.2, size=16)
    pic(s, art / "neural_reliability_diagram.png", 7.0, 1.6, h=2.8)
    pic(s, art / "sequential_forecasts.png", 6.8, 4.5, w=6.2)
    s = slide("Graph and RL results", "Results 2/2")
    bullets(s, [f"Adamic–Adar Hit@5 {G['adamic_adar']['hit_at_k']:.3f}, MAP@5 {G['adamic_adar']['map_at_k']:.3f}, coverage {G['adamic_adar']['coverage']:.2f}",
                f"Popularity baseline Hit@5 {G['popularity']['hit_at_k']:.3f}, coverage {G['popularity']['coverage']:.2f}",
                f"Q-learning reaches the optimal tour (return {RL['optimal_return']:.1f}) at episode {RL['convergence_episode']}",
                "α₀ = 0.1 needs 271–478 episodes; α₀ ≥ 0.5 needs 12–123"], w=5.6, size=16)
    pic(s, art / "graph_hit_at_k.png", 6.3, 1.6, h=2.7)
    pic(s, art / "rl_policy_heatmap.png", 6.3, 4.45, h=2.8)
    pic(s, art / "rl_return_curve.png", 9.2, 4.6, w=3.8)
    s = slide("MLOps and ethics", "MLOps & ethics")
    bullets(s, ["run_log.csv: run id, time, git commit, data + config SHA-256, seed, metric, latency, params (232 rows, 78 runs)",
                "Seeds, YAML configs, pinned requirements, PSI drift check, CI (ruff + 13 pytest tests), 6 model cards",
                "Bias: thin-market ZIPs missing, 2024→2026 drift (PSI up to 0.97), synthetic rows copy old patterns",
                "Privacy: aggregate ZIP data only; synthetic rows and buyers flagged",
                "Fair Housing: no demographics; never 'people like you'. Low-confidence → human review"], w=12, size=17)
    s = slide("Lessons learned and next steps", "Lessons")
    bullets(s, ["Drift mattered more than model choice: retrain often and watch PSI",
                "Honest negatives are results: augmentation and LSTM did not beat simpler options",
                "MC Dropout alone gave over-confident intervals; conformal calibration fixed coverage",
                "Next: monthly retraining job, real (consented) buyer interactions, FEMA flood data for routing"], w=12)
    s = slide("Live demo", "Demo")
    bullets(s, ["python src/integration/orchestrate.py --stages graph,rl",
                "uvicorn src.api.service:app --port 8600  → open /docs",
                "POST /predict/tabular {\"zip\": \"33127\"} · POST /forecast/ts {\"zip\": \"33127\"}",
                "POST /recommend/B0001?k=5 · GET /policy/gridworld"], w=12, size=20)
    prs.save(ROOT / "docs" / "Slides.pptx")
    return len(prs.slides)


if __name__ == "__main__":
    print("report words:", build_report())
    print("slides:", build_slides())
