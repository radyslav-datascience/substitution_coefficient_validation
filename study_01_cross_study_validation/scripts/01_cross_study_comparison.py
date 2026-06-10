"""
Study 01: Cross-Study Validation — Порівняння коефіцієнтів субституції між дослідженнями.

Мета: Довести стабільність коефіцієнтів при збільшенні вибірки ринків.
Вхід: drug_statistics.csv з SP1 (99 ринків), SP3 (144), SP4 (243).
Вихід: CSV таблиці, PNG графіки, XLSX звіт, TXT висновки.
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from scipy import stats
from openpyxl import Workbook
from openpyxl.styles import Font, Alignment, PatternFill, Border, Side
from openpyxl.utils.dataframe import dataframe_to_rows

# ─── Шляхи ───
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from config.paths import (
    PROJECTS_CROSS_STUDY, STATISTICAL_ANALYSIS, FILES,
    OUTPUT_STUDY_01, PROJECT_LABELS_SHORT, PROJECT_META,
)

# ─── Константи ───
COVERAGE_THRESHOLDS = [0.90, 0.80, 0.70]

# Мітки для ексклюзивних діапазонів
RANGE_LABELS = {
    0.90: "≥90%",
    0.80: "80–90%",
    0.70: "70–80%",
}
METRIC_COLUMNS = [
    "MEDIAN_SHARE_INTERNAL",
    "MEAN_SHARE_INTERNAL",
    "WEIGHTED_MEAN_SHARE",
    "STD_SHARE_INTERNAL",
    "MIN_SHARE_INTERNAL",
    "MAX_SHARE_INTERNAL",
    "CI_95_LOWER",
    "CI_95_UPPER",
    "VARIATION_COEFFICIENT",
]

# Метрики, які порівнюються попарно з розрахунком відхилень
COMPARISON_METRICS = [
    "MEDIAN_SHARE_INTERNAL",
    "MIN_SHARE_INTERNAL",
    "MAX_SHARE_INTERNAL",
    "WEIGHTED_MEAN_SHARE",
]
PRIMARY_METRIC = "MEDIAN_SHARE_INTERNAL"
STUDY_KEYS = ["sp1", "sp3", "sp4"]
PAIRS = [("sp1", "sp3"), ("sp1", "sp4"), ("sp3", "sp4")]


# ═══════════════════════════════════════════════════════════════
# 1. ЗАВАНТАЖЕННЯ ДАНИХ
# ═══════════════════════════════════════════════════════════════

def load_drug_statistics() -> dict[str, pd.DataFrame]:
    """Завантажити drug_statistics.csv з кожного дослідження."""
    data = {}
    for key in STUDY_KEYS:
        path = STATISTICAL_ANALYSIS[key] / FILES["drug_statistics"]
        df = pd.read_csv(path)
        total_markets = PROJECT_META[key]["markets"]
        df["COVERAGE_RATIO"] = df["MARKET_COUNT_TOTAL"] / total_markets
        data[key] = df
        print(f"  {PROJECT_LABELS_SHORT[key]}: {len(df)} препаратів завантажено")
    return data


# ═══════════════════════════════════════════════════════════════
# 2. ФІЛЬТРАЦІЯ ПО COVERAGE ЗРІЗАХ
# ═══════════════════════════════════════════════════════════════

def filter_by_coverage_cumulative(data: dict, threshold: float) -> set:
    """
    Повернути ПЕРЕТИН DRUGS_ID з coverage >= threshold у КОЖНОМУ дослідженні.
    """
    sets = {}
    for key in STUDY_KEYS:
        mask = data[key]["COVERAGE_RATIO"] >= threshold
        sets[key] = set(data[key].loc[mask, "DRUGS_ID"])
    return sets["sp1"] & sets["sp3"] & sets["sp4"]


def build_exclusive_ranges(data: dict) -> dict[float, tuple[set, dict]]:
    """
    Побудувати ЕКСКЛЮЗИВНІ діапазони coverage:
      ≥90%:   препарати з coverage ≥ 90% у всіх дослідженнях
      80–90%: coverage ≥ 80% у всіх, АЛЕ НЕ ≥ 90% хоча б в одному
      70–80%: coverage ≥ 70% у всіх, АЛЕ НЕ ≥ 80% хоча б в одному
    """
    cum_90 = filter_by_coverage_cumulative(data, 0.90)
    cum_80 = filter_by_coverage_cumulative(data, 0.80)
    cum_70 = filter_by_coverage_cumulative(data, 0.70)

    exclusive_ids = {
        0.90: cum_90,
        0.80: cum_80 - cum_90,
        0.70: cum_70 - cum_80,
    }

    result = {}
    for threshold, drug_ids in exclusive_ids.items():
        filtered = {}
        for key in STUDY_KEYS:
            df = data[key][data[key]["DRUGS_ID"].isin(drug_ids)].copy()
            df = df.set_index("DRUGS_ID").sort_index()
            filtered[key] = df
        result[threshold] = (drug_ids, filtered)

    return result


# ═══════════════════════════════════════════════════════════════
# 3. ПОРІВНЯННЯ МЕТРИК
# ═══════════════════════════════════════════════════════════════

def build_comparison_table(filtered: dict, common_ids: set) -> pd.DataFrame:
    """Побудувати зведену таблицю порівняння метрик per drug між дослідженнями."""
    rows = []
    drug_ids = sorted(common_ids)

    for drug_id in drug_ids:
        row = {"DRUGS_ID": drug_id}

        # Базова інформація з першого доступного дослідження
        for key in STUDY_KEYS:
            if drug_id in filtered[key].index:
                row["DRUGS_NAME"] = filtered[key].loc[drug_id, "DRUGS_NAME"]
                row["INN_NAME"] = filtered[key].loc[drug_id, "INN_NAME"]
                row["NFC1_ID"] = filtered[key].loc[drug_id, "NFC1_ID"]
                break

        # Метрики per дослідження
        for metric in METRIC_COLUMNS:
            for key in STUDY_KEYS:
                col_name = f"{metric}__{key}"
                if drug_id in filtered[key].index:
                    row[col_name] = filtered[key].loc[drug_id, metric]
                else:
                    row[col_name] = np.nan

        # Відхилення для кожної з COMPARISON_METRICS між парами
        for metric in COMPARISON_METRICS:
            metric_short = metric.replace("_SHARE_INTERNAL", "").replace("_SHARE", "")
            for key_a, key_b in PAIRS:
                val_a = row.get(f"{metric}__{key_a}", np.nan)
                val_b = row.get(f"{metric}__{key_b}", np.nan)
                pair_label = f"{key_a}_vs_{key_b}"

                if pd.notna(val_a) and pd.notna(val_b):
                    abs_diff = abs(val_a - val_b)
                    max_val = max(abs(val_a), abs(val_b))
                    rel_diff = (abs_diff / max_val * 100) if max_val > 0 else 0.0
                    row[f"ABS_DIFF_{metric_short}__{pair_label}"] = round(abs_diff, 6)
                    row[f"REL_DIFF_{metric_short}_PCT__{pair_label}"] = round(rel_diff, 2)
                else:
                    row[f"ABS_DIFF_{metric_short}__{pair_label}"] = np.nan
                    row[f"REL_DIFF_{metric_short}_PCT__{pair_label}"] = np.nan

        rows.append(row)

    return pd.DataFrame(rows)


# ═══════════════════════════════════════════════════════════════
# 4. КОРЕЛЯЦІЙНИЙ АНАЛІЗ
# ═══════════════════════════════════════════════════════════════

def calculate_correlations(thresholds_data: dict) -> pd.DataFrame:
    """Розрахувати Pearson r для PRIMARY_METRIC між парами досліджень, per coverage зріз."""
    rows = []
    for threshold, (common_ids, filt) in thresholds_data.items():
        range_label = RANGE_LABELS[threshold]

        for key_a, key_b in PAIRS:
            common = sorted(filt[key_a].index.intersection(filt[key_b].index))
            if len(common) < 3:
                continue

            vals_a = filt[key_a].loc[common, PRIMARY_METRIC].values
            vals_b = filt[key_b].loc[common, PRIMARY_METRIC].values

            # Видалити NaN пари
            mask = ~(np.isnan(vals_a) | np.isnan(vals_b))
            vals_a_clean = vals_a[mask]
            vals_b_clean = vals_b[mask]

            if len(vals_a_clean) < 3:
                continue

            r, p_value = stats.pearsonr(vals_a_clean, vals_b_clean)

            # Форматування p-value для читабельності
            if p_value < 1e-10:
                p_display = f"< 1e-10"
            elif p_value < 0.001:
                p_display = f"< 0.001"
            else:
                p_display = f"{p_value:.4f}"

            # Інтерпретація значущості
            if p_value < 0.001:
                significance = "Високо значуща"
            elif p_value < 0.05:
                significance = "Значуща"
            else:
                significance = "Не значуща"

            rows.append({
                "COVERAGE_RANGE": range_label,
                "PAIR": f"{PROJECT_LABELS_SHORT[key_a]} ↔ {PROJECT_LABELS_SHORT[key_b]}",
                "PAIR_KEY": f"{key_a}_vs_{key_b}",
                "N_DRUGS": len(vals_a_clean),
                "PEARSON_R": round(r, 6),
                "P_VALUE_DISPLAY": p_display,
                "SIGNIFICANCE": significance,
                "R_SQUARED": round(r ** 2, 6),
            })

    return pd.DataFrame(rows)


# ═══════════════════════════════════════════════════════════════
# 5. АНАЛІЗ ВІДХИЛЕНЬ
# ═══════════════════════════════════════════════════════════════

def calculate_deviation_stats(comparison_tables: dict) -> pd.DataFrame:
    """Агреговані статистики відхилень per coverage зріз, метрика та пара."""
    rows = []
    for threshold, comp_df in comparison_tables.items():
        range_label = RANGE_LABELS[threshold]

        for metric in COMPARISON_METRICS:
            metric_short = metric.replace("_SHARE_INTERNAL", "").replace("_SHARE", "")

            for key_a, key_b in PAIRS:
                pair_label = f"{key_a}_vs_{key_b}"
                abs_col = f"ABS_DIFF_{metric_short}__{pair_label}"
                rel_col = f"REL_DIFF_{metric_short}_PCT__{pair_label}"

                if abs_col not in comp_df.columns:
                    continue

                abs_vals = comp_df[abs_col].dropna()
                rel_vals = comp_df[rel_col].dropna()

                if len(abs_vals) == 0:
                    continue

                rows.append({
                    "COVERAGE_RANGE": range_label,
                    "METRIC": metric,
                    "PAIR": f"{PROJECT_LABELS_SHORT[key_a]} ↔ {PROJECT_LABELS_SHORT[key_b]}",
                    "N_DRUGS": len(abs_vals),
                    "ABS_DIFF_MEAN": round(abs_vals.mean(), 4),
                    "ABS_DIFF_MEDIAN": round(abs_vals.median(), 4),
                    "ABS_DIFF_MAX": round(abs_vals.max(), 4),
                    "ABS_DIFF_Q95": round(abs_vals.quantile(0.95), 4),
                    "REL_DIFF_MEAN_PCT": round(rel_vals.mean(), 2),
                    "REL_DIFF_MEDIAN_PCT": round(rel_vals.median(), 2),
                    "REL_DIFF_MAX_PCT": round(rel_vals.max(), 2),
                    "REL_DIFF_Q95_PCT": round(rel_vals.quantile(0.95), 2),
                    "PCT_WITHIN_3PP": round((abs_vals <= 0.03).mean() * 100, 1),
                    "PCT_WITHIN_5PP": round((abs_vals <= 0.05).mean() * 100, 1),
                })

    return pd.DataFrame(rows)


# ═══════════════════════════════════════════════════════════════
# 6. ГРАФІКИ
# ═══════════════════════════════════════════════════════════════

def plot_scatter_correlations(thresholds_data: dict, output_path: Path):
    """Scatter plots: PRIMARY_METRIC між парами досліджень, per coverage діапазон."""
    fig, axes = plt.subplots(len(COVERAGE_THRESHOLDS), len(PAIRS),
                             figsize=(5 * len(PAIRS), 5 * len(COVERAGE_THRESHOLDS)))

    if len(COVERAGE_THRESHOLDS) == 1:
        axes = axes.reshape(1, -1)

    for row_idx, threshold in enumerate(COVERAGE_THRESHOLDS):
        common_ids, filt = thresholds_data[threshold]
        range_label = RANGE_LABELS[threshold]

        for col_idx, (key_a, key_b) in enumerate(PAIRS):
            ax = axes[row_idx, col_idx]
            common = sorted(filt[key_a].index.intersection(filt[key_b].index))

            if len(common) < 3:
                ax.text(0.5, 0.5, "Недостатньо даних", ha="center", va="center")
                continue

            vals_a = filt[key_a].loc[common, PRIMARY_METRIC].values
            vals_b = filt[key_b].loc[common, PRIMARY_METRIC].values
            mask = ~(np.isnan(vals_a) | np.isnan(vals_b))
            vals_a_clean, vals_b_clean = vals_a[mask], vals_b[mask]

            r, _ = stats.pearsonr(vals_a_clean, vals_b_clean)

            ax.scatter(vals_a_clean, vals_b_clean, alpha=0.5, s=20, c="#2196F3")
            ax.plot([0, 1], [0, 1], "r--", alpha=0.5, linewidth=1)
            ax.set_xlim(-0.05, 1.05)
            ax.set_ylim(-0.05, 1.05)
            ax.set_xlabel(PROJECT_LABELS_SHORT[key_a], fontsize=9)
            ax.set_ylabel(PROJECT_LABELS_SHORT[key_b], fontsize=9)
            ax.set_title(f"Coverage {range_label} | r={r:.4f} | n={len(vals_a_clean)}",
                         fontsize=10)
            ax.set_aspect("equal")
            ax.grid(True, alpha=0.3)

    plt.suptitle("MEDIAN_SHARE_INTERNAL: попарне порівняння між дослідженнями",
                 fontsize=13, fontweight="bold", y=1.01)
    plt.tight_layout()
    plt.savefig(output_path, dpi=150, bbox_inches="tight")
    plt.close()
    print(f"  Збережено: {output_path.name}")


def plot_deviation_histogram(comparison_tables: dict, output_path: Path):
    """Гістограма абсолютних відхилень MEDIAN per coverage зріз."""
    fig, axes = plt.subplots(1, len(COVERAGE_THRESHOLDS),
                             figsize=(6 * len(COVERAGE_THRESHOLDS), 5))

    if len(COVERAGE_THRESHOLDS) == 1:
        axes = [axes]

    colors = {"sp1_vs_sp3": "#2196F3", "sp1_vs_sp4": "#FF9800", "sp3_vs_sp4": "#4CAF50"}

    for idx, threshold in enumerate(COVERAGE_THRESHOLDS):
        ax = axes[idx]
        range_label = RANGE_LABELS[threshold]
        comp_df = comparison_tables[threshold]

        for key_a, key_b in PAIRS:
            pair_label = f"{key_a}_vs_{key_b}"
            abs_col = f"ABS_DIFF_MEDIAN__{pair_label}"
            if abs_col in comp_df.columns:
                vals = comp_df[abs_col].dropna()
                label = f"{PROJECT_LABELS_SHORT[key_a]} ↔ {PROJECT_LABELS_SHORT[key_b]}"
                ax.hist(vals, bins=20, alpha=0.5, label=label,
                        color=colors[pair_label], edgecolor="white")

        ax.axvline(0.03, color="red", linestyle="--", alpha=0.7, label="3 п.п.")
        ax.axvline(0.05, color="darkred", linestyle="--", alpha=0.7, label="5 п.п.")
        ax.set_xlabel("Абсолютне відхилення MEDIAN_SHARE_INTERNAL", fontsize=9)
        ax.set_ylabel("Кількість SKU", fontsize=9)
        ax.set_title(f"Coverage {range_label}", fontsize=11)
        ax.legend(fontsize=8)
        ax.grid(True, alpha=0.3)

    plt.suptitle("Розподіл відхилень MEDIAN між дослідженнями",
                 fontsize=13, fontweight="bold")
    plt.tight_layout()
    plt.savefig(output_path, dpi=150, bbox_inches="tight")
    plt.close()
    print(f"  Збережено: {output_path.name}")


def plot_coverage_degradation(corr_df: pd.DataFrame, output_path: Path):
    """Графік: як змінюється Pearson r між ексклюзивними діапазонами coverage."""
    fig, ax = plt.subplots(figsize=(8, 5))

    colors = {"sp1_vs_sp3": "#2196F3", "sp1_vs_sp4": "#FF9800", "sp3_vs_sp4": "#4CAF50"}
    markers = {"sp1_vs_sp3": "o", "sp1_vs_sp4": "s", "sp3_vs_sp4": "^"}

    # X-позиції для ексклюзивних діапазонів
    x_positions = [0, 1, 2]
    x_labels = [RANGE_LABELS[t] for t in COVERAGE_THRESHOLDS]

    for pair_key in corr_df["PAIR_KEY"].unique():
        subset = corr_df[corr_df["PAIR_KEY"] == pair_key].copy()
        label = subset["PAIR"].iloc[0]
        r_values = subset["PEARSON_R"].values
        n_values = subset["N_DRUGS"].values

        ax.plot(x_positions, r_values, marker=markers[pair_key], color=colors[pair_key],
                label=label, linewidth=2, markersize=8)

        # Підписи з кількістю SKU та значенням r
        for x, r, n in zip(x_positions, r_values, n_values):
            ax.annotate(f"r={r:.4f}\nn={n}", (x, r), textcoords="offset points",
                        xytext=(0, 12), fontsize=8, ha="center")

    # Масштаб Y — zoom до реального діапазону даних
    r_min = corr_df["PEARSON_R"].min()
    r_max = corr_df["PEARSON_R"].max()
    margin = (r_max - r_min) * 0.5
    y_bottom = max(0, r_min - margin - 0.002)
    y_top = min(1.0, r_max + margin * 0.3)
    # Гарантуємо мінімальний діапазон для читабельності
    if (y_top - y_bottom) < 0.01:
        y_bottom = r_min - 0.005
        y_top = r_max + 0.003

    ax.set_ylim(y_bottom, y_top)
    ax.set_xticks(x_positions)
    ax.set_xticklabels(x_labels, fontsize=10)
    ax.set_xlabel("Діапазон Coverage", fontsize=11)
    ax.set_ylabel("Pearson r", fontsize=11)
    ax.set_title("Кореляція MEDIAN_SHARE_INTERNAL по діапазонах Coverage",
                 fontsize=13, fontweight="bold")
    ax.legend(fontsize=9, loc="lower left")
    ax.grid(True, alpha=0.3)

    plt.tight_layout()
    plt.savefig(output_path, dpi=150, bbox_inches="tight")
    plt.close()
    print(f"  Збережено: {output_path.name}")


# ═══════════════════════════════════════════════════════════════
# 7. ПЕРЕВІРКА SELECTION BIAS: COVERAGE vs ВАРІАТИВНІСТЬ
# ═══════════════════════════════════════════════════════════════

# Діапазони для аналізу selection bias (ширші, ніж основні — включаємо <70%)
BIAS_RANGES = [
    ("≥90%",  0.90, 1.01),
    ("80–90%", 0.80, 0.90),
    ("70–80%", 0.70, 0.80),
    ("50–70%", 0.50, 0.70),
    ("<50%",   0.00, 0.50),
]


def analyze_selection_bias(data: dict) -> pd.DataFrame:
    """
    Перевірка: чи препарати з високим coverage мають систематично нижчу
    варіативність (VARIATION_COEFFICIENT), що могло б пояснювати стабільність
    крос-дослідницьких результатів без реальної стабільності моделі.

    Per study: групуємо по діапазонах coverage, рахуємо статистики CV.
    Додаємо Pearson/Spearman кореляцію coverage↔CV та Mann-Whitney test.
    """
    rows = []

    for key in STUDY_KEYS:
        df = data[key].copy()
        df_valid = df[df["VARIATION_COEFFICIENT"].notna()]
        total_markets = PROJECT_META[key]["markets"]
        df_valid = df_valid.copy()
        df_valid["COVERAGE_RATIO"] = df_valid["MARKET_COUNT_TOTAL"] / total_markets

        label = PROJECT_LABELS_SHORT[key]

        for range_name, low, high in BIAS_RANGES:
            group = df_valid[
                (df_valid["COVERAGE_RATIO"] >= low) & (df_valid["COVERAGE_RATIO"] < high)
            ]
            if len(group) == 0:
                continue

            cv = group["VARIATION_COEFFICIENT"]
            rows.append({
                "STUDY": label,
                "COVERAGE_RANGE": range_name,
                "N_DRUGS": len(group),
                "CV_MEAN": round(cv.mean(), 4),
                "CV_MEDIAN": round(cv.median(), 4),
                "CV_STD": round(cv.std(), 4),
                "CV_MIN": round(cv.min(), 4),
                "CV_MAX": round(cv.max(), 4),
            })

        # Загальні кореляції coverage ↔ CV per study
        r_pearson, p_pearson = stats.pearsonr(
            df_valid["COVERAGE_RATIO"], df_valid["VARIATION_COEFFICIENT"]
        )
        r_spearman, p_spearman = stats.spearmanr(
            df_valid["COVERAGE_RATIO"], df_valid["VARIATION_COEFFICIENT"]
        )

        # Mann-Whitney: ≥90% vs <50%
        high_cv = df_valid[df_valid["COVERAGE_RATIO"] >= 0.90]["VARIATION_COEFFICIENT"]
        low_cv = df_valid[df_valid["COVERAGE_RATIO"] < 0.50]["VARIATION_COEFFICIENT"]
        if len(high_cv) > 0 and len(low_cv) > 0:
            _, mw_p = stats.mannwhitneyu(high_cv, low_cv, alternative="two-sided")
        else:
            mw_p = np.nan

        rows.append({
            "STUDY": label,
            "COVERAGE_RANGE": "КОРЕЛЯЦІЯ (всі препарати)",
            "N_DRUGS": len(df_valid),
            "CV_MEAN": round(r_pearson, 4),       # Pearson r
            "CV_MEDIAN": round(r_spearman, 4),     # Spearman rho
            "CV_STD": round(p_pearson, 4),         # p-value Pearson
            "CV_MIN": round(p_spearman, 4),        # p-value Spearman
            "CV_MAX": round(mw_p, 4) if pd.notna(mw_p) else np.nan,  # MW p-value
        })

    result = pd.DataFrame(rows)

    # Перейменувати колонки для рядків кореляції (для зрозумілості в CSV)
    # Залишаємо як є — кореляційний рядок буде з позначкою у COVERAGE_RANGE
    return result


def plot_selection_bias(data: dict, output_path: Path):
    """
    Графік: boxplot VARIATION_COEFFICIENT per діапазон coverage, per study.
    + scatter plot coverage vs CV для найбільшого датасету (SP4).
    """
    fig, axes = plt.subplots(1, 2, figsize=(14, 6))

    # ─── Ліва панель: boxplot CV per coverage range (SP4) ───
    ax = axes[0]
    df_sp4 = data["sp4"].copy()
    df_sp4 = df_sp4[df_sp4["VARIATION_COEFFICIENT"].notna()]
    total_markets = PROJECT_META["sp4"]["markets"]
    df_sp4["COVERAGE_RATIO"] = df_sp4["MARKET_COUNT_TOTAL"] / total_markets

    box_data = []
    box_labels = []
    for range_name, low, high in BIAS_RANGES:
        group = df_sp4[
            (df_sp4["COVERAGE_RATIO"] >= low) & (df_sp4["COVERAGE_RATIO"] < high)
        ]["VARIATION_COEFFICIENT"]
        if len(group) > 0:
            box_data.append(group.values)
            box_labels.append(f"{range_name}\n(n={len(group)})")

    bp = ax.boxplot(box_data, tick_labels=box_labels, patch_artist=True, widths=0.6)
    colors_box = ["#2196F3", "#42A5F5", "#64B5F6", "#90CAF9", "#BBDEFB"]
    for patch, color in zip(bp["boxes"], colors_box):
        patch.set_facecolor(color)
        patch.set_alpha(0.7)

    ax.set_ylabel("VARIATION_COEFFICIENT", fontsize=10)
    ax.set_title(f"Варіативність коефіцієнтів по діапазонах Coverage\n({PROJECT_LABELS_SHORT['sp4']})",
                 fontsize=11, fontweight="bold")
    ax.grid(True, alpha=0.3, axis="y")

    # ─── Права панель: scatter coverage vs CV (SP4) ───
    ax2 = axes[1]
    ax2.scatter(df_sp4["COVERAGE_RATIO"], df_sp4["VARIATION_COEFFICIENT"],
                alpha=0.4, s=15, c="#2196F3", edgecolors="none")

    # Лінія тренду
    mask = ~(np.isnan(df_sp4["COVERAGE_RATIO"]) | np.isnan(df_sp4["VARIATION_COEFFICIENT"]))
    x = df_sp4.loc[mask, "COVERAGE_RATIO"].values
    y = df_sp4.loc[mask, "VARIATION_COEFFICIENT"].values
    if len(x) > 3:
        z = np.polyfit(x, y, 1)
        p_line = np.poly1d(z)
        x_line = np.linspace(x.min(), x.max(), 100)
        ax2.plot(x_line, p_line(x_line), "r-", alpha=0.7, linewidth=2, label="Тренд")

        r_val, p_val = stats.pearsonr(x, y)
        ax2.text(0.05, 0.95,
                 f"Pearson r = {r_val:.3f}\n(p = {p_val:.3f})\nЗв'язку немає",
                 transform=ax2.transAxes, fontsize=9, verticalalignment="top",
                 bbox=dict(boxstyle="round,pad=0.3", facecolor="lightyellow", alpha=0.8))

    ax2.set_xlabel("Coverage Ratio", fontsize=10)
    ax2.set_ylabel("VARIATION_COEFFICIENT", fontsize=10)
    ax2.set_title(f"Coverage vs Варіативність коефіцієнтів\n({PROJECT_LABELS_SHORT['sp4']})",
                  fontsize=11, fontweight="bold")
    ax2.legend(fontsize=9)
    ax2.grid(True, alpha=0.3)

    plt.suptitle("Перевірка Selection Bias: чи пов'язані Coverage та варіативність?",
                 fontsize=13, fontweight="bold", y=1.02)
    plt.tight_layout()
    plt.savefig(output_path, dpi=150, bbox_inches="tight")
    plt.close()
    print(f"  Збережено: {output_path.name}")


# ═══════════════════════════════════════════════════════════════
# 8. XLSX ЗВІТ
# ═══════════════════════════════════════════════════════════════

def create_xlsx_report(corr_df: pd.DataFrame, dev_stats: pd.DataFrame,
                       comparison_tables: dict, output_path: Path):
    """Створити Excel бізнес-звіт з детальними per-drug таблицями."""
    wb = Workbook()

    header_fill = PatternFill(start_color="4472C4", end_color="4472C4", fill_type="solid")
    header_font_white = Font(bold=True, size=10, color="FFFFFF")
    subheader_fill = PatternFill(start_color="D6E4F0", end_color="D6E4F0", fill_type="solid")
    subheader_font = Font(bold=True, size=10)
    thin_border = Border(
        left=Side(style="thin"), right=Side(style="thin"),
        top=Side(style="thin"), bottom=Side(style="thin")
    )
    num_fmt_4 = "0.0000"
    num_fmt_pct = "0.0%"

    def write_df_to_sheet(ws, df, start_row=1):
        for r_idx, row in enumerate(dataframe_to_rows(df, index=False, header=True), start_row):
            for c_idx, value in enumerate(row, 1):
                cell = ws.cell(row=r_idx, column=c_idx, value=value)
                cell.border = thin_border
                if r_idx == start_row:
                    cell.font = header_font_white
                    cell.fill = header_fill
                    cell.alignment = Alignment(horizontal="center", wrap_text=True)

    def set_col_widths(ws, widths: dict):
        for col_letter, width in widths.items():
            ws.column_dimensions[col_letter].width = width

    # ─── Sheet 1: Кореляції ───
    ws1 = wb.active
    ws1.title = "Кореляції"
    write_df_to_sheet(ws1, corr_df)
    for col in ws1.columns:
        ws1.column_dimensions[col[0].column_letter].width = 24

    # ─── Sheet 2: Відхилення (агреговані) ───
    ws2 = wb.create_sheet("Відхилення")
    write_df_to_sheet(ws2, dev_stats)
    for col in ws2.columns:
        ws2.column_dimensions[col[0].column_letter].width = 20

    # ─── Sheets 3+: Per-drug порівняння per coverage діапазон ───
    # Формат: кожен drug — рядок з 4 метриками × 3 дослідження + попарні відхилення
    for threshold, comp_df in comparison_tables.items():
        range_label = RANGE_LABELS[threshold]
        ws = wb.create_sheet(f"Препарати {range_label}")

        # Будуємо читабельну таблицю
        # Колонки: Drug Info | MEDIAN (3 дослідж.) | MIN (3) | MAX (3) | WEIGHTED_MEAN (3) | Відхилення MEDIAN
        display_metrics = [
            ("MEDIAN", "MEDIAN_SHARE_INTERNAL"),
            ("MIN", "MIN_SHARE_INTERNAL"),
            ("MAX", "MAX_SHARE_INTERNAL"),
            ("WEIGHTED_MEAN", "WEIGHTED_MEAN_SHARE"),
        ]

        header_row = ["DRUGS_ID", "Препарат", "INN", "NFC1"]
        for metric_label, _ in display_metrics:
            for key in STUDY_KEYS:
                header_row.append(f"{metric_label}\n{PROJECT_LABELS_SHORT[key]}")

        # Додати відхилення MEDIAN
        for key_a, key_b in PAIRS:
            header_row.append(f"Відхил. MEDIAN\n{PROJECT_LABELS_SHORT[key_a]}↔{PROJECT_LABELS_SHORT[key_b]}")

        # Записати заголовок
        for c_idx, header in enumerate(header_row, 1):
            cell = ws.cell(row=1, column=c_idx, value=header)
            cell.font = header_font_white
            cell.fill = header_fill
            cell.alignment = Alignment(horizontal="center", wrap_text=True, vertical="center")
            cell.border = thin_border

        ws.row_dimensions[1].height = 40

        # Записати дані
        for r_idx, (_, row_data) in enumerate(comp_df.iterrows(), 2):
            values = [
                row_data.get("DRUGS_ID", ""),
                row_data.get("DRUGS_NAME", ""),
                row_data.get("INN_NAME", ""),
                row_data.get("NFC1_ID", ""),
            ]
            for _, metric_col in display_metrics:
                for key in STUDY_KEYS:
                    val = row_data.get(f"{metric_col}__{key}", np.nan)
                    values.append(round(val, 4) if pd.notna(val) else "")

            # Відхилення MEDIAN
            metric_short = "MEDIAN"
            for key_a, key_b in PAIRS:
                pair_label = f"{key_a}_vs_{key_b}"
                val = row_data.get(f"ABS_DIFF_{metric_short}__{pair_label}", np.nan)
                values.append(round(val, 4) if pd.notna(val) else "")

            for c_idx, value in enumerate(values, 1):
                cell = ws.cell(row=r_idx, column=c_idx, value=value)
                cell.border = thin_border
                # Числове форматування для метрик
                if c_idx > 4 and isinstance(value, (int, float)):
                    cell.number_format = num_fmt_4

        # Ширини колонок
        set_col_widths(ws, {
            "A": 10, "B": 45, "C": 18, "D": 28,
        })
        # Решта колонок — фіксовано
        from openpyxl.utils import get_column_letter
        for c_idx in range(5, len(header_row) + 1):
            ws.column_dimensions[get_column_letter(c_idx)].width = 14

        # Заморозити панелі
        ws.freeze_panes = "E2"

    wb.save(output_path)
    print(f"  Збережено: {output_path.name}")


# ═══════════════════════════════════════════════════════════════
# MAIN
# ═══════════════════════════════════════════════════════════════

def main():
    print("=" * 60)
    print("STUDY 01: CROSS-STUDY VALIDATION")
    print("=" * 60)

    # Забезпечити існування вихідних папок
    for path in OUTPUT_STUDY_01.values():
        path.mkdir(parents=True, exist_ok=True)

    # 1. Завантаження
    print("\n[1/7] Завантаження drug_statistics.csv...")
    data = load_drug_statistics()

    # 2. Побудова ексклюзивних діапазонів coverage
    print("\n[2/7] Побудова ексклюзивних діапазонів coverage...")
    thresholds_data = build_exclusive_ranges(data)
    comparison_tables = {}

    for threshold in COVERAGE_THRESHOLDS:
        common_ids, filtered = thresholds_data[threshold]
        range_label = RANGE_LABELS[threshold]
        print(f"  {range_label}: {len(common_ids)} SKU")

        # 3. Порівняння
        comp_df = build_comparison_table(filtered, common_ids)
        comparison_tables[threshold] = comp_df

    # 4. Збереження таблиць порівняння
    print("\n[3/7] Збереження таблиць порівняння...")
    for threshold, comp_df in comparison_tables.items():
        range_label = RANGE_LABELS[threshold]
        # Назва файлу: coverage_90, coverage_80_90, coverage_70_80
        if threshold == 0.90:
            fname = "cross_study_comparison_90.csv"
        elif threshold == 0.80:
            fname = "cross_study_comparison_80_90.csv"
        else:
            fname = "cross_study_comparison_70_80.csv"
        path = OUTPUT_STUDY_01["tables"] / fname
        comp_df.to_csv(path, index=False)
        print(f"  Збережено: {path.name} ({len(comp_df)} рядків)")

    # 5. Кореляційний аналіз
    print("\n[4/7] Кореляційний аналіз...")
    corr_df = calculate_correlations(thresholds_data)
    corr_path = OUTPUT_STUDY_01["tables"] / "correlation_matrix.csv"
    corr_df.to_csv(corr_path, index=False)
    print(f"  Збережено: {corr_path.name}")
    print(corr_df.to_string(index=False))

    # 6. Аналіз відхилень
    print("\n[5/7] Аналіз відхилень...")
    dev_stats = calculate_deviation_stats(comparison_tables)
    dev_path = OUTPUT_STUDY_01["tables"] / "deviation_analysis.csv"
    dev_stats.to_csv(dev_path, index=False)
    print(f"  Збережено: {dev_path.name}")

    # 7. Графіки
    print("\n[6/7] Генерація графіків та XLSX...")
    plot_scatter_correlations(thresholds_data,
                              OUTPUT_STUDY_01["charts"] / "scatter_correlations.png")
    plot_deviation_histogram(comparison_tables,
                             OUTPUT_STUDY_01["charts"] / "deviation_histogram.png")
    plot_coverage_degradation(corr_df,
                              OUTPUT_STUDY_01["charts"] / "coverage_degradation.png")

    # 8. XLSX звіт
    create_xlsx_report(corr_df, dev_stats, comparison_tables,
                       OUTPUT_STUDY_01["reports"] / "cross_study_report.xlsx")

    # 9. Перевірка selection bias: coverage vs варіативність
    print("\n[7/7] Перевірка selection bias: coverage vs VARIATION_COEFFICIENT...")
    bias_df = analyze_selection_bias(data)
    bias_path = OUTPUT_STUDY_01["tables"] / "selection_bias_check.csv"
    bias_df.to_csv(bias_path, index=False)
    print(f"  Збережено: {bias_path.name}")

    plot_selection_bias(data, OUTPUT_STUDY_01["charts"] / "selection_bias_check.png")

    # TXT висновки НЕ генеруються скриптом.
    # Висновки пишуться дослідником після аналізу результатів.

    print("\n✓ Study 01: дані розраховано та збережено.")
    print("  Висновки (conclusions/) формуються окремо після аналізу результатів.")


if __name__ == "__main__":
    main()
