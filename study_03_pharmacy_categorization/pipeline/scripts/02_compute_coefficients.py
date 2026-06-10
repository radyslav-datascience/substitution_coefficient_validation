"""
Ц-04 прообраз | Unified Coefficient Pipeline
Script 02: Обчислення коефіцієнтів (per DRUG_CLASS)

Алгоритм per клас:
  UNIMODAL          → COEF_1 = median(SHARE_INTERNAL)
  MULTIMODAL_SPREAD → GMM якщо STABILITY >= 0.90, інакше THRESHOLD (адаптивні пороги)
  MULTIMODAL_PEAKS  → тільки GMM (dip test підтвердив природні піки)
  BORDERLINE        → sub-класифікація → відповідний метод:
                        PEAKS_LIKE    → GMM
                        SPREAD_LIKE   → GMM або THRESHOLD (quantile-based fallback)
                        UNIMODAL_LIKE → median

Bootstrap (100 iters, 80% frac): COEF_i_STD → COEF_STABILITY (HIGH/MEDIUM/LOW)
Merge малих кластерів: weight < 5% АБО N < 3 → злиття з найближчим сусідом.

Вхід:
  data/output/01_classified_input.csv   — список препаратів з DRUG_CLASS
  data/output/{SOURCE_DATASET}_coefficients.csv — ринкові дані

Вихід:
  data/output/02_unimodal_results.csv
  data/output/02_spread_results.csv
  data/output/02_peaks_results.csv
  data/output/02_borderline_results.csv

Запуск:
  /opt/miniconda3/envs/proxima/bin/python3 \
      substitution_coefficient_validation/study_03_pharmacy_categorization/ \
      pipeline/scripts/02_compute_coefficients.py
"""

import sys
import warnings
from pathlib import Path

warnings.filterwarnings("ignore")

# ═══════════════════════════════════════════════════════════════
# ШЛЯХИ
# ═══════════════════════════════════════════════════════════════

SCRIPT_DIR    = Path(__file__).resolve().parent
PIPELINE_ROOT = SCRIPT_DIR.parent

sys.path.insert(0, str(PIPELINE_ROOT))
import config.paths      as cfg
import config.parameters as P

import numpy as np
import pandas as pd
from sklearn.mixture import GaussianMixture
from sklearn.metrics import silhouette_score

np.random.seed(P.RANDOM_SEED)

# ═══════════════════════════════════════════════════════════════
# 1. ЗАВАНТАЖЕННЯ ВХІДНИХ ДАНИХ
# ═══════════════════════════════════════════════════════════════

print("=" * 60)
print("Script 02 — Обчислення коефіцієнтів")
print(f"Датасет : {cfg.CURRENT_DATASET_LABEL}")
print("=" * 60)

classified  = pd.read_csv(cfg.CLASSIFIED_CSV)
coef_raw    = pd.read_csv(cfg.COEFS_INPUT_CSV)

print(f"\n[load] classified drugs : {len(classified)}")
print(f"[load] ринкових рядків  : {len(coef_raw):,}")

# Індекс DRUGS_ID → метадані класифікації
clf_meta = classified.set_index("DRUGS_ID")

# ═══════════════════════════════════════════════════════════════
# 2. УТИЛІТИ: GMM
# ═══════════════════════════════════════════════════════════════

def fit_gmm(x: np.ndarray, k: int, seed: int,
            n_init: int, cov_type: str = P.GMM_COV_TYPE) -> GaussianMixture:
    gm = GaussianMixture(
        n_components=k,
        covariance_type=cov_type,
        n_init=n_init,
        random_state=seed,
        max_iter=300,
    )
    gm.fit(x.reshape(-1, 1))
    return gm


def select_optimal_k(x: np.ndarray, max_k: int, n_init: int) -> tuple[int, list[float]]:
    """Вибір K за BIC з ΔBIC > GMM_BIC_DELTA_THRESH (Jeffrey scale: strong evidence)."""
    bics = []
    for k in range(1, max_k + 1):
        gm = fit_gmm(x, k, P.RANDOM_SEED, n_init)
        bics.append(gm.bic(x.reshape(-1, 1)))
    # Порівнюємо поточний найкращий k_opt з кожним наступним k.
    # (Не consecutive-порівняння: виправляє помилку для немонотонних BIC-кривих.)
    k_opt = 1
    for k in range(2, max_k + 1):
        if bics[k_opt - 1] - bics[k - 1] > P.GMM_BIC_DELTA_THRESH:
            k_opt = k
    return k_opt, bics


