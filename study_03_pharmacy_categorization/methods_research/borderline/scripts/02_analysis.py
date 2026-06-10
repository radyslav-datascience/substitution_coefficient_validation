"""
Study 03 | Methods Research: BORDERLINE
Script 02: Аналіз — GMM / THRESHOLD / MEDIAN per sub-class

Мета:
  Для кожного з 17 BORDERLINE SKU застосувати відповідний метод
  на основі SUB_CLASS із Script 01:
    PEAKS_LIKE    → GMM (як у Фазі 1C)
    SPREAD_LIKE   → GMM; якщо GMM_STABILITY < 0.80 → THRESHOLD fallback (як у Фазі 1A)
    UNIMODAL_LIKE → медіана (як у Фазі 1B)

  Для всіх методів: bootstrap-оцінка стабільності COEF_i.

Вхід:
  data/borderline_dataset.csv

Вихід:
  data/analysis_results.csv   — per-drug результати (COEF_i, BOUNDARY_i, ...)
  results/charts/02_distributions.png   — розподіли всіх 17 SKU
  results/charts/02_gmm_details.png     — GMM деталі (тільки GMM-препарати)

Запуск:
  /opt/miniconda3/envs/proxima/bin/python3 \
      substitution_coefficient_validation/study_03_pharmacy_categorization/ \
      methods_research/borderline/scripts/02_analysis.py
"""

import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from scipy.stats import gaussian_kde
from sklearn.mixture import GaussianMixture
from sklearn.metrics import silhouette_score

warnings.filterwarnings("ignore")

# ═══════════════════════════════════════════════════════════════
# ШЛЯХИ
# ═══════════════════════════════════════════════════════════════

SCRIPT_DIR      = Path(__file__).resolve().parent
BORDERLINE_DIR  = SCRIPT_DIR.parent
STUDY_03_DIR    = BORDERLINE_DIR.parents[1]
VALIDATION_ROOT = STUDY_03_DIR.parent

sys.path.insert(0, str(VALIDATION_ROOT))

# Параметри зчитуємо через importlib (уникаємо конфлікту пакету config)
import importlib.util as _ilu
_spec = _ilu.spec_from_file_location("bl_params", BORDERLINE_DIR / "config" / "parameters.py")
_mod  = _ilu.module_from_spec(_spec); _spec.loader.exec_module(_mod)

RANDOM_SEED             = _mod.RANDOM_SEED
IQR_SPREAD_THRESHOLD    = _mod.IQR_SPREAD_THRESHOLD
GMM_MAX_K               = _mod.GMM_MAX_K
GMM_N_INIT              = _mod.GMM_N_INIT
GMM_COV_TYPE            = _mod.GMM_COV_TYPE
GMM_BIC_DELTA_THRESH    = _mod.GMM_BIC_DELTA_THRESH
GMM_STABILITY_THRESHOLD = _mod.GMM_STABILITY_THRESHOLD
N_STABILITY_RUNS        = _mod.N_STABILITY_RUNS
GMM_STABILITY_WARN_THRESHOLD = _mod.GMM_STABILITY_WARN_THRESHOLD
MIN_CLUSTER_WEIGHT      = _mod.MIN_CLUSTER_WEIGHT
MIN_CLUSTER_MARKETS     = _mod.MIN_CLUSTER_MARKETS
SILHOUETTE_MIN_WARN     = _mod.SILHOUETTE_MIN_WARN
BOOTSTRAP_N             = _mod.BOOTSTRAP_N
BOOTSTRAP_FRAC          = _mod.BOOTSTRAP_FRAC
COEF_STD_HIGH_THRESH    = _mod.COEF_STD_HIGH_THRESH
COEF_STD_MEDIUM_THRESH  = _mod.COEF_STD_MEDIUM_THRESH
THRESHOLD_QUANTILES     = _mod.THRESHOLD_QUANTILES
HIST_BINS               = _mod.HIST_BINS
KDE_POINTS              = _mod.KDE_POINTS
CHART_COLS              = _mod.CHART_COLS

DATA_DIR    = BORDERLINE_DIR / "data"
CHARTS_DIR  = BORDERLINE_DIR / "results" / "charts"
INPUT_CSV   = DATA_DIR / "borderline_dataset.csv"
OUTPUT_CSV  = DATA_DIR / "analysis_results.csv"

np.random.seed(RANDOM_SEED)


# ═══════════════════════════════════════════════════════════════
# GMM УТИЛІТИ
# ═══════════════════════════════════════════════════════════════

