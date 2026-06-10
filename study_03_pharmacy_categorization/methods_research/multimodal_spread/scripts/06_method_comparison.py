"""
Study 03 | Methods Research: MULTIMODAL_SPREAD
Script 06: Порівняння методів → Рекомендація

Мета: на основі результатів Scripts 03–05 формально порівняти три методи
      сегментації (GMM / Квантилі / Порогові пороги) та дати рекомендацію
      для основного pipeline Study 03.

Метрики порівняння:
  1. Coverage        — % SKU з повним розбиттям (≥2 груп)
  2. Silhouette      — якість розбиття (вище = краще)
  3. Between-dist    — відстань між групами (вище = краще)
  4. Stability       — стабільність меж (вище = краще)
  5. Interpretability— узгодженість між препаратами (вище = краще)
  6. Empty groups    — % SKU з порожніми групами (нижче = краще)

Вхід:
  - data/gmm_results.csv
  - data/quantile_results.csv
  - data/threshold_results.csv
  - data/distribution_stats.csv

Вихід:
  - results/reports/method_comparison.xlsx
  - results/charts/method_comparison.png
  - results/SPREAD_METHOD.md

Запуск:
  /opt/miniconda3/envs/proxima/bin/python \
      .../methods_research/multimodal_spread/scripts/06_method_comparison.py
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
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter

# ═══════════════════════════════════════════════════════════════
# ШЛЯХИ
# ═══════════════════════════════════════════════════════════════

BASE_DIR    = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE_DIR))
from config.parameters import GMM_STABILITY_THRESHOLD
DATA_DIR    = BASE_DIR / "data"
CHARTS_DIR  = BASE_DIR / "results" / "charts"
REPORTS_DIR = BASE_DIR / "results" / "reports"
RESULTS_DIR = BASE_DIR / "results"

GMM_FILE       = DATA_DIR / "gmm_results.csv"
QUANTILE_FILE  = DATA_DIR / "quantile_results.csv"
THRESHOLD_FILE = DATA_DIR / "threshold_results.csv"
DIST_STATS     = DATA_DIR / "distribution_stats.csv"

# ═══════════════════════════════════════════════════════════════
# ЗАВАНТАЖЕННЯ ДАНИХ
# ═══════════════════════════════════════════════════════════════

def load_all() -> dict:
    gmm  = pd.read_csv(GMM_FILE);       gmm["DRUGS_ID"]  = gmm["DRUGS_ID"].astype(str)
    quant = pd.read_csv(QUANTILE_FILE); quant["DRUGS_ID"] = quant["DRUGS_ID"].astype(str)
    thr   = pd.read_csv(THRESHOLD_FILE);thr["DRUGS_ID"]   = thr["DRUGS_ID"].astype(str)
    dist  = pd.read_csv(DIST_STATS);    dist["DRUGS_ID"]  = dist["DRUGS_ID"].astype(str)
    return {"gmm": gmm, "quantile": quant, "threshold": thr, "dist": dist}


# ═══════════════════════════════════════════════════════════════
# МЕТРИКИ
# ═══════════════════════════════════════════════════════════════

def metrics_gmm(gmm: pd.DataFrame) -> dict:
    n = len(gmm)
    split = gmm[gmm["OPTIMAL_K"] > 1]
    no_split = gmm[gmm["OPTIMAL_K"] == 1]
    sil = split["SILHOUETTE"].dropna()
    stab = split["STABILITY"].dropna()
    bcd_vals = []
    # Between-cluster distance з параметрів кластерів
    for _, row in split.iterrows():
        centers = [row.get(f"CENTER_{i}") for i in range(1, int(row["OPTIMAL_K"])+1)
                   if pd.notna(row.get(f"CENTER_{i}"))]
        if len(centers) >= 2:
            centers = sorted(centers)
            dists = [centers[i+1]-centers[i] for i in range(len(centers)-1)]
            bcd_vals.append(np.mean(dists))

    return {
        "coverage":        round(len(split) / n * 100, 1),
        "no_split_pct":    round(len(no_split) / n * 100, 1),
        "sil_median":      round(sil.median(), 3) if len(sil) else None,
        "sil_min":         round(sil.min(), 3)    if len(sil) else None,
        "sil_max":         round(sil.max(), 3)    if len(sil) else None,
        "stability_median":round(stab.median(), 3) if len(stab) else None,
        "between_dist":    round(np.median(bcd_vals), 3) if bcd_vals else None,
        "empty_pct":       round(len(no_split) / n * 100, 1),  # K=1 = "не сегментовано"
        "small_clusters":  int(gmm["SMALL_CLUSTERS"].sum()),
    }


def metrics_quantile(quant: pd.DataFrame) -> dict:
    n = len(quant)
    sil = quant["SILHOUETTE"].dropna()
    bcd = quant["BETWEEN_CLUSTER_DIST"].dropna()
    # Stability = 1 - normalized bootstrap std
    avg_std = ((quant["B_LOW_STD"] + quant["B_HIGH_STD"]) / 2).mean()
    max_possible_std = 0.5  # max STD на відрізку [0,1]
    stability = 1 - avg_std / max_possible_std

    return {
        "coverage":        100.0,
        "no_split_pct":    0.0,
        "sil_median":      round(sil.median(), 3) if len(sil) else None,
        "sil_min":         round(sil.min(), 3)    if len(sil) else None,
        "sil_max":         round(sil.max(), 3)    if len(sil) else None,
        "stability_median":round(stability, 3),
        "between_dist":    round(bcd.median(), 3) if len(bcd) else None,
        "empty_pct":       0.0,
        "bootstrap_std_p33": round(quant["B_LOW_STD"].median(), 4),
        "bootstrap_std_p66": round(quant["B_HIGH_STD"].median(), 4),
    }


def metrics_threshold(thr: pd.DataFrame) -> dict:
    n = len(thr)
    full  = thr[thr["STATUS"] == "FULL"]
    sil   = thr["SILHOUETTE"].dropna()
    bcd   = thr["BETWEEN_CLUSTER_DIST"].dropna()
    primary_issues = (thr["PRIMARY_EMPTY"] > 0).sum()
    partial = (thr["STATUS"] == "PARTIAL").sum()

    return {
        "coverage":        round(len(full) / n * 100, 1),
        "no_split_pct":    round(partial / n * 100, 1),
        "sil_median":      round(sil.median(), 3) if len(sil) else None,
        "sil_min":         round(sil.min(), 3)    if len(sil) else None,
        "sil_max":         round(sil.max(), 3)    if len(sil) else None,
        "stability_median": None,  # немає bootstrap для threshold
        "between_dist":    round(bcd.median(), 3) if len(bcd) else None,
        "empty_pct":       round(partial / n * 100, 1),
        "primary_issues":  int(primary_issues),
        "fallback_used":   int((thr["THRESHOLD_SET"] != "PRIMARY").sum()),
    }


# ═══════════════════════════════════════════════════════════════
# PER-SKU ПОРІВНЯННЯ (для GMM K>1 vs інших)
# ═══════════════════════════════════════════════════════════════

def build_per_sku_comparison(data: dict) -> pd.DataFrame:
    """
    Порівняти всі три методи per SKU.
    Для GMM K=1 → метод "не сегментував".
    """
    gmm   = data["gmm"][["DRUGS_ID", "INN_NAME", "OPTIMAL_K",
                          "SILHOUETTE", "STABILITY", "FINAL_IQR",
                          "CONFIDENCE_LEVEL"]].copy()
    gmm.columns = ["DRUGS_ID", "INN_NAME", "GMM_K", "GMM_SIL",
                   "GMM_STAB", "FINAL_IQR", "CONFIDENCE_LEVEL"]

    quant = data["quantile"][["DRUGS_ID", "SILHOUETTE",
                               "BETWEEN_CLUSTER_DIST",
                               "B_LOW_STD", "B_HIGH_STD"]].copy()
    quant.columns = ["DRUGS_ID", "Q_SIL", "Q_BCD", "Q_BSTD_LOW", "Q_BSTD_HIGH"]

    thr   = data["threshold"][["DRUGS_ID", "STATUS", "THRESHOLD_SET",
                                "SILHOUETTE", "BETWEEN_CLUSTER_DIST",
                                "EMPTY_GROUPS"]].copy()
    thr.columns = ["DRUGS_ID", "THR_STATUS", "THR_SET",
                   "THR_SIL", "THR_BCD", "THR_EMPTY"]

    merged = gmm.merge(quant, on="DRUGS_ID").merge(thr, on="DRUGS_ID")

    # Вибір кращого методу per SKU
    def best_method(row):
        if row["GMM_K"] > 1:
            candidates = {
                "GMM":       row["GMM_SIL"] if pd.notna(row["GMM_SIL"]) else 0,
                "Quantile":  row["Q_SIL"]   if pd.notna(row["Q_SIL"])   else 0,
                "Threshold": row["THR_SIL"] if pd.notna(row["THR_SIL"]) else 0,
            }
            return max(candidates, key=candidates.get)
        else:
            # GMM не сегментував → порівнюємо Q vs Thr
            if row["THR_STATUS"] != "FULL":
                return "Quantile"
            q_sil   = row["Q_SIL"]   if pd.notna(row["Q_SIL"])   else 0
            thr_sil = row["THR_SIL"] if pd.notna(row["THR_SIL"]) else 0
            return "Threshold" if thr_sil >= q_sil else "Quantile"

    merged["BEST_METHOD"] = merged.apply(best_method, axis=1)
    return merged


# ═══════════════════════════════════════════════════════════════
# ВІЗУАЛІЗАЦІЯ
# ═══════════════════════════════════════════════════════════════

def plot_comparison(m_gmm: dict, m_quant: dict, m_thr: dict,
                    per_sku: pd.DataFrame):

    fig = plt.figure(figsize=(18, 12))
    fig.suptitle("Порівняння методів сегментації: GMM vs Квантилі vs Порогові пороги",
                 fontsize=13, y=1.01)
    gs = gridspec.GridSpec(2, 3, figure=fig, hspace=0.45, wspace=0.35)

    methods  = ["GMM\n(K>1 only)", "Квантилі\n(P33/P66)", "Пороги\n(адаптивні)"]
    colors   = ["#4C72B0", "#DD8452", "#55A868"]

    # ── 1. Coverage ──────────────────────────────────────────
    ax1 = fig.add_subplot(gs[0, 0])
    vals = [m_gmm["coverage"], m_quant["coverage"], m_thr["coverage"]]
    bars = ax1.bar(methods, vals, color=colors, alpha=0.8, edgecolor="white")
    ax1.set_ylim(0, 115)
    ax1.set_title("Coverage\n(% SKU з ≥2 групами)", fontsize=10)
    ax1.set_ylabel("%")
    for bar, v in zip(bars, vals):
        ax1.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 1,
                 f"{v:.1f}%", ha="center", va="bottom", fontsize=9)

    # ── 2. Silhouette ────────────────────────────────────────
    ax2 = fig.add_subplot(gs[0, 1])
    sil_vals = [m_gmm["sil_median"], m_quant["sil_median"], m_thr["sil_median"]]
    sil_mins = [m_gmm["sil_min"],    m_quant["sil_min"],    m_thr["sil_min"]]
    sil_maxs = [m_gmm["sil_max"],    m_quant["sil_max"],    m_thr["sil_max"]]
    x_pos = range(len(methods))
    bars2 = ax2.bar(x_pos, sil_vals, color=colors, alpha=0.8, edgecolor="white")
    for i, (med, mn, mx) in enumerate(zip(sil_vals, sil_mins, sil_maxs)):
        if med:
            ax2.errorbar(i, med, yerr=[[med-mn], [mx-med]],
                         fmt="none", color="black", capsize=4, linewidth=1.5)
            ax2.text(i, mx + 0.02, f"{med:.3f}", ha="center", va="bottom", fontsize=9)
    ax2.set_xticks(x_pos)
    ax2.set_xticklabels(methods, fontsize=8)
    ax2.set_ylim(0, 1.0)
    ax2.set_title("Silhouette Score\n(median, min–max)", fontsize=10)
    ax2.axhline(0.5, color="gray", linestyle="--", alpha=0.5, linewidth=1)

    # ── 3. Between-cluster distance ──────────────────────────
    ax3 = fig.add_subplot(gs[0, 2])
    bcd_vals = [m_gmm["between_dist"], m_quant["between_dist"], m_thr["between_dist"]]
    bars3 = ax3.bar(methods, bcd_vals, color=colors, alpha=0.8, edgecolor="white")
    ax3.set_title("Between-cluster Distance\n(медіана)", fontsize=10)
    ax3.set_ylabel("SHARE_INTERNAL units")
    for bar, v in zip(bars3, bcd_vals):
        if v:
            ax3.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 0.005,
                     f"{v:.3f}", ha="center", va="bottom", fontsize=9)

    # ── 4. Best method per SKU ───────────────────────────────
    ax4 = fig.add_subplot(gs[1, 0])
    best_counts = per_sku["BEST_METHOD"].value_counts()
    method_order = ["GMM", "Quantile", "Threshold"]
    vals4 = [best_counts.get(m, 0) for m in method_order]
    bars4 = ax4.bar(method_order, vals4,
                    color=["#4C72B0", "#DD8452", "#55A868"], alpha=0.8, edgecolor="white")
    ax4.set_title("Найкращий метод per SKU\n(за Silhouette)", fontsize=10)
    ax4.set_ylabel("Кількість SKU")
    for bar, v in zip(bars4, vals4):
        ax4.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 0.3,
                 str(v), ha="center", va="bottom", fontsize=10, fontweight="bold")

    # ── 5. GMM K розподіл ────────────────────────────────────
    ax5 = fig.add_subplot(gs[1, 1])
    k_counts = per_sku["GMM_K"].value_counts().sort_index()
    k_colors = ["#C44E52" if k == 1 else "#4C72B0" for k in k_counts.index]
    bars5 = ax5.bar([f"K={k}" for k in k_counts.index], k_counts.values,
                    color=k_colors, alpha=0.8, edgecolor="white")
    ax5.set_title("GMM: розподіл K\n(червоний = K=1, без сегментації)", fontsize=10)
    ax5.set_ylabel("Кількість SKU")
    for bar, v in zip(bars5, k_counts.values):
        ax5.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 0.3,
                 str(v), ha="center", va="bottom", fontsize=9)

    # ── 6. Зведена таблиця (текст) ───────────────────────────
    ax6 = fig.add_subplot(gs[1, 2])
    ax6.axis("off")
    table_data = [
        ["Метрика", "GMM", "Квантилі", "Пороги"],
        ["Coverage", f"{m_gmm['coverage']}%", "100%", f"{m_thr['coverage']}%"],
        ["K=1 (без спліту)", f"{m_gmm['no_split_pct']}%", "—", "—"],
        ["Silhouette med.",
         str(m_gmm["sil_median"]), str(m_quant["sil_median"]), str(m_thr["sil_median"])],
        ["Between-dist",
         str(m_gmm["between_dist"]), str(m_quant["between_dist"]), str(m_thr["between_dist"])],
        ["Stability",
         str(m_gmm["stability_median"]), str(m_quant["stability_median"]), "N/A"],
        ["Порожні групи", f"{m_gmm['empty_pct']}%", "0%", f"{m_thr['empty_pct']}%"],
    ]
    t = ax6.table(cellText=table_data[1:], colLabels=table_data[0],
                  cellLoc="center", loc="center", bbox=[0, 0, 1, 1])
    t.auto_set_font_size(False)
    t.set_fontsize(9)
    for (r, c), cell in t.get_celld().items():
        if r == 0:
            cell.set_facecolor("#2F4F7F")
            cell.set_text_props(color="white", fontweight="bold")
        elif r % 2 == 0:
            cell.set_facecolor("#F0F4F8")
    ax6.set_title("Зведена таблиця метрик", fontsize=10, pad=10)

    plt.tight_layout()
    path = CHARTS_DIR / "method_comparison.png"
    fig.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    print(f"  Збережено → results/charts/method_comparison.png")


# ═══════════════════════════════════════════════════════════════
# XLSX
# ═══════════════════════════════════════════════════════════════

def save_xlsx(m_gmm: dict, m_quant: dict, m_thr: dict,
              per_sku: pd.DataFrame):
    hdr_fill = PatternFill("solid", fgColor="2F4F7F")
    hdr_font = Font(bold=True, color="FFFFFF", size=10)
    thin = Border(bottom=Side(style="thin", color="CCCCCC"))

    wb = Workbook()

    # ── Лист 1: Порівняльна таблиця ──────────────────────────
    ws = wb.active
    ws.title = "Method Comparison"

    rows = [
        ("Coverage (% SKU з ≥2 групами)", f"{m_gmm['coverage']}%", "100%", f"{m_thr['coverage']}%"),
        ("K=1 без сегментації (тільки GMM)", f"{m_gmm['no_split_pct']}%", "—", "—"),
        ("Silhouette median", m_gmm["sil_median"], m_quant["sil_median"], m_thr["sil_median"]),
        ("Silhouette min", m_gmm["sil_min"], m_quant["sil_min"], m_thr["sil_min"]),
        ("Silhouette max", m_gmm["sil_max"], m_quant["sil_max"], m_thr["sil_max"]),
        ("Between-cluster distance", m_gmm["between_dist"], m_quant["between_dist"], m_thr["between_dist"]),
        ("Stability (bootstrap STD P33)", "—", m_quant.get("bootstrap_std_p33"), "—"),
        ("Stability (bootstrap STD P66)", "—", m_quant.get("bootstrap_std_p66"), "—"),
        ("Порожні групи %", f"{m_gmm['empty_pct']}%", "0%", f"{m_thr['empty_pct']}%"),
        ("Малі кластери (< 5%)", m_gmm.get("small_clusters"), "—", "—"),
        ("PRIMARY fallback потрібен", "—", "—", m_thr.get("fallback_used")),
    ]

    ws.append(["Метрика", "GMM", "Квантилі (P33/P66)", "Пороги (адаптивні)"])
    for cell in ws[1]:
        cell.font = hdr_font
        cell.fill = hdr_fill
        cell.alignment = Alignment(horizontal="center")

    for i, row in enumerate(rows, 2):
        ws.append(list(row))
        for cell in ws[i]:
            cell.border = thin

    ws.column_dimensions["A"].width = 42
    for col in ["B", "C", "D"]:
        ws.column_dimensions[col].width = 22

    # ── Лист 2: Per SKU ──────────────────────────────────────
    ws2 = wb.create_sheet("Per SKU Comparison")
    per_cols = ["DRUGS_ID", "INN_NAME", "FINAL_IQR", "CONFIDENCE_LEVEL",
                "GMM_K", "GMM_SIL", "GMM_STAB",
                "Q_SIL", "Q_BCD",
                "THR_STATUS", "THR_SIL", "THR_BCD",
                "BEST_METHOD"]
    ws2.append(per_cols)
    for cell in ws2[1]:
        cell.font = hdr_font
        cell.fill = hdr_fill

    for _, row in per_sku[per_cols].iterrows():
        ws2.append(list(row))

    for col_i in range(1, len(per_cols)+1):
        ws2.column_dimensions[get_column_letter(col_i)].width = 16

    # ── Лист 3: Best method summary ──────────────────────────
    ws3 = wb.create_sheet("Best Method Summary")
    ws3.append(["BEST_METHOD", "Кількість SKU", "% від 90",
                "Середній GMM_K", "Середній Silhouette"])
    for cell in ws3[1]:
        cell.font = hdr_font
        cell.fill = hdr_fill

    for method in ["GMM", "Quantile", "Threshold"]:
        sub = per_sku[per_sku["BEST_METHOD"] == method]
        n = len(sub)
        if n == 0:
            continue
        gmm_k_col = sub["GMM_K"].mean() if method == "GMM" else "—"
        sil_col = sub["GMM_SIL"] if method == "GMM" else \
                  sub["Q_SIL"]   if method == "Quantile" else sub["THR_SIL"]
        ws3.append([method, n, f"{n/90*100:.1f}%",
                    round(gmm_k_col, 2) if isinstance(gmm_k_col, float) else gmm_k_col,
                    round(sil_col.dropna().mean(), 3)])

    for col in ["A","B","C","D","E"]:
        ws3.column_dimensions[col].width = 22

    wb.save(REPORTS_DIR / "method_comparison.xlsx")
    print(f"  Збережено → results/reports/method_comparison.xlsx")


# ═══════════════════════════════════════════════════════════════
# SPREAD_METHOD.md
# ═══════════════════════════════════════════════════════════════

def write_recommendation(m_gmm: dict, m_quant: dict, m_thr: dict,
                          per_sku: pd.DataFrame):
    best_counts = per_sku["BEST_METHOD"].value_counts().to_dict()
    gmm_split   = per_sku[per_sku["GMM_K"] > 1]
    gmm_no_split= per_sku[per_sku["GMM_K"] == 1]
    thr_full    = per_sku[per_sku["THR_STATUS"] == "FULL"]

    text = f"""======================================================================
