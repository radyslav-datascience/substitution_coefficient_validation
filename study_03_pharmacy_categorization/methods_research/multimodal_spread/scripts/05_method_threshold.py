"""
Study 03 | Methods Research: MULTIMODAL_SPREAD
Script 05: Метод порогової сегментації

Мета: для кожного з 90 MULTIMODAL_SPREAD SKU розбити аптеки на групи
      за фіксованими бізнес-порогами та оцінити якість розбиття.

Логіка per SKU:
  1. Основні пороги: LOW (≤0.10), MED (0.10–0.40), HIGH (>0.40)
  2. Якщо група порожня → спробувати адаптивні пороги (декілька наборів)
  3. Per group: mean, median, std, count, weight
  4. Silhouette score для оцінки роздільності
  5. Статус: FULL (3 непорожні групи) / PARTIAL (1–2 порожні) / COLLAPSED (1 група)

Набори порогів (застосовуються по черзі якщо виникають порожні групи):
  SET_A: [0.10, 0.40]  — основний (бізнес-логіка)
  SET_B: [0.20, 0.50]  — зміщені вгору (для препаратів з P33 > 0.40)
  SET_C: [0.30, 0.60]  — ще вище
  SET_D: [0.25, 0.75]  — квартилі-подібні фіксовані

Вхід:
  - data/ms_spread_dataset.csv

Вихід:
  - data/threshold_results.csv         — per SKU: пороги, параметри груп, статус
  - results/charts/threshold_examples.png — візуалізація 12 SKU
  - results/reports/threshold_results.xlsx

Запуск:
  /opt/miniconda3/envs/proxima/bin/python \
      .../methods_research/multimodal_spread/scripts/05_method_threshold.py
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
    PRIMARY_THRESHOLDS, FALLBACK_THRESHOLDS,
    KDE_POINTS, N_EXAMPLES, GROUP_COLORS, CHART_COLS,
)

GROUP_LABELS = ["LOW", "MED", "HIGH"]

# ═══════════════════════════════════════════════════════════════
# ФУНКЦІЇ
# ═══════════════════════════════════════════════════════════════

def segment_threshold(values: np.ndarray,
                      t_low: float, t_high: float) -> tuple:
    """Розбити значення на 3 групи за фіксованими порогами."""
    labels = np.where(values <= t_low, 0,
             np.where(values <= t_high, 1, 2))
    return labels


def count_empty(labels: np.ndarray) -> int:
    return sum(1 for i in range(3) if (labels == i).sum() == 0)


def group_stats(values: np.ndarray, labels: np.ndarray) -> list[dict]:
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


def between_cluster_distance(stats: list[dict]) -> float:
    medians = [s["median"] for s in stats if s["median"] is not None]
    if len(medians) < 2:
        return float("nan")
    dists = [abs(medians[i+1] - medians[i]) for i in range(len(medians)-1)]
    return round(float(np.mean(dists)), 4)


def select_thresholds(values: np.ndarray) -> tuple:
    """
    Вибрати найкращий набір порогів:
    спочатку PRIMARY, потім FALLBACK по черзі.
    Повертає (t_low, t_high, threshold_set_name, n_empty).
    """
    all_sets = [("PRIMARY", PRIMARY_THRESHOLDS)] + [
        (f"FALLBACK_{i+1}", t) for i, t in enumerate(FALLBACK_THRESHOLDS)
    ]
    best_name, best_t, best_empty = None, None, 99

    for name, (t_low, t_high) in all_sets:
        labels = segment_threshold(values, t_low, t_high)
        n_empty = count_empty(labels)
        if n_empty < best_empty:
            best_name, best_t, best_empty = name, (t_low, t_high), n_empty
        if n_empty == 0:
            break  # Знайшли повний набір — зупиняємось

    return best_t[0], best_t[1], best_name, best_empty


def get_status(n_empty: int) -> str:
    if n_empty == 0:
        return "FULL"
    elif n_empty <= 2:
        return "PARTIAL"
    else:
        return "COLLAPSED"


def analyze_sku(drug_id: str, values: np.ndarray, meta: dict) -> dict:
    """Повний threshold аналіз одного SKU."""
    t_low, t_high, t_set, n_empty = select_thresholds(values)
    labels = segment_threshold(values, t_low, t_high)
    stats  = group_stats(values, labels)
    sil    = compute_silhouette(values, labels)
    bcd    = between_cluster_distance(stats)
    status = get_status(n_empty)

    # Додатково: скільки SKU PRIMARY дало б порожні групи
    primary_labels = segment_threshold(values, *PRIMARY_THRESHOLDS)
    primary_empty  = count_empty(primary_labels)

    row = {
        "DRUGS_ID":           drug_id,
        "DRUGS_NAME":         meta.get("DRUGS_NAME"),
        "INN_NAME":           meta.get("INN_NAME"),
        "N_MARKETS":          len(values),
        "THRESHOLD_SET":      t_set,
        "T_LOW":              t_low,
        "T_HIGH":             t_high,
        "STATUS":             status,
        "EMPTY_GROUPS":       n_empty,
        "PRIMARY_EMPTY":      primary_empty,
        "SILHOUETTE":         round(sil, 4) if not np.isnan(sil) else None,
        "BETWEEN_CLUSTER_DIST": bcd,
        "CONFIDENCE_LEVEL":   meta.get("CONFIDENCE_LEVEL"),
        "FINAL_IQR":          meta.get("FINAL_IQR"),
    }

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
    12 SKU: 4 FULL PRIMARY, 4 PARTIAL (потребували fallback), 4 з найбільшим IQR.
    """
    full_primary  = results_df[
        (results_df["STATUS"] == "FULL") &
        (results_df["THRESHOLD_SET"] == "PRIMARY")
    ].nlargest(4, "FINAL_IQR")

    partial = results_df[
        results_df["THRESHOLD_SET"] != "PRIMARY"
    ].nlargest(4, "FINAL_IQR")

    top_iqr = results_df.nlargest(4, "FINAL_IQR")

    examples_df = pd.concat([full_primary, partial, top_iqr]) \
                    .drop_duplicates("DRUGS_ID").head(N_EXAMPLES)

    n_ex = min(N_EXAMPLES, len(examples_df))
    n_rows = math.ceil(n_ex / CHART_COLS)
    fig, axes = plt.subplots(n_rows, CHART_COLS, figsize=(4 * CHART_COLS, 5 * n_rows))
    fig.suptitle("Порогова сегментація SHARE_INTERNAL: LOW / MED / HIGH (фіксовані пороги)",
                 fontsize=11)
    axes_flat = axes.flatten() if n_rows > 1 else axes.reshape(-1)

    x_grid = np.linspace(0, 1, KDE_POINTS)

    for ax, (_, row) in zip(axes_flat, examples_df.iterrows()):
        drug_id = str(row["DRUGS_ID"])
        values  = dataset[dataset["DRUGS_ID"] == drug_id]["SHARE_INTERNAL"].dropna().values

        t_low  = row["T_LOW"]
        t_high = row["T_HIGH"]
        labels = segment_threshold(values, t_low, t_high)

        for i, (name, color) in enumerate(GROUP_COLORS.items()):
            mask = labels == i
            if mask.sum() > 0:
                ax.hist(values[mask], bins=15, range=(0, 1), density=True,
                        color=color, alpha=0.55, edgecolor="white",
                        linewidth=0.4, label=f"{name} n={mask.sum()}")

        kde = sp_stats.gaussian_kde(values, bw_method="silverman")
        ax.plot(x_grid, kde(x_grid), "k-", linewidth=1.5, alpha=0.6)

        ax.axvline(t_low,  color="red",    linestyle="--", linewidth=1.5,
                   label=f"t={t_low:.2f}")
        ax.axvline(t_high, color="darkred", linestyle="--", linewidth=1.5,
                   label=f"t={t_high:.2f}")

        ax.set_xlim(0, 1)
        t_set = row["THRESHOLD_SET"]
        status = row["STATUS"]
        sil = row["SILHOUETTE"]
        sil_str = f"{sil:.3f}" if sil else "—"
        ax.set_title(f"[{status}|{t_set}] {row['INN_NAME'][:22]}", fontsize=7.5)
        ax.set_xlabel(
            f"n={int(row['N_MARKETS'])}  sil={sil_str}  IQR={row['FINAL_IQR']:.2f}",
            fontsize=6.5
        )
        ax.legend(fontsize=5.5, loc="upper left")
        ax.tick_params(labelsize=6)
        ax.set_yticks([])

    # Приховати зайві панелі
    for j in range(n_ex, n_rows * CHART_COLS):
        axes_flat[j].set_visible(False)

    plt.tight_layout()
    path = CHARTS_DIR / "threshold_examples.png"
    fig.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    print(f"  Збережено → results/charts/threshold_examples.png")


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
        "THRESHOLD_SET", "T_LOW", "T_HIGH", "STATUS", "EMPTY_GROUPS",
        "PRIMARY_EMPTY", "SILHOUETTE", "BETWEEN_CLUSTER_DIST",
        "CONFIDENCE_LEVEL", "FINAL_IQR",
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

    # ── Лист 2: Status Breakdown ─────────────────────────────
    ws2 = wb.create_sheet("Status Breakdown")
    ws2.append(["THRESHOLD_SET", "STATUS", "Кількість SKU", "% від 90"])
    for cell in ws2[1]:
        cell.font = hdr_font
        cell.fill = hdr_fill

    total = len(results_df)
    breakdown = results_df.groupby(["THRESHOLD_SET", "STATUS"]).size().reset_index(name="COUNT")
    for _, row in breakdown.iterrows():
        ws2.append([row["THRESHOLD_SET"], row["STATUS"],
                    row["COUNT"], f"{row['COUNT']/total*100:.1f}%"])

    for col in ["A", "B", "C", "D"]:
        ws2.column_dimensions[col].width = 20

    # ── Лист 3: Primary Threshold Issues ─────────────────────
    ws3 = wb.create_sheet("Primary Issues")
    ws3.append(["DRUGS_ID", "INN_NAME", "N_MARKETS",
                "PRIMARY_EMPTY", "USED_SET", "T_LOW", "T_HIGH",
                "LOW_COUNT", "MED_COUNT", "HIGH_COUNT", "FINAL_IQR"])
    for cell in ws3[1]:
        cell.font = hdr_font
        cell.fill = hdr_fill

    issues = results_df[results_df["PRIMARY_EMPTY"] > 0].sort_values(
        "PRIMARY_EMPTY", ascending=False
    )
    issue_cols = ["DRUGS_ID", "INN_NAME", "N_MARKETS",
                  "PRIMARY_EMPTY", "THRESHOLD_SET", "T_LOW", "T_HIGH",
                  "LOW_COUNT", "MED_COUNT", "HIGH_COUNT", "FINAL_IQR"]
    for _, row in issues[issue_cols].iterrows():
        ws3.append(list(row))

    for col_i in range(1, len(issue_cols) + 1):
        ws3.column_dimensions[get_column_letter(col_i)].width = 16

    wb.save(REPORTS_DIR / "threshold_results.xlsx")
    print(f"  Збережено → results/reports/threshold_results.xlsx  "
          f"(3 листи: Summary, Status Breakdown, Primary Issues)")


