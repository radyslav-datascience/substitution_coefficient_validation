"""
Study 03 | Methods Research: MULTIMODAL_SPREAD
Script 04: Метод квантильної сегментації

Мета: для кожного з 90 MULTIMODAL_SPREAD SKU розбити аптеки на
      LOW / MED / HIGH групи за тертилями (P33, P66).
      Оцінити якість розбиття та стабільність меж через bootstrap.

Логіка per SKU:
  1. Тертильна сегментація: LOW (≤P33), MED (P33–P66), HIGH (>P66)
  2. Per group: mean, median, std, count, weight
  3. Silhouette score для оцінки роздільності груп
  4. Bootstrap (100 ітерацій, 80% sample): variance меж P33/P66
  5. Between-cluster distance: відстань між медіанами груп

Вхід:
  - data/ms_spread_dataset.csv

Вихід:
  - data/quantile_results.csv          — per SKU: межі, параметри груп, якість
  - results/charts/quantile_examples.png — візуалізація сегментації 12 SKU
  - results/reports/quantile_results.xlsx

Запуск:
  /opt/miniconda3/envs/proxima/bin/python \
      .../methods_research/multimodal_spread/scripts/04_method_quantile.py
"""

from pathlib import Path
import sys
import warnings
warnings.filterwarnings("ignore")

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import math
from scipy import stats as sp_stats
from sklearn.metrics import silhouette_score
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter

# ═══════════════════════════════════════════════════════════════
# ШЛЯХИ
# ═══════════════════════════════════════════════════════════════

BASE_DIR    = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE_DIR))
INPUT_FILE  = BASE_DIR / "data" / "ms_spread_dataset.csv"
DATA_DIR    = BASE_DIR / "data"
CHARTS_DIR  = BASE_DIR / "results" / "charts"
REPORTS_DIR = BASE_DIR / "results" / "reports"

for d in [DATA_DIR, CHARTS_DIR, REPORTS_DIR]:
    d.mkdir(parents=True, exist_ok=True)

from config.parameters import (
    QUANTILE_BOUNDARIES, BOOTSTRAP_N, BOOTSTRAP_FRAC,
    RANDOM_SEED, N_EXAMPLES, KDE_POINTS, GROUP_COLORS, CHART_COLS,
)

GROUP_LABELS = ["LOW", "MED", "HIGH"]

# ═══════════════════════════════════════════════════════════════
# ФУНКЦІЇ
# ═══════════════════════════════════════════════════════════════

def segment(values: np.ndarray, q_low: float, q_high: float) -> tuple:
    """Розбити значення на 3 групи за двома квантильними порогами."""
    b_low  = np.percentile(values, q_low * 100)
    b_high = np.percentile(values, q_high * 100)
    labels = np.where(values <= b_low, 0,
             np.where(values <= b_high, 1, 2))
    return labels, b_low, b_high


def group_stats(values: np.ndarray, labels: np.ndarray) -> list[dict]:
    """Статистики per group."""
    stats = []
    for i, name in enumerate(GROUP_LABELS):
        mask = labels == i
        grp  = values[mask]
        n    = len(grp)
        stats.append({
            "group":  name,
            "count":  n,
            "weight": round(n / len(values), 4) if len(values) else 0,
            "mean":   round(float(np.mean(grp)), 4)   if n else None,
            "median": round(float(np.median(grp)), 4) if n else None,
            "std":    round(float(np.std(grp)), 4)    if n else None,
        })
    return stats


def compute_silhouette(values: np.ndarray, labels: np.ndarray) -> float:
    unique = np.unique(labels)
    if len(unique) < 2:
        return float("nan")
    try:
        return float(silhouette_score(values.reshape(-1, 1), labels))
    except Exception:
        return float("nan")


def bootstrap_boundaries(values: np.ndarray,
                         q_low: float, q_high: float) -> dict:
    """
    Bootstrap: 100 разів беремо 80% вибірки, рахуємо P33 та P66.
    Повертаємо std меж (міру стабільності).
    """
    rng = np.random.default_rng(RANDOM_SEED)
    b_lows, b_highs = [], []
    n = max(int(len(values) * BOOTSTRAP_FRAC), 5)

    for _ in range(BOOTSTRAP_N):
        sample = rng.choice(values, size=n, replace=True)
        b_lows.append(np.percentile(sample, q_low * 100))
        b_highs.append(np.percentile(sample, q_high * 100))

    return {
        "b_low_mean":  round(float(np.mean(b_lows)), 4),
        "b_low_std":   round(float(np.std(b_lows)), 4),
        "b_high_mean": round(float(np.mean(b_highs)), 4),
        "b_high_std":  round(float(np.std(b_highs)), 4),
    }


