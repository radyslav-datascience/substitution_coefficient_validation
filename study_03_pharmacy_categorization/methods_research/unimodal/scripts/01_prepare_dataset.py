"""
Study 03 | Methods Research: UNIMODAL
Script 01: Підготовка датасету

Мета:
  Витягти 276 UNIMODAL SKU з SP4 коефіцієнтів → unimodal_dataset.csv.
  Додати метадані з drug_classification.csv (IQR, N_AVAILABLE тощо).
  Виконати sanity-перевірку: підтвердити що IQR ≤ 0.20 для всіх SKU.

Джерела даних:
  - substitution_coefficient_validation/config/paths.py  (спільні шляхи)
  - study_02/data/sp4_coefficients.csv
  - study_02/data/classification/drug_classification.csv
  - study_02/core_parameters/parameters.py  (MIN_AVAILABLE_MARKETS)

Вихід:
  - methods_research/unimodal/data/unimodal_dataset.csv

Примітка:
  Pipeline Funnel (xlsx) вже створено Script 01 фази MULTIMODAL_SPREAD.
  Тут виводимо скорочений summary до консолі.

Запуск:
  /opt/miniconda3/envs/proxima/bin/python \
      substitution_coefficient_validation/study_03_pharmacy_categorization/ \
      methods_research/unimodal/scripts/01_prepare_dataset.py
"""

import sys
from pathlib import Path

import pandas as pd

# ═══════════════════════════════════════════════════════════════
# ШЛЯХИ
# ═══════════════════════════════════════════════════════════════

SCRIPT_DIR      = Path(__file__).resolve().parent
UNIMODAL_DIR    = SCRIPT_DIR.parent                   # methods_research/unimodal/
STUDY_03_DIR    = UNIMODAL_DIR.parents[1]             # study_03_pharmacy_categorization/
VALIDATION_ROOT = STUDY_03_DIR.parent                 # substitution_coefficient_validation/

# Підключаємо спільні шляхи
sys.path.insert(0, str(VALIDATION_ROOT))
from config.paths import STUDY_02_ROOT

# TARGET_DRUG_CLASS визначений локально (не імпортуємо config тут,
# щоб уникнути конфлікту між unimodal/config/ та validation_root/config/)
TARGET_DRUG_CLASS = "UNIMODAL"

# Вхідні файли
SP4_COEFFICIENTS   = STUDY_02_ROOT / "data" / "sp4_coefficients.csv"
CLASSIFICATION_CSV = STUDY_02_ROOT / "data" / "classification" / "drug_classification.csv"

# Параметри Study 02
sys.path.insert(0, str(STUDY_02_ROOT))
from core_parameters.parameters import MIN_AVAILABLE_MARKETS, IQR_SPREAD_THRESHOLD

# Вихідні файли
DATA_DIR        = UNIMODAL_DIR / "data"
OUTPUT_DATASET  = DATA_DIR / "unimodal_dataset.csv"

# ═══════════════════════════════════════════════════════════════
# МЕТАДАНІ — колонки з drug_classification для приєднання
# ═══════════════════════════════════════════════════════════════

META_COLS = [
    "INN_ID",
    "INN_NAME",
    "MIN_N_DECISION",
    "FINAL_IQR",
    "CONFIDENCE_LEVEL",
    "N_AVAILABLE",
    "MEDIAN_SHARE_INTERNAL",
    "STD_SHARE_INTERNAL",
]

# ═══════════════════════════════════════════════════════════════
# ДОПОМІЖНІ ФУНКЦІЇ
# ═══════════════════════════════════════════════════════════════

def _pct(part: int, total: int) -> str:
    return f"{part / total * 100:.1f}%" if total else "—"


def print_funnel(classification: pd.DataFrame, unimodal: pd.DataFrame,
                 dataset: pd.DataFrame) -> None:
    """Вивести скорочену воронку до консолі."""
    total_clf  = len(classification)
    by_class   = classification["DRUG_CLASS"].value_counts()
    n_uni      = by_class.get(TARGET_DRUG_CLASS, 0)
    n_markets  = dataset["DRUGS_ID"].nunique()
    n_rows     = len(dataset)
    per_sku    = dataset.groupby("DRUGS_ID").size()

    print()
    print("=" * 65)
    print("PIPELINE FUNNEL: UNIMODAL")
    print("=" * 65)
    print(f"  Всього SKU у класифікації (Study 02):  {total_clf}")
    for cls in ["UNIMODAL", "MULTIMODAL_SPREAD", "MULTIMODAL_PEAKS", "BORDERLINE"]:
        n = by_class.get(cls, 0)
        marker = " ←" if cls == TARGET_DRUG_CLASS else ""
        print(f"    {cls:<22} {n:>4}  ({_pct(n, total_clf)}){marker}")
    print(f"\n  Відфільтровано {TARGET_DRUG_CLASS}:      {n_uni} SKU")
    print(f"  Рядків у датасеті:               {n_rows}")
    print(f"  Ринків per SKU:  "
          f"min={per_sku.min()}, median={per_sku.median():.0f}, max={per_sku.max()}")
    print("=" * 65)


