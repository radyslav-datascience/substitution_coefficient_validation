"""
Ц-04 прообраз | Unified Coefficient Pipeline
Script 03: Злиття бібліотеки коефіцієнтів

Мета:
  Об'єднати 4 per-class result CSV (02_*.csv) + data_insufficient.csv
  → drug_coefficients_final.csv (повна бібліотека коефіцієнтів).

  Порядок рядків: UNIMODAL → SPREAD → PEAKS → BORDERLINE → DATA_INSUFFICIENT
  Статус препарату (STATUS):
    COMPUTED    — коефіцієнт успішно обчислено
    INSUFFICIENT — менше MIN_N_MARKETS ринків (перенесено з 01_data_insufficient.csv)

Вхід:
  data/output/02_unimodal_results.csv
  data/output/02_spread_results.csv
  data/output/02_peaks_results.csv
  data/output/02_borderline_results.csv
  data/output/01_data_insufficient.csv

Вихід:
  data/output/drug_coefficients_final.csv

Запуск:
  /opt/miniconda3/envs/proxima/bin/python3 \
      substitution_coefficient_validation/study_03_pharmacy_categorization/ \
      pipeline/scripts/03_merge_library.py
"""

import sys
from pathlib import Path

# ═══════════════════════════════════════════════════════════════
# ШЛЯХИ
# ═══════════════════════════════════════════════════════════════

SCRIPT_DIR    = Path(__file__).resolve().parent
PIPELINE_ROOT = SCRIPT_DIR.parent

sys.path.insert(0, str(PIPELINE_ROOT))
import config.paths      as cfg
import config.parameters as P

import pandas as pd

# ═══════════════════════════════════════════════════════════════
# 1. ЗАВАНТАЖЕННЯ PER-CLASS РЕЗУЛЬТАТІВ
# ═══════════════════════════════════════════════════════════════

print("=" * 60)
print("Script 03 — Злиття бібліотеки коефіцієнтів")
print(f"Датасет : {cfg.CURRENT_DATASET_LABEL}")
print("=" * 60)

# Mapping: клас → файл
class_files = {
    P.CLASS_UNIMODAL:   cfg.UNIMODAL_RESULT_CSV,
    P.CLASS_SPREAD:     cfg.SPREAD_RESULT_CSV,
    P.CLASS_PEAKS:      cfg.PEAKS_RESULT_CSV,
    P.CLASS_BORDERLINE: cfg.BORDERLINE_RESULT_CSV,
}

frames_computed = []

for cls, path in class_files.items():
    if not path.exists():
        print(f"  [MISSING] {path.name} — пропущено")
        continue
    df = pd.read_csv(path)
    if df.empty:
        print(f"  [EMPTY]   {path.name} — {cls}")
        continue
    df["STATUS"] = "COMPUTED"
    df["DATASET"] = cfg.SOURCE_DATASET
    frames_computed.append(df)
    print(f"  [OK] {path.name:<45} {len(df):>4} рядків")

if not frames_computed:
    raise RuntimeError("Жодного per-class результату не знайдено. "
                       "Спочатку запустіть Script 02.")

# ═══════════════════════════════════════════════════════════════
# 2. INSUFFICIENT ПРЕПАРАТИ
# ═══════════════════════════════════════════════════════════════

insuff_df = None
if cfg.DATA_INSUFFICIENT_CSV.exists():
    insuff_raw = pd.read_csv(cfg.DATA_INSUFFICIENT_CSV)
    if not insuff_raw.empty:
        insuff_df = insuff_raw.copy()
        insuff_df["STATUS"]  = "INSUFFICIENT"
        insuff_df["DATASET"] = cfg.SOURCE_DATASET
        # Всі поля результату — null для INSUFFICIENT
        result_cols = [
            "METHOD_USED", "K_OPT", "K_EFF", "GMM_STABILITY", "SILHOUETTE",
            "COEF_STABILITY", "COEF_MAX_STD", "COEF_TYPE", "BL_SUB_CLASS",
        ] + [f"COEF_{i+1}"     for i in range(4)] \
          + [f"COEF_{i+1}_STD" for i in range(4)] \
          + [f"BOUNDARY_{i+1}" for i in range(3)]
        for col in result_cols:
            if col not in insuff_df.columns:
                insuff_df[col] = None
        print(f"  [OK] {cfg.DATA_INSUFFICIENT_CSV.name:<45} {len(insuff_df):>4} рядків")

