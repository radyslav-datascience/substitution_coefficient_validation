"""
Конфігурація шляхів до результатів всіх досліджень.
Єдине місце для управління шляхами — скрипти всіх study імпортують звідси.
"""

from pathlib import Path

# ─── Базові директорії ───
PROXIMA_ROOT = Path("/Users/radyslav/data_analysis/proxima")
STRESS_TEST_ROOT = PROXIMA_ROOT / "pharm_market_data_sufficiency_detection"
VALIDATION_ROOT = PROXIMA_ROOT / "substitution_coefficient_validation"

# ─── Шляхи до кореневих папок проектів-джерел ───
# Всі дослідження — без аптечних пунктів
PROJECTS = {
    "sp1": STRESS_TEST_ROOT / "subproject_01_no_pharm_points",
    "sp2": STRESS_TEST_ROOT / "subproject_02_retarget_pharmacies",
    "sp3": STRESS_TEST_ROOT / "subproject_03_new_markets",
    "sp4": STRESS_TEST_ROOT / "subproject_04_combined",
}

# ─── Підмножини проектів для різних задач ───
# Задачі А та Б: три дослідження без аптечних пунктів (100, 150, 250 ринків)
PROJECTS_CROSS_STUDY = {
    "sp1": PROJECTS["sp1"],   # 99 ринків (Res1 без апт. пунктів)
    "sp3": PROJECTS["sp3"],   # 144 ринки (Res3 нові ринки)
    "sp4": PROJECTS["sp4"],   # 243 ринки (Res1 + Res3 об'єднано)
}

# Задача В: всі 4 субпроекти для максимального обсягу даних
PROJECTS_CATEGORIZATION = {
    "sp1": PROJECTS["sp1"],
    "sp2": PROJECTS["sp2"],
    "sp3": PROJECTS["sp3"],
    "sp4": PROJECTS["sp4"],
}

# ─── Відносні шляхи до ключових результатів (однакові для всіх проектів) ───
REL_STATISTICAL_ANALYSIS = Path(
    "results/substitution_research/02_statistics_and_filter/02_01_statistical_analysis"
)
REL_VALID_DATA_FILTER = Path(
    "results/substitution_research/02_statistics_and_filter/02_02_valid_data_filter"
)
REL_PREPARATION = Path("results/substitution_research/01_preparation")
REL_CROSS_MARKET_DATA = Path("results/cross_market_data")

# ─── Повні шляхи до папок результатів ───
STATISTICAL_ANALYSIS = {key: proj / REL_STATISTICAL_ANALYSIS for key, proj in PROJECTS.items()}
VALID_DATA_FILTER = {key: proj / REL_VALID_DATA_FILTER for key, proj in PROJECTS.items()}
PREPARATION = {key: proj / REL_PREPARATION for key, proj in PROJECTS.items()}
CROSS_MARKET_DATA = {key: proj / REL_CROSS_MARKET_DATA for key, proj in PROJECTS.items()}

# ─── Ключові файли ───
FILES = {
    "drug_statistics":  "drug_statistics.csv",
    "valid_drugs":      "valid_drugs.csv",
    "rejected_drugs":   "rejected_drugs.csv",
    "filter_summary":   "filter_summary.csv",
    "all_drugs_list":   "all_drugs_list.csv",
}

# Паттерн per-market коефіцієнтів
SUB_COEF_DIR_PATTERN = "market_substitution_*"
SUB_COEF_FILE_PATTERN = "sub_coef_*.csv"

# ─── Вихідні папки для кожного study ───
STUDY_01_ROOT = VALIDATION_ROOT / "study_01_cross_study_validation"
STUDY_02_ROOT = VALIDATION_ROOT / "study_02_sample_size_sufficiency"
STUDY_03_ROOT = VALIDATION_ROOT / "study_03_pharmacy_categorization"

STUDY_ROOTS = {
    "study_01": STUDY_01_ROOT,
    "study_02": STUDY_02_ROOT,
    "study_03": STUDY_03_ROOT,
}

# Стандартні вихідні підпапки per study
def get_output_paths(study_root: Path) -> dict:
    """Повертає dict зі стандартними вихідними шляхами для study."""
    return {
        "tables":      study_root / "results" / "tables",
        "charts":      study_root / "results" / "charts",
        "reports":     study_root / "results" / "reports",
        "conclusions": study_root / "results" / "conclusions",
        "data":        study_root / "data",
    }

OUTPUT_STUDY_01 = get_output_paths(STUDY_01_ROOT)
OUTPUT_STUDY_02 = get_output_paths(STUDY_02_ROOT)
OUTPUT_STUDY_03 = get_output_paths(STUDY_03_ROOT)

# ─── Людиночитабельні назви ───
PROJECT_LABELS = {
    "sp1": "СП1: без апт. пунктів (99 ринків)",
    "sp2": "СП2: retarget аптеки (99 ринків)",
    "sp3": "СП3: нові ринки (144 ринки)",
    "sp4": "СП4: об'єднаний (243 ринки)",
}

PROJECT_LABELS_SHORT = {
    "sp1": "SP1 (99)",
    "sp3": "SP3 (144)",
    "sp4": "SP4 (243)",
}

# ─── Метадані проектів ───
PROJECT_META = {
    "sp1": {"markets": 99,  "data_source": "Res1 без апт. пунктів"},
    "sp2": {"markets": 99,  "data_source": "Res1 + retarget"},
    "sp3": {"markets": 144, "data_source": "Res3 нові ринки"},
    "sp4": {"markets": 243, "data_source": "Res1 + Res3"},
}
