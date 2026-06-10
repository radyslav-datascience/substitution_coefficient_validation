"""
Study 03 | Methods Research: MULTIMODAL_SPREAD
Script 03: Метод GMM (Gaussian Mixture Model)

Мета: для кожного з 90 MULTIMODAL_SPREAD SKU підібрати оптимальну GMM,
      визначити кількість кластерів K та параметри кожного кластера.
      Результат використовується для порівняння методів у Script 06.

Логіка per SKU:
  1. GMM для K=1..GMM_MAX_K (covariance_type='full'), N_INIT повторів
  2. Вибір оптимального K за мінімальним BIC (з урахуванням порогу ΔBIC)
  3. Параметри кластерів: CENTER_k, STD_k, WEIGHT_k
  4. Межі між кластерами: posterior probability = 0.5 (перетин)
  5. Silhouette score (якщо K > 1)
  6. Стабільність: N_STABILITY_RUNS повторів → variance assignments

Вхід:
  - data/ms_spread_dataset.csv
  - data/distribution_stats.csv

Вихід:
  - data/gmm_results.csv               — per SKU: K, BIC, параметри кластерів
  - results/charts/gmm_bic_curves.png  — BIC vs K для 12 прикладових SKU
  - results/charts/gmm_clusters_examples.png — візуалізація кластерів 12 SKU
  - results/reports/gmm_results.xlsx

Запуск:
  /opt/miniconda3/envs/proxima/bin/python \
      .../methods_research/multimodal_spread/scripts/03_method_gmm.py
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
from sklearn.mixture import GaussianMixture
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
STATS_FILE  = BASE_DIR / "data" / "distribution_stats.csv"
DATA_DIR    = BASE_DIR / "data"
CHARTS_DIR  = BASE_DIR / "results" / "charts"
REPORTS_DIR = BASE_DIR / "results" / "reports"

for d in [DATA_DIR, CHARTS_DIR, REPORTS_DIR]:
    d.mkdir(parents=True, exist_ok=True)

from config.parameters import (
    GMM_MAX_K, GMM_N_INIT, GMM_COV_TYPE, RANDOM_SEED,
    GMM_BIC_DELTA_THRESH, MIN_CLUSTER_WEIGHT, N_STABILITY_RUNS,
    KDE_POINTS, N_EXAMPLES, CHART_COLS,
)

# ═══════════════════════════════════════════════════════════════
# ФУНКЦІЇ: GMM per SKU
# ═══════════════════════════════════════════════════════════════

def fit_gmm(values: np.ndarray, k: int, seed: int = RANDOM_SEED) -> GaussianMixture:
    """Підібрати GMM для заданого K."""
    gm = GaussianMixture(
        n_components=k,
        covariance_type=GMM_COV_TYPE,
        n_init=GMM_N_INIT,
        random_state=seed,
        max_iter=200,
    )
    gm.fit(values.reshape(-1, 1))
    return gm


def select_optimal_k(values: np.ndarray) -> tuple[int, dict]:
    """
    Перебрати K=1..GMM_MAX_K, обчислити BIC/AIC.
    Повернути оптимальний K та dict з BIC/AIC per K.
    Правило вибору: починаємо з K=1, переходимо до K+1 тільки якщо
    ΔBIC > GMM_BIC_DELTA_THRESH (суттєве покращення).
    """
    bic_scores = {}
    aic_scores = {}
    models = {}

    for k in range(1, GMM_MAX_K + 1):
        gm = fit_gmm(values, k)
        bic_scores[k] = gm.bic(values.reshape(-1, 1))
        aic_scores[k] = gm.aic(values.reshape(-1, 1))
        models[k] = gm

    # Вибір K: мінімальний BIC з урахуванням DELTA_THRESH
    optimal_k = 1
    for k in range(2, GMM_MAX_K + 1):
        delta = bic_scores[optimal_k] - bic_scores[k]
        if delta > GMM_BIC_DELTA_THRESH:
            optimal_k = k

    return optimal_k, bic_scores, aic_scores, models


def get_cluster_params(gm: GaussianMixture) -> list[dict]:
    """Витягти параметри кластерів, відсортовані за CENTER."""
    params = []
    k = gm.n_components
    for i in range(k):
        params.append({
            "center": float(gm.means_[i][0]),
            "std":    float(np.sqrt(gm.covariances_[i][0][0])),
            "weight": float(gm.weights_[i]),
        })
    # Сортуємо за центром
    params.sort(key=lambda x: x["center"])
    return params


def find_boundaries(gm: GaussianMixture, params: list[dict]) -> list[float]:
    """
    Знайти межі між кластерами: точки де posterior probability = 0.5
    між сусідніми кластерами.
    Для K кластерів → K-1 меж.
    """
    if gm.n_components == 1:
        return []

    boundaries = []
    x_grid = np.linspace(0, 1, KDE_POINTS).reshape(-1, 1)
    posteriors = gm.predict_proba(x_grid)  # shape: (KDE_POINTS, K)

    # Індекси відсортованих кластерів (за center)
    sorted_indices = np.argsort(gm.means_[:, 0])

    for i in range(len(sorted_indices) - 1):
        idx_left  = sorted_indices[i]
        idx_right = sorted_indices[i + 1]

        # Знайти точку де posterior_left ≈ posterior_right
        diff = posteriors[:, idx_left] - posteriors[:, idx_right]
        # Шукаємо перетин (зміна знаку) між центрами двох кластерів
        left_center  = gm.means_[idx_left][0]
        right_center = gm.means_[idx_right][0]
        mask = (x_grid[:, 0] >= left_center) & (x_grid[:, 0] <= right_center)

        if mask.sum() >= 2:
            diff_masked = diff[mask]
            x_masked    = x_grid[mask, 0]
            sign_changes = np.where(np.diff(np.sign(diff_masked)))[0]
            if len(sign_changes) > 0:
                idx_sc = sign_changes[0]
                # Лінійна інтерполяція
                x1, x2 = x_masked[idx_sc], x_masked[idx_sc + 1]
                d1, d2 = diff_masked[idx_sc], diff_masked[idx_sc + 1]
                if d2 != d1:
                    boundary = x1 - d1 * (x2 - x1) / (d2 - d1)
                else:
                    boundary = (x1 + x2) / 2
                boundaries.append(round(float(boundary), 4))
            else:
                # Якщо перетину немає — беремо середину
                boundaries.append(round(float((left_center + right_center) / 2), 4))
        else:
            boundaries.append(round(float((left_center + right_center) / 2), 4))

    return boundaries


def compute_silhouette(values: np.ndarray, gm: GaussianMixture) -> float:
    """Silhouette score для K > 1. Повертає NaN для K=1."""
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
    """
    Оцінити стабільність: N_STABILITY_RUNS запусків з різними seed.
    Повертає середній % збігу призначень між парами запусків.
    """
    if k == 1:
        return 1.0

    all_labels = []
    for seed in range(N_STABILITY_RUNS):
        gm = fit_gmm(values, k, seed=seed)
        labels = gm.predict(values.reshape(-1, 1))
        # Приводимо до сортованого порядку (label 0 = менший центр)
        centers = [gm.means_[i][0] for i in range(k)]
        rank = np.argsort(np.argsort(centers))
        labels_sorted = np.array([rank[l] for l in labels])
        all_labels.append(labels_sorted)

    # Попарний % збігу
    agreements = []
    for i in range(len(all_labels)):
        for j in range(i + 1, len(all_labels)):
            agree = np.mean(all_labels[i] == all_labels[j])
            agreements.append(agree)
    return float(np.mean(agreements)) if agreements else float("nan")


def analyze_sku(drug_id: str, values: np.ndarray,
                drug_name: str, inn_name: str,
                meta: dict) -> dict:
    """Повний GMM аналіз одного SKU."""
    optimal_k, bic_scores, aic_scores, models = select_optimal_k(values)
    gm_opt = models[optimal_k]

    cluster_params = get_cluster_params(gm_opt)
    boundaries     = find_boundaries(gm_opt, cluster_params)
    silhouette     = compute_silhouette(values, gm_opt)
    stability      = compute_stability(values, optimal_k)

    # Перевірка: чи всі кластери мають вагу > MIN_CLUSTER_WEIGHT
    small_clusters = sum(1 for p in cluster_params if p["weight"] < MIN_CLUSTER_WEIGHT)

    row = {
        "DRUGS_ID":         drug_id,
        "DRUGS_NAME":       drug_name,
        "INN_NAME":         inn_name,
        "N_MARKETS":        len(values),
        "OPTIMAL_K":        optimal_k,
        "SMALL_CLUSTERS":   small_clusters,
        "SILHOUETTE":       round(silhouette, 4) if not np.isnan(silhouette) else None,
        "STABILITY":        round(stability, 4),
        "CONFIDENCE_LEVEL": meta.get("CONFIDENCE_LEVEL"),
        "FINAL_IQR":        meta.get("FINAL_IQR"),
        "MIN_N_DECISION":   meta.get("MIN_N_DECISION"),
    }

    # BIC та AIC per K
    for k in range(1, GMM_MAX_K + 1):
        row[f"BIC_K{k}"] = round(bic_scores.get(k, float("nan")), 2)
        row[f"AIC_K{k}"] = round(aic_scores.get(k, float("nan")), 2)

    # Параметри кластерів (до 5)
    for i, cp in enumerate(cluster_params, 1):
        row[f"CENTER_{i}"] = round(cp["center"], 4)
        row[f"STD_{i}"]    = round(cp["std"], 4)
        row[f"WEIGHT_{i}"] = round(cp["weight"], 4)

    # Межі
    for i, b in enumerate(boundaries, 1):
        row[f"BOUNDARY_{i}"] = b

    return row, models, bic_scores


# ═══════════════════════════════════════════════════════════════
# ФУНКЦІЇ: Візуалізація
# ═══════════════════════════════════════════════════════════════

def plot_bic_curves(results_df: pd.DataFrame, dataset: pd.DataFrame):
    """BIC vs K для прикладових SKU (топ за IQR)."""
    examples = results_df.nlargest(N_EXAMPLES, "FINAL_IQR")
    n_ex = min(N_EXAMPLES, len(examples))
    n_rows = math.ceil(n_ex / CHART_COLS)

    fig, axes = plt.subplots(n_rows, CHART_COLS, figsize=(4 * CHART_COLS, 5 * n_rows))
    fig.suptitle(f"GMM: BIC vs K для {n_ex} SKU (топ за IQR)", fontsize=12)
    axes_flat = axes.flatten() if n_rows > 1 else axes.reshape(-1)

    k_vals = list(range(1, GMM_MAX_K + 1))
    colors = plt.cm.tab10.colors

    for ax, (_, row) in zip(axes_flat, examples.iterrows()):
        bic_vals = [row.get(f"BIC_K{k}", np.nan) for k in k_vals]
        ax.plot(k_vals, bic_vals, "o-", color=colors[0], linewidth=2, markersize=6)
        opt_k = int(row["OPTIMAL_K"])
        ax.axvline(opt_k, color="red", linestyle="--", linewidth=1, alpha=0.7,
                   label=f"K={opt_k}")
        ax.set_xticks(k_vals)
        ax.set_title(row["INN_NAME"][:28], fontsize=8)
        ax.set_xlabel("K", fontsize=7)
        ax.set_ylabel("BIC", fontsize=7)
        ax.tick_params(labelsize=7)
        ax.legend(fontsize=7)

    # Приховати зайві панелі
    for j in range(n_ex, n_rows * CHART_COLS):
        axes_flat[j].set_visible(False)

    plt.tight_layout()
    path = CHARTS_DIR / "gmm_bic_curves.png"
    fig.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    print(f"  Збережено → results/charts/gmm_bic_curves.png")


def plot_gmm_clusters(results_df: pd.DataFrame, dataset: pd.DataFrame):
    """Візуалізація GMM кластерів для прикладових SKU."""
    # Вибір: 4 з K=1, 4 з K=2, 4 з K=3+ (або топ за IQR якщо менше)
    examples = []
    for k_target in [1, 2, 3]:
        sub = results_df[results_df["OPTIMAL_K"] == k_target]
        if k_target == 3:
            sub = results_df[results_df["OPTIMAL_K"] >= 3]
        examples.append(sub.nlargest(min(4, len(sub)), "FINAL_IQR"))
    examples_df = pd.concat(examples).drop_duplicates("DRUGS_ID").head(N_EXAMPLES)

    n_ex = min(N_EXAMPLES, len(examples_df))
    n_rows = math.ceil(n_ex / CHART_COLS)
    fig, axes = plt.subplots(n_rows, CHART_COLS, figsize=(4 * CHART_COLS, 5 * n_rows))
    fig.suptitle(f"GMM: кластери SHARE_INTERNAL ({n_ex} SKU)", fontsize=12)
    axes_flat = axes.flatten() if n_rows > 1 else axes.reshape(-1)

    cluster_colors = ["#4C72B0", "#DD8452", "#55A868", "#C44E52", "#9467BD"]
    x_grid = np.linspace(0, 1, KDE_POINTS)

    for ax, (_, row) in zip(axes_flat, examples_df.iterrows()):
        drug_id = str(row["DRUGS_ID"])
        values  = dataset[dataset["DRUGS_ID"] == drug_id]["SHARE_INTERNAL"].dropna().values
        k       = int(row["OPTIMAL_K"])

        ax.hist(values, bins=20, range=(0, 1), density=True,
                color="#AAAAAA", alpha=0.4, edgecolor="white", linewidth=0.4)

        # Перебудовуємо GMM для графіку
        gm = fit_gmm(values, k)
        params = get_cluster_params(gm)

        # Малюємо компоненти GMM
        for i, cp in enumerate(params):
            comp = cp["weight"] * sp_stats.norm.pdf(
                x_grid, cp["center"], cp["std"]
            )
            ax.plot(x_grid, comp, color=cluster_colors[i % len(cluster_colors)],
                    linewidth=2, label=f"K{i+1}: c={cp['center']:.2f} w={cp['weight']:.2f}")

        # Сумарна щільність
        total = np.zeros(KDE_POINTS)
        for cp in params:
            total += cp["weight"] * sp_stats.norm.pdf(x_grid, cp["center"], cp["std"])
        ax.plot(x_grid, total, "k--", linewidth=1.5, alpha=0.7, label="sum")

        # Межі
        boundaries = find_boundaries(gm, params)
        for b in boundaries:
            ax.axvline(b, color="red", linestyle=":", linewidth=1.5, alpha=0.8)

        ax.set_xlim(0, 1)
        title = f"[K={k}] {row['INN_NAME'][:25]}"
        sil = row.get("SILHOUETTE")
        sil_str = f" sil={sil:.2f}" if sil and not np.isnan(float(sil)) else ""
        ax.set_title(title, fontsize=7.5)
        ax.set_xlabel(
            f"n={int(row['N_MARKETS'])}  IQR={row['FINAL_IQR']:.2f}"
            f"  stab={row['STABILITY']:.2f}{sil_str}",
            fontsize=6.5
        )
        ax.tick_params(labelsize=6)
        ax.legend(fontsize=5.5, loc="upper right")
        ax.set_yticks([])

    # Приховати зайві панелі
    for j in range(n_ex, n_rows * CHART_COLS):
        axes_flat[j].set_visible(False)

    plt.tight_layout()
    path = CHARTS_DIR / "gmm_clusters_examples.png"
    fig.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    print(f"  Збережено → results/charts/gmm_clusters_examples.png")


# ═══════════════════════════════════════════════════════════════
# ФУНКЦІЇ: XLSX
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
        "OPTIMAL_K", "SILHOUETTE", "STABILITY", "SMALL_CLUSTERS",
        "CONFIDENCE_LEVEL", "FINAL_IQR",
        "BIC_K1", "BIC_K2", "BIC_K3", "BIC_K4", "BIC_K5",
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
        max_len = max(len(col), results_df[col].astype(str).str.len().max()
                      if col in results_df else 10)
        ws.column_dimensions[get_column_letter(col_i)].width = min(max_len + 2, 35)

    # ── Лист 2: K Distribution ───────────────────────────────
    ws2 = wb.create_sheet("K Distribution")
    ws2.append(["OPTIMAL_K", "Кількість SKU", "% від 90",
                "Середній Silhouette", "Середня Stability"])
    for cell in ws2[1]:
        cell.font = hdr_font
        cell.fill = hdr_fill

    total = len(results_df)
    for k in sorted(results_df["OPTIMAL_K"].unique()):
        sub = results_df[results_df["OPTIMAL_K"] == k]
        sil_mean = sub["SILHOUETTE"].dropna().mean()
        ws2.append([
            k, len(sub), f"{len(sub)/total*100:.1f}%",
            round(sil_mean, 3) if not np.isnan(sil_mean) else "—",
            round(sub["STABILITY"].mean(), 3),
        ])

    for col in ["A", "B", "C", "D", "E"]:
        ws2.column_dimensions[col].width = 22

    # ── Лист 3: Cluster Parameters ───────────────────────────
    ws3 = wb.create_sheet("Cluster Parameters")
    param_cols = (["DRUGS_ID", "INN_NAME", "OPTIMAL_K", "N_MARKETS"] +
                  [f"CENTER_{i}" for i in range(1, 6)] +
                  [f"STD_{i}"    for i in range(1, 6)] +
                  [f"WEIGHT_{i}" for i in range(1, 6)] +
                  [f"BOUNDARY_{i}" for i in range(1, 5)])

    avail_cols = [c for c in param_cols if c in results_df.columns]
    ws3.append(avail_cols)
    for cell in ws3[1]:
        cell.font = hdr_font
        cell.fill = hdr_fill

    for _, row in results_df[avail_cols].iterrows():
        ws3.append([row[c] for c in avail_cols])

    for col_i in range(1, len(avail_cols) + 1):
        ws3.column_dimensions[get_column_letter(col_i)].width = 14

    wb.save(REPORTS_DIR / "gmm_results.xlsx")
    print(f"  Збережено → results/reports/gmm_results.xlsx  "
          f"(3 листи: Summary, K Distribution, Cluster Parameters)")


# ═══════════════════════════════════════════════════════════════
# MAIN
# ═══════════════════════════════════════════════════════════════

def main():
    print("Завантаження даних ...")
    df    = pd.read_csv(INPUT_FILE)
    df["DRUGS_ID"] = df["DRUGS_ID"].astype(str)
    stats = pd.read_csv(STATS_FILE)
    stats["DRUGS_ID"] = stats["DRUGS_ID"].astype(str)

    skus = df["DRUGS_ID"].unique()
    print(f"  SKU: {len(skus)},  рядків: {len(df)}\n")

    # ── GMM per SKU ──────────────────────────────────────────
    print("GMM аналіз per SKU ...")
    results = []
    for i, drug_id in enumerate(skus, 1):
        sub    = df[df["DRUGS_ID"] == drug_id]
        values = sub["SHARE_INTERNAL"].dropna().values
        meta   = sub[["CONFIDENCE_LEVEL", "FINAL_IQR", "MIN_N_DECISION"]].iloc[0].to_dict()

        row, _, _ = analyze_sku(
            drug_id, values,
            sub["DRUGS_NAME"].iloc[0],
            sub["INN_NAME"].iloc[0],
            meta,
        )
        results.append(row)

        if i % 20 == 0 or i == len(skus):
            print(f"  [{i}/{len(skus)}] оброблено ...")

    results_df = pd.DataFrame(results)

    # Зберігаємо CSV
    results_df.to_csv(DATA_DIR / "gmm_results.csv", index=False)
    print(f"\nЗбережено → data/gmm_results.csv")

    # ── Графіки ──────────────────────────────────────────────
    print("\nПобудова графіків ...")
    plot_bic_curves(results_df, df)
    plot_gmm_clusters(results_df, df)

    # ── XLSX ─────────────────────────────────────────────────
    print("\nФормування gmm_results.xlsx ...")
    save_xlsx(results_df)

    # ── Summary ──────────────────────────────────────────────
    print("\n" + "=" * 60)
    print("SUMMARY — GMM результати")
    print("=" * 60)
    k_dist = results_df["OPTIMAL_K"].value_counts().sort_index()
    total = len(results_df)
    print("  Розподіл OPTIMAL_K:")
    for k, cnt in k_dist.items():
        sil = results_df[results_df["OPTIMAL_K"] == k]["SILHOUETTE"].dropna().mean()
        stab = results_df[results_df["OPTIMAL_K"] == k]["STABILITY"].mean()
        sil_str = f"  sil={sil:.3f}" if not np.isnan(sil) else ""
        print(f"    K={k}: {cnt:>3} SKU ({cnt/total*100:.1f}%)"
              f"  stab={stab:.3f}{sil_str}")

    small = (results_df["SMALL_CLUSTERS"] > 0).sum()
    print(f"\n  SKU з малими кластерами (< {MIN_CLUSTER_WEIGHT*100:.0f}% ваги): {small}")

    sil_all = results_df["SILHOUETTE"].dropna()
    if len(sil_all):
        print(f"\n  Silhouette (K>1): "
              f"min={sil_all.min():.3f}  "
              f"median={sil_all.median():.3f}  "
              f"max={sil_all.max():.3f}")

    stab_all = results_df["STABILITY"]
    print(f"  Stability:        "
          f"min={stab_all.min():.3f}  "
          f"median={stab_all.median():.3f}  "
          f"max={stab_all.max():.3f}")
    print("=" * 60)


if __name__ == "__main__":
    main()