def between_cluster_distance(stats: list[dict]) -> float:
    """Середня відстань між медіанами сусідніх груп."""
    medians = [s["median"] for s in stats if s["median"] is not None]
    if len(medians) < 2:
        return float("nan")
    dists = [abs(medians[i+1] - medians[i]) for i in range(len(medians)-1)]
    return round(float(np.mean(dists)), 4)


def analyze_sku(drug_id: str, values: np.ndarray, meta: dict) -> dict:
    """Повний квантильний аналіз одного SKU."""
    q_low, q_high = QUANTILE_BOUNDARIES

    labels, b_low, b_high = segment(values, q_low, q_high)
    stats  = group_stats(values, labels)
    sil    = compute_silhouette(values, labels)
    boot   = bootstrap_boundaries(values, q_low, q_high)
    bcd    = between_cluster_distance(stats)

    # Перевірка: чи є порожні групи
    empty_groups = sum(1 for s in stats if s["count"] == 0)

    row = {
        "DRUGS_ID":         drug_id,
        "DRUGS_NAME":       meta.get("DRUGS_NAME"),
        "INN_NAME":         meta.get("INN_NAME"),
        "N_MARKETS":        len(values),
        "BOUNDARY_LOW":     round(float(b_low), 4),
        "BOUNDARY_HIGH":    round(float(b_high), 4),
        "BOUNDARY_RANGE":   round(float(b_high - b_low), 4),
        "SILHOUETTE":       round(sil, 4) if not np.isnan(sil) else None,
        "BETWEEN_CLUSTER_DIST": bcd,
        "EMPTY_GROUPS":     empty_groups,
        "B_LOW_STD":        boot["b_low_std"],
        "B_HIGH_STD":       boot["b_high_std"],
        "B_LOW_MEAN":       boot["b_low_mean"],
        "B_HIGH_MEAN":      boot["b_high_mean"],
        "CONFIDENCE_LEVEL": meta.get("CONFIDENCE_LEVEL"),
        "FINAL_IQR":        meta.get("FINAL_IQR"),
    }

    # Параметри груп
    for s in stats:
        g = s["group"]
        row[f"{g}_COUNT"]  = s["count"]
        row[f"{g}_WEIGHT"] = s["weight"]
        row[f"{g}_MEAN"]   = s["mean"]
        row[f"{g}_MEDIAN"] = s["median"]
        row[f"{g}_STD"]    = s["std"]

    return row


# ═══════════════════════════════════════════════════════════════
# ВІЗУАЛІЗАЦІЯ
# ═══════════════════════════════════════════════════════════════

def plot_examples(results_df: pd.DataFrame, dataset: pd.DataFrame):
    """
    Візуалізація квантильної сегментації для 12 SKU.
    Вибір: 4 з найбільшим B_RANGE (широкі межі),
           4 з найменшим Silhouette (погана роздільність),
           4 з найбільшим Silhouette (хороша роздільність).
    """
    top_sil  = results_df.nlargest(4, "SILHOUETTE")
    low_sil  = results_df.nsmallest(4, "SILHOUETTE")
    wide_bnd = results_df.nlargest(4, "BOUNDARY_RANGE")
    examples_df = pd.concat([top_sil, low_sil, wide_bnd]).drop_duplicates("DRUGS_ID").head(N_EXAMPLES)

    n_ex = min(N_EXAMPLES, len(examples_df))
    n_rows = math.ceil(n_ex / CHART_COLS)
    fig, axes = plt.subplots(n_rows, CHART_COLS, figsize=(4 * CHART_COLS, 5 * n_rows))
    fig.suptitle("Квантильна сегментація SHARE_INTERNAL: LOW / MED / HIGH (P33/P66)",
                 fontsize=11)
    axes_flat = axes.flatten() if n_rows > 1 else axes.reshape(-1)

    x_grid = np.linspace(0, 1, KDE_POINTS)

    for ax, (_, row) in zip(axes_flat, examples_df.iterrows()):
        drug_id = str(row["DRUGS_ID"])
        values  = dataset[dataset["DRUGS_ID"] == drug_id]["SHARE_INTERNAL"].dropna().values

        b_low  = row["BOUNDARY_LOW"]
        b_high = row["BOUNDARY_HIGH"]
        labels, _, _ = segment(values, QUANTILE_BOUNDARIES[0], QUANTILE_BOUNDARIES[1])

        # Гістограма з кольорами груп
        for i, (name, color) in enumerate(GROUP_COLORS.items()):
            mask = labels == i
            if mask.sum() > 0:
                ax.hist(values[mask], bins=15, range=(0, 1), density=True,
                        color=color, alpha=0.55, edgecolor="white",
                        linewidth=0.4, label=f"{name} n={mask.sum()}")

        # KDE загальна
        kde = sp_stats.gaussian_kde(values, bw_method="silverman")
        ax.plot(x_grid, kde(x_grid), "k-", linewidth=1.5, alpha=0.6)

        # Межі
        ax.axvline(b_low,  color="red",    linestyle="--", linewidth=1.5,
                   label=f"P33={b_low:.2f}")
        ax.axvline(b_high, color="darkred", linestyle="--", linewidth=1.5,
                   label=f"P66={b_high:.2f}")

        ax.set_xlim(0, 1)
        ax.set_title(row["INN_NAME"][:28], fontsize=8)
        sil = row["SILHOUETTE"]
        sil_str = f"{sil:.3f}" if sil else "—"
        ax.set_xlabel(
            f"n={int(row['N_MARKETS'])}  sil={sil_str}  "
            f"bstd=({row['B_LOW_STD']:.3f}/{row['B_HIGH_STD']:.3f})",
            fontsize=6.5
        )
        ax.legend(fontsize=5.5, loc="upper right")
        ax.tick_params(labelsize=6)
        ax.set_yticks([])

    # Приховати зайві панелі
    for j in range(n_ex, n_rows * CHART_COLS):
        axes_flat[j].set_visible(False)

    plt.tight_layout()
    path = CHARTS_DIR / "quantile_examples.png"
    fig.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    print(f"  Збережено → results/charts/quantile_examples.png")