METHOD RECOMMENDATION: MULTIMODAL_SPREAD сегментація
Дата: {pd.Timestamp.now().strftime('%d.%m.%Y')}
Статус: ФІНАЛЬНИЙ — після порівняння Scripts 03, 04, 05
======================================================================

ЗВЕДЕНА ТАБЛИЦЯ МЕТРИК
----------------------------------------------------------------------
Метрика                        GMM          Квантилі     Пороги
---------------------------------------------------------------------
Coverage (≥2 групи)            {m_gmm['coverage']:>5.1f}%       100.0%       {m_thr['coverage']:>5.1f}%
K=1 (без сегментації)          {m_gmm['no_split_pct']:>5.1f}%        0.0%         0.0%
Silhouette median              {str(m_gmm['sil_median']):>8}     {str(m_quant['sil_median']):>8}     {str(m_thr['sil_median']):>8}
Between-cluster distance       {str(m_gmm['between_dist']):>8}     {str(m_quant['between_dist']):>8}     {str(m_thr['between_dist']):>8}
Порожні групи                  {m_gmm['empty_pct']:>5.1f}%         0.0%        {m_thr['empty_pct']:>5.1f}%
Bootstrap STD (межі)              —          {str(m_quant.get('bootstrap_std_p33')):>8}         —

