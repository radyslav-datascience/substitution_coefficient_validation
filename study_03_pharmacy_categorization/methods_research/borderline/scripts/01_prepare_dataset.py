"""
Study 03 | Methods Research: BORDERLINE
Script 01: Підготовка датасету + Sub-класифікація

Мета:
  Витягти 17 BORDERLINE SKU з SP4 коефіцієнтів → borderline_dataset.csv
  та виконати sub-класифікацію кожного препарату для вибору методу аналізу.

Sub-класифікація (per SKU):
  FINAL_DIP_DECISION = multimodal               → SUB_CLASS = "PEAKS_LIKE"   → метод GMM
  FINAL_DIP_DECISION = unimodal, IQR > 0.20     → SUB_CLASS = "SPREAD_LIKE"  → GMM/THRESHOLD
  FINAL_DIP_DECISION = unimodal, IQR ≤ 0.20     → SUB_CLASS = "UNIMODAL_LIKE" → медіана

Вхід:
  study_02/data/sp4_coefficients.csv
  study_02/data/classification/drug_classification.csv

Вихід:
  data/borderline_dataset.csv
    → 17 SKU, рядок per ринок, SHARE_INTERNAL + метадані + SUB_CLASS

Запуск:
  /opt/miniconda3/envs/proxima/bin/python3 \
      substitution_coefficient_validation/study_03_pharmacy_categorization/ \
      methods_research/borderline/scripts/01_prepare_dataset.py
"""

import sys
from pathlib import Path

import pandas as pd

# ═══════════════════════════════════════════════════════════════
# ШЛЯХИ
# ═══════════════════════════════════════════════════════════════

SCRIPT_DIR      = Path(__file__).resolve().parent
BORDERLINE_DIR  = SCRIPT_DIR.parent                    # methods_research/borderline/
STUDY_03_DIR    = BORDERLINE_DIR.parents[1]            # study_03_pharmacy_categorization/
VALIDATION_ROOT = STUDY_03_DIR.parent                  # substitution_coefficient_validation/

sys.path.insert(0, str(VALIDATION_ROOT))
from config.paths import STUDY_02_ROOT

# Локальні константи визначені inline (уникаємо конфлікту пакету config)
TARGET_DRUG_CLASS    = "BORDERLINE"
IQR_SPREAD_THRESHOLD = 0.20

SP4_COEFFICIENTS   = STUDY_02_ROOT / "data" / "sp4_coefficients.csv"
CLASSIFICATION_CSV = STUDY_02_ROOT / "data" / "classification" / "drug_classification.csv"

DATA_DIR   = BORDERLINE_DIR / "data"
OUTPUT_CSV = DATA_DIR / "borderline_dataset.csv"

META_COLS = [
    # DRUGS_NAME, INN_ID, INN_NAME не включаємо — вже в sp4_coefficients.csv
    "N_AVAILABLE",
    "MIN_N_DECISION",
    "FINAL_IQR",
    "FINAL_DIP_DECISION",
    "FINAL_CONFIDENCE",
    "FINAL_CV_IQR",
    "CONFIDENCE_LEVEL",
    "MEDIAN_SHARE_INTERNAL",
    "STD_SHARE_INTERNAL",
    "BLOCKING_FACTOR",
    "DOMINANT_STOP_REASON",
    "DRUG_CLASS",
]


# ═══════════════════════════════════════════════════════════════
# SUB-КЛАСИФІКАЦІЯ
# ═══════════════════════════════════════════════════════════════

def assign_sub_class(dip: str, iqr: float) -> str:
    """Визначити SUB_CLASS для BORDERLINE препарату."""
    if dip == "multimodal":
        return "PEAKS_LIKE"
    if iqr > IQR_SPREAD_THRESHOLD:
        return "SPREAD_LIKE"
    return "UNIMODAL_LIKE"


def assign_method(sub_class: str) -> str:
    """Метод аналізу для sub-класу."""
    return {
        "PEAKS_LIKE":    "GMM",
        "SPREAD_LIKE":   "GMM/THRESHOLD",
        "UNIMODAL_LIKE": "MEDIAN",
    }[sub_class]


# ═══════════════════════════════════════════════════════════════
# MAIN
# ═══════════════════════════════════════════════════════════════

