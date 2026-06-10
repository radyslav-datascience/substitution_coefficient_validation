<h1 align="center">Substitution Coefficient Validation</h1>

<p align="center">
  Three independent studies probing the statistical properties of drug substitution coefficients:<br>
  cross-dataset stability, distribution structure, and minimum data requirements per drug.
</p>

<p align="center">
  <a href="https://lomanov.dev"><img src="https://img.shields.io/badge/🌐%20lomanov.dev-visit-0a9396?style=flat" alt="lomanov.dev"></a>
  <img src="https://img.shields.io/badge/python-3.13-blue?logo=python&logoColor=white" alt="Python 3.13">
  <img src="https://img.shields.io/badge/scipy-1.16-orange" alt="scipy">
  <img src="https://img.shields.io/badge/studies-3%20%2B%20extension-blueviolet" alt="3+1 Studies">
  <img src="https://img.shields.io/badge/drugs-386%20SKU-informational" alt="386 SKU">
  <img src="https://img.shields.io/badge/license-All%20Rights%20Reserved-red" alt="License">
</p>

---

<p align="center">
  <img src="study_01_cross_study_validation/results/charts/scatter_correlations.png"
       alt="Cross-study pairwise correlation of drug substitution coefficients. Pearson r ≥ 0.997 across all 9 comparisons."
       width="820">
</p>

<p align="center">
  <em>Pairwise correlation of median substitution coefficients across 3 independent datasets (SP1 / SP3 / SP4)<br>
  and 3 exclusive coverage ranges. Pearson r ≥ 0.997 in all 9 comparisons — zero degradation by coverage level.</em>
</p>

---

## Key Findings

- **Study 01:** Coefficients are a market property, not a dataset artifact — Pearson r ≥ 0.9969 in all 9 pairwise comparisons across 3 coverage tiers; mean deviation of median < 2%; no selection bias detected
- **Study 02:** Median drug requires **50 markets** for reliable type classification; 71.5% of drugs are UNIMODAL (one stable coefficient), 23.3% are SPREAD (segmentation needed), 4.4% remain BORDERLINE
- **Study 03:** UNIMODAL class cross-validates near-perfectly (r = 0.994); MULTIMODAL_SPREAD class is unstable (r = 0.52) regardless of segmentation method chosen
- **Study 03b:** SPREAD instability is **fundamental** — even within a single dataset (SP3 internal 50/50 splits), r = 0.82, never reaching 0.95 in any of 20 trials

---

## Background

