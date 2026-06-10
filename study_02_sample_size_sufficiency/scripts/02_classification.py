"""
Study 02: Classification v5.0 — класифікація препаратів + діагностика.

Читає агреговані результати від 01_sequential_analyzer.py,
застосовує пороги класифікації та генерує діагностику для нестабілізованих.

Вхід:  data/sequential/drug_aggregated.csv
Вихід: data/classification/drug_classification.csv
       data/classification/unstable_diagnostics.csv
"""

import sys
from pathlib import Path

import pandas as pd

# ─── Шляхи ───
STUDY_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(STUDY_ROOT.parent))

from study_02_sample_size_sufficiency.core_parameters.parameters import (
    DECISION_STABILITY_THRESHOLD, IQR_CV_THRESHOLD,
    IQR_SPREAD_THRESHOLD, CONFIDENCE_LOW_THRESHOLD,
    DECISION_CLASS_THRESHOLDS,
)

# ─── Шляхи до даних ───
DATA_DIR = STUDY_ROOT / "data"
AGGREGATED_CSV = DATA_DIR / "sequential" / "drug_aggregated.csv"
CLASSIFICATION_DIR = DATA_DIR / "classification"

CLASSIFICATION_CSV = CLASSIFICATION_DIR / "drug_classification.csv"
DIAGNOSTICS_CSV = CLASSIFICATION_DIR / "unstable_diagnostics.csv"


# ══════════════════════════════════════════════════════════════════════════════
# 1. CLASSIFICATION
# ══════════════════════════════════════════════════════════════════════════════

def classify_drug_type(row: pd.Series) -> str:
    """Визначити DRUG_CLASS на основі Dip Test та IQR."""
    if row["FINAL_DIP_DECISION"] == "multimodal":
        return "MULTIMODAL_PEAKS"
    elif row["FINAL_IQR"] > IQR_SPREAD_THRESHOLD:
        return "MULTIMODAL_SPREAD"
    else:
        return "UNIMODAL"


def classify_confidence_level(row: pd.Series) -> str:
    """Визначити CONFIDENCE_LEVEL на основі стабілізації."""
    if row["FINAL_CONFIDENCE"] >= DECISION_STABILITY_THRESHOLD and row["FINAL_CV_IQR"] < IQR_CV_THRESHOLD:
        if row["PCT_SUFFICIENT"] >= 0.5:
            return "CONFIDENT"
    if row["FINAL_CONFIDENCE"] >= CONFIDENCE_LOW_THRESHOLD:
        return "LOW_CONFIDENCE"
    return "BORDERLINE"


def classify_speed(row: pd.Series) -> str:
    """Визначити DECISION_SPEED_CLASS (тільки для CONFIDENT)."""
    if row["CONFIDENCE_LEVEL"] != "CONFIDENT":
        return ""
    min_n = row["MIN_N_DECISION"]
    if min_n <= DECISION_CLASS_THRESHOLDS["FAST"]:
        return "FAST"
    elif min_n <= DECISION_CLASS_THRESHOLDS["MODERATE"]:
        return "MODERATE"
    elif min_n <= DECISION_CLASS_THRESHOLDS["SLOW"]:
        return "SLOW"
    return ""


def determine_blocking_factor(row: pd.Series) -> str:
    """Визначити, який критерій блокує стабілізацію."""
    if row["CONFIDENCE_LEVEL"] == "CONFIDENT":
        return ""
    conf_ok = row["FINAL_CONFIDENCE"] >= DECISION_STABILITY_THRESHOLD
    iqr_ok = row["FINAL_CV_IQR"] < IQR_CV_THRESHOLD
    if not conf_ok and not iqr_ok:
        return "BOTH"
    elif not conf_ok:
        return "CONFIDENCE"
    elif not iqr_ok:
        return "IQR_CV"
    return "PCT_SUFFICIENT_LOW"


def apply_classification(agg_df: pd.DataFrame) -> pd.DataFrame:
    """Застосувати всю класифікацію до агрегованих даних."""
    df = agg_df.copy()

    df["CONFIDENCE_LEVEL"] = df.apply(classify_confidence_level, axis=1)

    # DRUG_CLASS: для CONFIDENT та LOW_CONFIDENCE — за даними, для BORDERLINE — BORDERLINE
    df["DRUG_CLASS"] = df.apply(
        lambda r: "BORDERLINE" if r["CONFIDENCE_LEVEL"] == "BORDERLINE"
        else classify_drug_type(r),
        axis=1,
    )

    df["DECISION_SPEED_CLASS"] = df.apply(classify_speed, axis=1)
    df["BLOCKING_FACTOR"] = df.apply(determine_blocking_factor, axis=1)

    return df


# ══════════════════════════════════════════════════════════════════════════════
# 2. DIAGNOSTICS
# ══════════════════════════════════════════════════════════════════════════════

