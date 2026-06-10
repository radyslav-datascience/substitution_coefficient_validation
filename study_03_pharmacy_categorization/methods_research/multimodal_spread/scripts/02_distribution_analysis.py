"""
Study 03 | Methods Research: MULTIMODAL_SPREAD
Script 02: Аналіз розподілів

Мета: для кожного з 90 MULTIMODAL_SPREAD SKU обчислити статистики розподілу
      та побудувати візуалізації для розуміння природи даних перед
      вибором методу кластеризації.

Вхід:
  - methods_research/multimodal_spread/data/ms_spread_dataset.csv

Вихід:
  - data/distribution_stats.csv          — per SKU статистики + dip test
  - results/reports/distribution_analysis.xlsx  — XLSX: Summary + per SKU листи
  - results/charts/distributions_grid.png       — сітка 90 гістограм (9×10)
  - results/charts/distributions_examples.png   — 12 найбільш характерних прикладів

Запуск:
  /opt/miniconda3/envs/proxima/bin/python \
      .../methods_research/multimodal_spread/scripts/02_distribution_analysis.py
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
import matplotlib.gridspec as gridspec
import math
from scipy import stats
from scipy.signal import find_peaks
import diptest
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter

# ═══════════════════════════════════════════════════════════════
# ШЛЯХИ
# ═══════════════════════════════════════════════════════════════

BASE_DIR   = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE_DIR))
INPUT_FILE = BASE_DIR / "data" / "ms_spread_dataset.csv"

DATA_DIR    = BASE_DIR / "data"
CHARTS_DIR  = BASE_DIR / "results" / "charts"
REPORTS_DIR = BASE_DIR / "results" / "reports"

for d in [DATA_DIR, CHARTS_DIR, REPORTS_DIR]:
    d.mkdir(parents=True, exist_ok=True)

from config.parameters import (
    HIST_BINS, KDE_POINTS, KDE_BANDWIDTH,
    PEAK_MIN_HEIGHT, PEAK_MIN_DIST, N_EXAMPLES, CHART_COLS,
)

# ═══════════════════════════════════════════════════════════════
# ФУНКЦІЇ
# ═══════════════════════════════════════════════════════════════

def compute_stats(values: np.ndarray) -> dict:
    """Обчислити повний набір статистик для одного SKU."""
    n = len(values)
    q25, q50, q75 = np.percentile(values, [25, 50, 75])
    iqr = q75 - q25

    dip_stat, dip_pval = diptest.diptest(values)

    # KDE та детекція піків
    kde = stats.gaussian_kde(values, bw_method=KDE_BANDWIDTH)
    x_grid = np.linspace(0, 1, KDE_POINTS)
    kde_vals = kde(x_grid)
    peak_indices, _ = find_peaks(
        kde_vals,
        height=kde_vals.max() * PEAK_MIN_HEIGHT,
        distance=PEAK_MIN_DIST,
    )
    n_peaks = len(peak_indices)
    peak_positions = [round(x_grid[i], 4) for i in peak_indices]

    return {
        "N_MARKETS":       n,
        "MEAN":            round(float(np.mean(values)), 4),
        "MEDIAN":          round(float(q50), 4),
        "STD":             round(float(np.std(values)), 4),
        "IQR":             round(float(iqr), 4),
        "Q25":             round(float(q25), 4),
        "Q75":             round(float(q75), 4),
        "MIN":             round(float(values.min()), 4),
        "MAX":             round(float(values.max()), 4),
        "SKEWNESS":        round(float(stats.skew(values)), 4),
        "KURTOSIS":        round(float(stats.kurtosis(values)), 4),
        "DIP_STAT":        round(float(dip_stat), 6),
        "DIP_PVAL":        round(float(dip_pval), 6),
        "DIP_DECISION":    "multimodal" if dip_pval < 0.05 else "unimodal",
        "N_KDE_PEAKS":     n_peaks,
        "KDE_PEAK_POS":    str(peak_positions),
    }


def plot_single(ax, values: np.ndarray, title: str, stats_row: dict, color: str = "#4C72B0"):
    """Намалювати гістограму + KDE для одного SKU."""
    ax.hist(values, bins=HIST_BINS, range=(0, 1), density=True,
            color=color, alpha=0.55, edgecolor="white", linewidth=0.4)

    kde = stats.gaussian_kde(values, bw_method=KDE_BANDWIDTH)
    x_grid = np.linspace(0, 1, KDE_POINTS)
    ax.plot(x_grid, kde(x_grid), color="#C44E52", linewidth=1.5)

    ax.set_xlim(0, 1)
    ax.set_title(title, fontsize=6.5, pad=2)
    info = (f"n={stats_row['N_MARKETS']}  IQR={stats_row['IQR']:.2f}  "
            f"peaks={stats_row['N_KDE_PEAKS']}")
    ax.set_xlabel(info, fontsize=5.5)
    ax.tick_params(labelsize=5)
    ax.set_yticks([])


# ═══════════════════════════════════════════════════════════════
# MAIN
# ═══════════════════════════════════════════════════════════════

def main():
    print("Завантаження ms_spread_dataset.csv ...")
    df = pd.read_csv(INPUT_FILE)
    df["DRUGS_ID"] = df["DRUGS_ID"].astype(str)
    skus = df["DRUGS_ID"].unique()
    print(f"  SKU: {len(skus)},  рядків: {len(df)}")

    # ── 1. Статистики per SKU ────────────────────────────────
    print("\nОбчислення статистик per SKU ...")
    records = []
    for drug_id in skus:
        sub = df[df["DRUGS_ID"] == drug_id]
        values = sub["SHARE_INTERNAL"].dropna().values
        row = {"DRUGS_ID": drug_id,
               "DRUGS_NAME": sub["DRUGS_NAME"].iloc[0],
               "INN_NAME":   sub["INN_NAME"].iloc[0]}
        row.update(compute_stats(values))
        # Метадані з препарату
        row["FINAL_IQR_STUDY02"]      = sub["FINAL_IQR"].iloc[0]
        row["CONFIDENCE_LEVEL"]       = sub["CONFIDENCE_LEVEL"].iloc[0]
        row["MIN_N_DECISION"]         = sub["MIN_N_DECISION"].iloc[0]
        row["MEDIAN_SHARE_STUDY02"]   = sub["MEDIAN_SHARE_INTERNAL"].iloc[0]
        records.append(row)

    stats_df = pd.DataFrame(records)

    # Сортування: спочатку за кількістю піків DESC, потім IQR DESC
    stats_df = stats_df.sort_values(["N_KDE_PEAKS", "IQR"], ascending=[False, False])
    stats_df.reset_index(drop=True, inplace=True)

    stats_df.to_csv(DATA_DIR / "distribution_stats.csv", index=False)
    print(f"  Збережено → data/distribution_stats.csv")

    # Коротка агрегація
    print("\n  Розподіл N_KDE_PEAKS:")
    print(stats_df["N_KDE_PEAKS"].value_counts().sort_index().to_string())
    print(f"\n  IQR: min={stats_df['IQR'].min():.3f}, "
          f"median={stats_df['IQR'].median():.3f}, "
          f"max={stats_df['IQR'].max():.3f}")
    print(f"  DIP multimodal: {(stats_df['DIP_DECISION']=='multimodal').sum()} SKU")

    # ── 2. Grid: всі 90 гістограм ────────────────────────────
    print("\nПобудова distributions_grid.png (90 SKU) ...")
    n_cols, n_rows_grid = 9, 10
    fig, axes = plt.subplots(n_rows_grid, n_cols, figsize=(18, 20))
    fig.suptitle("MULTIMODAL_SPREAD: розподіли SHARE_INTERNAL (всі 90 SKU, SP4)",
                 fontsize=12, y=1.002)

    colors = {1: "#4C72B0", 2: "#DD8452", 3: "#55A868", 0: "#C44E52"}

    for idx, row in stats_df.iterrows():
        r, c = divmod(idx, n_cols)
        ax = axes[r][c]
        drug_id = row["DRUGS_ID"]
        values = df[df["DRUGS_ID"] == drug_id]["SHARE_INTERNAL"].dropna().values
        color = colors.get(min(row["N_KDE_PEAKS"], 3), "#4C72B0")
        short_name = row["DRUGS_NAME"][:35] + "…" if len(row["DRUGS_NAME"]) > 35 else row["DRUGS_NAME"]
        plot_single(ax, values, short_name, row, color=color)

    # Приховати зайві осі (якщо SKU < n_cols × n_rows)
    for idx in range(len(stats_df), n_cols * n_rows_grid):
        r, c = divmod(idx, n_cols)
        axes[r][c].set_visible(False)

    # Легенда кольорів
    from matplotlib.patches import Patch
    legend_elements = [
        Patch(facecolor=colors[1], alpha=0.7, label="1 пік KDE"),
        Patch(facecolor=colors[2], alpha=0.7, label="2 піки KDE"),
        Patch(facecolor=colors[3], alpha=0.7, label="3+ піки KDE"),
        Patch(facecolor=colors[0], alpha=0.7, label="0 піків KDE"),
    ]
    fig.legend(handles=legend_elements, loc="lower center", ncol=4,
               fontsize=8, bbox_to_anchor=(0.5, -0.005))

    plt.tight_layout()
    grid_path = CHARTS_DIR / "distributions_grid.png"
    fig.savefig(grid_path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    print(f"  Збережено → results/charts/distributions_grid.png")

    # ── 3. Examples: найбільш характерні ─────────────────────
    print(f"\nПобудова distributions_examples.png ({N_EXAMPLES} SKU) ...")

    # Вибір: по 3 з кожної групи піків (0, 1, 2, 3+)
    examples = []
    for n_peaks_val in [0, 1, 2, 3]:
        group = stats_df[stats_df["N_KDE_PEAKS"] == n_peaks_val]
        if n_peaks_val == 3:
            group = stats_df[stats_df["N_KDE_PEAKS"] >= 3]
        # Обираємо з найбільшим IQR (найцікавіші для дослідження)
        top = group.nlargest(3, "IQR")
        examples.append(top)

    examples_df = pd.concat(examples).head(N_EXAMPLES)

    n_ex = min(N_EXAMPLES, len(examples_df))
    n_rows2 = math.ceil(n_ex / CHART_COLS)
    fig2, axes2 = plt.subplots(n_rows2, CHART_COLS, figsize=(4 * CHART_COLS, 5 * n_rows2))
    fig2.suptitle("MULTIMODAL_SPREAD: характерні приклади (топ за IQR у кожній групі піків)",
                  fontsize=11)
    axes2_flat = axes2.flatten() if n_rows2 > 1 else axes2.reshape(-1)

    peak_labels = {0: "0 піків", 1: "1 пік", 2: "2 піки"}
    for i, (_, row) in enumerate(examples_df.iterrows()):
        ax = axes2_flat[i]
        drug_id = row["DRUGS_ID"]
        values = df[df["DRUGS_ID"] == drug_id]["SHARE_INTERNAL"].dropna().values
        color = colors.get(min(row["N_KDE_PEAKS"], 3), "#4C72B0")
        n_p = row["N_KDE_PEAKS"]
        label = peak_labels.get(n_p, f"{n_p} піки")
        short_name = row["DRUGS_NAME"][:40] + "…" if len(row["DRUGS_NAME"]) > 40 else row["DRUGS_NAME"]
        title = f"[{label}] {short_name}"

        ax.hist(values, bins=HIST_BINS, range=(0, 1), density=True,
                color=color, alpha=0.55, edgecolor="white", linewidth=0.5)
        kde = stats.gaussian_kde(values, bw_method=KDE_BANDWIDTH)
        x_grid = np.linspace(0, 1, KDE_POINTS)
        ax.plot(x_grid, kde(x_grid), color="#C44E52", linewidth=2)
        ax.set_xlim(0, 1)
        ax.set_title(title, fontsize=8, pad=3)
        ax.set_xlabel(
            f"n={row['N_MARKETS']}  IQR={row['IQR']:.2f}  "
            f"skew={row['SKEWNESS']:.2f}  CI={row['CONFIDENCE_LEVEL']}",
            fontsize=7
        )
        ax.tick_params(labelsize=7)
        ax.set_yticks([])

    # Приховати зайві панелі
    for j in range(n_ex, n_rows2 * CHART_COLS):
        axes2_flat[j].set_visible(False)

    plt.tight_layout()
    examples_path = CHARTS_DIR / "distributions_examples.png"
    fig2.savefig(examples_path, dpi=150, bbox_inches="tight")
    plt.close(fig2)
    print(f"  Збережено → results/charts/distributions_examples.png")

    # ── 4. XLSX звіт ─────────────────────────────────────────
    print("\nФормування distribution_analysis.xlsx ...")
    wb = Workbook()

    # --- Лист Summary ---
    ws_sum = wb.active
    ws_sum.title = "Summary"

    header_fill = PatternFill("solid", fgColor="2F4F7F")
    header_font = Font(bold=True, color="FFFFFF", size=10)

    summary_cols = [
        "DRUGS_ID", "DRUGS_NAME", "INN_NAME", "N_MARKETS",
        "MEAN", "MEDIAN", "STD", "IQR", "Q25", "Q75",
        "SKEWNESS", "KURTOSIS", "DIP_PVAL", "DIP_DECISION",
        "N_KDE_PEAKS", "KDE_PEAK_POS", "CONFIDENCE_LEVEL",
        "FINAL_IQR_STUDY02", "MIN_N_DECISION",
    ]

    for col_i, col_name in enumerate(summary_cols, 1):
        cell = ws_sum.cell(row=1, column=col_i, value=col_name)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal="center")

    for row_i, row in enumerate(stats_df[summary_cols].itertuples(index=False), 2):
        for col_i, val in enumerate(row, 1):
            ws_sum.cell(row=row_i, column=col_i, value=val)

    # Авторозмір колонок
    for col_i, col_name in enumerate(summary_cols, 1):
        max_len = max(len(str(col_name)),
                      stats_df[col_name].astype(str).str.len().max() if col_name in stats_df else 10)
        ws_sum.column_dimensions[get_column_letter(col_i)].width = min(max_len + 2, 40)

    # --- Окремий лист per SKU (топ 20 найцікавіших за IQR) ---
    top20 = stats_df.nlargest(20, "IQR")
    for _, row in top20.iterrows():
        drug_id = row["DRUGS_ID"]
        short = str(row["INN_NAME"])[:25]
        ws = wb.create_sheet(title=f"{drug_id}_{short}"[:31])

        ws.append(["Препарат:", row["DRUGS_NAME"]])
        ws.append(["INN:", row["INN_NAME"]])
        ws.append(["DRUG_CLASS:", "MULTIMODAL_SPREAD"])
        ws.append(["CONFIDENCE_LEVEL:", row["CONFIDENCE_LEVEL"]])
        ws.append([])

        stat_pairs = [
            ("N_MARKETS", row["N_MARKETS"]),
            ("MEAN", row["MEAN"]),
            ("MEDIAN", row["MEDIAN"]),
            ("STD", row["STD"]),
            ("IQR", row["IQR"]),
            ("Q25", row["Q25"]),
            ("Q75", row["Q75"]),
            ("SKEWNESS", row["SKEWNESS"]),
            ("KURTOSIS", row["KURTOSIS"]),
            ("DIP_PVAL", row["DIP_PVAL"]),
            ("DIP_DECISION", row["DIP_DECISION"]),
            ("N_KDE_PEAKS", row["N_KDE_PEAKS"]),
            ("KDE_PEAK_POS", row["KDE_PEAK_POS"]),
            ("FINAL_IQR_STUDY02", row["FINAL_IQR_STUDY02"]),
            ("MIN_N_DECISION", row["MIN_N_DECISION"]),
        ]
        ws.append(["Показник", "Значення"])
        for k, v in stat_pairs:
            ws.append([k, v])

        ws.column_dimensions["A"].width = 22
        ws.column_dimensions["B"].width = 30

    xlsx_path = REPORTS_DIR / "distribution_analysis.xlsx"
    wb.save(xlsx_path)
    print(f"  Збережено → results/reports/distribution_analysis.xlsx")
    print(f"  Листів у XLSX: 1 Summary + {len(top20)} per-SKU (топ 20 за IQR)")

    # ── 5. Фінальний summary ──────────────────────────────────
    print("\n" + "=" * 60)
    print("SUMMARY")
    print("=" * 60)
    print(f"  SKU проаналізовано:    {len(stats_df)}")
    print(f"  Рядків (ринків):       {len(df)}")
    print()
    print("  Розподіл піків KDE:")
    for k, v in stats_df["N_KDE_PEAKS"].value_counts().sort_index().items():
        print(f"    {k} піків: {v} SKU")
    print()
    print("  DIP test → multimodal: "
          f"{(stats_df['DIP_DECISION'] == 'multimodal').sum()} SKU")
    print("  DIP test → unimodal:   "
          f"{(stats_df['DIP_DECISION'] == 'unimodal').sum()} SKU")
    print()
    print("  IQR статистики:")
    print(f"    min={stats_df['IQR'].min():.3f}  "
          f"p25={stats_df['IQR'].quantile(0.25):.3f}  "
          f"median={stats_df['IQR'].median():.3f}  "
          f"p75={stats_df['IQR'].quantile(0.75):.3f}  "
          f"max={stats_df['IQR'].max():.3f}")
    print("=" * 60)


if __name__ == "__main__":
    main()