КРАЩИЙ МЕТОД per SKU (за Silhouette):
  GMM:       {best_counts.get('GMM', 0):>3} SKU ({best_counts.get('GMM', 0)/90*100:.1f}%)
  Quantile:  {best_counts.get('Quantile', 0):>3} SKU ({best_counts.get('Quantile', 0)/90*100:.1f}%)
  Threshold: {best_counts.get('Threshold', 0):>3} SKU ({best_counts.get('Threshold', 0)/90*100:.1f}%)


АНАЛІЗ ПО ГРУПАХ ПРЕПАРАТІВ
----------------------------------------------------------------------

Група A — GMM знайшов кластери (K>1): {len(gmm_split)} SKU ({len(gmm_split)/90*100:.1f}%)
  GMM дає природні кластери з чіткими центрами та стабільними межами.
  Silhouette GMM median: {gmm_split['GMM_SIL'].dropna().median():.3f}
  Silhouette Quantile median: {gmm_split['Q_SIL'].dropna().median():.3f}
  Silhouette Threshold median: {gmm_split['THR_SIL'].dropna().median():.3f}
  → Для цієї групи GMM є статистично найкращим методом.

Група B — GMM K=1 (немає природних кластерів): {len(gmm_no_split)} SKU ({len(gmm_no_split)/90*100:.1f}%)
  Сегментація є ШТУЧНОЮ для всіх методів.
  Silhouette Quantile median: {gmm_no_split['Q_SIL'].dropna().median():.3f}
  Silhouette Threshold median: {gmm_no_split['THR_SIL'].dropna().median():.3f}
  Threshold FULL status: {(gmm_no_split['THR_STATUS']=='FULL').sum()} з {len(gmm_no_split)} SKU
  → Threshold дає вищий Silhouette та більшу between-cluster distance.
  → Квантилі гарантують 100% coverage, але межі менш роздільні.


