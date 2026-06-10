"""
Ц-04 прообраз | Unified Coefficient Pipeline
Script 01: Завантаження даних + Класифікація препаратів

Мета:
  1. Завантажити коефіцієнти для SOURCE_DATASET (SP4 / SP3 / SP1).
  2. Розрахувати N_MARKETS per DRUGS_ID.
  3. Приєднати drug_classification.csv.
  4. Відфільтрувати препарати з N_MARKETS < MIN_N_MARKETS → DATA_INSUFFICIENT.
  5. Зберегти розбиття по класах для Script 02.

Вхід:
  pipeline/config/paths.py      → шляхи до файлів
  pipeline/config/parameters.py → мінімальний поріг N_MARKETS

Вихід:
  data/output/01_classified_input.csv    — препарати що пройшли фільтр
  data/output/01_data_insufficient.csv   — препарати що не пройшли

Запуск (з кореня proxima):
  /opt/miniconda3/envs/proxima/bin/python3 \
      substitution_coefficient_validation/study_03_pharmacy_categorization/ \
      pipeline/scripts/01_classify.py
"""

import sys
from pathlib import Path

# ═══════════════════════════════════════════════════════════════
# ШЛЯХИ — Pipeline root у sys.path для чистого імпорту config
# ═══════════════════════════════════════════════════════════════

SCRIPT_DIR    = Path(__file__).resolve().parent
PIPELINE_ROOT = SCRIPT_DIR.parent   # study_03_pharmacy_categorization/pipeline/

sys.path.insert(0, str(PIPELINE_ROOT))
import config.paths      as cfg   # noqa: E402
import config.parameters as P     # noqa: E402

import pandas as pd

# ═══════════════════════════════════════════════════════════════
# 1. ІНІЦІАЛІЗАЦІЯ: директорії та логування
# ═══════════════════════════════════════════════════════════════

cfg.OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

print("=" * 60)
print("Script 01 — Класифікація вхідних даних")
print(f"Датасет : {cfg.CURRENT_DATASET_LABEL}")
print(f"Поріг   : N_MARKETS >= {P.MIN_N_MARKETS}")
print("=" * 60)


# ═══════════════════════════════════════════════════════════════
# 2. ЗАВАНТАЖЕННЯ КОЕФІЦІЄНТІВ (SP4 або per-market для SP3/SP1)
# ═══════════════════════════════════════════════════════════════

def load_coefficients() -> pd.DataFrame:
    """
    Повертає DataFrame з колонками:
      CLIENT_ID, DRUGS_ID, DRUGS_NAME, INN_ID, INN_NAME, SHARE_INTERNAL
    """
    if cfg.SOURCE_DATASET == "sp4":
        print(f"\n[load] SP4 агрегований файл: {cfg.SP4_COEFFICIENTS_CSV.name}")
        df = pd.read_csv(cfg.SP4_COEFFICIENTS_CSV)
        # Зберігаємо копію в output для трасабельності
        out_path = cfg.COEFS_INPUT_CSV
        df.to_csv(out_path, index=False)
        print(f"       → збережено копію: {out_path.relative_to(PIPELINE_ROOT)}")
        return df

    # SP3 або SP1: збираємо per-market файли
    print(f"\n[load] Сканування per-market папок: {cfg.CROSS_MARKET_DATA_DIR}")
    market_dirs = sorted(cfg.CROSS_MARKET_DATA_DIR.glob(cfg.SUB_COEF_DIR_PATTERN))
    print(f"       Знайдено {len(market_dirs)} ринків")

    frames = []
    for market_dir in market_dirs:
        files = list(market_dir.glob(cfg.SUB_COEF_FILE_PATTERN))
        if not files:
            continue
        part = pd.read_csv(files[0], usecols=["CLIENT_ID", "DRUGS_ID", "DRUGS_NAME",
                                               "INN_ID", "INN_NAME", "SHARE_INTERNAL"])
        frames.append(part)

    if not frames:
        raise RuntimeError(f"Не знайдено жодного sub_coef файлу в {cfg.CROSS_MARKET_DATA_DIR}")

    df = pd.concat(frames, ignore_index=True)
    df.to_csv(cfg.COEFS_INPUT_CSV, index=False)
    print(f"       → агрегований файл збережено: {cfg.COEFS_INPUT_CSV.name}")
    print(f"       Рядків: {len(df):,} | DRUGS_ID унікальних: {df['DRUGS_ID'].nunique()}")
    return df


coef_df = load_coefficients()

# ═══════════════════════════════════════════════════════════════
# 3. N_MARKETS per DRUGS_ID
# ═══════════════════════════════════════════════════════════════

