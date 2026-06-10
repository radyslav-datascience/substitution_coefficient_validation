<h1 align="center">Substitution Coefficient Validation</h1>

<p align="center">
  The median substitution coefficient is stable. But what lies beneath the median?<br>
  A four-study investigation into the structure, reliability limits, and open problems<br>
  of per-drug substitution coefficients in the Kyiv pharmacy market.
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
       alt="Pairwise correlation of median substitution coefficients across 3 datasets and 3 coverage ranges. Pearson r ≥ 0.997 in all 9 comparisons."
       width="820">
</p>

<p align="center">
  <em>Pairwise correlation of median substitution coefficients: SP1 (99 markets) vs SP3 (144) vs SP4 (243),<br>
  across three exclusive coverage ranges. Pearson r ≥ 0.997 in all 9 comparisons — zero degradation by coverage level.</em>
</p>

---

## Key Findings

- **The median is rock-solid:** r ≥ 0.9969 across all 9 pairwise comparisons, mean deviation < 2%, no selection bias — coefficients are a property of the market, not the sample
- **But per-market distributions are wide:** IQR ~14 pp, dominant bin covers only ~37% of markets — one number is not enough for per-pharmacy recommendations
- **71.5% of drugs are UNIMODAL** — one stable coefficient, production-ready, median 50 markets needed to confirm
- **23.3% are SPREAD** — wide uniform distribution with no natural peaks; attempting GMM segmentation yields r = 0.52, and this instability is fundamental: internal split r = 0.82, never ≥ 0.95 in 20 trials

---

## The Discovery Chain

Each study was motivated by the finding of the previous one:

```
Study 01: Median coefficient is stable (r ≥ 0.997) across datasets
    │
    └─► But IQR is large (~14 pp). One number isn't enough for per-pharmacy use.
        ↓
Study 02: Sequential algorithm classifies each drug's distribution type.
          71.5% UNIMODAL / 23.3% SPREAD / 0.8% PEAKS / 4.4% BORDERLINE.
          Median 50 markets needed per drug.
    │
    └─► Now we know the type. Can we compute per-segment coefficients via GMM?
        ↓
Study 03: UNIMODAL cross-validates at r = 0.994 ✅
          MULTIMODAL_SPREAD cross-validates at r = 0.52 — unstable regardless of method ❌
    │
    └─► Is the instability a method problem, or something deeper?
        ↓
Study 03b: Internal SP3 50/50 splits yield r = 0.82. Never ≥ 0.95 in 20 trials.
           SPREAD instability is fundamental — not a method problem.
           These drugs have no natural segmentation point. Different modeling required.
```

---

## Results

### Study 01 — The median holds

<p align="center">
  <img src="study_01_cross_study_validation/results/charts/coverage_degradation.png"
       alt="Pearson r across coverage tiers: no degradation" width="700">
</p>

Pearson r stays ≥ 0.997 regardless of how strictly drugs are filtered by coverage level. Drugs at the 70–80% coverage threshold are just as stable as drugs at ≥90%.

<p align="center">
  <img src="study_01_cross_study_validation/results/charts/selection_bias_check.png"
       alt="Selection bias check: no correlation between coverage and variability" width="680">
</p>

Selection bias test: the high stability isn't because we're only looking at "easy" drugs. Coverage level has zero correlation with coefficient variability (r ≈ 0).

<p align="center">
  <img src="study_01_cross_study_validation/results/charts/distribution_examples.png"
       alt="Per-drug per-market coefficient distribution examples" width="720">
</p>

But the per-market distribution around that stable median is wide. The chart above shows examples across coverage tiers — the spread within each drug motivates everything that follows.

---

### Study 02 — How many markets per drug?

A **Sequential Analyzer** simulates the production scenario: markets arrive one by one per drug, and after each batch of 5 new markets, a Bootstrap Dip Test checks whether the distribution type has stabilized. The algorithm stops automatically as soon as confidence ≥ 80% AND IQR stability ≥ 80% are met simultaneously — saving compute on markets that would not change the result.