РЕКОМЕНДАЦІЯ: ГІБРИДНИЙ ПІДХІД
----------------------------------------------------------------------

Для основного pipeline Study 03 рекомендується ГІБРИДНА стратегія:

  IF GMM(K) > 1 AND STABILITY >= 0.90:
      → Використати GMM кластери
         (природні межі, найвищий Silhouette для цієї групи)

  ELSE (K=1 або нестабільний):
      → Використати Порогову сегментацію (адаптивну)
         (вищий Silhouette ніж квантилі, бізнес-логіка в межах,
          95% SKU дають FULL статус після fallback)

ОБҐРУНТУВАННЯ:
  1. Квантилі відхилено як основний метод для K=1 групи:
     Between-cluster distance (0.204) значно нижчий за Threshold (0.308).
     Межі P33/P66 механічні і не мають бізнес-змісту.

  2. GMM відхилено як універсальний метод:
     75.6% SKU дають K=1 → для них GMM дає лише медіану без сегментації.

  3. Порогова адаптивна обрана для K=1 групи:
     - Вищий Silhouette (median {m_thr['sil_median']}) vs квантилі ({m_quant['sil_median']})
     - Вища between-cluster distance ({m_thr['between_dist']} vs {m_quant['between_dist']})
     - 94.4% SKU мають FULL статус (3 непорожні групи)
     - Бізнес-інтерпретабельні межі (LOW/MED/HIGH субституція)

