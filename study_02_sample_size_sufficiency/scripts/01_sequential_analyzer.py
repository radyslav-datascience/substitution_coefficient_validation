"""
Study 02: Sequential Analyzer v5.0 — основні обчислення.

Імітує production pipeline: ринки подаються послідовно per drug,
аналізатор визначає момент, коли тип препарату стабільно визначений.

Два критерії зупинки:
  А) Dip Test confidence >= DECISION_STABILITY_THRESHOLD
  Б) CV(bootstrap IQR) < IQR_CV_THRESHOLD

Механізми захисту:
  - Early Stop: зупинка при відсутності прогресу
  - MAX_MARKETS: жорсткий ліміт ринків per SKU

Вхід:  data/sp4_coefficients.csv (від 00_data_preparation.py)
Вихід: data/sequential/sequential_analysis_raw.csv
       data/sequential/drug_aggregated.csv
"""

import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
import diptest

warnings.filterwarnings("ignore", category=FutureWarning)
warnings.filterwarnings("ignore", category=UserWarning)

# ─── Шляхи ───
STUDY_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(STUDY_ROOT.parent))

from study_02_sample_size_sufficiency.core_parameters.parameters import (
    RANDOM_SEED, MIN_OBSERVATIONS, ANALYSIS_STEP,
    N_BOOTSTRAP_ITERATIONS, BOOTSTRAP_SAMPLE_FRACTION,
    DECISION_STABILITY_THRESHOLD, DIP_TEST_ALPHA,
    IQR_CV_THRESHOLD, N_SHUFFLES, MIN_AVAILABLE_MARKETS,
    MAX_MARKETS, EARLY_STOP_MIN_N, EARLY_STOP_WINDOW, EARLY_STOP_DELTA,
)

# ─── Шляхи до даних ───
DATA_DIR = STUDY_ROOT / "data"
PREPARED_CSV = DATA_DIR / "sp4_coefficients.csv"
SEQUENTIAL_DIR = DATA_DIR / "sequential"

RAW_CSV = SEQUENTIAL_DIR / "sequential_analysis_raw.csv"
AGGREGATED_CSV = SEQUENTIAL_DIR / "drug_aggregated.csv"


# ══════════════════════════════════════════════════════════════════════════════
# 1. DATA LOADING
# ══════════════════════════════════════════════════════════════════════════════

def load_prepared_data() -> pd.DataFrame:
    """Завантажити підготовлений CSV (створюється 00_data_preparation.py)."""
    if not PREPARED_CSV.exists():
        raise FileNotFoundError(
            f"Файл {PREPARED_CSV} не знайдено. "
            f"Спочатку запустіть: python scripts/00_data_preparation.py"
        )
    return pd.read_csv(PREPARED_CSV)


def build_drug_arrays(df: pd.DataFrame) -> dict[int, np.ndarray]:
    """Побудувати dict {DRUGS_ID: array of SHARE_INTERNAL} з фільтром MIN_AVAILABLE."""
    grouped = df.groupby("DRUGS_ID")["SHARE_INTERNAL"].apply(np.array)
    return {did: arr for did, arr in grouped.items()
            if len(arr) >= MIN_AVAILABLE_MARKETS}


def get_drug_meta(df: pd.DataFrame) -> pd.DataFrame:
    """Метадані per drug (перший рядок)."""
    return (df.groupby("DRUGS_ID")
              .agg({"DRUGS_NAME": "first", "INN_ID": "first",
                     "INN_NAME": "first", "NFC1_ID": "first"})
              .reset_index())


# ══════════════════════════════════════════════════════════════════════════════
# 2. BOOTSTRAP ANALYSIS
# ══════════════════════════════════════════════════════════════════════════════

def bootstrap_analysis(data: np.ndarray, rng: np.random.Generator):
    """
    Bootstrap: Dip Test + IQR + Median на одному наборі samples.

    Returns: (decision, confidence, iqr_value, cv_iqr, median_value)
    """
    n = len(data)
    sample_size = max(int(n * BOOTSTRAP_SAMPLE_FRACTION), min(n, MIN_OBSERVATIONS))
    decisions = []
    iqrs = []
    medians = []

    for _ in range(N_BOOTSTRAP_ITERATIONS):
        idx = rng.choice(n, size=sample_size, replace=True)
        sample = data[idx]

        _, p_value = diptest.diptest(sample)
        decisions.append("multimodal" if p_value < DIP_TEST_ALPHA else "unimodal")

        q75, q25 = np.percentile(sample, [75, 25])
        iqrs.append(q75 - q25)
        medians.append(np.median(sample))

    n_uni = decisions.count("unimodal")
    n_multi = decisions.count("multimodal")
    dominant = "unimodal" if n_uni >= n_multi else "multimodal"
    confidence = max(n_uni, n_multi) / len(decisions)

    iqr_arr = np.array(iqrs)
    iqr_mean = iqr_arr.mean()
    cv_iqr = iqr_arr.std() / iqr_mean if iqr_mean > 0 else 0.0
    iqr_value = np.median(iqr_arr)
    median_value = np.median(medians)

    return dominant, confidence, iqr_value, cv_iqr, median_value


