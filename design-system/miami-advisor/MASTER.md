# Miami Real Estate Advisor — Master Design System (`ui-ux-pro-max`)

> **Design Paradigm:** Dark & Soft UI Evolution (`ui-ux-pro-max-skill`)  
> **Agent Presence Engine:** Semantic 2D Canvas Thought Orbs (`Jakubantalik/thinking-orbs`)  
> **Core Palette:** Deep Obsidian Black + Electric Amethyst Purple + Biscayne Coastal Mint-Teal (`#2DD4BF`)

---

## 1. Design Direction & Domain Rationale

1. **Purpose:** An institutional-grade, audit-first RAG advisor and data governance console for Miami-Dade County real estate buyers and compliance reviewers.
2. **Audience:** Home buyers seeking legally grounded answers and financial clarity, plus human auditors reviewing 7-gate ingestion pipelines, statutory diffs, and Fair Housing guardrails.
3. **Tone:** Refined, calm, tactile, authoritative, and transparent ("Dark Soft UI Evolution").
4. **Memorable Detail:** Live semantic **Thinking Orbs** rendered on HTML5 2D Canvas that physically morph their 3D dot-globe trajectories (`listening` → `searching` → `solving` → `composing`) in sync with the deterministic RAG + Audit pipeline stages.

---

## 2. Color Palette & Reasoning Profile

Early-2020s Neumorphism failed WCAG accessibility because low-contrast monochrome surfaces blurred boundaries and text. **Dark Soft UI Evolution** solves this by pairing deep obsidian-violet tactile surfaces (using subtle top-edge specular highlights and multi-layered ambient shadows) with high-contrast typography and a triadic jewel-tone accent system:

### Surface Hierarchy (Obsidian & Soft Carbon Violet)
| Token | Hex | Role |
|---|---|---|
| `--bg-canvas` | `#09080E` | Deep Obsidian root background |
| `--bg-surface-1` | `#110F1B` | Primary container / sidebar / panel surface |
| `--bg-surface-2` | `#181526` | Elevated card / chat bubble / metric tile surface |
| `--bg-surface-3` | `#221E35` | Interactive hover / tactile raised control surface |
| `--bg-inset` | `#07060B` | Recessed soft well for inputs, code diffs, and canvas stages |

### Accent Triad (Purple + Black + Biscayne Teal)
| Token | Hex | Contrast on `#110F1B` | Semantic Role |
|---|---|---|---|
| `--accent-purple` | `#8B5CF6` | 5.2:1 (AA) | Primary interactive brand, AI reasoning, active controls |
| `--accent-purple-soft` | `#B49BF8` | 8.1:1 (AAA) | High-legibility links, citation badges `[1]`, statute headers |
| `--accent-teal` | `#14B8A6` | 7.9:1 (AAA) | **Matching 3rd Color (Biscayne Mint-Teal):** Audited `PASS`, Tier 1 truth, grounded numbers, financial outputs |
| `--accent-teal-soft` | `#2DD4BF` | 10.4:1 (AAA) | Secondary Thinking Orb particles, verified badges, active metrics |
| `--accent-amber` | `#FBBF24` | 11.6:1 (AAA) | `FLAG` outcome, human review queue, staleness warnings |
| `--accent-rose` | `#FB7185` | 6.8:1 (AA+) | `FAIL` outcome, quarantine, Fair Housing / injection blocks |

### Typography Hierarchy (WCAG AA/AAA Enforced)
| Token | Hex | Contrast on `#110F1B` | Usage |
|---|---|---|---|
| `--text-primary` | `#F4F2FA` | 16.8:1 (AAA) | Headings, primary answers, metric values |
| `--text-secondary` | `#B6B0CB` | 8.9:1 (AAA) | Body copy, chunk excerpts, descriptions |
| `--text-muted` | `#7E7796` | 4.6:1 (AA) | Timestamps, hashes, secondary labels |

---

## 3. Soft UI Evolution — Elevation, Radii & Tactile Tokens

