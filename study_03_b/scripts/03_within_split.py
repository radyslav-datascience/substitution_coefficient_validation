"""
Study 03b | Скрипт 03: Внутрішня крос-валідація SP3 (split 50/50)

Мета:
  Відповісти на ключове питання:
    Чи є SPREAD нестабільність фундаментальною (inherent market sensitivity)
    чи вона виникає тільки при порівнянні різних типів ринків (SP3 vs SP1)?

Метод:
  1. Завантажити SP3 raw data.
  2. Відфільтрувати SPREAD препарати (тільки вони нестабільні, UNIMODAL — стабільні).
  3. Для кожного препарату: випадково розбити CLIENT_ID на 2 рівні частини.
  4. Застосувати variant A (SINGLE: медіана) і variant B (THRESHOLD_2: межа 0.50)
     до кожної половини окремо.
  5. Порівняти COEF_1(половина_1) vs COEF_1(половина_2) → Pearson r, MAE.
  6. Повторити N_SPLITS разів з різними seed → звіт по середньому та std.

Інтерпретація:
  r > 0.95 (mid-split) → SPREAD стабільний всередині SP3
                         → нестабільність SP3 vs SP1 = структурна різниця ринків
                         → рішення: ринкова стратифікація або окремі бібліотеки
  r < 0.95 (mid-split) → SPREAD фундаментально нестабільний
                         → коефіцієнт суттєво залежить від вибірки ринків
                         → рішення: прийняти single коефіцієнт + довірчий інтервал

Запуск (з кореня proxima):
  /opt/miniconda3/envs/proxima/bin/python3 \
      substitution_coefficient_validation/study_03_b/scripts/03_within_split.py
"""

import sys
from pathlib import Path

SCRIPT_DIR    = Path(__file__).resolve().parent
STUDY_ROOT    = SCRIPT_DIR.parent
CONFIG_ROOT   = STUDY_ROOT / "config"

sys.path.insert(0, str(STUDY_ROOT))
import config.paths      as C   # noqa: E402
import config.parameters as P   # noqa: E402

import numpy  as np
import pandas as pd
from scipy import stats
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

# ═══════════════════════════════════════════════════════════════
# ПАРАМЕТРИ
# ═══════════════════════════════════════════════════════════════

N_SPLITS      = 20          # кількість випадкових розбиттів
SEED_BASE     = 1000        # seed_i = SEED_BASE + i
MIN_HALF_SIZE = 10          # мін. ринків у кожній половині для включення препарату
THRESHOLD_B   = 0.50        # межа для THRESHOLD_2 (variant B)

TESTED_VARIANTS = {
    "single":      {"method": "SINGLE"},
    "threshold_B": {"method": "THRESHOLD_2", "t": THRESHOLD_B},
}

# ═══════════════════════════════════════════════════════════════
# ДИРЕКТОРІЇ
# ═══════════════════════════════════════════════════════════════

WITHIN_OUTPUT_DIR = STUDY_ROOT / "data" / "output" / "within_sp3"
COMPARISON_DIR    = C.COMPARISON_DIR
WITHIN_OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
COMPARISON_DIR.mkdir(parents=True, exist_ok=True)

print("=" * 60)
print("Script 03 — Внутрішня крос-валідація SP3 (split 50/50)")
print(f"N_SPLITS      : {N_SPLITS}")
print(f"MIN_HALF_SIZE : {MIN_HALF_SIZE}")
print("=" * 60)

# ═══════════════════════════════════════════════════════════════
# 1. ЗАВАНТАЖЕННЯ SP3 RAW DATA
# ═══════════════════════════════════════════════════════════════

print("\n[step 1] Завантаження SP3 per-market файлів...")

sp3_dir    = C.CROSS_MARKET_DATA["sp3"]
market_dirs = sorted(sp3_dir.glob(C.SUB_COEF_DIR_PATTERN))
print(f"         Знайдено {len(market_dirs)} ринків")

frames = []
for md in market_dirs:
    files = list(md.glob(C.SUB_COEF_FILE_PATTERN))
    if not files:
        continue
    part = pd.read_csv(
        files[0],
        usecols=["CLIENT_ID", "DRUGS_ID", "DRUGS_NAME", "INN_ID", "INN_NAME", "SHARE_INTERNAL"]
    )
    frames.append(part)

raw_sp3 = pd.concat(frames, ignore_index=True)
print(f"         Рядків: {len(raw_sp3):,} | DRUGS_ID унікальних: {raw_sp3['DRUGS_ID'].nunique()}")