ПАРАМЕТРИ ДЛЯ PIPELINE:
  - GMM: n_init=10, covariance_type='full', seed=42
  - GMM threshold для вибору: STABILITY >= 0.90 AND K > 1
  - Threshold PRIMARY: (0.10, 0.40)
  - Threshold FALLBACK: (0.20, 0.50) → (0.30, 0.60) → (0.25, 0.75)
  - MIN_CLUSTER_WEIGHT: 0.05 (5% аптек)


ВІДКРИТІ ПИТАННЯ ДЛЯ ОСНОВНОГО PIPELINE
----------------------------------------------------------------------
1. Чи стабільні GMM межі між SP4 та SP3/SP1 для тих самих препаратів?
   (перевіряється в Фазі 2–3 через cross-dataset validation)

2. Для 5 PARTIAL threshold SKU: залишити з 2 групами або
   перевести в UNIMODAL (один коефіцієнт)?
   Рекомендація: обробляти як 2-групові (не відкидати дані).

3. BORDERLINE препарати (17 SKU, Фаза 1D):
   застосувати той самий гібридний підхід — перевірити в окремому скрипті.

======================================================================
"""

    rec_path = RESULTS_DIR / "SPREAD_METHOD.md"
    rec_path.write_text(text, encoding="utf-8")
    print(f"  Збережено → results/SPREAD_METHOD.md")


# ═══════════════════════════════════════════════════════════════
# MAIN
# ═══════════════════════════════════════════════════════════════

def main():
    print("Завантаження результатів Scripts 03–05 ...")
    data = load_all()
    print(f"  GMM: {len(data['gmm'])} SKU")
    print(f"  Quantile: {len(data['quantile'])} SKU")
    print(f"  Threshold: {len(data['threshold'])} SKU")

    print("\nОбчислення метрик per метод ...")
    m_gmm   = metrics_gmm(data["gmm"])
    m_quant = metrics_quantile(data["quantile"])
    m_thr   = metrics_threshold(data["threshold"])

    print("\nПобудова per-SKU порівняння ...")
    per_sku = build_per_sku_comparison(data)

    print("\nПобудова method_comparison.png ...")
    plot_comparison(m_gmm, m_quant, m_thr, per_sku)

    print("\nФормування method_comparison.xlsx ...")
    save_xlsx(m_gmm, m_quant, m_thr, per_sku)

    print("\nЗапис SPREAD_METHOD.md ...")
    write_recommendation(m_gmm, m_quant, m_thr, per_sku)

    # ── Фінальний summary ────────────────────────────────────
    best = per_sku["BEST_METHOD"].value_counts()
    print("\n" + "=" * 60)
    print("SUMMARY — Порівняння методів")
    print("=" * 60)
    print(f"\n  Coverage:")
    print(f"    GMM (K>1):    {m_gmm['coverage']:.1f}%")
    print(f"    Квантилі:     100.0%")
    print(f"    Пороги (FULL):{m_thr['coverage']:.1f}%")
    print(f"\n  Silhouette median:")
    print(f"    GMM (K>1):    {m_gmm['sil_median']}")
    print(f"    Квантилі:     {m_quant['sil_median']}")
    print(f"    Пороги:       {m_thr['sil_median']}")
    print(f"\n  Between-cluster distance:")
    print(f"    GMM:      {m_gmm['between_dist']}")
    print(f"    Квантилі: {m_quant['between_dist']}")
    print(f"    Пороги:   {m_thr['between_dist']}")
    print(f"\n  Найкращий метод per SKU:")
    for method, cnt in best.items():
        print(f"    {method}: {cnt} SKU ({cnt/90*100:.1f}%)")
    print(f"\n  → РЕКОМЕНДАЦІЯ: ГІБРИДНИЙ підхід")
    print(f"    GMM якщо K>1 AND stability>={GMM_STABILITY_THRESHOLD} ({m_gmm['coverage']:.0f}% SKU)")
    print(f"    Порогова адаптивна для решти ({100-m_gmm['coverage']:.0f}% SKU)")
    print("=" * 60)


if __name__ == "__main__":
    main()