def fit_gmm(x: np.ndarray, k: int, seed: int) -> GaussianMixture:
    gm = GaussianMixture(
        n_components=k,
        covariance_type=GMM_COV_TYPE,
        n_init=GMM_N_INIT,
        random_state=seed,
        max_iter=300,
    )
    gm.fit(x.reshape(-1, 1))
    return gm


def select_optimal_k(x: np.ndarray) -> tuple[int, list[float]]:
    """Вибрати K за BIC з порогом ΔBIC > GMM_BIC_DELTA_THRESH."""
    bics = []
    for k in range(1, GMM_MAX_K + 1):
        gm = fit_gmm(x, k, RANDOM_SEED)
        bics.append(gm.bic(x.reshape(-1, 1)))
    k_opt = 1
    for k in range(1, GMM_MAX_K):
        if bics[k - 1] - bics[k] > GMM_BIC_DELTA_THRESH:
            k_opt = k + 1
    return k_opt, bics


def get_sorted_components(gm: GaussianMixture) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Повертає (means, stds, weights) відсортовані по means."""
    idx     = np.argsort(gm.means_.flatten())
    means   = gm.means_.flatten()[idx]
    stds    = np.sqrt(gm.covariances_.flatten())[idx]
    weights = gm.weights_[idx]
    return means, stds, weights


def find_boundaries(gm: GaussianMixture, k: int, x_grid: np.ndarray) -> list[float]:
    """Межі між кластерами: точки де posterior probability сусідніх = 0.5."""
    if k == 1:
        return []
    means, _, _ = get_sorted_components(gm)
    boundaries = []
    for i in range(k - 1):
        lo, hi = means[i], means[i + 1]
        candidates = x_grid[(x_grid >= lo) & (x_grid <= hi)]
        if len(candidates) == 0:
            boundaries.append((lo + hi) / 2)
            continue
        probs = gm.predict_proba(candidates.reshape(-1, 1))
        diffs = np.abs(probs[:, i] - probs[:, i + 1])
        boundaries.append(float(candidates[np.argmin(diffs)]))
    return boundaries


def compute_gmm_stability(x: np.ndarray, k: int) -> float:
    """Середня попарна узгодженість міток (20 runs)."""
    labels_list = []
    for seed in range(N_STABILITY_RUNS):
        gm = fit_gmm(x, k, seed)
        raw_labels = gm.predict(x.reshape(-1, 1))
        means = gm.means_.flatten()
        order = np.argsort(means)
        remap  = {old: new for new, old in enumerate(order)}
        labels_list.append(np.array([remap[l] for l in raw_labels]))
    agreements = []
    for i in range(len(labels_list)):
        for j in range(i + 1, len(labels_list)):
            agreements.append(np.mean(labels_list[i] == labels_list[j]))
    return float(np.mean(agreements)) if agreements else 1.0


def merge_small_clusters(
    x: np.ndarray, labels: np.ndarray, means: np.ndarray
) -> np.ndarray:
    """Злити малі кластери (weight<5% АБО N<3) з найближчим сусідом."""
    changed = True
    while changed:
        changed = False
        unique, counts = np.unique(labels, return_counts=True)
        n_total = len(x)
        for u, cnt in zip(unique, counts):
            weight = cnt / n_total
            if weight < MIN_CLUSTER_WEIGHT or cnt < MIN_CLUSTER_MARKETS:
                # Найближчий сусід за means
                other = [v for v in unique if v != u]
                if not other:
                    break
                nearest = min(other, key=lambda v: abs(means[u] - means[v]))
                labels[labels == u] = nearest
                changed = True
                break
    # Перенумерація
    unique_sorted = sorted(np.unique(labels))
    remap = {old: new for new, old in enumerate(unique_sorted)}
    return np.array([remap[l] for l in labels])


# ═══════════════════════════════════════════════════════════════
# МЕТОД: GMM
# ═══════════════════════════════════════════════════════════════

def analyze_gmm(x: np.ndarray, drug_id: str) -> dict:
    """Повний GMM pipeline (PEAKS_LIKE і перша спроба для SPREAD_LIKE)."""
    k_opt, bics = select_optimal_k(x)
    gm = fit_gmm(x, k_opt, RANDOM_SEED)

    means, stds, weights = get_sorted_components(gm)
    raw_labels = gm.predict(x.reshape(-1, 1))

    # Сортовані мітки
    order = np.argsort(gm.means_.flatten())
    remap_lbl = {old: new for new, old in enumerate(order)}
    labels = np.array([remap_lbl[l] for l in raw_labels])

    # GMM stability (перед merge — на оригінальному k_opt)
    stability = compute_gmm_stability(x, k_opt)

    # Silhouette на оригінальних мітках
    sil_raw = float(silhouette_score(x.reshape(-1, 1), raw_labels)) if k_opt > 1 else None

    # Merge small clusters
    labels = merge_small_clusters(x, labels, means)
    k_eff  = int(np.max(labels) + 1)
    medians = np.array([float(np.median(x[labels == i])) for i in range(k_eff)])
    stds    = np.array([np.std(x[labels == i]) for i in range(k_eff)])
    weights = np.array([np.mean(labels == i) for i in range(k_eff)])

    # Silhouette після merge
    sil = float(silhouette_score(x.reshape(-1, 1), labels)) if k_eff > 1 else sil_raw

    # Boundaries:
    # Якщо k_eff == k_opt → posterior probability через оригінальний GMM
    # Якщо k_eff != k_opt (merge відбувся) → midpoint між медіанами кластерів
    # (перебудова GMM з іншим K дає ненадійні posterior при BORDERLINE даних)
    if k_eff > 1:
        if k_eff == k_opt:
            x_grid = np.linspace(x.min(), x.max(), 2000)
            boundaries = find_boundaries(gm, k_eff, x_grid)
        else:
            boundaries = [float((medians[i] + medians[i + 1]) / 2) for i in range(k_eff - 1)]
    else:
        boundaries = []

    means = medians  # для сумісності зі структурою результату

    return {
        "method_used": "GMM",
        "k_opt": k_opt,
        "k_eff": k_eff,
        "gmm_stability": stability,
        "silhouette": sil,
        "labels": labels,
        "means": means,
        "stds": stds,
        "weights": weights,
        "boundaries": boundaries,
        "bics": bics,
    }


# ═══════════════════════════════════════════════════════════════
# МЕТОД: THRESHOLD FALLBACK
# ═══════════════════════════════════════════════════════════════

def analyze_threshold(x: np.ndarray) -> dict:
    """Порогова сегментація за квантилями THRESHOLD_QUANTILES."""
    thresholds = [float(np.quantile(x, q)) for q in THRESHOLD_QUANTILES]
    labels = np.zeros(len(x), dtype=int)
    for i, thr in enumerate(thresholds):
        labels[x > thr] = i + 1

    k_eff = int(np.max(labels) + 1)
    # Видалити порожні сегменти
    unique = np.unique(labels)
    remap  = {old: new for new, old in enumerate(unique)}
    labels = np.array([remap[l] for l in labels])
    k_eff  = int(np.max(labels) + 1)

    means   = np.array([np.mean(x[labels == i]) for i in range(k_eff)])
    stds    = np.array([np.std(x[labels == i]) for i in range(k_eff)])
    weights = np.array([np.mean(labels == i) for i in range(k_eff)])
    sil = float(silhouette_score(x.reshape(-1, 1), labels)) if k_eff > 1 else None

    return {
        "method_used": "THRESHOLD",
        "k_opt": None,
        "k_eff": k_eff,
        "gmm_stability": None,
        "silhouette": sil,
        "labels": labels,
        "means": means,
        "stds": stds,
        "weights": weights,
        "boundaries": thresholds[:k_eff - 1],
        "bics": None,
    }


# ═══════════════════════════════════════════════════════════════
# МЕТОД: MEDIAN (UNIMODAL_LIKE)
# ═══════════════════════════════════════════════════════════════

def analyze_median(x: np.ndarray) -> dict:
    """Один коефіцієнт = медіана. Без кластеризації."""
    labels = np.zeros(len(x), dtype=int)
    return {
        "method_used": "MEDIAN",
        "k_opt": 1,
        "k_eff": 1,
        "gmm_stability": None,
        "silhouette": None,
        "labels": labels,
        "means": np.array([np.mean(x)]),
        "stds": np.array([np.std(x)]),
        "weights": np.array([1.0]),
        "boundaries": [],
        "bics": None,
    }


# ═══════════════════════════════════════════════════════════════
# BOOTSTRAP
# ═══════════════════════════════════════════════════════════════

def bootstrap_coefs(x: np.ndarray, labels: np.ndarray, k_eff: int, method: str) -> dict:
    """Bootstrap-оцінка стабільності COEF_i = median(cluster_i)."""
    rng = np.random.default_rng(RANDOM_SEED)
    n   = len(x)
    n_sample = max(3, int(n * BOOTSTRAP_FRAC))

    coef_samples: dict[int, list[float]] = {i: [] for i in range(k_eff)}

    for _ in range(BOOTSTRAP_N):
        idx   = rng.choice(n, size=n_sample, replace=False)
        x_b   = x[idx]
        lbl_b = labels[idx]

        for i in range(k_eff):
            cluster = x_b[lbl_b == i]
            if len(cluster) >= 1:
                coef_samples[i].append(float(np.median(cluster)))

    coefs = {}
    stds  = {}
    for i in range(k_eff):
        vals = coef_samples[i]
        coefs[i] = float(np.median(x[labels == i])) if len(x[labels == i]) > 0 else float("nan")
        stds[i]  = float(np.std(vals)) if len(vals) > 1 else 0.0

    max_std = max(stds.values()) if stds else 0.0
    if max_std < COEF_STD_HIGH_THRESH:
        stability = "HIGH"
    elif max_std < COEF_STD_MEDIUM_THRESH:
        stability = "MEDIUM"
    else:
        stability = "LOW"

    return {"coefs": coefs, "stds": stds, "max_std": max_std, "coef_stability": stability}


def classify_stability(max_std: float) -> str:
    if max_std < COEF_STD_HIGH_THRESH:
        return "HIGH"
    if max_std < COEF_STD_MEDIUM_THRESH:
        return "MEDIUM"
    return "LOW"


# ═══════════════════════════════════════════════════════════════
# ВІЗУАЛІЗАЦІЯ
# ═══════════════════════════════════════════════════════════════

CLUSTER_COLORS = ["#4C72B0", "#DD8452", "#55A868", "#C44E52"]

def plot_distributions(df: pd.DataFrame, results: dict) -> None:
    """Сітка гістограм + KDE для всіх 17 SKU."""
    CHARTS_DIR.mkdir(parents=True, exist_ok=True)
    drugs = sorted(df["DRUGS_ID"].unique())
    n     = len(drugs)
    ncols = CHART_COLS
    nrows = (n + ncols - 1) // ncols

    fig, axes = plt.subplots(nrows, ncols, figsize=(ncols * 4, nrows * 3))
    axes_flat = axes.flatten()

    for idx, did in enumerate(drugs):
        ax   = axes_flat[idx]
        sub  = df[df["DRUGS_ID"] == did]
        x    = sub["SHARE_INTERNAL"].values
        res  = results[did]

        name = str(sub["DRUGS_NAME"].iloc[0])[:35] + "…" if len(str(sub["DRUGS_NAME"].iloc[0])) > 35 else str(sub["DRUGS_NAME"].iloc[0])
        inn  = str(sub["INN_NAME"].iloc[0])[:15]
        sub_cls = str(sub["SUB_CLASS"].iloc[0])
        method  = res["method_used"]
        labels  = res["labels"]
        k_eff   = res["k_eff"]

        # Кластерні гістограми
        for i in range(k_eff):
            cluster = x[labels == i]
            coef_i  = res["bt"]["coefs"].get(i, float("nan"))
            ax.hist(cluster, bins=HIST_BINS, alpha=0.55, color=CLUSTER_COLORS[i % len(CLUSTER_COLORS)],
                    label=f"C{i+1}: {coef_i:.3f}")

        # KDE повна
        if len(x) >= 3:
            try:
                kde = gaussian_kde(x, bw_method="silverman")
                xg  = np.linspace(0, 1, KDE_POINTS)
                ax.plot(xg, kde(xg) * len(x) * (x.max() - x.min()) / HIST_BINS,
                        "k-", lw=1.4, alpha=0.8)
            except Exception:
                pass

        # Межі
        for b in res.get("boundaries", []):
            ax.axvline(b, color="red", lw=1.2, ls="--", alpha=0.8)

        ax.set_title(f"{inn}\n[{sub_cls[:7]}] {method} K={k_eff}\nN={len(x)}", fontsize=7.5)
        ax.legend(fontsize=6, loc="upper right")
        ax.set_xlim(0, 1)
        ax.tick_params(labelsize=6)

    for idx in range(len(drugs), len(axes_flat)):
        axes_flat[idx].set_visible(False)

    fig.suptitle("BORDERLINE — розподіли SHARE_INTERNAL (SP4)", fontsize=12, y=1.01)
    plt.tight_layout()
    out = CHARTS_DIR / "02_distributions.png"
    plt.savefig(out, dpi=130, bbox_inches="tight")
    plt.close()
    print(f"   Збережено: {out.name}")


def plot_gmm_details(df: pd.DataFrame, results: dict) -> None:
    """BIC криві та GMM компоненти для GMM-препаратів."""
    gmm_drugs = [did for did, res in results.items() if res["method_used"] == "GMM"]
    if not gmm_drugs:
        return

    n     = len(gmm_drugs)
    ncols = min(CHART_COLS, n)
    nrows = (n + ncols - 1) // ncols

    fig, axes = plt.subplots(nrows, ncols, figsize=(ncols * 4, nrows * 3))
    if nrows * ncols == 1:
        axes = np.array([[axes]])
    elif nrows == 1:
        axes = axes.reshape(1, -1)
    axes_flat = axes.flatten()

    for idx, did in enumerate(sorted(gmm_drugs)):
        ax  = axes_flat[idx]
        sub = df[df["DRUGS_ID"] == did]
        x   = sub["SHARE_INTERNAL"].values
        res = results[did]

        bics = res.get("bics")
        if bics:
            ks = range(1, len(bics) + 1)
            ax.bar(ks, bics, color="#4C72B0", alpha=0.75)
            ax.axvline(res["k_opt"], color="red", lw=1.5, ls="--", label=f"K_opt={res['k_opt']}")
            ax.set_xlabel("K", fontsize=7)
            ax.set_ylabel("BIC", fontsize=7)
        else:
            ax.text(0.5, 0.5, "No BIC\n(THRESHOLD)", ha="center", va="center",
                    transform=ax.transAxes, fontsize=8)

        inn = str(sub["INN_NAME"].iloc[0])[:15]
        stab_str = f"{res['gmm_stability']:.3f}" if res["gmm_stability"] is not None else "—"
        ax.set_title(f"{inn}\nGMM_STAB={stab_str}  K_eff={res['k_eff']}", fontsize=8)
        ax.legend(fontsize=7)
        ax.tick_params(labelsize=6)

    for idx in range(len(gmm_drugs), len(axes_flat)):
        axes_flat[idx].set_visible(False)

    fig.suptitle("BORDERLINE GMM — BIC криві", fontsize=11)
    plt.tight_layout()
    out = CHARTS_DIR / "02_gmm_details.png"
    plt.savefig(out, dpi=130, bbox_inches="tight")
    plt.close()
    print(f"   Збережено: {out.name}")


# ═══════════════════════════════════════════════════════════════
# MAIN
# ═══════════════════════════════════════════════════════════════

def main() -> None:
    print("Script 02: Аналіз BORDERLINE (GMM / THRESHOLD / MEDIAN)")
    print("─" * 60)

    df = pd.read_csv(INPUT_CSV)
    df["DRUGS_ID"] = df["DRUGS_ID"].astype(str)
    print(f"Завантажено: {len(df):,} рядків  |  {df['DRUGS_ID'].nunique()} SKU")

    results: dict[str, dict] = {}
    rows: list[dict] = []

    for drugs_id in sorted(df["DRUGS_ID"].unique()):
        sub     = df[df["DRUGS_ID"] == drugs_id]
        x       = sub["SHARE_INTERNAL"].values.astype(float)
        meta    = sub.iloc[0]
        sub_cls = str(meta.get("SUB_CLASS", "SPREAD_LIKE"))
        inn     = str(meta.get("INN_NAME", "—"))[:20]

        print(f"\n{'─'*55}")
        print(f"DRUGS_ID={drugs_id}  INN={inn}  N={len(x)}  SUB_CLASS={sub_cls}")

        # ── Аналіз ────────────────────────────────────────────
        if sub_cls == "UNIMODAL_LIKE":
            res = analyze_median(x)

        elif sub_cls == "PEAKS_LIKE":
            res = analyze_gmm(x, drugs_id)

        else:  # SPREAD_LIKE
            res = analyze_gmm(x, drugs_id)
            stab = res["gmm_stability"] if res["gmm_stability"] is not None else 1.0
            if stab < GMM_STABILITY_THRESHOLD:
                print(f"   GMM_STABILITY={stab:.3f} < {GMM_STABILITY_THRESHOLD} → THRESHOLD fallback")
                res = analyze_threshold(x)
            else:
                print(f"   GMM_STABILITY={stab:.3f} ≥ {GMM_STABILITY_THRESHOLD} → GMM застосовано")

        # ── Bootstrap ─────────────────────────────────────────
        bt = bootstrap_coefs(x, res["labels"], res["k_eff"], res["method_used"])
        res["bt"] = bt

        # ── Вивід ─────────────────────────────────────────────
        k_eff = res["k_eff"]
        print(f"   Метод: {res['method_used']}  K_eff={k_eff}  COEF_STABILITY={bt['coef_stability']}")
        for i in range(k_eff):
            coef_val = bt["coefs"].get(i, float("nan"))
            std_val  = bt["stds"].get(i, float("nan"))
            n_clust  = int(np.sum(res["labels"] == i))
            print(f"   COEF_{i+1} = {coef_val:.4f}  STD={std_val:.4f}  N_markets={n_clust}")
        if res["boundaries"]:
            for bi, bv in enumerate(res["boundaries"]):
                print(f"   BOUNDARY_{bi+1} = {bv:.4f}")
        if res["gmm_stability"] is not None and res["gmm_stability"] < GMM_STABILITY_WARN_THRESHOLD:
            print(f"   [WARN] GMM_STABILITY={res['gmm_stability']:.3f} нижче порогу попередження")
        if res["silhouette"] is not None and res["silhouette"] < SILHOUETTE_MIN_WARN:
            print(f"   [WARN] SILHOUETTE={res['silhouette']:.3f} < {SILHOUETTE_MIN_WARN}")

        results[drugs_id] = res

        # ── Рядок для CSV ─────────────────────────────────────
        row: dict = {
            "DRUGS_ID":        drugs_id,
            "DRUGS_NAME":      meta.get("DRUGS_NAME", ""),
            "INN_NAME":        meta.get("INN_NAME", ""),
            "SUB_CLASS":       sub_cls,
            "METHOD_USED":     res["method_used"],
            "N_MARKETS":       len(x),
            "N_AVAILABLE":     meta.get("N_AVAILABLE", ""),
            "FINAL_IQR":       meta.get("FINAL_IQR", ""),
            "FINAL_DIP_DECISION": meta.get("FINAL_DIP_DECISION", ""),
            "FINAL_CONFIDENCE": meta.get("FINAL_CONFIDENCE", ""),
            "BLOCKING_FACTOR": meta.get("BLOCKING_FACTOR", ""),
            "K_OPT":           res["k_opt"],
            "K_EFF":           k_eff,
            "GMM_STABILITY":   res["gmm_stability"],
            "SILHOUETTE":      res["silhouette"],
            "COEF_STABILITY":  bt["coef_stability"],
            "MAX_COEF_STD":    round(bt["max_std"], 6),
        }
        for i in range(k_eff):
            row[f"COEF_{i+1}"]        = round(bt["coefs"].get(i, float("nan")), 6)
            row[f"COEF_{i+1}_STD"]    = round(bt["stds"].get(i, float("nan")), 6)
            row[f"N_CLUSTER_{i+1}"]   = int(np.sum(res["labels"] == i))
        for i, bv in enumerate(res.get("boundaries", [])):
            row[f"BOUNDARY_{i+1}"] = round(bv, 6)
        rows.append(row)

    # ── Збереження результатів ────────────────────────────────
    out_df = pd.DataFrame(rows)
    out_df.to_csv(OUTPUT_CSV, index=False)
    print(f"\n{'═'*60}")
    print(f"Результати збережено: {OUTPUT_CSV.name}  ({len(out_df)} рядків)")

    # ── Зведена таблиця ───────────────────────────────────────
    print(f"\n{'─'*60}")
    print(f"{'DRUGS_ID':<10} {'INN':<16} {'METHOD':<12} {'K_EFF':>5}  {'COEF_1':>7}  {'COEF_2':>7}  {'STAB'}")
    print("─" * 60)
    for row in rows:
        c1 = f"{row.get('COEF_1', float('nan')):.4f}"
        c2 = f"{row.get('COEF_2', float('nan')):.4f}" if "COEF_2" in row else "  —   "
        print(f"  {row['DRUGS_ID']:<10} {str(row['INN_NAME'])[:15]:<16} "
              f"{row['METHOD_USED']:<12} {row['K_EFF']:>5}  {c1:>7}  {c2:>7}  {row['COEF_STABILITY']}")

    # ── Графіки ───────────────────────────────────────────────
    print(f"\nПобудова графіків ...")
    plot_distributions(df, results)
    plot_gmm_details(df, results)

    print(f"\nГотово. Наступний крок: Script 03 — фінальна таблиця коефіцієнтів")


if __name__ == "__main__":
    main()
