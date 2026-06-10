"""
Study 03b | SPREAD Method Revision
Script 01: Завантаження даних + Обчислення коефіцієнтів per варіант

Мета:
  Для кожного з 4 варіантів методу × 2 датасети (SP3, SP1):
  1. Зібрати SHARE_INTERNAL per drug з per-market CSV файлів.
  2. Застосувати метод сегментації варіанту (SINGLE / THRESHOLD_2 / THRESHOLD_3).
  3. Злити сегменти < MIN_N_MARKETS_PER_SEGMENT з найближчим сусіднім.
  4. Обчислити COEF_i = median(SHARE_INTERNAL у сегменті i).
  5. Bootstrap STD: 100 ітерацій, 80% ринків, фіксовані межі.
  6. Зберегти spread_results.csv у відповідну директорію.

Вихід (8 файлів):
  data/output/variant_A_single/{sp3,sp1}/spread_results.csv
  data/output/variant_B_two_group/{sp3,sp1}/spread_results.csv
  data/output/variant_C_balanced/{sp3,sp1}/spread_results.csv
  data/output/variant_D_current/{sp3,sp1}/spread_results.csv

Запуск:
  /opt/miniconda3/envs/proxima/bin/python \
      substitution_coefficient_validation/study_03_b/scripts/01_compute.py
"""

import sys
from pathlib import Path

STUDY_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(STUDY_ROOT))

import numpy as np
import pandas as pd

import config.paths      as P
import config.parameters as C

RNG = np.random.default_rng(C.RANDOM_SEED)

# ═══════════════════════════════════════════════════════════════
# 1. ЗАВАНТАЖЕННЯ СИРИХ ДАНИХ
# ═══════════════════════════════════════════════════════════════

def load_raw(dataset: str) -> pd.DataFrame:
    """
    Збирає всі sub_coef_*.csv для датасету (sp3 або sp1).
    Повертає DataFrame з колонками:
      CLIENT_ID, DRUGS_ID, DRUGS_NAME, INN_ID, INN_NAME, SHARE_INTERNAL
    """
    data_dir = P.CROSS_MARKET_DATA[dataset]
    market_dirs = sorted(data_dir.glob(P.SUB_COEF_DIR_PATTERN))
    print(f"  [{dataset.upper()}] Знайдено {len(market_dirs)} ринків у {data_dir.name}/")

    frames = []
    for mdir in market_dirs:
        files = list(mdir.glob(P.SUB_COEF_FILE_PATTERN))
        if not files:
            continue
        try:
            part = pd.read_csv(
                files[0],
                usecols=["CLIENT_ID", "DRUGS_ID", "DRUGS_NAME",
                         "INN_ID", "INN_NAME", "SHARE_INTERNAL"],
            )
            frames.append(part)
        except Exception as e:
            print(f"    WARN: пропущено {files[0].name} — {e}")

    if not frames:
        raise RuntimeError(f"Не знайдено жодного файлу у {data_dir}")

    df = pd.concat(frames, ignore_index=True)
    df["DRUGS_ID"] = df["DRUGS_ID"].astype(str)
    print(f"         Рядків: {len(df):,} | унікальних DRUGS_ID: {df['DRUGS_ID'].nunique()}")
    return df


def load_classification() -> pd.DataFrame:
    clf = pd.read_csv(
        P.CLASSIFICATION_CSV,
        usecols=["DRUGS_ID", "DRUGS_NAME", "INN_ID", "INN_NAME",
                 "DRUG_CLASS", "FINAL_IQR", "CONFIDENCE_LEVEL", "N_AVAILABLE"],
    )
    clf["DRUGS_ID"] = clf["DRUGS_ID"].astype(str)
    return clf


# ═══════════════════════════════════════════════════════════════
# 2. МЕТОДИ СЕГМЕНТАЦІЇ
# ═══════════════════════════════════════════════════════════════

