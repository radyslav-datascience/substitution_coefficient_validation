"""
Study 03 | Methods Research: MULTIMODAL_PEAKS
Script 01: Підготовка датасету

Мета:
  Витягти 3 MULTIMODAL_PEAKS SKU з SP4 коефіцієнтів → peaks_dataset.csv
  і вивести детальний per-drug звіт для ручної верифікації.

  MULTIMODAL_PEAKS = препарати з підтвердженими статистично значущими піками
  (Dip Test = multimodal). Усього 3 SKU в поточному датасеті.

  Pipeline Funnel для PEAKS не будується окремо — він вже зафіксований
  у SPREAD Script 01 (6d: MULTIMODAL_PEAKS = 3 SKU, 0.8% від дослідження).

Вхід:
  study_02/data/sp4_coefficients.csv
  study_02/data/classification/drug_classification.csv

Вихід:
  data/peaks_dataset.csv
    → 3 SKU, повний набір ринків, SHARE_INTERNAL per market
    → з метаданими: INN_NAME, N_AVAILABLE, FINAL_IQR, CONFIDENCE_LEVEL, etc.

Запуск:
  /opt/miniconda3/envs/proxima/bin/python3 \
      substitution_coefficient_validation/study_03_pharmacy_categorization/ \
      methods_research/multimodal_peaks/scripts/01_prepare_dataset.py
"""

import sys
from pathlib import Path

import pandas as pd

# ═══════════════════════════════════════════════════════════════
# ШЛЯХИ
# ═══════════════════════════════════════════════════════════════

SCRIPT_DIR      = Path(__file__).resolve().parent
PEAKS_DIR       = SCRIPT_DIR.parent                    # methods_research/multimodal_peaks/
STUDY_03_DIR    = PEAKS_DIR.parents[1]                 # study_03_pharmacy_categorization/
VALIDATION_ROOT = STUDY_03_DIR.parent                  # substitution_coefficient_validation/

# Підключаємо конфіг шляхів (validation_root/config/paths.py)
sys.path.insert(0, str(VALIDATION_ROOT))
from config.paths import STUDY_02_ROOT

# Вхідні файли
SP4_COEFFICIENTS   = STUDY_02_ROOT / "data" / "sp4_coefficients.csv"
CLASSIFICATION_CSV = STUDY_02_ROOT / "data" / "classification" / "drug_classification.csv"

# Вихідні файли
DATA_DIR    = PEAKS_DIR / "data"
OUTPUT_CSV  = DATA_DIR / "peaks_dataset.csv"

# TARGET_CLASS визначається локально (уникаємо конфлікту з validation_root/config/)
TARGET_CLASS = "MULTIMODAL_PEAKS"

META_COLS = [
    # Не включаємо: DRUGS_NAME, INN_ID, INN_NAME — вони вже є в sp4_coefficients.csv
    # (уникаємо конфлікту суфіксів _x/_y при merge)
    "N_AVAILABLE",
    "MIN_N_DECISION",
    "FINAL_IQR",
    "FINAL_DIP_DECISION",
    "FINAL_CONFIDENCE",
    "CONFIDENCE_LEVEL",
    "MEDIAN_SHARE_INTERNAL",
    "STD_SHARE_INTERNAL",
    "DRUG_CLASS",
]


# ═══════════════════════════════════════════════════════════════
# MAIN
# ═══════════════════════════════════════════════════════════════

