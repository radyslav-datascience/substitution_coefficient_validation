"""
Study 03 | Methods Research: MULTIMODAL_SPREAD
Script 07: Витяг коефіцієнтів субституції + Bootstrap-стабільність

Мета: застосувати гібридний алгоритм (GMM або порогова сегментація)
      до кожного з 90 MULTIMODAL_SPREAD SKU, сформувати фінальну таблицю
      коефіцієнтів та оцінити їх стабільність методом bootstrap.

Алгоритм:
  КРОК 1 — Метод сегментації:
    IF GMM(K>1) AND STABILITY >= 0.90 → METHOD = GMM
    ELSE                               → METHOD = THRESHOLD (адаптивний)

  КРОК 2 — Витяг коефіцієнтів:
    COEF_i = МЕДІАНА значень у кластері i (НЕ GMM center)
    Кластер вважається валідним якщо: WEIGHT >= 5% І COUNT >= 3
    Невалідні кластери зливаються з найближчим сусіднім.

  КРОК 3 — Bootstrap-стабільність (n_boot=100, frac=0.80):
    Фіксуємо BOUNDARY_i. Для кожної вибірки 80% ринків:
      → перераховуємо медіану per кластер
    COEF_i_STD = STD bootstrap-оцінок
    COEF_STABILITY = HIGH (<0.05) / MEDIUM (<0.10) / LOW (>=0.10)

  КРОК 4 — Фінальна таблиця per SKU.

Вхід:
  - data/ms_spread_dataset.csv
  - data/gmm_results.csv
  - data/threshold_results.csv

Вихід:
  - data/spread_coefficients_final.csv
  - results/reports/spread_coefficients_final.xlsx
  - results/charts/coef_distribution.png

Запуск:
  /opt/miniconda3/envs/proxima/bin/python \\
      .../methods_research/multimodal_spread/scripts/07_extract_coefficients.py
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
from sklearn.mixture import GaussianMixture
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter

# ═══════════════════════════════════════════════════════════════
# ШЛЯХИ
# ═══════════════════════════════════════════════════════════════

BASE_DIR    = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE_DIR))

INPUT_DS    = BASE_DIR / "data" / "ms_spread_dataset.csv"
GMM_FILE    = BASE_DIR / "data" / "gmm_results.csv"
THR_FILE    = BASE_DIR / "data" / "threshold_results.csv"
DATA_DIR    = BASE_DIR / "data"
CHARTS_DIR  = BASE_DIR / "results" / "charts"
REPORTS_DIR = BASE_DIR / "results" / "reports"

for d in [DATA_DIR, CHARTS_DIR, REPORTS_DIR]:
    d.mkdir(parents=True, exist_ok=True)

from config.parameters import (
    RANDOM_SEED,
    GMM_N_INIT,
    GMM_STABILITY_THRESHOLD,
    MIN_CLUSTER_WEIGHT,
    MIN_CLUSTER_MARKETS,
    BOOTSTRAP_N,
    BOOTSTRAP_FRAC,
    COEF_STD_HIGH_THRESH,
    COEF_STD_MEDIUM_THRESH,
)

# ═══════════════════════════════════════════════════════════════
# ФУНКЦІЇ: GMM
# ═══════════════════════════════════════════════════════════════

def refit_gmm(values: np.ndarray, k: int) -> GaussianMixture:
    gm = GaussianMixture(
        n_components=k, covariance_type="full",
        n_init=GMM_N_INIT, random_state=RANDOM_SEED, max_iter=200
    )
    gm.fit(values.reshape(-1, 1))
    return gm


def extract_gmm_coefficients(values: np.ndarray, gmm_row: pd.Series) -> dict:
    """
    Застосувати GMM, призначити кожне значення до кластера.
    COEF_i = медіана кластера (не GMM center).
    """
    k = int(gmm_row["OPTIMAL_K"])
    gm = refit_gmm(values, k)
    labels = gm.predict(values.reshape(-1, 1))
    sorted_idx = np.argsort(gm.means_[:, 0])

    clusters = []
    for rank, gmm_idx in enumerate(sorted_idx):
        mask = labels == gmm_idx
        grp = values[mask]
        if len(grp) == 0:
            continue
        clusters.append({
            "rank":       rank + 1,
            "coef":       round(float(np.median(grp)), 4),
            "weight":     round(float(gm.weights_[gmm_idx]), 4),
            "count":      int(mask.sum()),
            "gmm_center": round(float(gm.means_[gmm_idx][0]), 4),
        })

    clusters = merge_small_clusters(clusters, values)

    # Межі між кластерами (posterior=0.5, з gmm_results)
    k_eff = len(clusters)
    boundaries = []
    for i in range(1, k_eff):
        b = gmm_row.get(f"BOUNDARY_{i}")
        if pd.notna(b):
            boundaries.append(round(float(b), 4))

    # Якщо після злиття K зменшився — перераховуємо межі як середину
    if len(boundaries) != k_eff - 1:
        boundaries = recompute_boundaries(clusters)

    return {"method": "GMM", "k_eff": k_eff, "clusters": clusters, "boundaries": boundaries}


# ═══════════════════════════════════════════════════════════════
# ФУНКЦІЇ: THRESHOLD
# ═══════════════════════════════════════════════════════════════

def extract_threshold_coefficients(values: np.ndarray, thr_row: pd.Series) -> dict:
    """
    Витягти кластери з порогових результатів.
    COEF_i = медіана групи. Застосовуємо merge_small_clusters.
    """
    clusters = []
    for grp_name, rank in [("LOW", 1), ("MED", 2), ("HIGH", 3)]:
        count  = int(thr_row.get(f"{grp_name}_COUNT", 0) or 0)
        median = thr_row.get(f"{grp_name}_MEDIAN")
        weight = float(thr_row.get(f"{grp_name}_WEIGHT", 0) or 0)
        if count > 0 and pd.notna(median):
            clusters.append({
                "rank":   rank,
                "coef":   round(float(median), 4),
                "weight": round(weight, 4),
                "count":  count,
                "group":  grp_name,
            })

    clusters = merge_small_clusters(clusters, values)

    k_eff = len(clusters)
    boundaries = []
    if k_eff >= 2:
        boundaries.append(round(float(thr_row["T_LOW"]), 4))
    if k_eff == 3:
        boundaries.append(round(float(thr_row["T_HIGH"]), 4))

    # Якщо після злиття межі вже не відповідають кластерам — перераховуємо
    if len(boundaries) != k_eff - 1:
        boundaries = recompute_boundaries(clusters)

    return {"method": "THRESHOLD", "k_eff": k_eff, "clusters": clusters, "boundaries": boundaries}


# ═══════════════════════════════════════════════════════════════
# ФУНКЦІЇ: ЗЛИТТЯ МАЛИХ КЛАСТЕРІВ
# ═══════════════════════════════════════════════════════════════

def is_small_cluster(cl: dict) -> bool:
    """Кластер невалідний якщо weight < 5% АБО count < MIN_CLUSTER_MARKETS."""
    return cl["weight"] < MIN_CLUSTER_WEIGHT or cl["count"] < MIN_CLUSTER_MARKETS


def merge_small_clusters(clusters: list, values: np.ndarray) -> list:
    """
    Зливає невалідні кластери (weight < MIN_CLUSTER_WEIGHT АБО
    count < MIN_CLUSTER_MARKETS) з найближчим сусіднім за COEF.
    Застосовується однаково для GMM та THRESHOLD кластерів.
    """
    if len(clusters) <= 1:
        return clusters

    changed = True
    while changed and len(clusters) > 1:
        changed = False
        for i, cl in enumerate(clusters):
            if is_small_cluster(cl):
                neighbors = [j for j in range(len(clusters)) if j != i]
                nearest = min(neighbors, key=lambda j: abs(clusters[j]["coef"] - cl["coef"]))
                total_count = cl["count"] + clusters[nearest]["count"]
                # Зважена апроксимація нової медіани
                merged_coef = (
                    cl["coef"] * cl["count"] +
                    clusters[nearest]["coef"] * clusters[nearest]["count"]
                ) / total_count
                clusters[nearest] = {
                    "rank":   min(cl["rank"], clusters[nearest]["rank"]),
                    "coef":   round(merged_coef, 4),
                    "weight": round(cl["weight"] + clusters[nearest]["weight"], 4),
                    "count":  total_count,
                    "gmm_center": clusters[nearest].get("gmm_center"),
                }
                clusters.pop(i)
                clusters = sorted(clusters, key=lambda x: x["coef"])
                for r, c in enumerate(clusters, 1):
                    c["rank"] = r
                changed = True
                break

    return clusters


def recompute_boundaries(clusters: list) -> list:
    """Перерахувати межі як середину між сусідніми COEF."""
    return [
        round((clusters[i]["coef"] + clusters[i+1]["coef"]) / 2, 4)
        for i in range(len(clusters) - 1)
    ]


# ═══════════════════════════════════════════════════════════════
# ФУНКЦІЇ: BOOTSTRAP
# ═══════════════════════════════════════════════════════════════

def assign_to_clusters(values: np.ndarray, boundaries: list) -> np.ndarray:
    """Призначити значення до кластерів за межами."""
    labels = np.zeros(len(values), dtype=int)
    for i, b in enumerate(boundaries):
        labels[values > b] = i + 1
    return labels


def bootstrap_stability(
    values: np.ndarray,
    boundaries: list,
    k: int,
) -> list[dict]:
    """
    Bootstrap-оцінка стабільності COEF_i.
    Повертає список dict per кластер: {std, p10, p90, n_valid}.
    """
    rng = np.random.default_rng(RANDOM_SEED)
    n = len(values)
    sample_size = max(int(n * BOOTSTRAP_FRAC), 1)

    boot_medians: list[list[float]] = [[] for _ in range(k)]

    for _ in range(BOOTSTRAP_N):
        idx = rng.choice(n, size=sample_size, replace=False)
        sample = values[idx]
        labels = assign_to_clusters(sample, boundaries)
        for i in range(k):
            cluster_vals = sample[labels == i]
            if len(cluster_vals) >= MIN_CLUSTER_MARKETS:
                boot_medians[i].append(float(np.median(cluster_vals)))

    results = []
    for i in range(k):
        boots = np.array(boot_medians[i])
        if len(boots) >= 2:
            results.append({
                "std":     round(float(np.std(boots, ddof=1)), 4),
                "p10":     round(float(np.percentile(boots, 10)), 4),
                "p90":     round(float(np.percentile(boots, 90)), 4),
                "n_valid": len(boots),
            })
        else:
            results.append({"std": None, "p10": None, "p90": None, "n_valid": len(boots)})

    return results


def classify_stability(stds: list) -> str:
    """HIGH / MEDIUM / LOW за max(COEF_i_STD)."""
    valid = [s for s in stds if s is not None]
    if not valid:
        return "UNKNOWN"
    max_std = max(valid)
    if max_std < COEF_STD_HIGH_THRESH:
        return "HIGH"
    elif max_std < COEF_STD_MEDIUM_THRESH:
        return "MEDIUM"
    else:
        return "LOW"


# ═══════════════════════════════════════════════════════════════
# ФУНКЦІЇ: ФОРМУВАННЯ РЯДКА РЕЗУЛЬТАТУ
# ═══════════════════════════════════════════════════════════════

def build_output_row(drug_id, drug_name, inn_name, n_markets,
                     result: dict, boot: list,
                     confidence_level: str, final_iqr: float) -> dict:
    k   = result["k_eff"]
    cls = result["clusters"]
    bnd = result["boundaries"]
    stab = classify_stability([b["std"] for b in boot])

    row = {
        "DRUGS_ID":         drug_id,
        "DRUGS_NAME":       drug_name,
        "INN_NAME":         inn_name,
        "N_MARKETS":        n_markets,
        "METHOD":           result["method"],
        "K":                k,
        "COEF_STABILITY":   stab,
        "FINAL_IQR":        final_iqr,
    }

    for i in range(1, 6):
        if i <= k:
            cl = cls[i - 1]
            bt = boot[i - 1] if i <= len(boot) else {}
            row[f"COEF_{i}"]     = cl["coef"]
            row[f"COEF_{i}_STD"] = bt.get("std")
            row[f"COEF_{i}_P10"] = bt.get("p10")
            row[f"COEF_{i}_P90"] = bt.get("p90")
            row[f"N_{i}"]        = cl["count"]
            row[f"WEIGHT_{i}"]   = round(cl["weight"] * 100, 1)  # у %
        else:
            row[f"COEF_{i}"]     = None
            row[f"COEF_{i}_STD"] = None
            row[f"COEF_{i}_P10"] = None
            row[f"COEF_{i}_P90"] = None
            row[f"N_{i}"]        = None
            row[f"WEIGHT_{i}"]   = None

    for i in range(1, 5):
        row[f"BOUNDARY_{i}"] = bnd[i - 1] if i <= len(bnd) else None

    return row


# ═══════════════════════════════════════════════════════════════
# ВІЗУАЛІЗАЦІЯ
# ═══════════════════════════════════════════════════════════════

def plot_coef_distribution(results_df: pd.DataFrame):
    coef_cols = [c for c in ["COEF_1", "COEF_2", "COEF_3", "COEF_4"]
                 if results_df[c].notna().any()]
    std_cols  = [f"{c}_STD" for c in ["COEF_1", "COEF_2", "COEF_3", "COEF_4"]
                 if f"{c}_STD" in results_df.columns and results_df[f"{c}_STD"].notna().any()]

    n_plots = len(coef_cols) + 1
    fig, axes = plt.subplots(1, n_plots, figsize=(5 * n_plots, 5))
    fig.suptitle(
        f"MULTIMODAL_SPREAD: коефіцієнти субституції (90 SKU)\n"
        f"bootstrap n={BOOTSTRAP_N}, frac={BOOTSTRAP_FRAC}",
        fontsize=12
    )
    colors = ["#1A5276", "#6E2F8A", "#1E8449", "#7D6608"]

    for ax, col, color in zip(axes[:-1], coef_cols, colors):
        vals = results_df[col].dropna()
        std_col = f"{col}_STD"
        stds = results_df[std_col].dropna() if std_col in results_df.columns else pd.Series([])

        ax.hist(vals, bins=20, range=(0, 1), color=color,
                alpha=0.75, edgecolor="white", linewidth=0.5)
        ax.axvline(vals.median(), color="red", linestyle="--",
                   linewidth=2, label=f"median={vals.median():.3f}")
        cluster_num = col.replace("COEF_", "")
        std_info = f"  STD median={stds.median():.4f}" if len(stds) > 0 else ""
        ax.set_title(f"{col}\nn={len(vals)} SKU{std_info}", fontsize=9)
        ax.set_xlabel("Коефіцієнт субституції")
        ax.set_ylabel("Кількість SKU")
        ax.legend(fontsize=8)

    # Pie: COEF_STABILITY
    ax_pie = axes[-1]
    stab_counts = results_df["COEF_STABILITY"].value_counts()
    pie_colors = {"HIGH": "#27AE60", "MEDIUM": "#F4D03F", "LOW": "#E74C3C", "UNKNOWN": "#BDC3C7"}
    labels = stab_counts.index.tolist()
    pie_clrs = [pie_colors.get(l, "#BDC3C7") for l in labels]
    ax_pie.pie(stab_counts.values, labels=[f"{l}\n({v})" for l, v in zip(labels, stab_counts.values)],
               colors=pie_clrs, autopct="%1.0f%%", startangle=90)
    ax_pie.set_title("COEF_STABILITY\n(розподіл 90 SKU)", fontsize=10)

    plt.tight_layout()
    path = CHARTS_DIR / "coef_distribution.png"
    plt.savefig(path, dpi=150, bbox_inches="tight")
    plt.close()
    print(f"  Збережено → results/charts/coef_distribution.png")


# ═══════════════════════════════════════════════════════════════
# XLSX
# ═══════════════════════════════════════════════════════════════

def save_xlsx(results_df: pd.DataFrame):
    wb = Workbook()

    hdr_font   = Font(bold=True, color="FFFFFF")
    gmm_fill   = PatternFill("solid", fgColor="D6EAF8")
    thr_fill   = PatternFill("solid", fgColor="D5F5E3")
    high_fill  = PatternFill("solid", fgColor="D5F5E3")
    med_fill   = PatternFill("solid", fgColor="FEF9E7")
    low_fill   = PatternFill("solid", fgColor="FADBD8")
    unk_fill   = PatternFill("solid", fgColor="F2F3F4")
    stab_fills = {"HIGH": high_fill, "MEDIUM": med_fill, "LOW": low_fill, "UNKNOWN": unk_fill}

    # ── Лист 1: Головна таблиця ───────────────────────────────
    ws = wb.active
    ws.title = "Coefficients"

    # Колонки: ідентифікатори → per кластер (COEF|STD|N|WEIGHT) → BOUNDARY → стабільність
    main_cols = [
        "DRUGS_ID", "DRUGS_NAME", "INN_NAME", "N_MARKETS", "METHOD", "K",
    ]
    for i in range(1, 5):
        coef_c = f"COEF_{i}"
        if results_df[coef_c].notna().any():
            main_cols += [f"COEF_{i}", f"COEF_{i}_STD", f"N_{i}", f"WEIGHT_{i}"]

    for i in range(1, 4):
        b_c = f"BOUNDARY_{i}"
        if b_c in results_df.columns and results_df[b_c].notna().any():
            main_cols.append(b_c)

    main_cols += ["COEF_STABILITY", "FINAL_IQR"]

    # Кольори заголовків per групі колонок
    hdr_colors = {
        "DRUGS_ID": "2C3E50", "DRUGS_NAME": "2C3E50", "INN_NAME": "2C3E50",
        "N_MARKETS": "2C3E50", "METHOD": "2C3E50", "K": "2C3E50",
        "COEF_1": "1A5276", "COEF_1_STD": "1A5276", "N_1": "1A5276", "WEIGHT_1": "1A5276",
        "COEF_2": "6E2F8A", "COEF_2_STD": "6E2F8A", "N_2": "6E2F8A", "WEIGHT_2": "6E2F8A",
        "COEF_3": "1E8449", "COEF_3_STD": "1E8449", "N_3": "1E8449", "WEIGHT_3": "1E8449",
        "COEF_4": "7D6608", "COEF_4_STD": "7D6608", "N_4": "7D6608", "WEIGHT_4": "7D6608",
        "BOUNDARY_1": "784212", "BOUNDARY_2": "784212", "BOUNDARY_3": "784212",
        "COEF_STABILITY": "922B21", "FINAL_IQR": "2C3E50",
    }

    for col_i, col in enumerate(main_cols, 1):
        cell = ws.cell(row=1, column=col_i, value=col)
        cell.font = hdr_font
        cell.fill = PatternFill("solid", fgColor=hdr_colors.get(col, "2C3E50"))
        cell.alignment = Alignment(horizontal="center")

    for row_i, (_, row) in enumerate(results_df[main_cols].iterrows(), 2):
        for col_i, col in enumerate(main_cols, 1):
            val = row[col]
            ws.cell(row=row_i, column=col_i, value=None if pd.isna(val) else val)
        row_fill = gmm_fill if row["METHOD"] == "GMM" else thr_fill
        for col_i in range(1, len(main_cols) + 1):
            ws.cell(row=row_i, column=col_i).fill = row_fill
        # Виділяємо COEF_STABILITY кольором
        stab_col_i = main_cols.index("COEF_STABILITY") + 1
        ws.cell(row=row_i, column=stab_col_i).fill = stab_fills.get(row["COEF_STABILITY"], unk_fill)

    # Ширини колонок
    col_widths = {
        "DRUGS_ID": 10, "DRUGS_NAME": 45, "INN_NAME": 18, "N_MARKETS": 10,
        "METHOD": 11, "K": 4,
        "COEF_1": 8, "COEF_1_STD": 9, "N_1": 6, "WEIGHT_1": 9,
        "COEF_2": 8, "COEF_2_STD": 9, "N_2": 6, "WEIGHT_2": 9,
        "COEF_3": 8, "COEF_3_STD": 9, "N_3": 6, "WEIGHT_3": 9,
        "COEF_4": 8, "COEF_4_STD": 9, "N_4": 6, "WEIGHT_4": 9,
        "BOUNDARY_1": 12, "BOUNDARY_2": 12, "BOUNDARY_3": 12,
        "COEF_STABILITY": 16, "FINAL_IQR": 10,
    }
    for col_i, col in enumerate(main_cols, 1):
        ws.column_dimensions[get_column_letter(col_i)].width = col_widths.get(col, 10)

    # ── Лист 2: Зведена статистика ───────────────────────────
    ws2 = wb.create_sheet("Summary")
    ws2.append(["Показник", "Значення"])
    for cell in ws2[1]:
        cell.font = Font(bold=True)

    n = len(results_df)
    stab_counts = results_df["COEF_STABILITY"].value_counts()

    stats = [
        ("Всього SKU",                        n),
        ("METHOD = GMM",                      f"{(results_df['METHOD']=='GMM').sum()} ({(results_df['METHOD']=='GMM').sum()/n*100:.1f}%)"),
        ("METHOD = THRESHOLD",                f"{(results_df['METHOD']=='THRESHOLD').sum()} ({(results_df['METHOD']=='THRESHOLD').sum()/n*100:.1f}%)"),
        ("", ""),
        ("K=2 (два коефіцієнти)",             f"{(results_df['K']==2).sum()} SKU"),
        ("K=3 (три коефіцієнти)",             f"{(results_df['K']==3).sum()} SKU"),
        ("K=4 (чотири коефіцієнти)",          f"{(results_df['K']==4).sum()} SKU"),
        ("", ""),
        ("COEF_STABILITY = HIGH",             f"{stab_counts.get('HIGH', 0)} ({stab_counts.get('HIGH', 0)/n*100:.1f}%)"),
        ("COEF_STABILITY = MEDIUM",           f"{stab_counts.get('MEDIUM', 0)} ({stab_counts.get('MEDIUM', 0)/n*100:.1f}%)"),
        ("COEF_STABILITY = LOW",              f"{stab_counts.get('LOW', 0)} ({stab_counts.get('LOW', 0)/n*100:.1f}%)"),
        ("", ""),
        ("Bootstrap ітерацій (n_boot)",       BOOTSTRAP_N),
        ("Bootstrap частка вибірки (frac)",   f"{int(BOOTSTRAP_FRAC*100)}%"),
        ("Мін. ринків у кластері",            MIN_CLUSTER_MARKETS),
        ("Мін. частка кластера",              f"{int(MIN_CLUSTER_WEIGHT*100)}%"),
        ("", ""),
        ("COEF_1 median",                     round(results_df["COEF_1"].dropna().median(), 4)),
        ("COEF_1_STD median",                 round(results_df["COEF_1_STD"].dropna().median(), 4) if results_df["COEF_1_STD"].notna().any() else "—"),
        ("COEF_2 median",                     round(results_df["COEF_2"].dropna().median(), 4)),
        ("COEF_2_STD median",                 round(results_df["COEF_2_STD"].dropna().median(), 4) if results_df["COEF_2_STD"].notna().any() else "—"),
        ("COEF_3 median",                     round(results_df["COEF_3"].dropna().median(), 4)),
        ("COEF_3_STD median",                 round(results_df["COEF_3_STD"].dropna().median(), 4) if results_df["COEF_3_STD"].notna().any() else "—"),
    ]
    for stat in stats:
        ws2.append(list(stat))
    ws2.column_dimensions["A"].width = 35
    ws2.column_dimensions["B"].width = 25

    # ── Лист 3: Технічні деталі (P10/P90 + GMM center) ───────
    ws3 = wb.create_sheet("Technical Details")
    tech_cols = ["DRUGS_ID", "INN_NAME", "METHOD", "K"]
    for i in range(1, 5):
        if results_df[f"COEF_{i}"].notna().any():
            tech_cols += [f"COEF_{i}", f"COEF_{i}_STD", f"COEF_{i}_P10", f"COEF_{i}_P90"]
    tech_cols += ["COEF_STABILITY"]

    ws3.append(tech_cols)
    for cell in ws3[1]:
        cell.font = Font(bold=True)
        cell.fill = PatternFill("solid", fgColor="2C3E50")
        cell.font = Font(bold=True, color="FFFFFF")

    for _, row in results_df[tech_cols].iterrows():
        ws3.append([None if pd.isna(v) else v for v in row.values])

    for col_i in range(1, len(tech_cols) + 1):
        ws3.column_dimensions[get_column_letter(col_i)].width = 14

    wb.save(REPORTS_DIR / "spread_coefficients_final.xlsx")
    print(f"  Збережено → results/reports/spread_coefficients_final.xlsx"
          f"  (3 листи: Coefficients, Summary, Technical Details)")


# ═══════════════════════════════════════════════════════════════
# MAIN
# ═══════════════════════════════════════════════════════════════

def main():
    print("Завантаження даних ...")
    ds  = pd.read_csv(INPUT_DS);  ds["DRUGS_ID"]  = ds["DRUGS_ID"].astype(str)
    gmm = pd.read_csv(GMM_FILE);  gmm["DRUGS_ID"] = gmm["DRUGS_ID"].astype(str)
    thr = pd.read_csv(THR_FILE);  thr["DRUGS_ID"] = thr["DRUGS_ID"].astype(str)
    print(f"  SKU: {ds['DRUGS_ID'].nunique()}")

    print(f"\nВитяг коефіцієнтів + bootstrap (n_boot={BOOTSTRAP_N}) ...")
    rows = []
    stats_log = {"GMM": 0, "THRESHOLD": 0}

    for drug_id in sorted(ds["DRUGS_ID"].unique()):
        sub     = ds[ds["DRUGS_ID"] == drug_id]
        values  = sub["SHARE_INTERNAL"].dropna().values
        gmm_row = gmm[gmm["DRUGS_ID"] == drug_id].iloc[0]
        thr_row = thr[thr["DRUGS_ID"] == drug_id].iloc[0]

        use_gmm = (int(gmm_row["OPTIMAL_K"]) > 1 and
                   float(gmm_row["STABILITY"]) >= GMM_STABILITY_THRESHOLD)

        if use_gmm:
            result = extract_gmm_coefficients(values, gmm_row)
            stats_log["GMM"] += 1
        else:
            result = extract_threshold_coefficients(values, thr_row)
            stats_log["THRESHOLD"] += 1

        # Bootstrap зі зафіксованими межами кластерів
        boot = bootstrap_stability(values, result["boundaries"], result["k_eff"])

        row = build_output_row(
            drug_id,
            sub["DRUGS_NAME"].iloc[0],
            sub["INN_NAME"].iloc[0],
            len(values),
            result, boot,
            sub["CONFIDENCE_LEVEL"].iloc[0],
            float(sub["FINAL_IQR"].iloc[0]),
        )
        rows.append(row)

    # Сортування: INN_NAME → N_MARKETS спадно
    results_df = pd.DataFrame(rows).sort_values(
        ["INN_NAME", "N_MARKETS"], ascending=[True, False]
    ).reset_index(drop=True)

    results_df.to_csv(DATA_DIR / "spread_coefficients_final.csv", index=False)
    print(f"  Збережено → data/spread_coefficients_final.csv")

    print("\nПобудова coef_distribution.png ...")
    plot_coef_distribution(results_df)

    print("\nФормування spread_coefficients_final.xlsx ...")
    save_xlsx(results_df)

    # ── SUMMARY ─────────────────────────────────────────────
    n = len(results_df)
    stab_counts = results_df["COEF_STABILITY"].value_counts()
    print()
    print("=" * 60)
    print("ФІНАЛЬНА ТАБЛИЦЯ КОЕФІЦІЄНТІВ — MULTIMODAL_SPREAD")
    print("=" * 60)
    print(f"\n  Метод сегментації:")
    print(f"    GMM:        {stats_log['GMM']} SKU ({stats_log['GMM']/n*100:.1f}%)")
    print(f"    THRESHOLD:  {stats_log['THRESHOLD']} SKU ({stats_log['THRESHOLD']/n*100:.1f}%)")
    print(f"\n  Розподіл K:")
    for k_val in sorted(results_df["K"].unique()):
        cnt = (results_df["K"] == k_val).sum()
        print(f"    K={k_val}: {cnt} SKU")
    print(f"\n  COEF_STABILITY:")
    for label in ["HIGH", "MEDIUM", "LOW", "UNKNOWN"]:
        cnt = stab_counts.get(label, 0)
        print(f"    {label:8s}: {cnt:3d} SKU ({cnt/n*100:.1f}%)")
    print(f"\n  Медіани коефіцієнтів:")
    for i in range(1, 5):
        col = f"COEF_{i}"
        if col in results_df.columns:
            vals = results_df[col].dropna()
            if len(vals) > 0:
                std_col = f"COEF_{i}_STD"
                std_med = results_df[std_col].dropna().median() if std_col in results_df.columns else None
                std_str = f"  STD median={std_med:.4f}" if std_med is not None else ""
                print(f"    COEF_{i}: n={len(vals):3d}  median={vals.median():.4f}{std_str}")
    print("=" * 60)


if __name__ == "__main__":
    main()