def active_boundaries(x: np.ndarray, labels: np.ndarray, original_thresholds: tuple) -> list:
    """
    Повертає список порогів, що залишаються активними після злиття сегментів.
    Поріг t активний, якщо по обидва боки від t є різні мітки.
    """
    result = []
    for t in original_thresholds:
        below = set(labels[x <  t].tolist()) if (x <  t).any() else set()
        above = set(labels[x >= t].tolist()) if (x >= t).any() else set()
        if below and above and below != above:
            result.append(t)
    return sorted(result)


def merge_small_segments(x: np.ndarray, labels: np.ndarray) -> tuple[np.ndarray, list]:
    """
    Зливає сегменти, що містять < MIN_N_MARKETS_PER_SEGMENT ринків,
    з найближчим сусіднім сегментом (за порядком у відсортованому списку міток).
    Повертає (нові мітки, лог злиттів).
    """
    merge_log = []
    changed = True
    while changed:
        changed = False
        unique = sorted(np.unique(labels))
        if len(unique) <= 1:
            break
        for lbl in unique:
            n = int((labels == lbl).sum())
            if n < C.MIN_N_MARKETS_PER_SEGMENT:
                idx = unique.index(lbl)
                if idx == 0:
                    neighbor = unique[1]
                elif idx == len(unique) - 1:
                    neighbor = unique[-2]
                else:
                    n_left  = int((labels == unique[idx - 1]).sum())
                    n_right = int((labels == unique[idx + 1]).sum())
                    neighbor = unique[idx - 1] if n_left <= n_right else unique[idx + 1]
                merge_log.append(
                    f"seg {lbl}(n={n}) → {neighbor}(n={(labels==neighbor).sum()})"
                )
                labels = labels.copy()
                labels[labels == lbl] = neighbor
                changed = True
                break

    # Перенумерувати мітки 0, 1, 2, ...
    unique_final = sorted(np.unique(labels))
    remap = {old: new for new, old in enumerate(unique_final)}
    labels = np.array([remap[int(l)] for l in labels])
    return labels, merge_log


def compute_segments(
    x: np.ndarray,
    method: str,
    thresholds: tuple | None,
) -> dict:
    """
    Застосовує метод сегментації та злиття.
    Повертає словник із усіма результатами per сегмент.
    """
    if method == "SINGLE":
        labels    = np.zeros(len(x), dtype=int)
        merge_log = []
    elif method == "THRESHOLD_2":
        t1     = thresholds[0]
        labels = np.where(x < t1, 0, 1)
        labels, merge_log = merge_small_segments(x, labels)
    elif method == "THRESHOLD_3":
        t1, t2 = thresholds
        labels = np.where(x < t1, 0, np.where(x <= t2, 1, 2))
        labels, merge_log = merge_small_segments(x, labels)
    else:
        raise ValueError(f"Невідомий метод: {method}")

    k_eff = int(np.max(labels) + 1)
    orig_thresh = thresholds if thresholds else ()
    bounds = active_boundaries(x, labels, orig_thresh)

    medians    = []
    seg_sizes  = []
    for i in range(k_eff):
        mask = labels == i
        medians.append(float(np.median(x[mask])))
        seg_sizes.append(int(mask.sum()))

    return {
        "labels":    labels,
        "k_eff":     k_eff,
        "medians":   medians,
        "bounds":    bounds,
        "seg_sizes": seg_sizes,
        "merge_log": "; ".join(merge_log) if merge_log else "",
    }


# ═══════════════════════════════════════════════════════════════
# 3. BOOTSTRAP
# ═══════════════════════════════════════════════════════════════

def bootstrap_std(
    x: np.ndarray,
    markets: np.ndarray,
    method: str,
    thresholds: tuple | None,
    k_eff: int,
) -> list[float]:
    """
    Bootstrap STD для кожного з k_eff коефіцієнтів.
    Фіксує структуру сегментів (межі / метод) з повного датасету,
    вибирає 80% ринків, обчислює медіану per сегмент.
    Повертає список STD (len == k_eff).
    """
    unique_markets = np.unique(markets)
    n_boot         = C.BOOTSTRAP_N
    frac           = C.BOOTSTRAP_FRAC
    n_sample       = max(1, int(len(unique_markets) * frac))

    boot_coefs = [[] for _ in range(k_eff)]

    for _ in range(n_boot):
        sampled_markets = RNG.choice(unique_markets, size=n_sample, replace=False)
        mask_boot       = np.isin(markets, sampled_markets)
        x_boot          = x[mask_boot]
        if len(x_boot) == 0:
            continue

        res_boot = compute_segments(x_boot, method, thresholds)
        k_boot   = res_boot["k_eff"]

        for i in range(k_eff):
            if i < k_boot:
                boot_coefs[i].append(res_boot["medians"][i])
            # якщо bootstrap дав менше сегментів — пропускаємо ітерацію для i

    stds = []
    for coef_list in boot_coefs:
        stds.append(float(np.std(coef_list)) if len(coef_list) >= 2 else float("nan"))
    return stds