# ══════════════════════════════════════════════════════════════════════════════
# 3. SEQUENTIAL SIMULATION (з Early Stop та MAX_MARKETS)
# ══════════════════════════════════════════════════════════════════════════════

def run_sequential_simulation(values: np.ndarray, rng: np.random.Generator) -> dict:
    """Одна ітерація sequential simulation для одного SKU."""
    order = rng.permutation(len(values))
    shuffled = values[order]

    n_max = min(len(shuffled), MAX_MARKETS)

    check_points = sorted(set(
        list(range(MIN_OBSERVATIONS, n_max + 1, ANALYSIS_STEP)) + [n_max]
    ))

    confidence_history = []
    cv_iqr_history = []

    for n_acc in check_points:
        data = shuffled[:n_acc]
        decision, confidence, iqr_value, cv_iqr, median_value = bootstrap_analysis(data, rng)

        confidence_history.append(confidence)
        cv_iqr_history.append(cv_iqr)

        # Критерій зупинки: обидва виконуються
        if confidence >= DECISION_STABILITY_THRESHOLD and cv_iqr < IQR_CV_THRESHOLD:
            return dict(
                n_stop=n_acc, decision=decision, confidence=confidence,
                iqr_value=iqr_value, cv_iqr=cv_iqr, median_value=median_value,
                is_sufficient=True, stop_reason="STABILIZED",
            )

        # Early Stop: перевірка плато
        if n_acc >= EARLY_STOP_MIN_N and len(confidence_history) >= EARLY_STOP_WINDOW + 1:
            conf_delta = confidence - confidence_history[-(EARLY_STOP_WINDOW + 1)]
            cv_iqr_old = cv_iqr_history[-(EARLY_STOP_WINDOW + 1)]
            cv_iqr_delta = cv_iqr_old - cv_iqr

            if conf_delta < EARLY_STOP_DELTA and cv_iqr_delta < EARLY_STOP_DELTA:
                return dict(
                    n_stop=n_acc, decision=decision, confidence=confidence,
                    iqr_value=iqr_value, cv_iqr=cv_iqr, median_value=median_value,
                    is_sufficient=False, stop_reason="EARLY_STOP",
                )

    # Hard stop або дані вичерпані
    data = shuffled[:n_max]
    decision, confidence, iqr_value, cv_iqr, median_value = bootstrap_analysis(data, rng)
    stop_reason = "HARD_STOP" if len(shuffled) > MAX_MARKETS else "DATA_EXHAUSTED"

    return dict(
        n_stop=n_max, decision=decision, confidence=confidence,
        iqr_value=iqr_value, cv_iqr=cv_iqr, median_value=median_value,
        is_sufficient=False, stop_reason=stop_reason,
    )


# ══════════════════════════════════════════════════════════════════════════════
# 4. MAIN ANALYSIS LOOP
# ══════════════════════════════════════════════════════════════════════════════