# ═══════════════════════════════════════════════════════════════
# MAIN
# ═══════════════════════════════════════════════════════════════

def main():
    print("Завантаження ms_spread_dataset.csv ...")
    df = pd.read_csv(INPUT_FILE)
    df["DRUGS_ID"] = df["DRUGS_ID"].astype(str)
    skus = df["DRUGS_ID"].unique()
    print(f"  SKU: {len(skus)},  рядків: {len(df)}\n")

    print("Порогова сегментація per SKU ...")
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
    results_df.to_csv(DATA_DIR / "threshold_results.csv", index=False)
    print(f"\nЗбережено → data/threshold_results.csv")

    print("\nПобудова threshold_examples.png ...")
    plot_examples(results_df, df)

    print("\nФормування threshold_results.xlsx ...")
    save_xlsx(results_df)

    # ── Summary ──────────────────────────────────────────────
    print("\n" + "=" * 60)
    print("SUMMARY — Порогова сегментація")
    print("=" * 60)

    print("  Розподіл STATUS (з найкращими порогами):")
    for status, cnt in results_df["STATUS"].value_counts().items():
        print(f"    {status}: {cnt} SKU ({cnt/len(results_df)*100:.1f}%)")

    print(f"\n  PRIMARY пороги (0.10 / 0.40) — проблеми:")
    primary_issues = (results_df["PRIMARY_EMPTY"] > 0).sum()
    print(f"    SKU де PRIMARY дає порожні групи: {primary_issues} ({primary_issues/len(results_df)*100:.1f}%)")

    print(f"\n  Використані набори порогів:")
    for t_set, cnt in results_df["THRESHOLD_SET"].value_counts().items():
        print(f"    {t_set}: {cnt} SKU ({cnt/len(results_df)*100:.1f}%)")

    sil = results_df["SILHOUETTE"].dropna()
    print(f"\n  Silhouette: min={sil.min():.3f}  "
          f"median={sil.median():.3f}  max={sil.max():.3f}")

    bcd = results_df["BETWEEN_CLUSTER_DIST"].dropna()
    print(f"  Between-cluster dist: min={bcd.min():.3f}  "
          f"median={bcd.median():.3f}  max={bcd.max():.3f}")

    print("=" * 60)


if __name__ == "__main__":
    main()