The [canonical project](https://github.com/radyslav-datascience/cross_pharm_market_analysis) computes a single median substitution coefficient per drug across 99 pharmacy markets. The [stress test project](https://github.com/radyslav-datascience/pharm_market_data_sufficiency_detection) confirmed that this median is stable across datasets (r = 0.985–1.0).

This project goes one level deeper and asks: **what is the structure beneath that median?**

Specifically:
- Is the distribution of per-market coefficients the same shape across studies (Study 01)?
- How many markets are needed to reliably classify a drug's distribution type (Study 02)?
- Can we compute multiple coefficients per drug for different pharmacy segments (Study 03)?

---

## Studies Overview

| Study | Question | Key method | Datasets |
|:---|:---|:---|:---|
| **01** Cross-study validation | Are coefficients stable across different market sets? | Pearson r, deviation analysis | SP1 / SP3 / SP4 |
| **02** Sample size sufficiency | How many markets per drug to classify its type? | Sequential Analyzer + Bootstrap Dip Test | SP4 (243 markets) |
| **03** Pharmacy categorization | Can we compute per-segment coefficients via GMM? | GMM, Dip Test, cross-validation | SP1 / SP3 / SP4 |
| **03b** SPREAD investigation | Why is SPREAD class unstable? | Internal split validation | SP3 / SP1 |

---

## Results

### Study 01 — Cross-study stability

<p align="center">
  <img src="study_01_cross_study_validation/results/charts/coverage_degradation.png"
       alt="Pearson r across coverage tiers" width="700">
</p>

Pearson r stays ≥ 0.997 across all three coverage tiers (≥90%, 80–90%, 70–80%) — degradation is in the fourth decimal place. Drugs with 70–80% coverage are just as stable as those with ≥90%.

<p align="center">
  <img src="study_01_cross_study_validation/results/charts/selection_bias_check.png"
       alt="Selection bias check: coverage vs coefficient variability" width="680">
</p>

Selection bias check: no correlation between a drug's coverage level and its coefficient variability (r ≈ 0). High stability is not an artifact of selecting "easy" drugs.

---

### Study 02 — Sample size per drug

<p align="center">
  <img src="study_02_sample_size_sufficiency/results/charts/drug_class_distribution.png"
       alt="Drug class distribution: UNIMODAL 71.5%, SPREAD 23.3%, PEAKS 0.8%, BORDERLINE 4.4%" width="760">
</p>

386 drugs analyzed on 243-market dataset. 95.6% received a confident classification.

<p align="center">
  <img src="study_02_sample_size_sufficiency/results/charts/convergence_curves.png"
       alt="Convergence curves: how confidence evolves with market count" width="720">
</p>

<p align="center">
  <img src="study_02_sample_size_sufficiency/results/charts/min_markets_histogram.png"
       alt="Distribution of minimum markets required per drug" width="680">
</p>

| Class | Count | Share | Implication |
|:---|:---:|:---:|:---|
| UNIMODAL | 276 | 71.5% | One coefficient per drug — sufficient |
| MULTIMODAL_SPREAD | 90 | 23.3% | Wide spread — segmentation required |
| MULTIMODAL_PEAKS | 3 | 0.8% | Distinct peaks — GMM clusters |
| BORDERLINE | 17 | 4.4% | Cannot be classified reliably |

Typical drug needs **26–50 markets** to stabilize (69.5% of CONFIDENT drugs). A sequential algorithm stops data collection automatically when confidence ≥ 80% AND IQR stability ≥ 80%.

---

### Study 03 — Pharmacy categorization by GMM

<p align="center">
  <img src="study_03_pharmacy_categorization/results/cross_validation/charts/01_coef1_scatter_overview.png"
       alt="Cross-validation SP3 vs SP1 by drug class" width="700">
</p>

Cross-validation SP3 vs SP1 reveals a sharp class split:

| Class | N | SP3 vs SP1 Pearson r | Conclusion |
|:---|:---:|:---:|:---|
| UNIMODAL | 231 | **0.994** | Stable — production-ready |
| MULTIMODAL_SPREAD | 61 | **0.516** | Unstable — needs further work |
| BORDERLINE | 12 | 0.240 | Not classifiable |

<p align="center">
  <img src="study_03_pharmacy_categorization/results/cross_validation/charts/04_coverage_bar.png"
       alt="Coverage: drug count successfully processed per dataset" width="680">
</p>

---

### Study 03b — Why is SPREAD unstable?

<p align="center">
  <img src="study_03_b/results/comparison/01_coef1_scatter_grid.png"
       alt="SPREAD coefficients: cross-study scatter grid" width="700">
</p>

<p align="center">
  <img src="study_03_b/results/comparison/04_within_sp3_stability.png"
       alt="Within-SP3 internal split validation" width="680">
</p>

Four segmentation methods tested (single coefficient, 2-segment, 3-segment, current GMM). None exceeded r = 0.94 for SPREAD class.

Internal SP3 50/50 split confirms: **r = 0.82 on average, never ≥ 0.95 in 20 trials**. The instability is a fundamental property of SPREAD drugs — their per-market coefficients are uniformly distributed across [0, 1] with no natural clustering, making any aggregate sensitive to sample composition.

**Conclusion:** UNIMODAL coefficients are production-ready. SPREAD class requires a different modeling approach — per-pharmacy segmentation based on observable pharmacy characteristics rather than per-drug distribution analysis.

---

## Project Structure

```
substitution_coefficient_validation/
│
├── study_01_cross_study_validation/    # Stability of median coefficients across datasets
│   ├── scripts/                        # 01_cross_study_comparison.py, 02_distribution_profile.py
│   ├── docs/                           # Research context and methodology
│   └── results/
│       ├── charts/                     # 7 PNG visualizations
│       ├── tables/                     # Aggregate CSV (correlations, deviations)
│       ├── reports/                    # Excel reports
│       └── conclusions/               # Written conclusions
│
├── study_02_sample_size_sufficiency/   # Min markets per drug for type classification
│   ├── scripts/                        # 00_data_preparation → 01_sequential_analyzer → 02_classification → 03_reports
│   ├── core_parameters/               # All algorithm thresholds in one file
│   ├── determining_markets_algorithm/ # Production-ready sequential algorithm
│   ├── docs/                           # Context, glossary, parameters guide
│   └── results/
│       ├── charts/                     # 4 PNG visualizations
│       ├── reports/                    # Excel report
│       └── conclusions/               # Written conclusions
│
├── study_03_pharmacy_categorization/   # Per-drug GMM coefficient pipeline
│   ├── methods_research/               # 4 methods evaluated: unimodal, peaks, spread, borderline
│   ├── pipeline/                       # Final pipeline applied to SP1 / SP3 / SP4
│   ├── core_parameters/               # Parameters per method
│   ├── docs/                           # Research context
│   └── results/cross_validation/      # SP3 vs SP1 comparison charts and tables
│
├── study_03_b/                         # SPREAD instability deep dive
│   ├── scripts/                        # 01_compute → 02_cross_validate → 03_within_split
│   ├── config/                         # Paths and parameters
│   └── results/
│       ├── comparison/                 # 4 cross-study scatter charts
│       └── conclusions/               # STUDY_03B_CONCLUSIONS.md
│
└── config/                             # Shared paths across studies
```

---

## How to Run

**Requirements:** Python 3.11+

```bash
pip install -r requirements.txt
```

### Study 01 — Cross-study validation
```bash
cd study_01_cross_study_validation/
python scripts/01_cross_study_comparison.py
python scripts/02_distribution_profile.py
```

### Study 02 — Sample size sufficiency
```bash
cd study_02_sample_size_sufficiency/
python scripts/00_data_preparation.py      # collect SP4 data (~1 min)
python scripts/01_sequential_analyzer.py   # bootstrap analysis (~20 min)
python scripts/02_classification.py        # classify drugs (seconds)
python scripts/03_reports.py               # charts + Excel (seconds)
```

### Study 03 — Pharmacy categorization
```bash
cd study_03_pharmacy_categorization/
# Run pipeline per dataset (sp1, sp3, sp4):
python pipeline/scripts/01_classify.py --dataset sp1
python pipeline/scripts/02_compute_coefficients.py --dataset sp1
python pipeline/scripts/03_reports.py --dataset sp1
# Run cross-validation after all 3 datasets:
python pipeline/scripts/04_cross_validation.py
```

### Study 03b — SPREAD investigation
```bash
cd study_03_b/
python scripts/01_compute.py
python scripts/02_cross_validate.py
python scripts/03_within_split.py
```

---

## Data Privacy

Raw per-market coefficient files and drug-level result tables (containing drug names paired with quantitative metrics) are excluded from this repository. Published results contain aggregate statistics only: correlation matrices, distribution charts, confidence summaries. No personally identifiable information is present at any stage.

See [SECURITY.md](SECURITY.md) for the full data privacy statement.

---

## License

**© 2026 Radyslav Lomanov. All Rights Reserved.**  
See [LICENSE](LICENSE) for full terms.

---

## Author

**Radyslav Lomanov** — Data Scientist, Pharmaceutical Market Research

| | |
|:---|:---|
| Website | [lomanov.dev](https://lomanov.dev) |
| Email | [lomanov.mail@gmail.com](mailto:lomanov.mail@gmail.com) |
| Telegram | [@radyslav_datascience](https://t.me/radyslav_datascience) |
| GitHub | [radyslav-datascience](https://github.com/radyslav-datascience) |

---

> **Related projects:**
> - [cross_pharm_market_analysis](https://github.com/radyslav-datascience/cross_pharm_market_analysis) — canonical pipeline that produced the coefficients validated here
> - [pharm_market_data_sufficiency_detection](https://github.com/radyslav-datascience/pharm_market_data_sufficiency_detection) — dataset-level stress test (this project goes deeper, per-drug)
