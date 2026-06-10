"""
Study 03 | Methods Research: MULTIMODAL_SPREAD
Script 08: Cluster Visualization (post-pipeline)

Мета:
  Побудувати графіки кластеризації після Script 07 — з кольоровими стовпцями
  гістограми по кластерах, лініями BOUNDARY та маркерами COEF медіан.
  Це відповідь на обмеження distributions_grid.png (Script 02), де KDE Silverman
  змішує кластери в один широкий пік.

Вхідні дані:
  data/spread_coefficients_final.csv  — результати Script 07 (коефіцієнти + межі)
  data/ms_spread_dataset.csv          — сирі SHARE_INTERNAL per ринок

Вихідні файли:
  results/charts/08_cluster_examples.png  — 8 відібраних прикладів (різні K і METHOD)
  results/charts/08_cluster_all.png       — всі 90 SKU у повній сітці

Легенда (однакова для обох файлів):
  Кольори стовпців:  кластер 1 (LOW) = синій | кластер 2 (MED) = помаранчевий
                     кластер 3 (HIGH) = зелений | кластер 4 = червоний
  Суцільна вертикаль: COEF_i = медіана кластера i (колір = кластер)
  Пунктирна вертикаль: BOUNDARY_i = межа між кластерами (сіра)
  Тонка сіра крива: KDE (для орієнтації)
"""

import sys
import math
from pathlib import Path

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
from matplotlib.lines import Line2D
from scipy.stats import gaussian_kde

BASE_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE_DIR))

from config.parameters import (
    N_EXAMPLES, CHART_COLS, GROUP_COLORS,
    HIST_BINS, KDE_POINTS,
)

# ── Paths ───────────────────────────────────────────────────────────────────────
DATA_DIR   = BASE_DIR / "data"
CHARTS_DIR = BASE_DIR / "results" / "charts"
COEF_FILE  = DATA_DIR / "spread_coefficients_final.csv"
RAW_FILE   = DATA_DIR / "ms_spread_dataset.csv"

# ── Cluster color palette ────────────────────────────────────────────────────────
# Порядок: від найнижчого кластера до найвищого
CLUSTER_PALETTE = [
    GROUP_COLORS["LOW"],    # C1 (lowest)  — синій
    GROUP_COLORS["MED"],    # C2           — помаранчевий
    "#55A868",              # C3 (HIGH)    — зелений (з GROUP_COLORS["HIGH"])
    "#C44E52",              # C4           — червоний (для K=4)
    "#8172B2",              # C5           — фіолетовий (запас)
]


# ════════════════════════════════════════════════════════════════════════════════
# Допоміжні функції
# ════════════════════════════════════════════════════════════════════════════════

def get_colors(k: int) -> list:
    """Повернути список кольорів для k кластерів."""
    return CLUSTER_PALETTE[:k]


def get_boundaries(row: pd.Series, k: int) -> list:
    """Повернути k-1 меж-значень (float або None)."""
    boundaries = []
    for i in range(1, k):
        val = row.get(f"BOUNDARY_{i}")
        boundaries.append(float(val) if pd.notna(val) else None)
    return boundaries


def get_coefs(row: pd.Series, k: int) -> list:
    """Повернути k значень COEF (float або None)."""
    coefs = []
    for i in range(1, k + 1):
        val = row.get(f"COEF_{i}")
        coefs.append(float(val) if pd.notna(val) else None)
    return coefs


def get_weights(row: pd.Series, k: int) -> list:
    """Повернути k значень WEIGHT_i в % (float або None)."""
    weights = []
    for i in range(1, k + 1):
        val = row.get(f"WEIGHT_{i}")
        weights.append(float(val) if pd.notna(val) else None)
    return weights


def assign_cluster_to_value(value: float, boundaries: list, k: int) -> int:
    """Визначити індекс кластера за значенням і межами."""
    cluster_idx = 0
    for b in boundaries:
        if b is not None and value > b:
            cluster_idx += 1
    return min(cluster_idx, k - 1)


# ════════════════════════════════════════════════════════════════════════════════
# Головна функція рисування панелі
# ════════════════════════════════════════════════════════════════════════════════