def coef_stability(max_std: float) -> str:
    if np.isnan(max_std):
        return "UNKNOWN"
    if max_std < C.COEF_STD_HIGH_THRESH:
        return "HIGH"
    if max_std < C.COEF_STD_MEDIUM_THRESH:
        return "MEDIUM"
    return "LOW"


# ═══════════════════════════════════════════════════════════════
# 4. ОБЧИСЛЕННЯ PER DRUG
# ═══════════════════════════════════════════════════════════════

MAX_COEFS = 3  # максимум 3 сегменти (THRESHOLD_3)


def compute_drug(
    drug_id: str,
    drug_meta: dict,
    raw_df: pd.DataFrame,
    dataset: str,
    variant_name: str,
    variant_cfg: dict,
) -> dict:
    """Обчислює коефіцієнти одного препарату для одного варіанту."""
    method     = variant_cfg["method"]
    thresholds = variant_cfg["thresholds"]

    sub = raw_df[raw_df["DRUGS_ID"] == drug_id]
    x   = sub["SHARE_INTERNAL"].dropna().values
    mkt = sub["CLIENT_ID"].values

    n_markets = int(pd.Series(mkt).nunique())

    row = {
        "DRUGS_ID":       drug_id,
        "DRUGS_NAME":     drug_meta["DRUGS_NAME"],
        "INN_ID":         drug_meta["INN_ID"],
        "INN_NAME":       drug_meta["INN_NAME"],
        "DRUG_CLASS":     C.CLASS_SPREAD,
        "DATASET":        dataset,
        "VARIANT":        variant_name,
        "METHOD_USED":    method,
        "THRESHOLDS_SPEC": str(thresholds) if thresholds else "None",
        "N_MARKETS":      n_markets,
        "FINAL_IQR":      drug_meta.get("FINAL_IQR"),
        "CONFIDENCE_LEVEL": drug_meta.get("CONFIDENCE_LEVEL"),
    }

    # ─── Фільтр глобального порогу ───────────────────────────
    if n_markets < C.MIN_N_MARKETS:
        row["STATUS"] = "INSUFFICIENT"
        for i in range(1, MAX_COEFS + 1):
            row[f"COEF_{i}"]     = None
            row[f"COEF_{i}_STD"] = None
        for i in range(1, MAX_COEFS):
            row[f"BOUNDARY_{i}"] = None
        row.update({
            "K_EFF": None, "COEF_TYPE": None,
            "COEF_STABILITY": None, "COEF_MAX_STD": None,
            "SEGMENT_SIZES": None, "MERGE_LOG": None,
        })
        return row

    # ─── Сегментація ─────────────────────────────────────────
    seg = compute_segments(x, method, thresholds)
    k   = seg["k_eff"]

    # ─── Bootstrap ───────────────────────────────────────────
    stds     = bootstrap_std(x, mkt, method, thresholds, k)
    max_std  = max((s for s in stds if not np.isnan(s)), default=float("nan"))
    stability = coef_stability(max_std)

    # ─── Заповнення рядка ────────────────────────────────────
    row["STATUS"]        = "COMPUTED"
    row["K_EFF"]         = k
    row["COEF_TYPE"]     = "SINGLE_COEF" if k == 1 else "MULTI_COEF"
    row["COEF_STABILITY"] = stability
    row["COEF_MAX_STD"]  = round(max_std, 6) if not np.isnan(max_std) else None
    row["SEGMENT_SIZES"] = "/".join(str(s) for s in seg["seg_sizes"])
    row["MERGE_LOG"]     = seg["merge_log"]

    for i in range(MAX_COEFS):
        row[f"COEF_{i+1}"]     = round(seg["medians"][i], 6) if i < k else None
        row[f"COEF_{i+1}_STD"] = round(stds[i], 6) if i < k and not np.isnan(stds[i]) else None

    for i in range(MAX_COEFS - 1):
        row[f"BOUNDARY_{i+1}"] = seg["bounds"][i] if i < len(seg["bounds"]) else None

    return row