<p align="center">
  <img src="study_02_sample_size_sufficiency/results/charts/drug_class_distribution.png"
       alt="Drug class distribution across 386 SKU" width="760">
</p>

<p align="center">
  <img src="study_02_sample_size_sufficiency/results/charts/convergence_curves.png"
       alt="How confidence builds with each additional market" width="720">
</p>

<p align="center">
  <img src="study_02_sample_size_sufficiency/results/charts/min_markets_histogram.png"
       alt="Distribution of minimum markets required to classify each drug" width="680">
</p>

| Class | Count | Share | What it means |
|:---|:---:|:---:|:---|
| UNIMODAL | 276 | **71.5%** | Median is sufficient — one coefficient per drug |
| MULTIMODAL_SPREAD | 90 | **23.3%** | Wide spread — customers behave differently across pharmacies |
| MULTIMODAL_PEAKS | 3 | **0.8%** | Two distinct behavioral peaks — GMM finds them cleanly |
| BORDERLINE | 17 | **4.4%** | Distribution is objectively ambiguous — cannot classify |

95.6% of 386 drugs classified. Typical drug stabilizes in **26–50 markets** (69.5% of confident cases). A production deployment of this algorithm would stop data collection automatically rather than running to a fixed market count.

---

### Study 03 — Per-segment coefficients via GMM

For UNIMODAL drugs: fit a single median. For MULTIMODAL_SPREAD and PEAKS: use Gaussian Mixture Models to identify clusters of pharmacies with similar substitution behavior and compute a separate coefficient per cluster. Cross-validate by comparing the pipeline output on SP3 (144 markets) vs SP1 (99 different markets).

<p align="center">
  <img src="study_03_pharmacy_categorization/results/cross_validation/charts/01_coef1_scatter_overview.png"
       alt="Cross-validation SP3 vs SP1: COEF_1 per drug class" width="700">
</p>

The class split is sharp:

| Class | N | Pearson r (SP3 vs SP1) | Status |
|:---|:---:|:---:|:---:|
| UNIMODAL | 231 | **0.994** | ✅ Production-ready |
| MULTIMODAL_SPREAD | 61 | **0.516** | ❌ Unstable |
| BORDERLINE | 12 | 0.240 | ❌ Not classifiable |

<p align="center">
  <img src="study_03_pharmacy_categorization/results/cross_validation/charts/04_coverage_bar.png"
       alt="Drug counts processed per dataset" width="680">
</p>

UNIMODAL is solved. SPREAD is not — and Study 03b investigates why.

---

### Study 03b — SPREAD is a fundamental problem

<p align="center">
  <img src="study_03_b/results/comparison/02_r_comparison_bar.png"
       alt="Pearson r across 4 segmentation methods for SPREAD class" width="700">
</p>

Four segmentation methods tested: single median, 2-segment threshold, 3-segment threshold, current GMM. None broke r = 0.94 cross-study. The problem is not the method.

<p align="center">
  <img src="study_03_b/results/comparison/04_within_sp3_stability.png"
       alt="Within-SP3 internal 50/50 split validation: r = 0.82" width="700">
</p>

Internal validation: 20 random 50/50 splits of SP3 markets per drug. Mean r = 0.82, never ≥ 0.95 in any trial. The SPREAD drug's substitution coefficient is sensitive to which specific pharmacies ended up in the sample — because these drugs have **no natural clustering point**: SHARE_INTERNAL is uniformly spread across [0, 1] with no dominant peak or segment.

---

## Verdict