def get_sorted_components(gm: GaussianMixture) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    idx     = np.argsort(gm.means_.flatten())
    means   = gm.means_.flatten()[idx]
    stds    = np.sqrt(gm.covariances_.flatten())[idx]
    weights = gm.weights_[idx]
    return means, stds, weights


def find_boundaries(gm: GaussianMixture, k: int, x_grid: np.ndarray) -> list[float]:
    """Межі між кластерами де posterior probability = 0.5."""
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


def compute_gmm_stability(x: np.ndarray, k: int, n_runs: int, n_init: int) -> float:
    """Середня попарна узгодженість міток між N_RUNS незалежних GMM."""
    labels_list = []
    for seed in range(n_runs):
        gm = fit_gmm(x, k, seed, n_init)
        raw = gm.predict(x.reshape(-1, 1))
        order = np.argsort(gm.means_.flatten())
        remap = {old: new for new, old in enumerate(order)}
        labels_list.append(np.array([remap[l] for l in raw]))
    agreements = [
        np.mean(labels_list[i] == labels_list[j])
        for i in range(len(labels_list))
        for j in range(i + 1, len(labels_list))
    ]
    return float(np.mean(agreements)) if agreements else 1.0


def merge_small_clusters(x: np.ndarray, labels: np.ndarray,
                         medians: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Злити кластери з weight < MIN_CLUSTER_WEIGHT АБО N < MIN_CLUSTER_MARKETS.

    COEF merged = зважене середнє оригінальних медіан кластерів
    (weighted average of medians, відповідно до reference Script 07).

    Повертає: (нові_мітки, оновлені_медіани).
    """
    # Ініціалізуємо відстеження coef та count per cluster (за значенням мітки)
    unique_init, counts_init = np.unique(labels, return_counts=True)
    cluster_coef  = {int(u): float(medians[int(u)]) for u in unique_init}
    cluster_count = {int(u): int(cnt)               for u, cnt in zip(unique_init, counts_init)}

    changed = True
    while changed:
        changed = False
        unique, counts = np.unique(labels, return_counts=True)
        n_total = len(x)
        for u, cnt in zip(unique, counts):
            u = int(u)
            if cnt / n_total < P.MIN_CLUSTER_WEIGHT or cnt < P.MIN_CLUSTER_MARKETS:
                other = [int(v) for v in unique if v != u]
                if not other:
                    break
                nearest = min(other, key=lambda v: abs(cluster_coef[u] - cluster_coef[v]))
                # Зважене середнє медіан (weighted average of medians)
                n_u = cluster_count[u]
                n_n = cluster_count[nearest]
                cluster_coef[nearest]  = (cluster_coef[u] * n_u + cluster_coef[nearest] * n_n) / (n_u + n_n)
                cluster_count[nearest] = n_u + n_n
                del cluster_coef[u]
                del cluster_count[u]
                labels[labels == u] = nearest
                changed = True
                break

    unique_sorted = sorted(np.unique(labels))
    remap = {old: new for new, old in enumerate(unique_sorted)}
    new_labels  = np.array([remap[int(l)] for l in labels])
    new_medians = np.array([cluster_coef[int(old)] for old in unique_sorted])
    return new_labels, new_medians


# ═══════════════════════════════════════════════════════════════
# 3. УТИЛІТИ: THRESHOLD (SPREAD — фіксовані бізнес-пороги)
# ═══════════════════════════════════════════════════════════════

def apply_fixed_thresholds(x: np.ndarray, t_low: float, t_high: float) -> np.ndarray:
    return np.where(x <= t_low, 0, np.where(x <= t_high, 1, 2)).astype(int)


def threshold_spread(x: np.ndarray) -> dict:
    """
    Порогова сегментація для SPREAD (адаптивні бізнес-пороги).

    Пріоритет: FULL (всі 3 групи непорожні) → якщо не знайдено, беремо перший
    набір порогів з >= 2 непорожніми групами.
    Відповідає логіці reference Script 05.
    """
    all_thresholds = [P.SPREAD_PRIMARY_THRESHOLDS] + list(P.SPREAD_FALLBACK_THRESHOLDS)
    chosen_thresholds = P.SPREAD_PRIMARY_THRESHOLDS
    labels    = None
    labels_2  = None   # перший fallback з 2+ груп
    chosen_2  = P.SPREAD_PRIMARY_THRESHOLDS

    for t_low, t_high in all_thresholds:
        lbl      = apply_fixed_thresholds(x, t_low, t_high)
        n_groups = len(np.unique(lbl))
        if n_groups == 3:                          # FULL — всі 3 групи є
            labels            = lbl
            chosen_thresholds = (t_low, t_high)
            break
        elif n_groups >= 2 and labels_2 is None:   # запам'ятовуємо перший 2-груповий
            labels_2 = lbl
            chosen_2 = (t_low, t_high)

    if labels is None and labels_2 is not None:
        labels            = labels_2
        chosen_thresholds = chosen_2
    elif labels is None:
        labels            = np.zeros(len(x), dtype=int)
        chosen_thresholds = P.SPREAD_PRIMARY_THRESHOLDS

    # Merge small clusters (повертає зважені медіани)
    k_eff   = int(np.max(labels) + 1)
    medians = np.array([np.median(x[labels == i]) if np.sum(labels == i) > 0 else 0.0
                        for i in range(k_eff)])
    labels, medians = merge_small_clusters(x, labels, medians)
    k_eff           = int(np.max(labels) + 1)

    t_low, t_high = chosen_thresholds
    boundaries = []
    if k_eff >= 2:
        boundaries.append(float(t_low))
    if k_eff >= 3:
        boundaries.append(float(t_high))
    if len(boundaries) != k_eff - 1:
        boundaries = [float((medians[i] + medians[i + 1]) / 2)
                      for i in range(k_eff - 1)]

    sil = float(silhouette_score(x.reshape(-1, 1), labels)) if k_eff > 1 else None

    return {
        "method_used":   "THRESHOLD",
        "k_opt":         None,
        "k_eff":         k_eff,
        "gmm_stability": None,
        "silhouette":    sil,
        "labels":        labels,
        "medians":       medians,
        "boundaries":    boundaries,
    }


# ═══════════════════════════════════════════════════════════════
# 4. УТИЛІТИ: THRESHOLD (BORDERLINE — quantile-based)
# ═══════════════════════════════════════════════════════════════

def threshold_borderline(x: np.ndarray) -> dict:
    """Quantile-based threshold для BORDERLINE SPREAD_LIKE."""
    thresholds = [float(np.quantile(x, q)) for q in P.BL_THRESHOLD_QUANTILES]
    labels = np.zeros(len(x), dtype=int)
    for i, thr in enumerate(thresholds):
        labels[x > thr] = i + 1

    # Видалити порожні сегменти
    unique = np.unique(labels)
    remap  = {old: new for new, old in enumerate(unique)}
    labels = np.array([remap[l] for l in labels])
    k_eff  = int(np.max(labels) + 1)

    medians          = np.array([float(np.median(x[labels == i])) for i in range(k_eff)])
    labels, medians  = merge_small_clusters(x, labels, medians)
    k_eff            = int(np.max(labels) + 1)

    # Boundaries = quantile thresholds (до merge); після merge — midpoints
    boundaries = thresholds[: k_eff - 1]
    if len(boundaries) != k_eff - 1:
        boundaries = [float((medians[i] + medians[i + 1]) / 2) for i in range(k_eff - 1)]

    sil = float(silhouette_score(x.reshape(-1, 1), labels)) if k_eff > 1 else None

    return {
        "method_used":   "THRESHOLD",
        "k_opt":         None,
        "k_eff":         k_eff,
        "gmm_stability": None,
        "silhouette":    sil,
        "labels":        labels,
        "medians":       medians,
        "boundaries":    boundaries,
    }


# ═══════════════════════════════════════════════════════════════
# 5. УТИЛІТИ: BOOTSTRAP
# ═══════════════════════════════════════════════════════════════

def bootstrap_coefs(x: np.ndarray, labels: np.ndarray, k_eff: int) -> dict:
    """Bootstrap COEF_i = median(cluster_i). Повертає coefs, stds, max_std, stability."""
    rng      = np.random.default_rng(P.RANDOM_SEED)
    n        = len(x)
    n_sample = max(3, int(n * P.BOOTSTRAP_FRAC))

    samples: dict[int, list] = {i: [] for i in range(k_eff)}
    for _ in range(P.BOOTSTRAP_N):
        idx   = rng.choice(n, size=n_sample, replace=False)
        x_b   = x[idx]
        lbl_b = labels[idx]
        for i in range(k_eff):
            cl = x_b[lbl_b == i]
            if len(cl) >= 1:
                samples[i].append(float(np.median(cl)))

    coefs = {i: float(np.median(x[labels == i])) for i in range(k_eff)}
    stds  = {i: float(np.std(samples[i])) if len(samples[i]) > 1 else 0.0
             for i in range(k_eff)}

    max_std = max(stds.values()) if stds else 0.0
    if max_std < P.COEF_STD_HIGH_THRESH:
        stability = "HIGH"
    elif max_std < P.COEF_STD_MEDIUM_THRESH:
        stability = "MEDIUM"
    else:
        stability = "LOW"

    return {"coefs": coefs, "stds": stds, "max_std": max_std, "stability": stability}


# ═══════════════════════════════════════════════════════════════
# 6. МЕТОД: GMM ПОВНИЙ PIPELINE
# ═══════════════════════════════════════════════════════════════

def run_gmm(x: np.ndarray, max_k: int, n_init: int,
            n_stability_runs: int) -> dict:
    """
    Повний GMM pipeline: BIC selection → stability → merge → boundaries → bootstrap.
    Повертає standardized result dict.
    """
    k_opt, bics = select_optimal_k(x, max_k, n_init)
    gm          = fit_gmm(x, k_opt, P.RANDOM_SEED, n_init)

    # Stability (до merge — на оригінальному K)
    stability = compute_gmm_stability(x, k_opt, n_stability_runs, n_init)

    # Sorted labels
    order     = np.argsort(gm.means_.flatten())
    remap_lbl = {old: new for new, old in enumerate(order)}
    raw_lbl   = gm.predict(x.reshape(-1, 1))
    labels    = np.array([remap_lbl[l] for l in raw_lbl])

    # Silhouette до merge
    sil_pre = float(silhouette_score(x.reshape(-1, 1), labels)) if k_opt > 1 else None

    # Merge small clusters (повертає зважені медіани, не recompute з merged data)
    means_pre        = np.array([float(np.median(x[labels == i]))
                                 for i in range(k_opt)])
    labels, medians  = merge_small_clusters(x, labels.copy(), means_pre)
    k_eff            = int(np.max(labels) + 1)

    sil = float(silhouette_score(x.reshape(-1, 1), labels)) if k_eff > 1 else sil_pre

    # Boundaries: posterior (якщо k_eff == k_opt) або midpoints (якщо merged)
    if k_eff > 1:
        if k_eff == k_opt:
            x_grid     = np.linspace(x.min(), x.max(), 2000)
            boundaries = find_boundaries(gm, k_eff, x_grid)
        else:
            boundaries = [float((medians[i] + medians[i + 1]) / 2)
                          for i in range(k_eff - 1)]
    else:
        boundaries = []

    return {
        "method_used":   "GMM",
        "k_opt":         k_opt,
        "k_eff":         k_eff,
        "gmm_stability": stability,
        "silhouette":    sil,
        "labels":        labels,
        "medians":       medians,
        "boundaries":    boundaries,
    }


# ═══════════════════════════════════════════════════════════════
# 7. РЕЗУЛЬТАТ → СТАНДАРТНИЙ РЯДОК ТАБЛИЦІ
# ═══════════════════════════════════════════════════════════════

MAX_CLUSTERS = 4  # COEF_1..COEF_4

def build_result_row(drugs_id: int, meta: pd.Series,
                     res: dict, bt: dict,
                     bl_sub_class: str | None = None) -> dict:
    """
    Уніфікований рядок результату для будь-якого методу.
    meta — рядок із clf_meta (DRUGS_NAME, INN_ID, INN_NAME, N_MARKETS, ...)
    """
    k_eff      = res["k_eff"]
    coef_type  = "MULTI_COEF" if k_eff > 1 else "SINGLE_COEF"
    drug_class = meta["DRUG_CLASS"]

    row: dict = {
        "DRUGS_ID":          drugs_id,
        "DRUGS_NAME":        meta["DRUGS_NAME"],
        "INN_ID":            meta["INN_ID"],
        "INN_NAME":          meta["INN_NAME"],
        "DRUG_CLASS":        drug_class,
        "BL_SUB_CLASS":      bl_sub_class,
        "METHOD_USED":       res["method_used"],
        "K_OPT":             res.get("k_opt"),
        "K_EFF":             k_eff,
        "GMM_STABILITY":     res.get("gmm_stability"),
        "SILHOUETTE":        res.get("silhouette"),
        "COEF_STABILITY":    bt["stability"],
        "COEF_MAX_STD":      round(bt["max_std"], 6),
        "COEF_TYPE":         coef_type,
        "N_MARKETS":         int(meta["N_MARKETS"]),
        "FINAL_DIP_DECISION": meta.get("FINAL_DIP_DECISION"),
        "FINAL_IQR":          meta.get("FINAL_IQR"),
        "CONFIDENCE_LEVEL":   meta.get("CONFIDENCE_LEVEL"),
    }

    # COEF_i — беремо зважені медіани з res["medians"] (weighted average після злиття),
    # а не true median з merged-даних (bt["coefs"]).
    # Bootstrap використовується тільки для STD / COEF_STABILITY.
    coef_vals = res["medians"]
    for i in range(MAX_CLUSTERS):
        row[f"COEF_{i+1}"]     = round(float(coef_vals[i]), 6) if i < k_eff else None
        row[f"COEF_{i+1}_STD"] = round(bt["stds"][i],       6) if i < k_eff else None

    # BOUNDARY_i
    for i in range(MAX_CLUSTERS - 1):
        b_list = res.get("boundaries", [])
        row[f"BOUNDARY_{i+1}"] = round(b_list[i], 6) if i < len(b_list) else None

    return row


# ═══════════════════════════════════════════════════════════════
# 8. ОСНОВНИЙ ЦИКЛ PER DRUG_CLASS
# ═══════════════════════════════════════════════════════════════

all_results: dict[str, list] = {cls: [] for cls in P.ALL_CLASSES}

print(f"\nПрепаратів для обробки: {len(classified)}")
print("-" * 60)

for drugs_id, meta in clf_meta.iterrows():
    drug_class = meta["DRUG_CLASS"]
    drug_data  = coef_raw[coef_raw["DRUGS_ID"] == drugs_id]["SHARE_INTERNAL"].values

    if len(drug_data) < 3:
        print(f"  [SKIP] {drugs_id} — замало даних ({len(drug_data)} рядків)")
        continue

    x = drug_data.astype(float)

    # ── UNIMODAL ───────────────────────────────────────────────
    if drug_class == P.CLASS_UNIMODAL:
        labels = np.zeros(len(x), dtype=int)
        res = {
            "method_used":   "MEDIAN",
            "k_opt":         1,
            "k_eff":         1,
            "gmm_stability": None,
            "silhouette":    None,
            "labels":        labels,
            "medians":       np.array([float(np.median(x))]),
            "boundaries":    [],
        }
        bt  = bootstrap_coefs(x, labels, 1)
        row = build_result_row(drugs_id, meta, res, bt)

    # ── MULTIMODAL_SPREAD ──────────────────────────────────────
    elif drug_class == P.CLASS_SPREAD:
        res = run_gmm(x,
                      max_k=P.SPREAD_GMM_MAX_K,
                      n_init=P.SPREAD_GMM_N_INIT,
                      n_stability_runs=P.SPREAD_N_STABILITY_RUNS)

        # Fallback до THRESHOLD якщо:
        #   (а) GMM_STABILITY < порогу стабільності, АБО
        #   (б) BIC обрав K_OPT=1 (не знайшов багатомодальну структуру).
        #
        # ВАЖЛИВО: умова (б) перевіряє K_OPT (вибір BIC), а НЕ K_EFF.
        # Якщо BIC обрав K>1, але після злиття малих кластерів K_EFF=1 →
        # зберігаємо GMM-результат зі зваженою медіаною (як в reference Script 07).
        # Якщо BIC одразу обрав K=1 → бізнес-пороги THRESHOLD дають сегментацію.
        gmm_unstable = (res["gmm_stability"] is not None and
                        res["gmm_stability"] < P.SPREAD_GMM_STABILITY_THRESH)
        gmm_k1       = (res["k_opt"] == 1)
        if gmm_unstable or gmm_k1:
            res = threshold_spread(x)

        bt  = bootstrap_coefs(x, res["labels"], res["k_eff"])
        row = build_result_row(drugs_id, meta, res, bt)

    # ── MULTIMODAL_PEAKS ───────────────────────────────────────
    elif drug_class == P.CLASS_PEAKS:
        res = run_gmm(x,
                      max_k=P.PEAKS_GMM_MAX_K,
                      n_init=P.PEAKS_GMM_N_INIT,
                      n_stability_runs=P.PEAKS_N_STABILITY_RUNS)

        if (res["gmm_stability"] is not None and
                res["gmm_stability"] < P.PEAKS_GMM_STAB_WARN):
            print(f"  [WARN PEAKS] {drugs_id} GMM_STABILITY={res['gmm_stability']:.3f} "
                  f"< {P.PEAKS_GMM_STAB_WARN}")

        bt  = bootstrap_coefs(x, res["labels"], res["k_eff"])
        row = build_result_row(drugs_id, meta, res, bt)

    # ── BORDERLINE ─────────────────────────────────────────────
    elif drug_class == P.CLASS_BORDERLINE:
        dip_decision = str(meta.get("FINAL_DIP_DECISION", "unimodal")).lower()
        iqr          = float(meta.get("FINAL_IQR", 0.0) or 0.0)

        if dip_decision == "multimodal":
            bl_sub = P.BL_SUB_PEAKS_LIKE
        elif iqr > P.BL_IQR_SPREAD_THRESHOLD:
            bl_sub = P.BL_SUB_SPREAD_LIKE
        else:
            bl_sub = P.BL_SUB_UNIMODAL_LIKE

        if bl_sub == P.BL_SUB_PEAKS_LIKE:
            res = run_gmm(x,
                          max_k=P.BL_GMM_MAX_K,
                          n_init=P.BL_GMM_N_INIT,
                          n_stability_runs=P.BL_N_STABILITY_RUNS)

        elif bl_sub == P.BL_SUB_SPREAD_LIKE:
            res = run_gmm(x,
                          max_k=P.BL_GMM_MAX_K,
                          n_init=P.BL_GMM_N_INIT,
                          n_stability_runs=P.BL_N_STABILITY_RUNS)
            if (res["gmm_stability"] is not None and
                    res["gmm_stability"] < P.BL_GMM_STABILITY_THRESH):
                res = threshold_borderline(x)

        else:  # UNIMODAL_LIKE
            labels = np.zeros(len(x), dtype=int)
            res = {
                "method_used":   "MEDIAN",
                "k_opt":         1,
                "k_eff":         1,
                "gmm_stability": None,
                "silhouette":    None,
                "labels":        labels,
                "medians":       np.array([float(np.median(x))]),
                "boundaries":    [],
            }

        bt  = bootstrap_coefs(x, res["labels"], res["k_eff"])
        row = build_result_row(drugs_id, meta, res, bt, bl_sub_class=bl_sub)

    else:
        print(f"  [UNKNOWN CLASS] {drugs_id} → '{drug_class}' — пропущено")
        continue

    all_results[drug_class].append(row)

# ═══════════════════════════════════════════════════════════════
# 9. ЗБЕРЕЖЕННЯ РЕЗУЛЬТАТІВ
# ═══════════════════════════════════════════════════════════════

print("\n" + "=" * 60)
print("ЗБЕРЕЖЕННЯ РЕЗУЛЬТАТІВ")
print("=" * 60)

output_map = {
    P.CLASS_UNIMODAL:  cfg.UNIMODAL_RESULT_CSV,
    P.CLASS_SPREAD:    cfg.SPREAD_RESULT_CSV,
    P.CLASS_PEAKS:     cfg.PEAKS_RESULT_CSV,
    P.CLASS_BORDERLINE: cfg.BORDERLINE_RESULT_CSV,
}

for cls, rows in all_results.items():
    out_path = output_map[cls]
    if rows:
        df = pd.DataFrame(rows)
        df.to_csv(out_path, index=False)
        print(f"  {cls:<25} → {len(df):>4} рядків → {out_path.name}")
    else:
        print(f"  {cls:<25} → [порожньо]")

# ─── Зведений звіт ────────────────────────────────────────────

print("\n" + "=" * 60)
print("ПІДСУМОК METHOD_USED")
print("=" * 60)
for cls, rows in all_results.items():
    if not rows:
        continue
    df = pd.DataFrame(rows)
    method_counts = df["METHOD_USED"].value_counts().to_dict()
    stab_counts   = df["COEF_STABILITY"].value_counts().to_dict()
    print(f"\n  {cls}")
    print(f"    Методи    : {method_counts}")
    print(f"    Стабільність: {stab_counts}")

print("\nScript 02 завершено.\n")
