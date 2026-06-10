"""
Study 03 | Methods Research: MULTIMODAL_PEAKS
Script 02: GMM аналіз + витяг коефіцієнтів

Мета:
  Для кожного з 3 MULTIMODAL_PEAKS SKU:
    1. Підібрати оптимальний K за BIC (GMM)
    2. Оцінити стабільність кластеризації (N_STABILITY_RUNS=20)
    3. Призначити ринки до кластерів, злити малі кластери
    4. Обчислити COEF_i = median(кластер_i) — НЕ GMM center
    5. Bootstrap-стабільність COEF_i (n=100, frac=0.80)
    6. Побудувати детальні графіки

  На відміну від SPREAD: тільки GMM (без threshold-fallback),
  оскільки для PEAKS піки підтверджені статистично.
  Ризик перенавчання при малому N (30-31 ринок) — контролюється через
  SILHOUETTE та STABILITY warnings.

Вхід:
  data/peaks_dataset.csv  ← Script 01

Вихід:
  data/gmm_results.csv
  results/charts/02_gmm_overview.png   — гістограми + GMM компоненти (1×3)
  results/charts/02_bic_curves.png     — BIC vs K (1×3)
  results/reports/gmm_results.xlsx

Запуск:
  /opt/miniconda3/envs/proxima/bin/python3 \
      substitution_coefficient_validation/study_03_pharmacy_categorization/ \
      methods_research/multimodal_peaks/scripts/02_gmm_analysis.py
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
from scipy import stats as sp_stats
from sklearn.mixture import GaussianMixture
from sklearn.metrics import silhouette_score
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter

# ═══════════════════════════════════════════════════════════════
# ШЛЯХИ
# ═══════════════════════════════════════════════════════════════

BASE_DIR    = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE_DIR))

INPUT_FILE  = BASE_DIR / "data" / "peaks_dataset.csv"
DATA_DIR    = BASE_DIR / "data"
CHARTS_DIR  = BASE_DIR / "results" / "charts"
REPORTS_DIR = BASE_DIR / "results" / "reports"

for d in [DATA_DIR, CHARTS_DIR, REPORTS_DIR]:
    d.mkdir(parents=True, exist_ok=True)

from config.parameters import (
    RANDOM_SEED,
    GMM_MAX_K, GMM_N_INIT, GMM_COV_TYPE, GMM_BIC_DELTA_THRESH,
    N_STABILITY_RUNS, GMM_STABILITY_WARN_THRESHOLD,
    MIN_CLUSTER_WEIGHT, MIN_CLUSTER_MARKETS, SILHOUETTE_MIN_WARN,
    BOOTSTRAP_N, BOOTSTRAP_FRAC,
    COEF_STD_HIGH_THRESH, COEF_STD_MEDIUM_THRESH,
    KDE_POINTS, HIST_BINS,
)


# ═══════════════════════════════════════════════════════════════
# GMM: підбір моделі
# ═══════════════════════════════════════════════════════════════

def fit_gmm(values: np.ndarray, k: int, seed: int = RANDOM_SEED) -> GaussianMixture:
    gm = GaussianMixture(
        n_components=k,
        covariance_type=GMM_COV_TYPE,
        n_init=GMM_N_INIT,
        random_state=seed,
        max_iter=300,
    )
    gm.fit(values.reshape(-1, 1))
    return gm


def select_optimal_k(values: np.ndarray) -> tuple:
    """
    Перебрати K=1..GMM_MAX_K, вибрати оптимальний K за BIC.
    Правило: переходимо до K+1 тільки якщо ΔBIC > GMM_BIC_DELTA_THRESH.
    """
    bic_scores = {}
    aic_scores = {}
    models = {}

    for k in range(1, GMM_MAX_K + 1):
        gm = fit_gmm(values, k)
        bic_scores[k] = gm.bic(values.reshape(-1, 1))
        aic_scores[k] = gm.aic(values.reshape(-1, 1))
        models[k] = gm

    optimal_k = 1
    for k in range(2, GMM_MAX_K + 1):
        delta = bic_scores[optimal_k] - bic_scores[k]
        if delta > GMM_BIC_DELTA_THRESH:
            optimal_k = k

    return optimal_k, bic_scores, aic_scores, models


def get_cluster_params(gm: GaussianMixture) -> list:
    """Параметри кластерів, відсортовані за center."""
    params = []
    for i in range(gm.n_components):
        params.append({
            "center": float(gm.means_[i][0]),
            "std":    float(np.sqrt(gm.covariances_[i][0][0])),
            "weight": float(gm.weights_[i]),
        })
    params.sort(key=lambda x: x["center"])
    return params


def find_boundaries(gm: GaussianMixture) -> list:
    """Межі між кластерами: точки де posterior probability = 0.5."""
    if gm.n_components == 1:
        return []

    boundaries = []
    x_grid = np.linspace(0, 1, KDE_POINTS).reshape(-1, 1)
    posteriors = gm.predict_proba(x_grid)

    sorted_indices = np.argsort(gm.means_[:, 0])
    for i in range(len(sorted_indices) - 1):
        idx_left  = sorted_indices[i]
        idx_right = sorted_indices[i + 1]

        diff = posteriors[:, idx_left] - posteriors[:, idx_right]
        left_center  = gm.means_[idx_left][0]
        right_center = gm.means_[idx_right][0]
        mask = (x_grid[:, 0] >= left_center) & (x_grid[:, 0] <= right_center)

        if mask.sum() >= 2:
            diff_masked = diff[mask]
            x_masked    = x_grid[mask, 0]
            sign_changes = np.where(np.diff(np.sign(diff_masked)))[0]
            if len(sign_changes) > 0:
                idx_sc = sign_changes[0]
                x1, x2 = x_masked[idx_sc], x_masked[idx_sc + 1]
                d1, d2 = diff_masked[idx_sc], diff_masked[idx_sc + 1]
                if d2 != d1:
                    b = x1 - d1 * (x2 - x1) / (d2 - d1)
                else:
                    b = (x1 + x2) / 2
                boundaries.append(round(float(b), 4))
            else:
                mid = (gm.means_[idx_left][0] + gm.means_[idx_right][0]) / 2
                boundaries.append(round(float(mid), 4))
        else:
            mid = (gm.means_[idx_left][0] + gm.means_[idx_right][0]) / 2
            boundaries.append(round(float(mid), 4))

    return boundaries


def compute_silhouette(values: np.ndarray, gm: GaussianMixture) -> float:
    if gm.n_components == 1:
        return float("nan")
    labels = gm.predict(values.reshape(-1, 1))
    if len(np.unique(labels)) < 2:
        return float("nan")
    try:
        return float(silhouette_score(values.reshape(-1, 1), labels))
    except Exception:
        return float("nan")


def compute_stability(values: np.ndarray, k: int) -> float:
    """N_STABILITY_RUNS запусків → середній % збігу призначень між парами."""
    if k == 1:
        return 1.0

    all_labels = []
    for seed in range(N_STABILITY_RUNS):
        gm = fit_gmm(values, k, seed=seed)
        labels = gm.predict(values.reshape(-1, 1))
        centers = [gm.means_[i][0] for i in range(k)]
        rank = np.argsort(np.argsort(centers))
        all_labels.append(np.array([rank[l] for l in labels]))

    agreements = []
    for i in range(len(all_labels)):
        for j in range(i + 1, len(all_labels)):
            agreements.append(np.mean(all_labels[i] == all_labels[j]))
    return float(np.mean(agreements)) if agreements else float("nan")


# ═══════════════════════════════════════════════════════════════
# КЛАСТЕРИ: злиття малих + коефіцієнти
# ═══════════════════════════════════════════════════════════════

def is_small_cluster(cl: dict) -> bool:
    return cl["weight"] < MIN_CLUSTER_WEIGHT or cl["count"] < MIN_CLUSTER_MARKETS


def merge_small_clusters(clusters: list) -> list:
    """
    Зливає невалідні кластери (weight < 5% АБО count < MIN_CLUSTER_MARKETS)
    з найближчим сусіднім за COEF. Аналогічно SPREAD Script 07.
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
                merged_coef = (
                    cl["coef"] * cl["count"] +
                    clusters[nearest]["coef"] * clusters[nearest]["count"]
                ) / total_count
                clusters[nearest] = {
                    "rank":       min(cl["rank"], clusters[nearest]["rank"]),
                    "coef":       round(merged_coef, 4),
                    "weight":     round(cl["weight"] + clusters[nearest]["weight"], 4),
                    "count":      total_count,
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
    return [
        round((clusters[i]["coef"] + clusters[i+1]["coef"]) / 2, 4)
        for i in range(len(clusters) - 1)
    ]


def extract_coefficients(values: np.ndarray, gm: GaussianMixture,
                         gmm_boundaries: list) -> tuple:
    """
    Призначити ринки до кластерів. COEF_i = median(кластер_i).
    Злити малі кластери. Повернути (clusters, boundaries).
    """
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

    merged = merge_small_clusters(clusters)
    k_eff = len(merged)

    # Межі з posterior=0.5 (з GMM), або середини COEF якщо не збігається K_EFF
    if len(gmm_boundaries) == k_eff - 1:
        boundaries = gmm_boundaries
    else:
        boundaries = recompute_boundaries(merged)

    return merged, boundaries


# ═══════════════════════════════════════════════════════════════
# BOOTSTRAP
# ═══════════════════════════════════════════════════════════════

def assign_to_clusters(values: np.ndarray, boundaries: list) -> np.ndarray:
    labels = np.zeros(len(values), dtype=int)
    for i, b in enumerate(boundaries):
        labels[values > b] = i + 1
    return labels


def bootstrap_stability(values: np.ndarray, boundaries: list, k: int) -> list:
    """Bootstrap-оцінка стабільності COEF_i (n=BOOTSTRAP_N, frac=BOOTSTRAP_FRAC)."""
    rng = np.random.default_rng(RANDOM_SEED)
    n = len(values)
    sample_size = max(int(n * BOOTSTRAP_FRAC), MIN_CLUSTER_MARKETS)

    boot_medians = [[] for _ in range(k)]
    for _ in range(BOOTSTRAP_N):
        idx = rng.choice(n, size=sample_size, replace=False)
        sample = values[idx]
        labs = assign_to_clusters(sample, boundaries)
        for i in range(k):
            grp = sample[labs == i]
            if len(grp) >= MIN_CLUSTER_MARKETS:
                boot_medians[i].append(float(np.median(grp)))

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
# АНАЛІЗ ОДНОГО ПРЕПАРАТУ
# ═══════════════════════════════════════════════════════════════

def analyze_drug(drug_id: str, values: np.ndarray, meta: dict) -> dict:
    """Повний аналіз одного PEAKS препарату."""

    # 1. GMM підбір K
    optimal_k, bic_scores, aic_scores, models = select_optimal_k(values)
    gm_opt = models[optimal_k]

    # 2. Якість кластеризації
    params     = get_cluster_params(gm_opt)
    boundaries = find_boundaries(gm_opt)
    silhouette = compute_silhouette(values, gm_opt)
    stability  = compute_stability(values, optimal_k)

    # 3. Витяг коефіцієнтів (медіани кластерів, злиття малих)
    clusters, eff_boundaries = extract_coefficients(values, gm_opt, boundaries)
    k_eff = len(clusters)

    # 4. Bootstrap стабільність COEF_i
    boot = bootstrap_stability(values, eff_boundaries, k_eff)
    coef_stability = classify_stability([b["std"] for b in boot])

    # 5. Попередження
    warnings_list = []
    if not np.isnan(float(stability if stability == stability else float("nan"))):
        if stability < GMM_STABILITY_WARN_THRESHOLD:
            warnings_list.append(
                f"GMM STABILITY={stability:.3f} < {GMM_STABILITY_WARN_THRESHOLD} "
                f"(нестабільна кластеризація при N={len(values)})"
            )
    if not np.isnan(float(silhouette if silhouette == silhouette else float("nan"))):
        if silhouette < SILHOUETTE_MIN_WARN:
            warnings_list.append(
                f"SILHOUETTE={silhouette:.3f} < {SILHOUETTE_MIN_WARN} "
                f"(кластери перекриваються)"
            )

    # 6. Формування рядка результату
    row = {
        "DRUGS_ID":         drug_id,
        "DRUGS_NAME":       meta.get("DRUGS_NAME", ""),
        "INN_NAME":         meta.get("INN_NAME", ""),
        "N_MARKETS":        len(values),
        "METHOD":           "GMM",
        "OPTIMAL_K":        optimal_k,
        "K_EFF":            k_eff,
        "SILHOUETTE":       round(silhouette, 4) if not np.isnan(silhouette) else None,
        "STABILITY":        round(stability, 4),
        "COEF_STABILITY":   coef_stability,
        "FINAL_IQR":        meta.get("FINAL_IQR"),
        "CONFIDENCE_LEVEL": meta.get("CONFIDENCE_LEVEL"),
        "WARNINGS":         " | ".join(warnings_list) if warnings_list else "",
    }

    # BIC/AIC per K
    for k in range(1, GMM_MAX_K + 1):
        row[f"BIC_K{k}"] = round(bic_scores.get(k, float("nan")), 2)
        row[f"AIC_K{k}"] = round(aic_scores.get(k, float("nan")), 2)

    # COEF_i (медіана), GMM_CENTER_i, WEIGHT_i, N_i per кластер (після злиття)
    max_k = max(optimal_k, k_eff, 4)
    for i in range(1, max_k + 1):
        if i <= k_eff:
            cl = clusters[i - 1]
            bt = boot[i - 1] if i <= len(boot) else {}
            row[f"COEF_{i}"]       = cl["coef"]
            row[f"COEF_{i}_STD"]   = bt.get("std")
            row[f"COEF_{i}_P10"]   = bt.get("p10")
            row[f"COEF_{i}_P90"]   = bt.get("p90")
            row[f"N_{i}"]          = cl["count"]
            row[f"WEIGHT_{i}"]     = round(cl["weight"] * 100, 1)
            row[f"GMM_CENTER_{i}"] = cl.get("gmm_center")
        else:
            for suffix in ["COEF", "COEF_STD", "COEF_P10", "COEF_P90", "N", "WEIGHT", "GMM_CENTER"]:
                col = f"{suffix.split('_')[0]}_{i}" if "_" not in suffix else f"COEF_{i}_{suffix.split('_', 1)[1]}"
                row[f"{suffix.replace('_', '', 1) if suffix.startswith('_') else suffix}_{i}" if "COEF_" not in suffix else f"COEF_{i}{suffix[4:]}"] = None

    # BOUNDARY_i між кластерами
    for i in range(1, k_eff):
        row[f"BOUNDARY_{i}"] = eff_boundaries[i - 1] if i <= len(eff_boundaries) else None

    # Зберігаємо для графіків
    row["_gm"]       = gm_opt
    row["_clusters"] = clusters
    row["_bounds"]   = eff_boundaries
    row["_bic"]      = bic_scores

    return row


# ═══════════════════════════════════════════════════════════════
# ВІЗУАЛІЗАЦІЯ
# ═══════════════════════════════════════════════════════════════

CLUSTER_COLORS = ["#4C72B0", "#DD8452", "#55A868", "#C44E52"]

def plot_gmm_overview(drugs_analysis: list, dataset: pd.DataFrame):
    """
    Головний графік: 1 рядок × 3 стовпці.
    Кожна панель: гістограма (сірі стовпці) + GMM компоненти (кольорові криві)
    + сумарна GMM щільність (чорна пунктирна) + BOUNDARY (червона вертикальна)
    + COEF медіани (вертикальні кольорові лінії).
    """
    n = len(drugs_analysis)
    fig, axes = plt.subplots(1, n, figsize=(5.5 * n, 5.5))
    fig.suptitle(
        "MULTIMODAL_PEAKS: GMM кластеризація SHARE_INTERNAL\n"
        "COEF = медіана кластера (НЕ GMM center). "
        "Червона пунктирна = BOUNDARY (posterior=0.5)",
        fontsize=11, y=1.02
    )

    x_grid = np.linspace(0, 1, KDE_POINTS)

    for ax, result in zip(axes, drugs_analysis):
        drug_id = result["DRUGS_ID"]
        inn     = result["INN_NAME"]
        k_eff   = result["K_EFF"]
        opt_k   = result["OPTIMAL_K"]
        clusters = result["_clusters"]
        bounds   = result["_bounds"]
        gm       = result["_gm"]

        values = dataset[dataset["DRUGS_ID"] == drug_id]["SHARE_INTERNAL"].dropna().values

        # Гістограма
        ax.hist(values, bins=HIST_BINS, range=(0, 1), density=True,
                color="#CCCCCC", alpha=0.55, edgecolor="white", linewidth=0.5,
                label="SHARE_INTERNAL")

        # GMM компоненти
        params = get_cluster_params(gm)
        total_density = np.zeros(KDE_POINTS)
        for i, cp in enumerate(params):
            comp = cp["weight"] * sp_stats.norm.pdf(x_grid, cp["center"], cp["std"])
            total_density += comp
            color = CLUSTER_COLORS[i % len(CLUSTER_COLORS)]
            ax.plot(x_grid, comp, color=color, linewidth=1.8, alpha=0.7,
                    label=f"GMM c{i+1}: μ={cp['center']:.3f} w={cp['weight']:.2f}")

        # Сумарна GMM щільність
        ax.plot(x_grid, total_density, "k--", linewidth=1.5, alpha=0.6, label="GMM total")

        # BOUNDARY — червона вертикальна
        for b in bounds:
            ax.axvline(b, color="#E74C3C", linestyle="--", linewidth=1.8, alpha=0.9)
            ax.text(b + 0.01, ax.get_ylim()[1] * 0.95 if ax.get_ylim()[1] > 0 else 1,
                    f"B={b:.3f}", color="#E74C3C", fontsize=6.5, va="top")

        # COEF медіани кластерів
        for i, cl in enumerate(clusters):
            color = CLUSTER_COLORS[i % len(CLUSTER_COLORS)]
            ax.axvline(cl["coef"], color=color, linestyle="-", linewidth=2.5, alpha=0.95)
            ax.text(cl["coef"] + 0.01, ax.get_ylim()[1] * 0.5 if ax.get_ylim()[1] > 0 else 0.5,
                    f"COEF={cl['coef']:.3f}\n(n={cl['count']})", color=color,
                    fontsize=6, va="center")

        sil_str  = f"  sil={result['SILHOUETTE']:.3f}" if result["SILHOUETTE"] else ""
        warn_str = " ⚠" if result["WARNINGS"] else ""
        ax.set_title(
            f"{inn}\nDRUGS_ID={drug_id}  N={result['N_MARKETS']}\n"
            f"K_opt={opt_k} → K_eff={k_eff}  stab={result['STABILITY']:.3f}{sil_str}{warn_str}",
            fontsize=8.5
        )
        ax.set_xlabel("SHARE_INTERNAL", fontsize=8)
        ax.set_ylabel("Щільність", fontsize=8)
        ax.set_xlim(-0.02, 1.02)
        ax.tick_params(labelsize=7)
        ax.legend(fontsize=5.5, loc="upper center", framealpha=0.6)

    plt.tight_layout()
    path = CHARTS_DIR / "02_gmm_overview.png"
    fig.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    print(f"  Збережено → results/charts/02_gmm_overview.png")


def plot_bic_curves(drugs_analysis: list):
    """BIC vs K для всіх 3 препаратів (1×3 сітка)."""
    n = len(drugs_analysis)
    fig, axes = plt.subplots(1, n, figsize=(4.5 * n, 4.5))
    fig.suptitle("MULTIMODAL_PEAKS: BIC vs K (критерій вибору кількості кластерів)",
                 fontsize=11)

    k_vals = list(range(1, GMM_MAX_K + 1))

    for ax, result in zip(axes, drugs_analysis):
        bic_vals = [result.get(f"BIC_K{k}") for k in k_vals]
        opt_k    = result["OPTIMAL_K"]
        k_eff    = result["K_EFF"]

        ax.plot(k_vals, bic_vals, "o-", color="#2980B9", linewidth=2, markersize=8)

        # Відмітити різниці BIC (ΔBIC)
        for k in range(1, len(k_vals)):
            if bic_vals[k] is not None and bic_vals[k-1] is not None:
                delta = bic_vals[k-1] - bic_vals[k]
                mid_y = (bic_vals[k-1] + bic_vals[k]) / 2
                color = "#27AE60" if delta > 10 else "#E74C3C"
                ax.annotate(f"Δ={delta:.0f}", xy=(k_vals[k], bic_vals[k]),
                            xytext=(k_vals[k] + 0.1, mid_y),
                            fontsize=7, color=color)

        ax.axvline(opt_k, color="#E74C3C", linestyle="--", linewidth=2,
                   label=f"K_opt={opt_k} (BIC)")
        if k_eff != opt_k:
            ax.axvline(k_eff, color="#8E44AD", linestyle=":", linewidth=1.5,
                       label=f"K_eff={k_eff} (після злиття)")

        ax.set_xticks(k_vals)
        ax.set_title(f"{result['INN_NAME']}\n(N={result['N_MARKETS']})", fontsize=9)
        ax.set_xlabel("K (кількість кластерів)", fontsize=8)
        ax.set_ylabel("BIC", fontsize=8)
        ax.tick_params(labelsize=7)
        ax.legend(fontsize=7)
        ax.grid(True, alpha=0.3)

    plt.tight_layout()
    path = CHARTS_DIR / "02_bic_curves.png"
    fig.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    print(f"  Збережено → results/charts/02_bic_curves.png")


# ═══════════════════════════════════════════════════════════════
# XLSX
# ═══════════════════════════════════════════════════════════════

def save_xlsx(results_df: pd.DataFrame):
    wb = Workbook()

    HDR_FONT  = Font(bold=True, color="FFFFFF", size=10)
    HDR_FILL  = PatternFill("solid", fgColor="1A3E6E")
    HIGH_FILL = PatternFill("solid", fgColor="D4EDDA")
    MED_FILL  = PatternFill("solid", fgColor="FFF3CD")
    LOW_FILL  = PatternFill("solid", fgColor="F8D7DA")
    UNK_FILL  = PatternFill("solid", fgColor="F2F3F4")
    WARN_FILL = PatternFill("solid", fgColor="FFF3CD")
    THIN_BRD  = Border(bottom=Side(style="thin", color="CCCCCC"))
    stab_fills = {"HIGH": HIGH_FILL, "MEDIUM": MED_FILL, "LOW": LOW_FILL, "UNKNOWN": UNK_FILL}

    def write_header(ws, cols):
        ws.append(cols)
        for cell in ws[1]:
            cell.font = HDR_FONT
            cell.fill = HDR_FILL
            cell.alignment = Alignment(horizontal="center", wrap_text=True)
        ws.row_dimensions[1].height = 32

    # ── Лист 1: GMM Results ──────────────────────────────────
    ws1 = wb.active
    ws1.title = "GMM Results"

    # Динамічно визначаємо доступні колонки COEF/N/WEIGHT/BOUNDARY
    max_k = max(results_df["K_EFF"].max(), 2)
    coef_cols = []
    for i in range(1, max_k + 1):
        for c in [f"COEF_{i}", f"COEF_{i}_STD", f"N_{i}", f"WEIGHT_{i}", f"GMM_CENTER_{i}"]:
            if c in results_df.columns and results_df[c].notna().any():
                coef_cols.append(c)

    bound_cols = [f"BOUNDARY_{i}" for i in range(1, max_k)
                  if f"BOUNDARY_{i}" in results_df.columns and results_df[f"BOUNDARY_{i}"].notna().any()]

    cols1 = (
        ["DRUGS_ID", "INN_NAME", "N_MARKETS", "OPTIMAL_K", "K_EFF"] +
        coef_cols + bound_cols +
        ["SILHOUETTE", "STABILITY", "COEF_STABILITY", "FINAL_IQR", "CONFIDENCE_LEVEL", "WARNINGS"] +
        [f"BIC_K{k}" for k in range(1, GMM_MAX_K + 1)]
    )
    cols1 = [c for c in cols1 if c in results_df.columns]

    write_header(ws1, cols1)
    for _, row in results_df.iterrows():
        ws1.append([None if pd.isna(row.get(c)) else row.get(c) for c in cols1])
        r = ws1.max_row
        stab = row.get("COEF_STABILITY", "UNKNOWN")
        has_warn = bool(row.get("WARNINGS"))
        for ci, cell in enumerate(ws1[r], 1):
            cell.border = THIN_BRD
            cell.alignment = Alignment(horizontal="center")
            col_name = cols1[ci - 1]
            if col_name == "COEF_STABILITY":
                cell.fill = stab_fills.get(stab, UNK_FILL)
            elif col_name == "WARNINGS" and has_warn:
                cell.fill = WARN_FILL

    widths1 = {"DRUGS_ID": 10, "INN_NAME": 20, "N_MARKETS": 10, "OPTIMAL_K": 10, "K_EFF": 8,
               "SILHOUETTE": 11, "STABILITY": 11, "COEF_STABILITY": 16,
               "FINAL_IQR": 10, "CONFIDENCE_LEVEL": 16, "WARNINGS": 40}
    for ci, c in enumerate(cols1, 1):
        w = widths1.get(c, 12)
        ws1.column_dimensions[get_column_letter(ci)].width = w
    ws1.freeze_panes = "A2"

    # ── Лист 2: Per-Drug Detail ───────────────────────────────
    ws2 = wb.create_sheet("Per-Drug Detail")
    write_header(ws2, ["Параметр", "ДИКЛОФЕНАК (141088)", "ДЕЗЛОРАТАДИН (642476)", "ТРОКСЕРУТИН (891717)"])

    inn_order = ["ДИКЛОФЕНАК", "ДЕЗЛОРАТАДИН", "ТРОКСЕРУТИН"]
    drugs_sorted = []
    for inn in inn_order:
        match = results_df[results_df["INN_NAME"].str.contains(inn, na=False)]
        if len(match):
            drugs_sorted.append(match.iloc[0])
    if len(drugs_sorted) < len(results_df):
        for _, row in results_df.iterrows():
            if not any(row["DRUGS_ID"] == d["DRUGS_ID"] for d in drugs_sorted):
                drugs_sorted.append(row)

    def dval(d, key):
        v = d.get(key)
        return "—" if v is None or (isinstance(v, float) and np.isnan(v)) else v

    params_rows = [
        ("N_MARKETS",      [dval(d, "N_MARKETS")  for d in drugs_sorted]),
        ("OPTIMAL_K",      [dval(d, "OPTIMAL_K")  for d in drugs_sorted]),
        ("K_EFF",          [dval(d, "K_EFF")      for d in drugs_sorted]),
        ("STABILITY",      [dval(d, "STABILITY")  for d in drugs_sorted]),
        ("SILHOUETTE",     [dval(d, "SILHOUETTE") for d in drugs_sorted]),
        ("COEF_STABILITY", [dval(d, "COEF_STABILITY") for d in drugs_sorted]),
        ("", ["", "", ""]),
        ("COEF_1",         [dval(d, "COEF_1")     for d in drugs_sorted]),
        ("COEF_1_STD",     [dval(d, "COEF_1_STD") for d in drugs_sorted]),
        ("GMM_CENTER_1",   [dval(d, "GMM_CENTER_1") for d in drugs_sorted]),
        ("WEIGHT_1 (%)",   [dval(d, "WEIGHT_1")   for d in drugs_sorted]),
        ("N_1",            [dval(d, "N_1")         for d in drugs_sorted]),
        ("COEF_2",         [dval(d, "COEF_2")     for d in drugs_sorted]),
        ("COEF_2_STD",     [dval(d, "COEF_2_STD") for d in drugs_sorted]),
        ("GMM_CENTER_2",   [dval(d, "GMM_CENTER_2") for d in drugs_sorted]),
        ("WEIGHT_2 (%)",   [dval(d, "WEIGHT_2")   for d in drugs_sorted]),
        ("N_2",            [dval(d, "N_2")         for d in drugs_sorted]),
        ("COEF_3",         [dval(d, "COEF_3")     for d in drugs_sorted]),
        ("COEF_3_STD",     [dval(d, "COEF_3_STD") for d in drugs_sorted]),
        ("GMM_CENTER_3",   [dval(d, "GMM_CENTER_3") for d in drugs_sorted]),
        ("WEIGHT_3 (%)",   [dval(d, "WEIGHT_3")   for d in drugs_sorted]),
        ("N_3",            [dval(d, "N_3")         for d in drugs_sorted]),
        ("", ["", "", ""]),
        ("BOUNDARY_1",     [dval(d, "BOUNDARY_1") for d in drugs_sorted]),
        ("BOUNDARY_2",     [dval(d, "BOUNDARY_2") for d in drugs_sorted]),
        ("", ["", "", ""]),
        ("BIC K=1",        [dval(d, "BIC_K1")     for d in drugs_sorted]),
        ("BIC K=2",        [dval(d, "BIC_K2")     for d in drugs_sorted]),
        ("BIC K=3",        [dval(d, "BIC_K3")     for d in drugs_sorted]),
        ("BIC K=4",        [dval(d, "BIC_K4")     for d in drugs_sorted]),
        ("", ["", "", ""]),
        ("WARNINGS",       [dval(d, "WARNINGS")   for d in drugs_sorted]),
    ]

    for param, vals in params_rows:
        ws2.append([param] + vals)
        r = ws2.max_row
        if param.startswith("COEF_") or param.startswith("GMM_CENTER"):
            ws2.cell(r, 1).font = Font(bold=True, size=10)
        ws2[r][0].border = THIN_BRD
        for ci in range(1, 5):
            ws2.cell(r, ci).alignment = Alignment(horizontal="center" if ci > 1 else "left")

    ws2.column_dimensions["A"].width = 16
    for col in ["B", "C", "D"]:
        ws2.column_dimensions[col].width = 24
    ws2.freeze_panes = "B2"

    wb.save(REPORTS_DIR / "gmm_results.xlsx")
    print(f"  Збережено → results/reports/gmm_results.xlsx  (2 листи: GMM Results | Per-Drug Detail)")


# ═══════════════════════════════════════════════════════════════
# MAIN
# ═══════════════════════════════════════════════════════════════

def main() -> None:
    print("Script 02: GMM аналіз MULTIMODAL_PEAKS")
    print("─" * 55)

    df = pd.read_csv(INPUT_FILE)
    df["DRUGS_ID"] = df["DRUGS_ID"].astype(str)
    skus = sorted(df["DRUGS_ID"].unique())
    print(f"\nЗавантажено: {len(df)} рядків, {len(skus)} SKU\n")

    # ── GMM аналіз per SKU ───────────────────────────────────
    drugs_analysis = []
    for drug_id in skus:
        sub    = df[df["DRUGS_ID"] == drug_id]
        values = sub["SHARE_INTERNAL"].dropna().values
        meta   = sub.iloc[0].to_dict()

        inn = meta.get("INN_NAME", drug_id)
        print(f"  Аналіз: {inn} (N={len(values)}) ...", end="  ", flush=True)

        result = analyze_drug(drug_id, values, meta)
        drugs_analysis.append(result)

        k_str = f"K_opt={result['OPTIMAL_K']} → K_eff={result['K_EFF']}"
        stab  = f"stab={result['STABILITY']:.3f}"
        sil   = f"sil={result['SILHOUETTE']:.3f}" if result["SILHOUETTE"] else "sil=—"
        coef_stab = result["COEF_STABILITY"]
        print(f"{k_str}  {stab}  {sil}  [{coef_stab}]")

        if result["WARNINGS"]:
            print(f"     ⚠ {result['WARNINGS']}")

    # ── Збереження CSV ───────────────────────────────────────
    # Прибираємо службові ключі перед збереженням
    csv_rows = []
    for r in drugs_analysis:
        row = {k: v for k, v in r.items() if not k.startswith("_")}
        csv_rows.append(row)

    results_df = pd.DataFrame(csv_rows)
    results_df.to_csv(DATA_DIR / "gmm_results.csv", index=False)
    print(f"\nЗбережено → data/gmm_results.csv")

    # ── Графіки ──────────────────────────────────────────────
    print("\nПобудова графіків ...")
    plot_gmm_overview(drugs_analysis, df)
    plot_bic_curves(drugs_analysis)

    # ── XLSX ─────────────────────────────────────────────────
    print("\nФормування gmm_results.xlsx ...")
    save_xlsx(results_df)

    # ── Детальний консольний звіт ─────────────────────────────
    print("\n" + "═" * 65)
    print("ПІДСУМКОВИЙ ЗВІТ — GMM MULTIMODAL_PEAKS")
    print("═" * 65)

    for result in drugs_analysis:
        inn    = result["INN_NAME"]
        k_eff  = result["K_EFF"]
        k_opt  = result["OPTIMAL_K"]
        clusters = result["_clusters"]
        bounds   = result["_bounds"]

        print(f"\n  ── {inn} (ID={result['DRUGS_ID']}, N={result['N_MARKETS']}) ──")
        print(f"  OPTIMAL_K={k_opt} → K_EFF={k_eff}  |  "
              f"STABILITY={result['STABILITY']:.3f}  |  "
              f"SILHOUETTE={result['SILHOUETTE'] if result['SILHOUETTE'] else '—'}  |  "
              f"COEF_STABILITY={result['COEF_STABILITY']}")

        print(f"\n  Кластери (K_EFF={k_eff}):")
        for i, cl in enumerate(clusters):
            bt = result.get(f"COEF_{i+1}_STD")
            std_str = f"  STD={bt:.4f}" if bt is not None else ""
            diff = abs(cl["coef"] - (cl.get("gmm_center") or 0))
            diff_str = f"  |COEF−GMM_center|={diff:.4f}" if cl.get("gmm_center") else ""
            print(f"    Cluster {i+1}: COEF={cl['coef']:.4f}{std_str}  "
                  f"GMM_center={cl.get('gmm_center', '—')}{diff_str}  "
                  f"n={cl['count']}  weight={cl['weight']*100:.1f}%")

        if bounds:
            print(f"\n  Межі: {[f'{b:.4f}' for b in bounds]}")

        bic_vals = [f"K={k}: {result.get(f'BIC_K{k}', '—'):.1f}" for k in range(1, GMM_MAX_K + 1)]
        print(f"  BIC: {' | '.join(bic_vals)}")

        if result["WARNINGS"]:
            print(f"\n  ⚠ WARNINGS: {result['WARNINGS']}")

    print("\n" + "═" * 65)
    print("Готово. Наступний крок: Script 03 — фінальна таблиця + PEAKS_METHOD.md")


if __name__ == "__main__":
    main()