def analyze_all_drugs(drug_data: dict[int, np.ndarray],
                      drug_meta: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Запустити sequential analyzer для всіх SKU → raw + aggregated."""
    rng = np.random.default_rng(RANDOM_SEED)
    total = len(drug_data)
    raw_rows = []
    agg_rows = []
    meta_dict = drug_meta.set_index("DRUGS_ID").to_dict("index")

    print(f"\n{'='*60}", flush=True)
    print(f"Sequential Analyzer v5.0: {total} SKU x {N_SHUFFLES} shuffles", flush=True)
    print(f"{'='*60}\n", flush=True)

    for idx, (drug_id, values) in enumerate(sorted(drug_data.items()), 1):
        if idx % 50 == 0 or idx == 1 or idx == total:
            print(f"  [{idx}/{total}] DRUGS_ID={drug_id}, N_markets={len(values)}", flush=True)

        shuffle_results = []
        for s in range(N_SHUFFLES):
            res = run_sequential_simulation(values, rng)
            res["drug_id"] = drug_id
            res["shuffle"] = s + 1
            res["n_available"] = len(values)
            raw_rows.append(res)
            shuffle_results.append(res)

        # Агрегація per drug
        stops = [r["n_stop"] for r in shuffle_results]
        decisions = [r["decision"] for r in shuffle_results]
        confidences = [r["confidence"] for r in shuffle_results]
        iqr_values = [r["iqr_value"] for r in shuffle_results]
        cv_iqrs = [r["cv_iqr"] for r in shuffle_results]
        sufficient = [r["is_sufficient"] for r in shuffle_results]
        stop_reasons = [r["stop_reason"] for r in shuffle_results]
        median_values = [r["median_value"] for r in shuffle_results]

        n_uni = decisions.count("unimodal")
        final_dip = "unimodal" if n_uni >= len(decisions) - n_uni else "multimodal"

        meta = meta_dict.get(drug_id, {})
        agg_rows.append({
            "DRUGS_ID": drug_id,
            "DRUGS_NAME": meta.get("DRUGS_NAME", ""),
            "INN_ID": meta.get("INN_ID", ""),
            "INN_NAME": meta.get("INN_NAME", ""),
            "N_AVAILABLE": len(values),
            "MIN_N_DECISION": int(np.median(stops)),
            "FINAL_DIP_DECISION": final_dip,
            "FINAL_CONFIDENCE": round(float(np.median(confidences)), 4),
            "FINAL_CV_IQR": round(float(np.median(cv_iqrs)), 4),
            "FINAL_IQR": round(float(np.median(iqr_values)), 4),
            "MEDIAN_SHARE_INTERNAL": round(float(np.median(median_values)), 4),
            "STD_SHARE_INTERNAL": round(float(np.std(values)), 4),
            "PCT_SUFFICIENT": round(sum(sufficient) / len(sufficient), 4),
            "N_SUFFICIENT": sum(sufficient),
            "N_SHUFFLES": len(shuffle_results),
            "DOMINANT_STOP_REASON": max(set(stop_reasons), key=stop_reasons.count),
        })

    raw_df = pd.DataFrame(raw_rows)
    agg_df = pd.DataFrame(agg_rows)
    return raw_df, agg_df


# ══════════════════════════════════════════════════════════════════════════════
# 5. MAIN
# ══════════════════════════════════════════════════════════════════════════════

def main():
    print("=" * 60, flush=True)
    print("Study 02: Sequential Analyzer v5.0", flush=True)
    print("=" * 60, flush=True)

    SEQUENTIAL_DIR.mkdir(parents=True, exist_ok=True)

    # 1. Load
    print("\n[1/3] Завантаження підготовлених даних...", flush=True)
    df = load_prepared_data()
    print(f"  Завантажено: {PREPARED_CSV.name} ({len(df)} rows)", flush=True)
    drug_data = build_drug_arrays(df)
    drug_meta = get_drug_meta(df)
    print(f"  SKU для аналізу: {len(drug_data)} (N >= {MIN_AVAILABLE_MARKETS})", flush=True)

    # 2. Sequential analysis
    print(f"\n[2/3] Sequential Analyzer ({N_SHUFFLES} shuffles per SKU)...", flush=True)
    raw_df, agg_df = analyze_all_drugs(drug_data, drug_meta)

    # 3. Save
    print("\n[3/3] Збереження проміжних файлів...", flush=True)
    raw_df.to_csv(RAW_CSV, index=False)
    print(f"  -> {RAW_CSV.relative_to(STUDY_ROOT)} ({len(raw_df)} rows)", flush=True)
    agg_df.to_csv(AGGREGATED_CSV, index=False)
    print(f"  -> {AGGREGATED_CSV.relative_to(STUDY_ROOT)} ({len(agg_df)} rows)", flush=True)

    # Summary
    total = len(agg_df)
    confident = (agg_df["PCT_SUFFICIENT"] >= 0.5).sum()
    print(f"\n{'='*60}", flush=True)
    print("РЕЗУЛЬТАТИ (проміжні, класифікація — в 02_classification.py)", flush=True)
    print(f"{'='*60}", flush=True)
    print(f"  SKU analyzed:    {total}", flush=True)
    print(f"  Median MIN_N:    {agg_df['MIN_N_DECISION'].median():.0f}", flush=True)
    print(f"  Stabilized:      {confident}/{total} ({confident/total*100:.1f}%)", flush=True)
    print(f"  Not stabilized:  {total-confident}/{total} ({(total-confident)/total*100:.1f}%)", flush=True)
    print(f"{'='*60}", flush=True)


if __name__ == "__main__":
    main()