def plot_drug_panel(ax, row: pd.Series, values: np.ndarray) -> None:
    """
    Намалювати одну панель для препарату:
    - Гістограма з кольоровими стовпцями за кластером
    - KDE overlay (тонка сіра крива)
    - Вертикальні суцільні лінії COEF_i (колір кластера)
    - Вертикальні пунктирні лінії BOUNDARY_i (сірі)
    - Заголовок з ключовими параметрами
    """
    k = int(row["K"])
    colors = get_colors(k)
    boundaries = get_boundaries(row, k)
    coefs = get_coefs(row, k)
    weights = get_weights(row, k)

    bins = np.linspace(0, 1, HIST_BINS + 1)
    bin_midpoints = (bins[:-1] + bins[1:]) / 2

    # ── Гістограма: кожен стовпець — кольором кластера за серединою біна ──────
    for bi, midpoint in enumerate(bin_midpoints):
        left = bins[bi]
        right = bins[bi + 1]
        if bi == HIST_BINS - 1:
            mask = (values >= left) & (values <= right)
        else:
            mask = (values >= left) & (values < right)
        count = int(mask.sum())
        if count == 0:
            continue

        cluster_idx = assign_cluster_to_value(midpoint, boundaries, k)
        ax.bar(
            left, count, width=(right - left),
            align="edge",
            color=colors[cluster_idx],
            alpha=0.72,
            edgecolor="white",
            linewidth=0.3,
            zorder=3,
        )

    # ── KDE overlay (сіра, для орієнтації щодо форми розподілу) ──────────────
    if len(values) >= 5:
        try:
            kde = gaussian_kde(values, bw_method="silverman")
            x_grid = np.linspace(0, 1, KDE_POINTS)
            y_kde = kde(x_grid)
            # Масштаб: площа KDE = площа гістограми
            scale = len(values) * (1.0 / HIST_BINS)
            ax.plot(
                x_grid, y_kde * scale,
                color="#555555", linewidth=0.9, alpha=0.45, zorder=5,
            )
        except Exception:
            pass

    # ── BOUNDARY: пунктирні сірі вертикальні лінії ────────────────────────────
    for b in boundaries:
        if b is not None:
            ax.axvline(
                b, color="#777777", linewidth=1.3,
                linestyle="--", alpha=0.90, zorder=6,
            )

    # ── COEF: суцільні вертикальні лінії кольором кластера ───────────────────
    for ci, (c, color) in enumerate(zip(coefs, colors)):
        if c is not None:
            ax.axvline(
                c, color=color, linewidth=2.2,
                linestyle="-", alpha=0.98, zorder=7,
            )

    # ── Заголовок ─────────────────────────────────────────────────────────────
    inn = row["INN_NAME"]
    n_markets = int(row["N_MARKETS"])
    method = row["METHOD"]
    stability = row["COEF_STABILITY"]

    # Рядок з коефіцієнтами та вагами кластерів
    coef_parts = []
    for i, (c, w) in enumerate(zip(coefs, weights)):
        if c is not None:
            w_str = f"{w:.0f}%" if w is not None else "?"
            coef_parts.append(f"C{i+1}={c:.2f}({w_str})")
    coef_line = "  ".join(coef_parts)

    ax.set_title(
        f"{inn}  N={n_markets}\n"
        f"K={k} | {method} | {stability}\n"
        f"{coef_line}",
        fontsize=6.2, pad=2, loc="left", linespacing=1.3,
    )

    ax.set_xlim(0, 1)
    ax.tick_params(labelsize=5.5)
    ax.set_xlabel("SHARE_INTERNAL", fontsize=5.5)
    ax.set_ylabel("Ринки", fontsize=5.5)
    ax.spines[["top", "right"]].set_visible(False)


# ════════════════════════════════════════════════════════════════════════════════
# Легенда
# ════════════════════════════════════════════════════════════════════════════════

def build_legend_handles() -> list:
    """Зібрати handles для figure-level легенди."""
    cluster_labels = {
        0: "Кластер 1 (LOW)",
        1: "Кластер 2 (MED)",
        2: "Кластер 3 (HIGH)",
        3: "Кластер 4",
    }
    handles = [
        mpatches.Patch(color=CLUSTER_PALETTE[i], alpha=0.72, label=cluster_labels[i])
        for i in range(4)
    ]
    handles += [
        Line2D([0], [0], color=CLUSTER_PALETTE[0], linewidth=2.2,
               label="COEF (медіана кластера)"),
        Line2D([0], [0], color="#777777", linewidth=1.3, linestyle="--",
               label="BOUNDARY (межа кластерів)"),
        Line2D([0], [0], color="#555555", linewidth=0.9, alpha=0.45,
               label="KDE (Silverman)"),
    ]
    return handles


# ════════════════════════════════════════════════════════════════════════════════
# Grid: 8 прикладів
# ════════════════════════════════════════════════════════════════════════════════

def select_examples(coef_df: pd.DataFrame) -> list:
    """
    Відібрати N_EXAMPLES препаратів для демонстраційної сітки.
    Мета: показати різноманіття K та METHOD.
    Пріоритет: GMM K=4, GMM K=3, THRESHOLD K=3, THRESHOLD K=2,
               GMM K=2, THRESHOLD K=1, GMM K=1.
    """
    priority = [
        ("GMM",       4),
        ("GMM",       3),
        ("THRESHOLD", 3),
        ("THRESHOLD", 2),
        ("THRESHOLD", 2),
        ("GMM",       2),
        ("THRESHOLD", 1),
        ("GMM",       1),
    ]

    used_ids: set = set()
    examples: list = []

    for method, k in priority:
        if len(examples) >= N_EXAMPLES:
            break
        pool = coef_df[
            (coef_df["METHOD"] == method) &
            (coef_df["K"] == k) &
            (~coef_df["DRUGS_ID"].isin(used_ids))
        ]
        if pool.empty:
            continue
        # Обираємо найбільший N_MARKETS для наглядності
        row = pool.sort_values("N_MARKETS", ascending=False).iloc[0]
        examples.append(row)
        used_ids.add(row["DRUGS_ID"])

    # Дозаповнюємо якщо менше N_EXAMPLES
    if len(examples) < N_EXAMPLES:
        for _, row in coef_df[~coef_df["DRUGS_ID"].isin(used_ids)].iterrows():
            examples.append(row)
            if len(examples) >= N_EXAMPLES:
                break

    return examples