# ═══════════════════════════════════════════════════════════════
# 2. ЗАВАНТАЖЕННЯ КЛАСИФІКАЦІЇ → SPREAD препарати
# ═══════════════════════════════════════════════════════════════

print(f"\n[step 2] Класифікація: {C.CLASSIFICATION_CSV.name}")
clf = pd.read_csv(C.CLASSIFICATION_CSV, usecols=["DRUGS_ID", "DRUGS_NAME", "DRUG_CLASS"])
spread_ids = set(clf.loc[clf["DRUG_CLASS"] == P.CLASS_SPREAD, "DRUGS_ID"])
print(f"         SPREAD препаратів у класифікації: {len(spread_ids)}")

# Фільтруємо SP3 до SPREAD
sp3_spread = raw_sp3[raw_sp3["DRUGS_ID"].isin(spread_ids)].copy()
n_spread_sp3 = sp3_spread["DRUGS_ID"].nunique()
print(f"         SPREAD препаратів у SP3 raw data: {n_spread_sp3}")

# ═══════════════════════════════════════════════════════════════
# 3. ФУНКЦІЇ ОБЧИСЛЕННЯ КОЕФІЦІЄНТА
# ═══════════════════════════════════════════════════════════════

def coef_single(share_vals: pd.Series) -> float:
    """Variant A: медіана всіх значень."""
    return float(np.median(share_vals))


def coef_threshold2(share_vals: pd.Series, t: float = THRESHOLD_B) -> tuple[float, float]:
    """
    Variant B: два сегменти розділені межею t.
    Повертає (coef_low, coef_high).
    Якщо один сегмент порожній — обидва = медіана всіх.
    """
    low  = share_vals[share_vals <  t]
    high = share_vals[share_vals >= t]
    if len(low) == 0 or len(high) == 0:
        m = float(np.median(share_vals))
        return (m, m)
    return (float(np.median(low)), float(np.median(high)))


# ═══════════════════════════════════════════════════════════════
# 4. ЛОГІКА ОДНОГО SPLIT
# ═══════════════════════════════════════════════════════════════

def run_one_split(seed: int) -> pd.DataFrame:
    """
    Для кожного SPREAD препарату в SP3:
      - Перемішуємо CLIENT_ID і ділимо 50/50
      - Рахуємо COEF в кожній половині для обох варіантів
    Повертає DataFrame з результатами на рівні препарату.
    """
    rng = np.random.default_rng(seed)
    rows = []

    for drugs_id, group in sp3_spread.groupby("DRUGS_ID"):
        clients = group["CLIENT_ID"].unique()
        n = len(clients)

        if n < 2 * MIN_HALF_SIZE:
            continue  # не вистачає ринків для обох половин

        shuffled = rng.permutation(clients)
        mid      = n // 2
        half1_ids = set(shuffled[:mid])
        half2_ids = set(shuffled[mid:])

        s1 = group.loc[group["CLIENT_ID"].isin(half1_ids), "SHARE_INTERNAL"]
        s2 = group.loc[group["CLIENT_ID"].isin(half2_ids), "SHARE_INTERNAL"]

        row = {
            "DRUGS_ID":        drugs_id,
            "SEED":            seed,
            "N_MARKETS":       n,
            "N_HALF_1":        len(s1),
            "N_HALF_2":        len(s2),
            # Variant A: single
            "A_COEF1_h1":      coef_single(s1),
            "A_COEF1_h2":      coef_single(s2),
            # Variant B: threshold 2
            "B_COEF1_h1":      coef_threshold2(s1)[0],
            "B_COEF1_h2":      coef_threshold2(s2)[0],
            "B_COEF2_h1":      coef_threshold2(s1)[1],
            "B_COEF2_h2":      coef_threshold2(s2)[1],
        }
        rows.append(row)

    return pd.DataFrame(rows)


# ═══════════════════════════════════════════════════════════════
# 5. ЗАПУСК N_SPLITS РОЗБИТТІВ
# ═══════════════════════════════════════════════════════════════

print(f"\n[step 5] Запуск {N_SPLITS} split-ів...")

all_splits = []
split_stats = []

