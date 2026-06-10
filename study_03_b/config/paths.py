"""
Study 03b | SPREAD Method Revision
Paths-guide: вказівники на всі вхідні та вихідні файли.

Мета дослідження:
  Знайти метод обробки MULTIMODAL_SPREAD препаратів, що забезпечує
  крос-валідаційну стабільність r > 0.95 між SP3 та SP1.

Вхідні дані:
  - Ті самі SP3 і SP1 cross_market_data, що і в Study 03.
  - drug_classification.csv з Study 02.
  - SP4 НЕ використовується (верифікація pipeline вже пройдена в Study 03).
"""

from pathlib import Path

# ═══════════════════════════════════════════════════════════════
# БАЗОВІ ДИРЕКТОРІЇ
# ═══════════════════════════════════════════════════════════════

PROXIMA_ROOT      = Path("/Users/radyslav/data_analysis/proxima")
STRESS_TEST_ROOT  = PROXIMA_ROOT / "pharm_market_data_sufficiency_detection"
VALIDATION_ROOT   = PROXIMA_ROOT / "substitution_coefficient_validation"
STUDY_02_ROOT     = VALIDATION_ROOT / "study_02_sample_size_sufficiency"
STUDY_03_ROOT     = VALIDATION_ROOT / "study_03_pharmacy_categorization"
STUDY_03B_ROOT    = VALIDATION_ROOT / "study_03_b"

# ═══════════════════════════════════════════════════════════════
# ВХІДНІ ФАЙЛИ
# ═══════════════════════════════════════════════════════════════

# Класифікація препаратів (Study 02) — єдине джерело DRUG_CLASS
CLASSIFICATION_CSV = STUDY_02_ROOT / "data" / "classification" / "drug_classification.csv"

# Per-market дані SP3 і SP1 (ті самі що і в Study 03)
CROSS_MARKET_DATA = {
    "sp3": STRESS_TEST_ROOT / "subproject_03_new_markets"      / "results" / "cross_market_data",
    "sp1": STRESS_TEST_ROOT / "subproject_01_no_pharm_points"  / "results" / "cross_market_data",
}

# Паттерни для per-market файлів
SUB_COEF_DIR_PATTERN  = "market_substitution_*"
SUB_COEF_FILE_PATTERN = "sub_coef_*.csv"

# ═══════════════════════════════════════════════════════════════
# ВИХІДНІ ДИРЕКТОРІЇ — ізольовані per варіант × датасет
# ═══════════════════════════════════════════════════════════════
#
# Кожен варіант методу зберігає результати у власній підпапці:
#   data/output/variant_A_single/sp3/
#   data/output/variant_A_single/sp1/
#   data/output/variant_B_two_group/sp3/
#   ... тощо
#
# Це дозволяє порівнювати всі варіанти одночасно.

OUTPUT_ROOT = STUDY_03B_ROOT / "data" / "output"

RESULTS_DIR     = STUDY_03B_ROOT / "results"
COMPARISON_DIR  = RESULTS_DIR / "comparison"
CONCLUSIONS_DIR = RESULTS_DIR / "conclusions"


def variant_output_dir(variant_name: str, dataset: str) -> Path:
    """Повертає вихідну директорію для конкретного варіанту і датасету."""
    return OUTPUT_ROOT / variant_name / dataset


# ═══════════════════════════════════════════════════════════════
# МЕТАДАНІ ДАТАСЕТІВ
# ═══════════════════════════════════════════════════════════════

DATASET_META = {
    "sp3": {"label": "SP3 (144 нові ринки)",                  "markets": 144},
    "sp1": {"label": "SP1 (99 ринків, без аптечних пунктів)", "markets": 99},
}

DATASETS = list(DATASET_META.keys())
