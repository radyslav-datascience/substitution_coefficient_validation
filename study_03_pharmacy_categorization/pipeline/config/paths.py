"""
Ц-04 прообраз | Unified Coefficient Pipeline
Paths-guide: вказівники на всі вхідні та вихідні файли.

ЄДИНЕ місце для зміни датасету:
  SOURCE_DATASET = "sp4"   ← змінити на "sp3" або "sp1" для іншого датасету

Нічого не копіюється — всі вхідні дані читаються за вказаними шляхами.
"""

from pathlib import Path

# ═══════════════════════════════════════════════════════════════
# ВИБІР ДАТАСЕТУ — ЄДИНЕ МІСЦЕ ДЛЯ ЗМІНИ
# ═══════════════════════════════════════════════════════════════

SOURCE_DATASET = "sp4"
# Варіанти: "sp4" | "sp3" | "sp1"
#   sp4 — 243 ринки (SP1 + SP3 об'єднано). Методи research виконані на ньому.
#   sp3 — 144 нові ринки. Перший production run (Phase 2).
#   sp1 — 99 ринків (без аптечних пунктів). Validation run (Phase 3).

# ═══════════════════════════════════════════════════════════════
# БАЗОВІ ДИРЕКТОРІЇ (визначені inline — без імпорту конфліктного пакету)
# ═══════════════════════════════════════════════════════════════

PROXIMA_ROOT      = Path("/Users/radyslav/data_analysis/proxima")
STRESS_TEST_ROOT  = PROXIMA_ROOT / "pharm_market_data_sufficiency_detection"
VALIDATION_ROOT   = PROXIMA_ROOT / "substitution_coefficient_validation"
STUDY_02_ROOT     = VALIDATION_ROOT / "study_02_sample_size_sufficiency"
STUDY_03_ROOT     = VALIDATION_ROOT / "study_03_pharmacy_categorization"
PIPELINE_ROOT     = STUDY_03_ROOT / "pipeline"
METHODS_ROOT      = STUDY_03_ROOT / "methods_research"

# ═══════════════════════════════════════════════════════════════
# ВХІДНІ ФАЙЛИ (читаємо, не копіюємо)
# ═══════════════════════════════════════════════════════════════

# drug_classification.csv — результат Study 02 (Ц-03), єдине джерело класифікації
CLASSIFICATION_CSV = STUDY_02_ROOT / "data" / "classification" / "drug_classification.csv"

# Коефіцієнти SP4 — вже агрегований файл з Study 02
SP4_COEFFICIENTS_CSV = STUDY_02_ROOT / "data" / "sp4_coefficients.csv"

# Папки з per-market даними для SP3 та SP1 (потрібні якщо SOURCE_DATASET != "sp4")
_CROSS_MARKET = {
    "sp1": STRESS_TEST_ROOT / "subproject_01_no_pharm_points"  / "results" / "cross_market_data",
    "sp3": STRESS_TEST_ROOT / "subproject_03_new_markets"      / "results" / "cross_market_data",
    "sp4": None,  # SP4 вже агрегований → SP4_COEFFICIENTS_CSV
}
CROSS_MARKET_DATA_DIR = _CROSS_MARKET[SOURCE_DATASET]

# Паттерни для per-market файлів (SP3, SP1)
SUB_COEF_DIR_PATTERN  = "market_substitution_*"
SUB_COEF_FILE_PATTERN = "sub_coef_*.csv"

# ─── Фінальні коефіцієнти з methods_research (SP4, reference) ───────────────
UNIMODAL_COEFS_CSV   = METHODS_ROOT / "unimodal"          / "data" / "unimodal_coefficients_final.csv"
SPREAD_COEFS_CSV     = METHODS_ROOT / "multimodal_spread" / "data" / "spread_coefficients_final.csv"
PEAKS_COEFS_CSV      = METHODS_ROOT / "multimodal_peaks"  / "data" / "peaks_coefficients_final.csv"
BORDERLINE_COEFS_CSV = METHODS_ROOT / "borderline"        / "data" / "borderline_coefficients_final.csv"

# ═══════════════════════════════════════════════════════════════
# ВИХІДНІ ФАЙЛИ PIPELINE — ізольовані per датасет
# ═══════════════════════════════════════════════════════════════
#
# Кожен датасет (sp4 / sp3 / sp1) зберігає результати у власній підпапці.
# Це дозволяє зберігати результати всіх трьох запусків одночасно
# та порівнювати їх у Фазі 4 (cross-validation SP3 vs SP1).
#
#   pipeline/data/output/sp4/   ← SP4 результати (reference run)
#   pipeline/data/output/sp3/   ← SP3 результати (Phase 2)
#   pipeline/data/output/sp1/   ← SP1 результати (Phase 3)
#   pipeline/results/charts/sp4/
#   pipeline/results/reports/sp4/
#   ... тощо

OUTPUT_DIR  = PIPELINE_ROOT / "data"  / "output"  / SOURCE_DATASET
RESULTS_DIR = PIPELINE_ROOT / "results"
CHARTS_DIR  = RESULTS_DIR   / "charts"  / SOURCE_DATASET
REPORTS_DIR = RESULTS_DIR   / "reports" / SOURCE_DATASET

# Script 01 outputs
COEFS_INPUT_CSV       = OUTPUT_DIR / f"{SOURCE_DATASET}_coefficients.csv"
# ↑ для SP4 — агрегований файл; для SP3/SP1 — зібраний з per-market

CLASSIFIED_CSV        = OUTPUT_DIR / "01_classified_input.csv"
DATA_INSUFFICIENT_CSV = OUTPUT_DIR / "01_data_insufficient.csv"

# Script 02 outputs (per-class)
UNIMODAL_RESULT_CSV   = OUTPUT_DIR / "02_unimodal_results.csv"
SPREAD_RESULT_CSV     = OUTPUT_DIR / "02_spread_results.csv"
PEAKS_RESULT_CSV      = OUTPUT_DIR / "02_peaks_results.csv"
BORDERLINE_RESULT_CSV = OUTPUT_DIR / "02_borderline_results.csv"

# Script 03 output — фінальна бібліотека
LIBRARY_CSV           = OUTPUT_DIR / "drug_coefficients_final.csv"

# Script 04 outputs
LIBRARY_XLSX          = REPORTS_DIR / "drug_coefficients_final.xlsx"
SUMMARY_XLSX          = REPORTS_DIR / f"pipeline_summary_{SOURCE_DATASET}.xlsx"

# ═══════════════════════════════════════════════════════════════
# МЕТАДАНІ ДАТАСЕТІВ
# ═══════════════════════════════════════════════════════════════

DATASET_META = {
    "sp1": {"label": "SP1 (99 ринків, без аптечних пунктів)", "markets": 99},
    "sp3": {"label": "SP3 (144 нові ринки)",                  "markets": 144},
    "sp4": {"label": "SP4 (243 ринки = SP1 + SP3)",           "markets": 243},
}
CURRENT_DATASET_LABEL = DATASET_META[SOURCE_DATASET]["label"]