def main() -> None:
    print("Script 01: Підготовка датасету MULTIMODAL_PEAKS")
    print("─" * 55)

    DATA_DIR.mkdir(parents=True, exist_ok=True)

    # ── 1. Завантаження класифікації ─────────────────────────
    print("\n1. Завантаження drug_classification.csv ...")
    clf = pd.read_csv(CLASSIFICATION_CSV)
    clf["DRUGS_ID"] = clf["DRUGS_ID"].astype(str)

    total = len(clf)
    class_counts = clf["DRUG_CLASS"].value_counts()
    print(f"   Всього SKU у дослідженні: {total}")
    for cls in ["UNIMODAL", "MULTIMODAL_SPREAD", "MULTIMODAL_PEAKS", "BORDERLINE"]:
        cnt = class_counts.get(cls, 0)
        print(f"     {cls:<20s}: {cnt:3d} SKU  ({cnt / total * 100:.1f}%)")

    # ── 2. Фільтрація PEAKS ───────────────────────────────────
    peaks_clf = clf[clf["DRUG_CLASS"] == TARGET_CLASS].copy()
    peaks_ids = set(peaks_clf["DRUGS_ID"])
    print(f"\n2. Відфільтровано {TARGET_CLASS}: {len(peaks_clf)} SKU")

    # ── 3. Завантаження SP4 коефіцієнтів ─────────────────────
    print("\n3. Завантаження sp4_coefficients.csv ...")
    coefs = pd.read_csv(SP4_COEFFICIENTS)
    coefs["DRUGS_ID"] = coefs["DRUGS_ID"].astype(str)
    print(f"   Рядків: {len(coefs):,}  |  ринків: {coefs['CLIENT_ID'].nunique():,}"
          f"  |  SKU: {coefs['DRUGS_ID'].nunique()}")

    # ── 4. Фільтрація коефіцієнтів для PEAKS ─────────────────
    coefs_peaks = coefs[coefs["DRUGS_ID"].isin(peaks_ids)].copy()

    missing = peaks_ids - set(coefs_peaks["DRUGS_ID"])
    if missing:
        print(f"\n   УВАГА: {len(missing)} SKU відсутні в sp4_coefficients.csv: {missing}")
    else:
        print(f"   Всі {len(peaks_ids)} PEAKS SKU знайдені в коефіцієнтах ✓")

    # ── 5. Додавання метаданих ────────────────────────────────
    meta = peaks_clf[["DRUGS_ID"] + [c for c in META_COLS if c in peaks_clf.columns]].copy()
    result = coefs_peaks.merge(meta, on="DRUGS_ID", how="left")

    result.to_csv(OUTPUT_CSV, index=False)
    print(f"\n4. Збережено → {OUTPUT_CSV.name}")
    print(f"   Рядків: {len(result)}  |  SKU: {result['DRUGS_ID'].nunique()}")

    # ── 6. Детальний per-drug звіт ────────────────────────────
    print("\n" + "═" * 65)
    print("ДЕТАЛЬНИЙ ЗВІТ ПО КОЖНОМУ PEAKS ПРЕПАРАТУ")
    print("═" * 65)

    for drugs_id in sorted(result["DRUGS_ID"].unique()):
        drug_data = result[result["DRUGS_ID"] == drugs_id]
        row_meta  = drug_data.iloc[0]

        share = drug_data["SHARE_INTERNAL"]
        n_markets = len(drug_data)

        inn  = row_meta.get("INN_NAME", "—")
        name = row_meta.get("DRUGS_NAME", "—")
        iqr  = row_meta.get("FINAL_IQR", float("nan"))
        conf = row_meta.get("CONFIDENCE_LEVEL", "—")
        dip  = row_meta.get("FINAL_DIP_DECISION", "—")
        med  = row_meta.get("MEDIAN_SHARE_INTERNAL", float("nan"))

        # Розподіл по децилях
        quantiles = share.quantile([0.10, 0.25, 0.50, 0.75, 0.90])

        print(f"\n  DRUGS_ID : {drugs_id}")
        print(f"  INN      : {inn}")
        print(f"  Назва    : {name[:70]}")
        print(f"  N_MARKETS: {n_markets}  (N_AVAILABLE з класифікації: {row_meta.get('N_AVAILABLE', '?')})")
        print(f"  Dip Test : {dip}  |  FINAL_IQR: {iqr:.4f}  |  {conf}")
        print(f"  SHARE_INTERNAL розподіл:")
        print(f"    min={share.min():.4f}  P10={quantiles[0.10]:.4f}  P25={quantiles[0.25]:.4f}"
              f"  median={quantiles[0.50]:.4f}  P75={quantiles[0.75]:.4f}"
              f"  P90={quantiles[0.90]:.4f}  max={share.max():.4f}")
        print(f"    mean={share.mean():.4f}  std={share.std():.4f}")

        # Перевірка санітарна
        sanity_ok = True
        if dip != "multimodal":
            print(f"    [!] УВАГА: FINAL_DIP_DECISION = '{dip}', очікувалось 'multimodal'")
            sanity_ok = False
        if n_markets < 20:
            print(f"    [!] УВАГА: N_MARKETS = {n_markets} < 20 (мінімальний поріг)")
            sanity_ok = False
        if sanity_ok:
            print(f"    ✓ Sanity check пройдено")

    print("\n" + "═" * 65)
    print(f"Готово. Датасет збережено: {OUTPUT_CSV}")
    print("Наступний крок: Script 02 — GMM аналіз")


if __name__ == "__main__":
    main()