print("\n[step 3] Підрахунок N_MARKETS per DRUGS_ID...")
n_markets = (
    coef_df
    .groupby("DRUGS_ID")["CLIENT_ID"]
    .nunique()
    .rename("N_MARKETS")
    .reset_index()
)
print(f"         Препаратів з ринковими даними: {len(n_markets)}")

# ═══════════════════════════════════════════════════════════════
# 4. ЗАВАНТАЖЕННЯ КЛАСИФІКАЦІЇ (Study 02)
# ═══════════════════════════════════════════════════════════════

print(f"\n[step 4] Класифікація: {cfg.CLASSIFICATION_CSV.name}")
clf_df = pd.read_csv(cfg.CLASSIFICATION_CSV, usecols=[
    "DRUGS_ID", "DRUGS_NAME", "INN_ID", "INN_NAME",
    "DRUG_CLASS", "FINAL_DIP_DECISION", "FINAL_IQR", "CONFIDENCE_LEVEL",
    "N_AVAILABLE",
])
print(f"         Рядків: {len(clf_df)} | DRUG_CLASS:\n{clf_df['DRUG_CLASS'].value_counts().to_string()}")

# ═══════════════════════════════════════════════════════════════
# 5. MERGE: класифікація + N_MARKETS
# ═══════════════════════════════════════════════════════════════

print("\n[step 5] Об'єднання...")
merged = clf_df.merge(n_markets, on="DRUGS_ID", how="left")
merged["N_MARKETS"] = merged["N_MARKETS"].fillna(0).astype(int)

# Препарати у класифікації, але відсутні у target датасеті
no_data = merged[merged["N_MARKETS"] == 0]
if len(no_data) > 0:
    print(f"  УВАГА: {len(no_data)} препаратів з класифікації відсутні у {cfg.SOURCE_DATASET} датасеті")
    print(f"         Вони будуть записані в DATA_INSUFFICIENT з N_MARKETS=0")

# ═══════════════════════════════════════════════════════════════
# 6. ФІЛЬТРАЦІЯ
# ═══════════════════════════════════════════════════════════════

print(f"\n[step 6] Фільтрація: поріг N_MARKETS >= {P.MIN_N_MARKETS}")

sufficient   = merged[merged["N_MARKETS"] >= P.MIN_N_MARKETS].copy()
insufficient = merged[merged["N_MARKETS"] <  P.MIN_N_MARKETS].copy()

print(f"  Достатні  : {len(sufficient)} препаратів")
print(f"  Недостатні: {len(insufficient)} препаратів")

# ─── Колонки вихідних файлів ───────────────────────────────────

OUT_COLS = [
    "DRUGS_ID", "DRUGS_NAME", "INN_ID", "INN_NAME",
    "DRUG_CLASS", "N_MARKETS", "N_AVAILABLE",
    "FINAL_DIP_DECISION", "FINAL_IQR", "CONFIDENCE_LEVEL",
]

# ═══════════════════════════════════════════════════════════════
# 7. ЗБЕРЕЖЕННЯ ФАЙЛІВ
# ═══════════════════════════════════════════════════════════════

sufficient[OUT_COLS].to_csv(cfg.CLASSIFIED_CSV, index=False)
insufficient[OUT_COLS].to_csv(cfg.DATA_INSUFFICIENT_CSV, index=False)

print(f"\n[output] {cfg.CLASSIFIED_CSV.name}      → {len(sufficient)} рядків")
print(f"[output] {cfg.DATA_INSUFFICIENT_CSV.name} → {len(insufficient)} рядків")

# ═══════════════════════════════════════════════════════════════
# 8. ПІДСУМКОВИЙ ЗВІТ
# ═══════════════════════════════════════════════════════════════

print("\n" + "=" * 60)
print("ПІДСУМОК — розподіл по класах (достатні препарати)")
print("=" * 60)

class_summary = (
    sufficient
    .groupby("DRUG_CLASS")["DRUGS_ID"]
    .count()
    .rename("N_DRUGS")
    .reindex(P.ALL_CLASSES, fill_value=0)
)

for cls, count in class_summary.items():
    marker = "✓" if count > 0 else "–"
    print(f"  {marker} {cls:<25} {count:>4} препаратів")

print(f"\n  РАЗОМ достатніх  : {len(sufficient)}")
print(f"  РАЗОМ недостатніх: {len(insufficient)}")
print(f"  Датасет          : {cfg.CURRENT_DATASET_LABEL}")
print("=" * 60)
print("Script 01 завершено.\n")