def main() -> None:
    print("Script 01: Підготовка датасету BORDERLINE")
    print("─" * 55)

    DATA_DIR.mkdir(parents=True, exist_ok=True)

    # ── 1. Класифікація ───────────────────────────────────────
    print("\n1. Завантаження drug_classification.csv ...")
    clf = pd.read_csv(CLASSIFICATION_CSV)
    clf["DRUGS_ID"] = clf["DRUGS_ID"].astype(str)

    total = len(clf)
    class_counts = clf["DRUG_CLASS"].value_counts()
    print(f"   Всього SKU у дослідженні: {total}")
    for cls in ["UNIMODAL", "MULTIMODAL_SPREAD", "MULTIMODAL_PEAKS", "BORDERLINE"]:
        cnt = class_counts.get(cls, 0)
        print(f"     {cls:<20s}: {cnt:3d}  ({cnt / total * 100:.1f}%)")

    # ── 2. Фільтрація BORDERLINE ──────────────────────────────
    bl_clf = clf[clf["DRUG_CLASS"] == TARGET_DRUG_CLASS].copy()
    bl_ids = set(bl_clf["DRUGS_ID"])
    print(f"\n2. Відфільтровано BORDERLINE: {len(bl_clf)} SKU")

    # ── 3. SP4 коефіцієнти ────────────────────────────────────
    print("\n3. Завантаження sp4_coefficients.csv ...")
    coefs = pd.read_csv(SP4_COEFFICIENTS)
    coefs["DRUGS_ID"] = coefs["DRUGS_ID"].astype(str)
    print(f"   Рядків: {len(coefs):,}  |  ринків: {coefs['CLIENT_ID'].nunique():,}"
          f"  |  SKU: {coefs['DRUGS_ID'].nunique()}")

    coefs_bl = coefs[coefs["DRUGS_ID"].isin(bl_ids)].copy()
    missing = bl_ids - set(coefs_bl["DRUGS_ID"])
    if missing:
        print(f"\n   УВАГА: {len(missing)} SKU відсутні в sp4_coefficients.csv: {missing}")
    else:
        print(f"   Всі {len(bl_ids)} BORDERLINE SKU знайдені в коефіцієнтах ✓")

    # ── 4. Злиття метаданих ───────────────────────────────────
    meta = bl_clf[["DRUGS_ID"] + [c for c in META_COLS if c in bl_clf.columns]].copy()
    result = coefs_bl.merge(meta, on="DRUGS_ID", how="left")

    # ── 5. Sub-класифікація ───────────────────────────────────
    result["SUB_CLASS"] = result.apply(
        lambda r: assign_sub_class(r["FINAL_DIP_DECISION"], r["FINAL_IQR"]),
        axis=1,
    )
    result["METHOD"] = result["SUB_CLASS"].map({
        "PEAKS_LIKE":    "GMM",
        "SPREAD_LIKE":   "GMM/THRESHOLD",
        "UNIMODAL_LIKE": "MEDIAN",
    })

    result.to_csv(OUTPUT_CSV, index=False)
    print(f"\n4. Збережено → {OUTPUT_CSV.name}")
    print(f"   Рядків: {len(result):,}  |  SKU: {result['DRUGS_ID'].nunique()}")

    # ── 6. Зведення sub-класів ────────────────────────────────
    print("\n" + "═" * 65)
    print("SUB-КЛАСИФІКАЦІЯ BORDERLINE ПРЕПАРАТІВ")
    print("═" * 65)

    sub_summary = (
        result.drop_duplicates("DRUGS_ID")
        .groupby("SUB_CLASS")
        .size()
        .rename("N_SKU")
        .reset_index()
    )
    for _, row in sub_summary.iterrows():
        method = assign_method(row["SUB_CLASS"])
        print(f"  {row['SUB_CLASS']:<16s}: {row['N_SKU']:2d} SKU  → метод: {method}")

    # ── 7. Детальний звіт per drug ────────────────────────────
    print("\n" + "─" * 65)
    print(f"{'DRUGS_ID':<10} {'INN':<16} {'N':>4}  {'IQR':>6}  {'DIP':<12} {'SUB_CLASS':<16} {'BLOCK'}")
    print("─" * 65)

    for drugs_id in sorted(result["DRUGS_ID"].unique()):
        row = result[result["DRUGS_ID"] == drugs_id].iloc[0]
        inn   = str(row.get("INN_NAME", "—"))[:15]
        n     = int(row.get("N_AVAILABLE", 0))
        iqr   = float(row.get("FINAL_IQR", 0))
        dip   = str(row.get("FINAL_DIP_DECISION", "—"))
        sub   = str(row.get("SUB_CLASS", "—"))
        block = str(row.get("BLOCKING_FACTOR", "—"))
        print(f"  {drugs_id:<10} {inn:<16} {n:>4}  {iqr:>6.4f}  {dip:<12} {sub:<16} {block}")

    # ── 8. Sanity checks ──────────────────────────────────────
    print("\n" + "─" * 65)
    print("SANITY CHECKS")
    per_drug = result.drop_duplicates("DRUGS_ID")
    n_ok  = (per_drug["N_AVAILABLE"].fillna(0) >= 20).sum()
    n_low = (per_drug["N_AVAILABLE"].fillna(0) < 20).sum()
    print(f"  N_AVAILABLE ≥ 20 : {n_ok}/{len(per_drug)} SKU")
    if n_low:
        low_ids = per_drug[per_drug["N_AVAILABLE"] < 20]["DRUGS_ID"].tolist()
        print(f"  УВАГА N < 20     : {low_ids}")
    print(f"  DRUG_CLASS = BORDERLINE для всіх: "
          f"{'✓' if (per_drug['DRUG_CLASS'] == 'BORDERLINE').all() else '✗ ПОМИЛКА'}")

    print(f"\nГотово. Наступний крок: Script 02 — аналіз (GMM / THRESHOLD / MEDIAN per sub-class)")


if __name__ == "__main__":
    main()