for i in range(N_SPLITS):
    seed = SEED_BASE + i
    df   = run_one_split(seed)
    if df.empty:
        print(f"  split {i+1:02d}: порожньо (замало ринків)")
        continue

    all_splits.append(df)

    # Pearson r для кожного варіанту
    r_A, p_A = stats.pearsonr(df["A_COEF1_h1"], df["A_COEF1_h2"])
    r_B1, _  = stats.pearsonr(df["B_COEF1_h1"], df["B_COEF1_h2"])
    r_B2, _  = stats.pearsonr(df["B_COEF2_h1"], df["B_COEF2_h2"])
    mae_A    = float(np.mean(np.abs(df["A_COEF1_h1"] - df["A_COEF1_h2"])))
    mae_B1   = float(np.mean(np.abs(df["B_COEF1_h1"] - df["B_COEF1_h2"])))

    split_stats.append({
        "split":    i + 1,
        "seed":     seed,
        "n_drugs":  len(df),
        "r_A":      round(r_A,  4),
        "r_B_low":  round(r_B1, 4),
        "r_B_high": round(r_B2, 4),
        "mae_A":    round(mae_A,  4),
        "mae_B1":   round(mae_B1, 4),
        "stable_A": r_A  >= P.CROSS_VAL_R_THRESHOLD,
        "stable_B": min(r_B1, r_B2) >= P.CROSS_VAL_R_THRESHOLD,
    })

    marker_A = "✓" if r_A >= P.CROSS_VAL_R_THRESHOLD else "✗"
    print(f"  split {i+1:02d} (seed={seed}): n={len(df):3d} | "
          f"r_A={r_A:.4f} {marker_A} | r_B_low={r_B1:.4f} | r_B_high={r_B2:.4f}")

# ═══════════════════════════════════════════════════════════════
# 6. ЗВЕДЕНА СТАТИСТИКА
# ═══════════════════════════════════════════════════════════════

stats_df = pd.DataFrame(split_stats)

print("\n" + "=" * 60)
print("ЗВЕДЕНА СТАТИСТИКА ПО SPLIT-АХ")
print("=" * 60)

for col, label in [("r_A", "Variant A (single)"), ("r_B_low", "Variant B LOW"), ("r_B_high", "Variant B HIGH")]:
    vals  = stats_df[col]
    mean  = vals.mean()
    std   = vals.std()
    min_  = vals.min()
    max_  = vals.max()
    stable_count = (vals >= P.CROSS_VAL_R_THRESHOLD).sum()
    print(f"\n  {label}:")
    print(f"    mean r = {mean:.4f}  std = {std:.4f}  min = {min_:.4f}  max = {max_:.4f}")
    print(f"    Splits з r≥{P.CROSS_VAL_R_THRESHOLD}: {stable_count}/{len(stats_df)}")

# ─── ВИСНОВОК ─────────────────────────────────────────────────
mean_r_A = stats_df["r_A"].mean()
print("\n" + "─" * 60)
if mean_r_A >= P.CROSS_VAL_R_THRESHOLD:
    conclusion = (
        "ВИСНОВОК: SPREAD СТАБІЛЬНИЙ всередині SP3 (mean r_A ≥ 0.95).\n"
        "  → Нестабільність SP3 vs SP1 зумовлена структурною різницею ринків.\n"
        "  → Рішення: ринкова стратифікація або окремі бібліотеки per market-type."
    )
else:
    conclusion = (
        "ВИСНОВОК: SPREAD ФУНДАМЕНТАЛЬНО НЕСТАБІЛЬНИЙ (mean r_A < 0.95).\n"
        "  → Коефіцієнт суттєво залежить від вибірки ринків навіть всередині SP3.\n"
        "  → Рішення: прийняти одиночний коефіцієнт + повідомляти довірчий інтервал."
    )
print(conclusion)
print("─" * 60)

# ═══════════════════════════════════════════════════════════════
# 7. ЗБЕРЕЖЕННЯ РЕЗУЛЬТАТІВ
# ═══════════════════════════════════════════════════════════════

# Зведена таблиця по split-ах
split_stats_path = COMPARISON_DIR / "within_sp3_split_stats.csv"
stats_df.to_csv(split_stats_path, index=False)
print(f"\n[output] {split_stats_path.name}")

# Деталізація на рівні препарату (всі split-и)
if all_splits:
    per_drug_all = pd.concat(all_splits, ignore_index=True)
    per_drug_path = WITHIN_OUTPUT_DIR / "within_sp3_per_drug_all_splits.csv"
    per_drug_all.to_csv(per_drug_path, index=False)
    print(f"[output] {per_drug_path.name} ({len(per_drug_all)} рядків)")

    # Середнє по split-ах per препарат
    drug_agg = per_drug_all.groupby("DRUGS_ID").agg(
        N_MARKETS    = ("N_MARKETS", "first"),
        N_SPLITS_OK  = ("SEED",      "count"),
        A_COEF1_h1_mean = ("A_COEF1_h1", "mean"),
        A_COEF1_h2_mean = ("A_COEF1_h2", "mean"),
        A_diff_mean  = ("A_COEF1_h1", lambda x: np.mean(np.abs(x - per_drug_all.loc[x.index, "A_COEF1_h2"]))),
        A_diff_std   = ("A_COEF1_h1", lambda x: np.std( np.abs(x - per_drug_all.loc[x.index, "A_COEF1_h2"]))),
    ).reset_index()
    drug_agg_path = WITHIN_OUTPUT_DIR / "within_sp3_per_drug_mean.csv"
    drug_agg.to_csv(drug_agg_path, index=False)
    print(f"[output] {drug_agg_path.name}")