# ═══════════════════════════════════════════════════════════════
# 5. MAIN
# ═══════════════════════════════════════════════════════════════

def main():
    print("═" * 65)
    print("Study 03b | Script 01: Обчислення коефіцієнтів SPREAD")
    print("═" * 65)

    # ── Завантаження класифікації ─────────────────────────────
    clf = load_classification()
    spread_clf = clf[clf["DRUG_CLASS"] == C.CLASS_SPREAD].copy()
    print(f"\nMULTIMODAL_SPREAD препаратів у класифікації: {len(spread_clf)}")

    # ── Завантаження сирих даних ──────────────────────────────
    print("\n[Завантаження сирих даних]")
    raw = {}
    for ds in P.DATASETS:
        raw[ds] = load_raw(ds)

    # ── Цикл: варіант × датасет ───────────────────────────────
    total_files = 0

    for var_name, var_cfg in C.SPREAD_VARIANTS.items():
        print(f"\n{'─'*65}")
        print(f"ВАРІАНТ: {var_cfg['label']}")
        print(f"  method={var_cfg['method']}, thresholds={var_cfg['thresholds']}")

        for ds in P.DATASETS:
            out_dir = P.variant_output_dir(var_name, ds)
            out_dir.mkdir(parents=True, exist_ok=True)

            raw_ds = raw[ds]

            # N_MARKETS per drug у цьому датасеті
            n_markets_map = (
                raw_ds
                .groupby("DRUGS_ID")["CLIENT_ID"]
                .nunique()
                .to_dict()
            )

            rows = []
            for _, meta_row in spread_clf.iterrows():
                drug_id = str(meta_row["DRUGS_ID"])
                meta    = meta_row.to_dict()
                meta["N_MARKETS"] = n_markets_map.get(drug_id, 0)

                row = compute_drug(
                    drug_id  = drug_id,
                    drug_meta = meta,
                    raw_df   = raw_ds,
                    dataset  = ds,
                    variant_name = var_name,
                    variant_cfg  = var_cfg,
                )
                rows.append(row)

            result_df = pd.DataFrame(rows)
            out_csv   = out_dir / "spread_results.csv"
            result_df.to_csv(out_csv, index=False)

            computed   = (result_df["STATUS"] == "COMPUTED").sum()
            insuf      = (result_df["STATUS"] == "INSUFFICIENT").sum()
            multi_coef = (result_df["COEF_TYPE"] == "MULTI_COEF").sum()
            single_coef = (result_df["COEF_TYPE"] == "SINGLE_COEF").sum()
            merged_any = (result_df["MERGE_LOG"].fillna("") != "").sum()

            print(f"\n  [{ds.upper()}] → {out_csv.relative_to(STUDY_ROOT)}")
            print(f"    COMPUTED:        {computed}/{len(result_df)}")
            print(f"    INSUFFICIENT:    {insuf}")
            print(f"    MULTI_COEF:      {multi_coef} | SINGLE_COEF: {single_coef}")
            if merged_any:
                print(f"    Злиття сегментів: {merged_any} препаратів")

            # Стабільність
            if computed > 0:
                stab = result_df[result_df["STATUS"]=="COMPUTED"]["COEF_STABILITY"].value_counts()
                print(f"    COEF_STABILITY:  {dict(stab)}")

            total_files += 1

    print(f"\n{'═'*65}")
    print(f"Готово. Збережено {total_files} файлів spread_results.csv")
    print(f"{'═'*65}\n")


if __name__ == "__main__":
    main()