# ═══════════════════════════════════════════════════════════════
# 3. CONCAT + ВПОРЯДКУВАННЯ КОЛОНОК
# ═══════════════════════════════════════════════════════════════

all_frames = frames_computed + ([insuff_df] if insuff_df is not None else [])
merged = pd.concat(all_frames, ignore_index=True)

# Канонічний порядок колонок
ORDERED_COLS = [
    # Ідентифікатори
    "DRUGS_ID", "DRUGS_NAME", "INN_ID", "INN_NAME",
    # Класифікація
    "DRUG_CLASS", "BL_SUB_CLASS",
    # Статус та датасет
    "STATUS", "DATASET",
    # Метод
    "METHOD_USED", "K_OPT", "K_EFF",
    # Якість
    "GMM_STABILITY", "SILHOUETTE",
    "COEF_STABILITY", "COEF_MAX_STD", "COEF_TYPE",
    # Коефіцієнти
    "COEF_1", "COEF_1_STD",
    "COEF_2", "COEF_2_STD",
    "COEF_3", "COEF_3_STD",
    "COEF_4", "COEF_4_STD",
    # Межі
    "BOUNDARY_1", "BOUNDARY_2", "BOUNDARY_3",
    # Ринкові метадані
    "N_MARKETS", "N_AVAILABLE",
    # З drug_classification
    "FINAL_DIP_DECISION", "FINAL_IQR", "CONFIDENCE_LEVEL",
]

# Додати відсутні колонки (None)
for col in ORDERED_COLS:
    if col not in merged.columns:
        merged[col] = None

merged = merged[ORDERED_COLS]

# ─── Визначити COEF_TYPE для INSUFFICIENT рядків ──────────────
merged.loc[merged["STATUS"] == "INSUFFICIENT", "COEF_TYPE"] = None

# ═══════════════════════════════════════════════════════════════
# 4. СОРТУВАННЯ: клас → DRUG_CLASS, потім DRUGS_ID
# ═══════════════════════════════════════════════════════════════

class_order = {cls: i for i, cls in enumerate(P.ALL_CLASSES)}
class_order["INSUFFICIENT"] = len(P.ALL_CLASSES)   # для STATUS, але сортуємо по DRUG_CLASS

merged["_sort_key"] = merged["DRUG_CLASS"].map(lambda c: class_order.get(c, 99))
merged = merged.sort_values(["_sort_key", "DRUGS_ID"]).drop(columns="_sort_key")
merged = merged.reset_index(drop=True)

# ═══════════════════════════════════════════════════════════════
# 5. ЗБЕРЕЖЕННЯ
# ═══════════════════════════════════════════════════════════════

cfg.OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
merged.to_csv(cfg.LIBRARY_CSV, index=False)

computed_n    = int((merged["STATUS"] == "COMPUTED").sum())
insufficient_n = int((merged["STATUS"] == "INSUFFICIENT").sum())

print(f"\n[output] {cfg.LIBRARY_CSV.name}")
print(f"         Всього рядків : {len(merged)}")
print(f"         COMPUTED      : {computed_n}")
print(f"         INSUFFICIENT  : {insufficient_n}")

# ─── Зведення per class ───────────────────────────────────────
print("\n" + "=" * 60)
print("ЗВЕДЕННЯ ПО КЛАСАХ (COMPUTED)")
print("=" * 60)

computed_df = merged[merged["STATUS"] == "COMPUTED"]
if len(computed_df) > 0:
    summary = (
        computed_df
        .groupby("DRUG_CLASS")
        .agg(
            N_DRUGS=("DRUGS_ID", "count"),
            GMM=("METHOD_USED", lambda s: (s == "GMM").sum()),
            THRESHOLD=("METHOD_USED", lambda s: (s == "THRESHOLD").sum()),
            MEDIAN=("METHOD_USED", lambda s: (s == "MEDIAN").sum()),
            HIGH=("COEF_STABILITY", lambda s: (s == "HIGH").sum()),
            MEDIUM=("COEF_STABILITY", lambda s: (s == "MEDIUM").sum()),
            LOW=("COEF_STABILITY", lambda s: (s == "LOW").sum()),
        )
        .reindex(P.ALL_CLASSES, fill_value=0)
    )
    print(summary.to_string())

print("\nScript 03 завершено.\n")