def make_examples_grid(coef_df: pd.DataFrame, raw_df: pd.DataFrame) -> None:
    """Побудувати та зберегти 09_cluster_examples.png."""
    examples = select_examples(coef_df)
    n = len(examples)
    n_cols = CHART_COLS
    n_rows = math.ceil(n / n_cols)

    fig, axes = plt.subplots(
        n_rows, n_cols,
        figsize=(n_cols * 4.2, n_rows * 3.6 + 1.0),
    )
    axes = np.array(axes).reshape(-1)

    grouped = raw_df.groupby("DRUGS_ID")["SHARE_INTERNAL"].apply(np.array)

    for i, row in enumerate(examples):
        vals = grouped.get(row["DRUGS_ID"], np.array([]))
        plot_drug_panel(axes[i], row, vals)

    for j in range(n, len(axes)):
        axes[j].set_visible(False)

    # Figure-level заголовок
    fig.suptitle(
        "MULTIMODAL_SPREAD — Приклади алгоритмічної сегментації (Script 08)\n"
        "SPREAD = один широкий розподіл БЕЗ чітких піків (Dip Test = unimodal, IQR > 0.20)\n"
        "Кольори — алгоритмічні сегменти (LOW/MED/HIGH), а НЕ природні піки",
        fontsize=9.5, y=1.02, fontweight="bold",
    )

    # Figure-level легенда
    fig.legend(
        handles=build_legend_handles(),
        loc="lower center",
        ncol=7,
        fontsize=7.5,
        frameon=True,
        bbox_to_anchor=(0.5, -0.02),
    )

    plt.tight_layout(rect=[0, 0.04, 1, 1])
    out_path = CHARTS_DIR / "08_cluster_examples.png"
    fig.savefig(out_path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    print(f"  [OK] {out_path.name}  ({out_path.stat().st_size // 1024} KB)")


# ════════════════════════════════════════════════════════════════════════════════
# Grid: всі 90 SKU
# ════════════════════════════════════════════════════════════════════════════════

def make_full_grid(coef_df: pd.DataFrame, raw_df: pd.DataFrame) -> None:
    """Побудувати та зберегти 09_cluster_all.png (всі 90 SKU)."""
    n = len(coef_df)
    n_cols = 6
    n_rows = math.ceil(n / n_cols)

    fig, axes = plt.subplots(
        n_rows, n_cols,
        figsize=(n_cols * 3.8, n_rows * 3.2 + 0.8),
    )
    axes = np.array(axes).reshape(-1)

    grouped = raw_df.groupby("DRUGS_ID")["SHARE_INTERNAL"].apply(np.array)

    for i, (_, row) in enumerate(coef_df.iterrows()):
        vals = grouped.get(row["DRUGS_ID"], np.array([]))
        plot_drug_panel(axes[i], row, vals)

    for j in range(n, len(axes)):
        axes[j].set_visible(False)

    fig.suptitle(
        f"MULTIMODAL_SPREAD — Всі {n} SKU: алгоритмічна сегментація (Script 08)\n"
        "SPREAD = один широкий розподіл БЕЗ чітких піків. Кольори — штучні сегменти (LOW/MED/HIGH), НЕ природні піки\n"
        "Суцільна лінія = COEF (медіана сегмента)  |  Пунктир = BOUNDARY  |  Сіра крива = KDE",
        fontsize=10, y=1.003, fontweight="bold",
    )

    # Компактна легенда
    fig.legend(
        handles=build_legend_handles(),
        loc="lower center",
        ncol=7,
        fontsize=7,
        frameon=True,
        bbox_to_anchor=(0.5, -0.005),
    )

    plt.tight_layout(rect=[0, 0.01, 1, 1])
    out_path = CHARTS_DIR / "08_cluster_all.png"
    fig.savefig(out_path, dpi=120, bbox_inches="tight")
    plt.close(fig)
    print(f"  [OK] {out_path.name}  ({out_path.stat().st_size // 1024} KB)")


# ════════════════════════════════════════════════════════════════════════════════
# Main
# ════════════════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    print("Script 08: Cluster Visualization")
    print("─" * 50)

    coef_df = pd.read_csv(COEF_FILE)
    raw_df  = pd.read_csv(RAW_FILE)
    print(f"  Завантажено: {len(coef_df)} SKU | {len(raw_df)} рядків датасету")

    CHARTS_DIR.mkdir(parents=True, exist_ok=True)

    print("\n  Генерація 08_cluster_examples.png ...")
    make_examples_grid(coef_df, raw_df)

    print("  Генерація 08_cluster_all.png ...")
    make_full_grid(coef_df, raw_df)

    print("\nГотово. Файли збережено в results/charts/")