```css
:root {
  /* Concentric Border Radii: outer = inner + padding */
  --radius-xl: 20px;   /* Outer workspace panels */
  --radius-lg: 14px;   /* Cards, modals, chat containers */
  --radius-md: 10px;   /* Buttons, inputs, inner tiles */
  --radius-sm: 6px;    /* Badges, citation pills, tags */

  /* Multi-Layer Soft Shadows + Top Specular Rim (Dark Soft UI Evolution) */
  --shadow-soft-card:
    0 10px 28px -6px rgba(0, 0, 0, 0.65),
    0 2px 6px rgba(0, 0, 0, 0.45),
    inset 0 1px 0 rgba(255, 255, 255, 0.07);

  --shadow-soft-elevated:
    0 16px 36px -8px rgba(0, 0, 0, 0.78),
    0 4px 12px rgba(139, 92, 246, 0.14),
    inset 0 1px 0 rgba(255, 255, 255, 0.11);

  --shadow-soft-inset:
    inset 0 2px 6px rgba(0, 0, 0, 0.72),
    inset 0 1px 2px rgba(0, 0, 0, 0.55),
    0 1px 0 rgba(255, 255, 255, 0.04);

  /* Explicit Transition Scope (never transition: all) */
  --ease-out-soft: cubic-bezier(0.22, 1, 0.36, 1);
}
```

---

## 4. Thinking Orbs Specification (`Jakubantalik/thinking-orbs`)

Rendered via pure HTML5 2D `<canvas>` (`ui/static/thinking-orbs.js`) using 3D orthographic projection of a Fibonacci/latitude sphere with depth-sorted alpha and radius modulation:

| State | Visual Choreography | Trigger in Miami Advisor |
|---|---|---|
| `breathing` | Gentle spherical respiration with slow axial drift in amethyst & teal | Idle / Ready for buyer query |
| `listening` | Harmonic waveform ripples through latitude rings | User typing in chat input or editing parameters |
| `searching` | Luminous cyan-teal scan meridian sweeps across the dotted globe | Hybrid BM25 + Vector + Exact-citation lookup (`advisor/retrieval.py`) |
| `working` | Particles travel along tilted multi-axis orbital tracks | Running 7-Gate Data Audit Pipeline (`audit/pipeline.py`) |
| `solving` | Orbital bands scramble, converge, and lock into geometric alignment | Executing math/stats tools (`mortgage_payment`, `affordability`, `get_market_stats`) |
| `composing` | Soft multi-band ribbon undulates across the sphere | LLM drafting & Output Guardrail verification (`advisor/guardrails.py`) |
| `shaping` | Dot matrix morphs between sphere, torus ring, and octahedron lattice | Building Citation Graph & Statutory Diff synthesis (`storage/graph.py`) |

### Size Presets
- **`hero` (`64px`):** 140-dot matrix with dual-hue depth shading (Amethyst `#8B5CF6` front, Biscayne Teal `#2DD4BF` meridian/orbit highlights).
- **`avatar` (`36px`):** 76-dot matrix tuned for chat turn avatars and pipeline header cards.
- **`inline` (`20px`):** 32-dot matrix with boosted dot radius (`1.6px`) for inline trace pills.

---

## 5. Content States & Accessibility Contract

| State | UI Behavior |
|---|---|
| **Loading** | Active Thinking Orb with semantic state label (`Searching Ch. 718...`, `Solving Mortgage Math...`) and stable skeleton geometry |
| **Empty** | Clear explanation (e.g., "Review queue is clean — 0 flagged chunks") with one-click action ("Run Poisoned Demo Batch") |
| **Error** | Specific error banner with recovery action (e.g., "LLM API key not configured — running in Grounded Rules Mode" + button to open API Settings) |
| **Partial** | Shows promoted sources and marks pending manual downloads (`sources_local/`) with exact file path instructions |
| **Success** | Teal confirmation badge with audit log reference and next action |
| **Accessibility** | Minimum 4.5:1 contrast on all text, `tabular-nums` on all prices/rates/counters, `40x40px` minimum hit targets, `focus-visible` 2px purple/teal offset rings, and automatic `prefers-reduced-motion` static orb fallback |