# ═══════════════════════════════════════════════════════════════
# 8. XLSX ЗВІТ
# ═══════════════════════════════════════════════════════════════

xlsx_path = COMPARISON_DIR / "within_sp3_report.xlsx"
with pd.ExcelWriter(xlsx_path, engine="openpyxl") as writer:
    stats_df.to_excel(writer, sheet_name="Split Stats", index=False)
    if all_splits:
        drug_agg.to_excel(writer, sheet_name="Per Drug Mean", index=False)

    # Висновок
    concl_df = pd.DataFrame([{
        "Parameter": "mean_r_A",          "Value": round(mean_r_A, 4)},
        {"Parameter": "threshold",         "Value": P.CROSS_VAL_R_THRESHOLD},
        {"Parameter": "n_splits",          "Value": N_SPLITS},
        {"Parameter": "min_half_size",     "Value": MIN_HALF_SIZE},
        {"Parameter": "stable",            "Value": mean_r_A >= P.CROSS_VAL_R_THRESHOLD},
        {"Parameter": "conclusion",        "Value": "STABLE" if mean_r_A >= P.CROSS_VAL_R_THRESHOLD else "UNSTABLE"},
    ])
    concl_df.to_excel(writer, sheet_name="Conclusion", index=False)

print(f"[output] {xlsx_path.name}")

# ═══════════════════════════════════════════════════════════════
# 9. ГРАФІКИ
# ═══════════════════════════════════════════════════════════════

if all_splits:
    # ─── Графік 1: r_A per split ────────────────────────────────
    fig, axes = plt.subplots(1, 2, figsize=(14, 5))

    ax = axes[0]
    splits_range = stats_df["split"].values
    ax.bar(splits_range, stats_df["r_A"], color="steelblue", alpha=0.8, label="r_A (single)")
    ax.bar(splits_range, stats_df["r_B_low"],  color="orange", alpha=0.5, label="r_B_low")
    ax.axhline(P.CROSS_VAL_R_THRESHOLD, color="red", linestyle="--", linewidth=1.5,
               label=f"threshold={P.CROSS_VAL_R_THRESHOLD}")
    ax.axhline(mean_r_A, color="navy", linestyle=":", linewidth=1.5,
               label=f"mean r_A={mean_r_A:.4f}")
    ax.set_xlabel("Split #")
    ax.set_ylabel("Pearson r")
    ax.set_title("Within-SP3 Split Stability: r per split")
    ax.legend(fontsize=8)
    ax.set_ylim(0, 1.05)
    ax.grid(axis="y", alpha=0.3)

    # ─── Графік 2: scatter COEF_h1 vs COEF_h2 (усі split-и) ────
    ax = axes[1]
    # Беремо перший split для наочності
    first_split = per_drug_all[per_drug_all["SEED"] == SEED_BASE]
    if len(first_split) > 0:
        ax.scatter(first_split["A_COEF1_h1"], first_split["A_COEF1_h2"],
                   alpha=0.6, s=30, color="steelblue", label=f"split 1 (seed={SEED_BASE})")
    # Додаємо лінію ідеальності
    lims = [0, 1]
    ax.plot(lims, lims, "k--", linewidth=1, alpha=0.5, label="y=x")
    ax.set_xlabel("COEF_1 (половина 1)")
    ax.set_ylabel("COEF_1 (половина 2)")
    ax.set_title(f"Within-SP3: COEF_1 half1 vs half2 (Variant A)\nmean r={mean_r_A:.4f}")
    ax.legend(fontsize=8)
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.grid(alpha=0.3)

    plt.tight_layout()
    chart_path = COMPARISON_DIR / "04_within_sp3_stability.png"
    plt.savefig(chart_path, dpi=150, bbox_inches="tight")
    plt.close()
    print(f"[output] {chart_path.name}")

print("\n" + "=" * 60)
print("Script 03 завершено.")
print("=" * 60)