# ═══════════════════════════════════════════════════════════════
# XLSX
# ═══════════════════════════════════════════════════════════════

def save_xlsx(results_df: pd.DataFrame):
    hdr_fill = PatternFill("solid", fgColor="2F4F7F")
    hdr_font = Font(bold=True, color="FFFFFF", size=10)

    wb = Workbook()

    # ── Лист 1: Summary ─────────────────────────────────────
    ws = wb.active
    ws.title = "Summary"

    summary_cols = [
        "DRUGS_ID", "DRUGS_NAME", "INN_NAME", "N_MARKETS",
        "BOUNDARY_LOW", "BOUNDARY_HIGH", "BOUNDARY_RANGE",
        "SILHOUETTE", "BETWEEN_CLUSTER_DIST",
        "B_LOW_STD", "B_HIGH_STD",
        "EMPTY_GROUPS", "CONFIDENCE_LEVEL", "FINAL_IQR",
    ]
    for col_i, col in enumerate(summary_cols, 1):
        cell = ws.cell(row=1, column=col_i, value=col)
        cell.font = hdr_font
        cell.fill = hdr_fill
        cell.alignment = Alignment(horizontal="center")

    for row_i, row in enumerate(results_df[summary_cols].itertuples(index=False), 2):
        for col_i, val in enumerate(row, 1):
            ws.cell(row=row_i, column=col_i, value=val)

    for col_i, col in enumerate(summary_cols, 1):
        w = max(len(col), results_df[col].astype(str).str.len().max()
                if col in results_df else 10)
        ws.column_dimensions[get_column_letter(col_i)].width = min(w + 2, 35)

    # ── Лист 2: Group Weights ────────────────────────────────
    ws2 = wb.create_sheet("Group Weights")
    ws2.append(["DRUGS_ID", "INN_NAME",
                "LOW_COUNT", "LOW_WEIGHT",
                "MED_COUNT", "MED_WEIGHT",
                "HIGH_COUNT", "HIGH_WEIGHT",
                "EMPTY_GROUPS"])
    for cell in ws2[1]:
        cell.font = hdr_font
        cell.fill = hdr_fill

    grp_cols = ["DRUGS_ID", "INN_NAME",
                "LOW_COUNT", "LOW_WEIGHT",
                "MED_COUNT", "MED_WEIGHT",
                "HIGH_COUNT", "HIGH_WEIGHT",
                "EMPTY_GROUPS"]
    for _, row in results_df[grp_cols].iterrows():
        ws2.append(list(row))

    for col_i in range(1, len(grp_cols) + 1):
        ws2.column_dimensions[get_column_letter(col_i)].width = 16

    # ── Лист 3: Bootstrap Stability ──────────────────────────
    ws3 = wb.create_sheet("Bootstrap Stability")
    ws3.append(["DRUGS_ID", "INN_NAME", "N_MARKETS",
                "B_LOW_MEAN", "B_LOW_STD",
                "B_HIGH_MEAN", "B_HIGH_STD",
                "STABILITY_SCORE"])
    for cell in ws3[1]:
        cell.font = hdr_font
        cell.fill = hdr_fill

    # STABILITY_SCORE: чим менший std, тим стабільніший (інвертований)
    max_std = results_df[["B_LOW_STD", "B_HIGH_STD"]].max().max()
    results_df["STABILITY_SCORE"] = (
        1 - (results_df["B_LOW_STD"] + results_df["B_HIGH_STD"]) / 2 / max_std
    ).round(4)

    stab_cols = ["DRUGS_ID", "INN_NAME", "N_MARKETS",
                 "B_LOW_MEAN", "B_LOW_STD",
                 "B_HIGH_MEAN", "B_HIGH_STD",
                 "STABILITY_SCORE"]
    for _, row in results_df[stab_cols].iterrows():
        ws3.append(list(row))

    for col_i in range(1, len(stab_cols) + 1):
        ws3.column_dimensions[get_column_letter(col_i)].width = 18

    wb.save(REPORTS_DIR / "quantile_results.xlsx")
    print(f"  Збережено → results/reports/quantile_results.xlsx  "
          f"(3 листи: Summary, Group Weights, Bootstrap Stability)")