def sanity_check_iqr(unimodal_meta: pd.DataFrame) -> None:
    """
    Перевірити що FINAL_IQR ≤ IQR_SPREAD_THRESHOLD для всіх UNIMODAL SKU.
    UNIMODAL визначається саме цим критерієм у Study 02.
    """
    violations = unimodal_meta[unimodal_meta["FINAL_IQR"] > IQR_SPREAD_THRESHOLD]
    if violations.empty:
        print(f"\n  [OK] Sanity check IQR: всі {len(unimodal_meta)} SKU "
              f"мають FINAL_IQR ≤ {IQR_SPREAD_THRESHOLD} ✓")
    else:
        print(f"\n  [УВАГА] {len(violations)} SKU мають FINAL_IQR > {IQR_SPREAD_THRESHOLD}:")
        for _, row in violations.iterrows():
            print(f"    DRUGS_ID={row['DRUGS_ID']}  INN={row.get('INN_NAME','?')}  "
                  f"IQR={row['FINAL_IQR']:.4f}")

    # Розподіл IQR по діапазонах
    iqr_vals = unimodal_meta["FINAL_IQR"]
    print(f"\n  Розподіл FINAL_IQR по UNIMODAL SKU:")
    print(f"    min={iqr_vals.min():.4f}  median={iqr_vals.median():.4f}  "
          f"max={iqr_vals.max():.4f}")
    bins   = [0.00, 0.05, 0.10, 0.15, 0.20, 1.00]
    labels = ["0.00–0.05", "0.05–0.10", "0.10–0.15", "0.15–0.20", "> 0.20"]
    cuts = pd.cut(iqr_vals, bins=bins, labels=labels, include_lowest=True)
    for lbl, cnt in cuts.value_counts().reindex(labels, fill_value=0).items():
        print(f"    {lbl}: {cnt} SKU  ({_pct(cnt, len(unimodal_meta))})")


# ═══════════════════════════════════════════════════════════════
# MAIN
# ═══════════════════════════════════════════════════════════════

def main() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)

    # ── 1. Завантаження класифікації ────────────────────────────
    print("Завантаження drug_classification.csv ...")
    classification = pd.read_csv(CLASSIFICATION_CSV)
    print(f"  Всього SKU: {len(classification)}")

    # ── 2. Фільтрація UNIMODAL ──────────────────────────────────
    unimodal = classification[
        classification["DRUG_CLASS"] == TARGET_DRUG_CLASS
    ].copy()
    unimodal["DRUGS_ID"] = unimodal["DRUGS_ID"].astype(str)
    unimodal_ids = set(unimodal["DRUGS_ID"])
    print(f"  Відфільтровано {TARGET_DRUG_CLASS}: {len(unimodal)} SKU")

    # ── 3. Завантаження sp4_coefficients ────────────────────────
    print("\nЗавантаження sp4_coefficients.csv ...")
    coefs = pd.read_csv(SP4_COEFFICIENTS)
    coefs["DRUGS_ID"] = coefs["DRUGS_ID"].astype(str)
    print(f"  Рядків: {len(coefs)}  |  "
          f"Ринків: {coefs['CLIENT_ID'].nunique()}  |  "
          f"SKU: {coefs['DRUGS_ID'].nunique()}")

    # ── 4. Фільтрація коефіцієнтів для UNIMODAL ─────────────────
    coefs_uni = coefs[coefs["DRUGS_ID"].isin(unimodal_ids)].copy()
    missing   = unimodal_ids - set(coefs_uni["DRUGS_ID"])
    if missing:
        print(f"  УВАГА: {len(missing)} SKU відсутні в sp4_coefficients.csv: "
              f"{sorted(missing)[:5]}{'...' if len(missing) > 5 else ''}")
    else:
        print(f"  Всі {len(unimodal_ids)} UNIMODAL SKU знайдені ✓")

    # ── 5. Приєднання метаданих ──────────────────────────────────
    # Беремо META_COLS з classification; INN_ID та INN_NAME можуть вже бути
    # в coefs — якщо є, перевантажуємо з classification для консистентності
    available_meta = [c for c in META_COLS if c in unimodal.columns]
    meta = unimodal[["DRUGS_ID"] + available_meta].copy()

    # Видаляємо дублікати META_COLS з coefs_uni перед merge
    drop_from_coefs = [c for c in available_meta if c in coefs_uni.columns]
    coefs_uni = coefs_uni.drop(columns=drop_from_coefs, errors="ignore")

    dataset = coefs_uni.merge(meta, on="DRUGS_ID", how="left")

    # ── 6. Sanity check ──────────────────────────────────────────
    print(f"\nSanity check IQR (UNIMODAL = IQR ≤ {IQR_SPREAD_THRESHOLD}):")
    sanity_check_iqr(unimodal)

    # ── 7. Збереження ────────────────────────────────────────────
    dataset.to_csv(OUTPUT_DATASET, index=False)
    print(f"\nЗбережено → {OUTPUT_DATASET.name}")
    print(f"  Рядків: {len(dataset)}  |  SKU: {dataset['DRUGS_ID'].nunique()}")

    # ── 8. Funnel summary ────────────────────────────────────────
    print_funnel(classification, unimodal, dataset)


if __name__ == "__main__":
    main()