| Class | Result | Path forward |
|:---|:---:|:---|
| UNIMODAL (71.5%) | ✅ Solved | Median coefficient — reliable, production-ready |
| MULTIMODAL_PEAKS (0.8%) | ✅ Solved | GMM identifies peaks cleanly |
| BORDERLINE (4.4%) | ⚠️ Open | Insufficient data — collect more markets |
| MULTIMODAL_SPREAD (23.3%) | ❌ Open | Fundamentally unstable — requires per-pharmacy observable features as segmentation criteria, not per-drug distribution clustering |

---

## Project Structure

```
substitution_coefficient_validation/
│
├── study_01_cross_study_validation/    # Median stability across 3 datasets
│   ├── scripts/                        # 01_cross_study_comparison.py, 02_distribution_profile.py
│   ├── docs/                           # Research context (full methodology)
│   └── results/charts · tables · reports · conclusions/
│
├── study_02_sample_size_sufficiency/   # Sequential Analyzer: min markets per drug
│   ├── scripts/                        # 00_prepare → 01_sequential_analyzer → 02_classify → 03_reports
│   ├── core_parameters/               # All algorithm thresholds
│   ├── determining_markets_algorithm/ # Production-ready algorithm implementation
│   ├── docs/                           # Context, parameters guide, glossary
│   └── results/charts · reports · conclusions/
│
├── study_03_pharmacy_categorization/   # GMM per-segment coefficient pipeline
│   ├── methods_research/               # 4 methods explored: unimodal / peaks / spread / borderline
│   ├── pipeline/                       # Final pipeline: classify → compute → merge → report → cross-validate
│   ├── docs/                           # Research context and work plan
│   └── results/cross_validation/      # SP3 vs SP1 charts and reports
│
├── study_03_b/                         # SPREAD instability investigation
│   ├── scripts/                        # 01_compute → 02_cross_validate → 03_within_split
│   └── results/comparison · conclusions/
│
└── config/                             # Shared paths across studies
```

---

## How to Run

**Requirements:** Python 3.11+, input coefficient files from the canonical pipeline

```bash
pip install -r requirements.txt
```

Dataset routing is configured via `config/paths.py` for inter-study dependencies and `pipeline/config/paths.py` for Study 03. Set `SOURCE_DATASET` in the respective config before running.

```bash
# Study 01
python study_01_cross_study_validation/scripts/01_cross_study_comparison.py
python study_01_cross_study_validation/scripts/02_distribution_profile.py

# Study 02 (run in order; step 01 takes ~20 min)
python study_02_sample_size_sufficiency/scripts/00_data_preparation.py
python study_02_sample_size_sufficiency/scripts/01_sequential_analyzer.py
python study_02_sample_size_sufficiency/scripts/02_classification.py
python study_02_sample_size_sufficiency/scripts/03_reports.py

# Study 03 pipeline (configure SOURCE_DATASET in pipeline/config/paths.py first)
python study_03_pharmacy_categorization/pipeline/scripts/01_classify.py
python study_03_pharmacy_categorization/pipeline/scripts/02_compute_coefficients.py
python study_03_pharmacy_categorization/pipeline/scripts/03_merge_library.py
python study_03_pharmacy_categorization/pipeline/scripts/04_reports.py
python study_03_pharmacy_categorization/pipeline/scripts/05_cross_validation.py

# Study 03b
python study_03_b/scripts/01_compute.py
python study_03_b/scripts/02_cross_validate.py
python study_03_b/scripts/03_within_split.py
```

---

## Data Privacy

Per-market coefficient files and drug-level result tables are excluded. Published results contain aggregate statistics only: correlation matrices, distribution charts, confidence summaries. No drug names are paired with quantitative metrics in any published file. No personally identifiable information is present at any stage.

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
> - [cross_pharm_market_analysis](https://github.com/radyslav-datascience/cross_pharm_market_analysis) — canonical pipeline that computed the coefficients validated here
> - [pharm_market_data_sufficiency_detection](https://github.com/radyslav-datascience/pharm_market_data_sufficiency_detection) — dataset-level stress test (this project goes one level deeper, per-drug)