# ═══════════════════════════════════════════════════════════════
# MAIN
# ═══════════════════════════════════════════════════════════════

def main():
    print("Завантаження ms_spread_dataset.csv ...")
    df = pd.read_csv(INPUT_FILE)
    df["DRUGS_ID"] = df["DRUGS_ID"].astype(str)
    skus = df["DRUGS_ID"].unique()
    print(f"  SKU: {len(skus)},  рядків: {len(df)}\n")

    # ── Аналіз per SKU ───────────────────────────────────────
    print("Квантильна сегментація per SKU ...")
    results = []
    for i, drug_id in enumerate(skus, 1):
        sub    = df[df["DRUGS_ID"] == drug_id]
        values = sub["SHARE_INTERNAL"].dropna().values
        meta   = {
            "DRUGS_NAME":       sub["DRUGS_NAME"].iloc[0],
            "INN_NAME":         sub["INN_NAME"].iloc[0],
            "CONFIDENCE_LEVEL": sub["CONFIDENCE_LEVEL"].iloc[0],
            "FINAL_IQR":        sub["FINAL_IQR"].iloc[0],
        }
        results.append(analyze_sku(drug_id, values, meta))

        if i % 30 == 0 or i == len(skus):
            print(f"  [{i}/{len(skus)}] оброблено ...")

    results_df = pd.DataFrame(results)
    results_df.to_csv(DATA_DIR / "quantile_results.csv", index=False)
    print(f"\nЗбережено → data/quantile_results.csv")

    # ── Графіки ──────────────────────────────────────────────
    print("\nПобудова quantile_examples.png ...")
    plot_examples(results_df, df)

    # ── XLSX ─────────────────────────────────────────────────
    print("\nФормування quantile_results.xlsx ...")
    save_xlsx(results_df)

    # ── Summary ──────────────────────────────────────────────
    print("\n" + "=" * 60)
    print("SUMMARY — Квантильна сегментація")
    print("=" * 60)

    sil = results_df["SILHOUETTE"].dropna()
    print(f"  Silhouette:  min={sil.min():.3f}  "
          f"median={sil.median():.3f}  max={sil.max():.3f}")

    b_low_std  = results_df["B_LOW_STD"]
    b_high_std = results_df["B_HIGH_STD"]
    print(f"  Bootstrap STD (P33): min={b_low_std.min():.4f}  "
          f"median={b_low_std.median():.4f}  max={b_low_std.max():.4f}")
    print(f"  Bootstrap STD (P66): min={b_high_std.min():.4f}  "
          f"median={b_high_std.median():.4f}  max={b_high_std.max():.4f}")

    empty = (results_df["EMPTY_GROUPS"] > 0).sum()
    print(f"\n  SKU з порожніми групами: {empty}")

    bcd = results_df["BETWEEN_CLUSTER_DIST"].dropna()
    print(f"  Between-cluster dist: min={bcd.min():.3f}  "
          f"median={bcd.median():.3f}  max={bcd.max():.3f}")

    print(f"\n  Розподіл BOUNDARY_LOW (P33):")
    bins = [0, 0.1, 0.2, 0.3, 0.4, 1.0]
    labels_b = ["≤0.10", "0.10–0.20", "0.20–0.30", "0.30–0.40", ">0.40"]
    results_df["BL_BIN"] = pd.cut(results_df["BOUNDARY_LOW"], bins=bins, labels=labels_b)
    print(results_df["BL_BIN"].value_counts().sort_index().to_string())

    print(f"\n  Розподіл BOUNDARY_HIGH (P66):")
    results_df["BH_BIN"] = pd.cut(results_df["BOUNDARY_HIGH"], bins=bins, labels=labels_b)
    print(results_df["BH_BIN"].value_counts().sort_index().to_string())

    print("=" * 60)


if __name__ == "__main__":
    main()