def build_diagnostics(classified_df: pd.DataFrame) -> pd.DataFrame:
    """Побудувати діагностику для нестабілізованих препаратів."""
    unstable = classified_df[classified_df["CONFIDENCE_LEVEL"] != "CONFIDENT"].copy()

    if unstable.empty:
        return pd.DataFrame()

    diag = unstable[[
        "DRUGS_ID", "DRUGS_NAME", "INN_NAME",
        "N_AVAILABLE", "MIN_N_DECISION",
        "CONFIDENCE_LEVEL", "DRUG_CLASS",
        "FINAL_CONFIDENCE", "FINAL_CV_IQR", "FINAL_IQR",
        "BLOCKING_FACTOR", "DOMINANT_STOP_REASON",
        "PCT_SUFFICIENT", "N_SUFFICIENT", "N_SHUFFLES",
        "MEDIAN_SHARE_INTERNAL", "STD_SHARE_INTERNAL",
    ]].copy()

    diag = diag.sort_values(["CONFIDENCE_LEVEL", "FINAL_CONFIDENCE"],
                            ascending=[True, False])
    return diag


# ══════════════════════════════════════════════════════════════════════════════
# 3. MAIN
# ══════════════════════════════════════════════════════════════════════════════

def main():
    print("=" * 60)
    print("Study 02: Classification v5.0")
    print("=" * 60)

    # Load
    if not AGGREGATED_CSV.exists():
        raise FileNotFoundError(
            f"Файл {AGGREGATED_CSV} не знайдено. "
            f"Спочатку запустіть: python scripts/01_sequential_analyzer.py"
        )

    print(f"\n[1/3] Завантаження агрегованих даних...")
    agg_df = pd.read_csv(AGGREGATED_CSV)
    print(f"  Завантажено: {len(agg_df)} SKU")

    # Classify
    print(f"\n[2/3] Класифікація...")
    classified = apply_classification(agg_df)

    # Stats
    total = len(classified)
    confident = (classified["CONFIDENCE_LEVEL"] == "CONFIDENT").sum()
    low_conf = (classified["CONFIDENCE_LEVEL"] == "LOW_CONFIDENCE").sum()
    borderline = (classified["CONFIDENCE_LEVEL"] == "BORDERLINE").sum()

    uni = (classified["DRUG_CLASS"] == "UNIMODAL").sum()
    peaks = (classified["DRUG_CLASS"] == "MULTIMODAL_PEAKS").sum()
    spread = (classified["DRUG_CLASS"] == "MULTIMODAL_SPREAD").sum()
    border_cls = (classified["DRUG_CLASS"] == "BORDERLINE").sum()

    print(f"\n  Confidence Level:")
    print(f"    CONFIDENT:      {confident}/{total} ({confident/total*100:.1f}%)")
    print(f"    LOW_CONFIDENCE: {low_conf}/{total} ({low_conf/total*100:.1f}%)")
    print(f"    BORDERLINE:     {borderline}/{total} ({borderline/total*100:.1f}%)")

    print(f"\n  Drug Class:")
    print(f"    UNIMODAL:          {uni}/{total} ({uni/total*100:.1f}%)")
    print(f"    MULTIMODAL_PEAKS:  {peaks}/{total} ({peaks/total*100:.1f}%)")
    print(f"    MULTIMODAL_SPREAD: {spread}/{total} ({spread/total*100:.1f}%)")
    print(f"    BORDERLINE:        {border_cls}/{total} ({border_cls/total*100:.1f}%)")

    if confident > 0:
        speed_counts = classified[classified["CONFIDENCE_LEVEL"] == "CONFIDENT"]["DECISION_SPEED_CLASS"].value_counts()
        print(f"\n  Speed Class (CONFIDENT only):")
        for cls in ["FAST", "MODERATE", "SLOW"]:
            cnt = speed_counts.get(cls, 0)
            print(f"    {cls}: {cnt}/{confident} ({cnt/confident*100:.1f}%)")

    # Diagnostics
    diagnostics = build_diagnostics(classified)

    if not diagnostics.empty:
        not_stab = len(diagnostics)
        blocking = diagnostics["BLOCKING_FACTOR"].value_counts()
        stop_reasons = diagnostics["DOMINANT_STOP_REASON"].value_counts()
        print(f"\n  Діагностика нестабілізованих ({not_stab} SKU):")
        print(f"    Blocking factor:")
        for k, v in blocking.items():
            print(f"      {k}: {v}")
        print(f"    Stop reason:")
        for k, v in stop_reasons.items():
            print(f"      {k}: {v}")

    # Save
    print(f"\n[3/3] Збереження...")
    CLASSIFICATION_DIR.mkdir(parents=True, exist_ok=True)
    classified.to_csv(CLASSIFICATION_CSV, index=False)
    print(f"  -> {CLASSIFICATION_CSV.relative_to(STUDY_ROOT)} ({len(classified)} rows)")

    if not diagnostics.empty:
        diagnostics.to_csv(DIAGNOSTICS_CSV, index=False)
        print(f"  -> {DIAGNOSTICS_CSV.relative_to(STUDY_ROOT)} ({len(diagnostics)} rows)")
    else:
        print(f"  Всі SKU стабілізувались — діагностика не потрібна.")

    print(f"\n{'='*60}")
    print("ГОТОВО")
    print(f"{'='*60}")


if __name__ == "__main__":
    main()
