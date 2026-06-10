"""
Study 03 | Methods Research: UNIMODAL
Script 02: Аналіз оцінювачів

Мета:
  Порівняти три оцінювачі коефіцієнта субституції для 276 UNIMODAL препаратів:
    MEDIAN  — медіана (поточний кандидат)
    TRIM5   — trimmed mean, обрізка 5% з кожного боку
    TRIM10  — trimmed mean, обрізка 10% з кожного боку

  Критерій вибору: найменший bootstrap STD (стабільність оцінки між вибірками ринків).

  Три виміри аналізу:
    1. Bootstrap-стабільність: 100 разів × 80% ринків → STD per оцінювач
    2. MAE між оцінювачами: чи вони практично еквівалентні (< 0.02)?
    3. Чутливість до викидів: наскільки медіана змінюється при видаленні 5% крайніх?

Вхід:
  data/unimodal_dataset.csv  ← Script 01

Вихід:
  data/unimodal_analysis.csv
  results/reports/unimodal_validation.xlsx
  results/charts/02_estimator_comparison.png
  results/charts/02_distributions_examples.png
  results/UNIMODAL_METHOD.md

Запуск:
  /opt/miniconda3/envs/proxima/bin/python \
      .../methods_research/unimodal/scripts/02_analyze_estimators.py
"""

import sys
import math
from pathlib import Path

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from scipy.stats import trim_mean, gaussian_kde
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter

# ═══════════════════════════════════════════════════════════════
# ШЛЯХИ
# ═══════════════════════════════════════════════════════════════

BASE_DIR = Path(__file__).resolve().parents[1]   # methods_research/unimodal/
sys.path.insert(0, str(BASE_DIR))

from config.parameters import (
    RANDOM_SEED,
    TRIM_FRACS,
    MIN_MARKETS_FOR_TRIMMING,
    BOOTSTRAP_N,
    BOOTSTRAP_FRAC,
    MIN_MARKETS_FOR_BOOTSTRAP,
    COEF_STD_HIGH_THRESH,
    COEF_STD_MEDIUM_THRESH,
    OUTLIER_TRIM_FRAC,
    MEDIAN_WIN_THRESHOLD,
    MAE_EQUIVALENCE_THRESH,
    OUTLIER_SENSITIVITY_THRESH,
    HIST_BINS,
    KDE_POINTS,
    KDE_BANDWIDTH,
    N_EXAMPLES,
    CHART_COLS,
)

DATA_DIR    = BASE_DIR / "data"
CHARTS_DIR  = BASE_DIR / "results" / "charts"
REPORTS_DIR = BASE_DIR / "results" / "reports"
RESULTS_DIR = BASE_DIR / "results"

INPUT_FILE  = DATA_DIR / "unimodal_dataset.csv"
OUTPUT_CSV  = DATA_DIR / "unimodal_analysis.csv"
OUTPUT_XLSX = REPORTS_DIR / "unimodal_validation.xlsx"
OUTPUT_MD   = RESULTS_DIR / "UNIMODAL_METHOD.md"

RNG = np.random.default_rng(RANDOM_SEED)

# ═══════════════════════════════════════════════════════════════
# ОЦІНЮВАЧІ: назви та кольори
# ═══════════════════════════════════════════════════════════════

ESTIMATORS = ["MEDIAN"] + [f"TRIM{int(tf * 100)}" for tf in TRIM_FRACS]
# → ["MEDIAN", "TRIM5", "TRIM10"]

ESTIMATOR_COLORS = {
    "MEDIAN": "#4C72B0",   # синій
    "TRIM5":  "#DD8452",   # помаранчевий
    "TRIM10": "#55A868",   # зелений
}


# ════════════════════════════════════════════════════════════════════════════════
# АНАЛІЗ PER SKU
# ════════════════════════════════════════════════════════════════════════════════

def compute_estimators(values: np.ndarray) -> dict:
    """Обчислити значення всіх оцінювачів для масиву SHARE_INTERNAL."""
    n = len(values)
    result = {"MEDIAN": float(np.median(values))}
    for tf in TRIM_FRACS:
        key = f"TRIM{int(tf * 100)}"
        if n >= MIN_MARKETS_FOR_TRIMMING:
            result[key] = float(trim_mean(values, tf))
        else:
            result[key] = result["MEDIAN"]   # fallback при малій N
    return result


def bootstrap_stability(values: np.ndarray, rng: np.random.Generator) -> dict:
    """
    Bootstrap STD для кожного оцінювача.
    n_boot=BOOTSTRAP_N разів: вибірка BOOTSTRAP_FRAC×N ринків → STD оцінок.
    """
    n = len(values)
    if n < MIN_MARKETS_FOR_BOOTSTRAP:
        return {f"{est}_STD": np.nan for est in ESTIMATORS}

    k = max(int(n * BOOTSTRAP_FRAC), 2)
    boot: dict = {est: [] for est in ESTIMATORS}

    for _ in range(BOOTSTRAP_N):
        sample = rng.choice(values, size=k, replace=False)
        boot["MEDIAN"].append(np.median(sample))
        for tf in TRIM_FRACS:
            key = f"TRIM{int(tf * 100)}"
            if len(sample) >= MIN_MARKETS_FOR_TRIMMING:
                boot[key].append(float(trim_mean(sample, tf)))
            else:
                boot[key].append(np.median(sample))

    return {
        f"{est}_STD": float(np.std(boot[est], ddof=1))
        for est in ESTIMATORS
    }


def outlier_sensitivity(values: np.ndarray) -> float:
    """
    Δ = |median(всі ринки) − median(без OUTLIER_TRIM_FRAC% крайніх з кожного боку)|
    Мала Δ → розподіл стійкий до викидів.
    """
    n = len(values)
    k = max(int(n * OUTLIER_TRIM_FRAC), 1)
    trimmed = np.sort(values)[k: n - k]
    if len(trimmed) < 2:
        return 0.0
    return float(abs(np.median(values) - np.median(trimmed)))


def classify_stability(best_std: float) -> str:
    if np.isnan(best_std):
        return "UNKNOWN"
    if best_std < COEF_STD_HIGH_THRESH:
        return "HIGH"
    if best_std < COEF_STD_MEDIUM_THRESH:
        return "MEDIUM"
    return "LOW"


def analyze_sku(drugs_id: str, group: pd.DataFrame) -> dict:
    """Повний аналіз одного SKU: оцінювачі + bootstrap + чутливість."""
    values = group["SHARE_INTERNAL"].dropna().values
    n = len(values)
    meta = group.iloc[0]

    est_vals  = compute_estimators(values)
    boot_stds = bootstrap_stability(values, RNG)
    sens      = outlier_sensitivity(values)

    # Найкращий оцінювач = мінімальний bootstrap STD
    stds = {est: boot_stds.get(f"{est}_STD", np.nan) for est in ESTIMATORS}
    valid = {k: v for k, v in stds.items() if not np.isnan(v)}
    best_est = min(valid, key=valid.get) if valid else "MEDIAN"
    best_std = valid.get(best_est, np.nan)

    trim5_key  = f"TRIM{int(TRIM_FRACS[0] * 100)}"
    trim10_key = f"TRIM{int(TRIM_FRACS[1] * 100)}"

    row = {
        "DRUGS_ID":         drugs_id,
        "DRUGS_NAME":       meta.get("DRUGS_NAME", ""),
        "INN_NAME":         meta.get("INN_NAME", ""),
        "N_MARKETS":        n,
        "FINAL_IQR":        round(float(meta.get("FINAL_IQR", np.nan)), 4),
        "CONFIDENCE_LEVEL": meta.get("CONFIDENCE_LEVEL", ""),
    }

    for est in ESTIMATORS:
        row[est] = round(est_vals[est], 4)

    for est in ESTIMATORS:
        v = boot_stds.get(f"{est}_STD", np.nan)
        row[f"{est}_STD"] = round(v, 4) if not np.isnan(v) else np.nan

    row["BEST_ESTIMATOR"]          = best_est
    row["RECOMMENDED_COEF"]        = round(est_vals[best_est], 4)
    row[f"DIFF_MEDIAN_{trim5_key}"]  = round(abs(est_vals["MEDIAN"] - est_vals[trim5_key]), 4)
    row[f"DIFF_MEDIAN_{trim10_key}"] = round(abs(est_vals["MEDIAN"] - est_vals[trim10_key]), 4)
    row["OUTLIER_SENSITIVITY"]     = round(sens, 4)
    row["COEF_STABILITY"]          = classify_stability(best_std)

    return row


# ════════════════════════════════════════════════════════════════════════════════
# АГРЕГОВАНИЙ АНАЛІЗ + РІШЕННЯ
# ════════════════════════════════════════════════════════════════════════════════

def aggregate_analysis(df: pd.DataFrame) -> dict:
    """Агрегована статистика по всіх 276 SKU та фінальне рішення."""
    n_total    = len(df)
    win_counts = df["BEST_ESTIMATOR"].value_counts().to_dict()

    trim5_key  = f"TRIM{int(TRIM_FRACS[0] * 100)}"
    trim10_key = f"TRIM{int(TRIM_FRACS[1] * 100)}"

    mae_trim5  = float(df[f"DIFF_MEDIAN_{trim5_key}"].mean())
    mae_trim10 = float(df[f"DIFF_MEDIAN_{trim10_key}"].mean())

    pct_median = win_counts.get("MEDIAN", 0) / n_total

    # ── Логіка рішення ─────────────────────────────────────────
    if pct_median >= MEDIAN_WIN_THRESHOLD:
        decision  = "MEDIAN"
        rationale = (
            f"Медіана має найменший bootstrap STD у {win_counts.get('MEDIAN', 0)} "
            f"з {n_total} SKU ({pct_median * 100:.1f}% ≥ порогу {MEDIAN_WIN_THRESHOLD * 100:.0f}%). "
            f"Рекомендується медіана як найстабільніший та найпростіший оцінювач."
        )
    elif mae_trim5 < MAE_EQUIVALENCE_THRESH:
        decision  = "MEDIAN"
        rationale = (
            f"MAE між MEDIAN і {trim5_key} = {mae_trim5:.4f} < порогу {MAE_EQUIVALENCE_THRESH}. "
            f"Оцінювачі практично еквівалентні → обираємо медіану за замовчуванням "
            f"(простіша, стандартна для робастної статистики)."
        )
    else:
        trim_winner = max(
            [trim5_key, trim10_key],
            key=lambda t: win_counts.get(t, 0),
        )
        decision  = trim_winner
        rationale = (
            f"Медіана виграє лише у {pct_median * 100:.1f}% SKU "
            f"(< порогу {MEDIAN_WIN_THRESHOLD * 100:.0f}%). "
            f"MAE = {mae_trim5:.4f} ≥ {MAE_EQUIVALENCE_THRESH}. "
            f"{trim_winner} демонструє кращу стабільність."
        )

    stability   = df["COEF_STABILITY"].value_counts().to_dict()
    sens_ok_pct = float((df["OUTLIER_SENSITIVITY"] < OUTLIER_SENSITIVITY_THRESH).mean() * 100)

    return {
        "n_total":            n_total,
        "win_counts":         win_counts,
        "pct_median":         pct_median,
        "mae_trim5":          mae_trim5,
        "mae_trim10":         mae_trim10,
        "decision":           decision,
        "rationale":          rationale,
        "stability":          stability,
        "sens_ok_pct":        sens_ok_pct,
        "median_std_median":  float(df["MEDIAN_STD"].median()),
        "trim5_key":          trim5_key,
        "trim10_key":         trim10_key,
    }


# ════════════════════════════════════════════════════════════════════════════════
# ГРАФІКИ
# ════════════════════════════════════════════════════════════════════════════════

def make_estimator_comparison_chart(df: pd.DataFrame, agg: dict) -> None:
    """
    2×2 сітка:
      [0,0] Scatter MEDIAN vs TRIM5 (per SKU)
      [0,1] Scatter MEDIAN vs TRIM10 (per SKU)
      [1,0] Гістограма |MEDIAN − TRIM5|
      [1,1] Box plot bootstrap STD per оцінювач
    """
    t5, t10 = agg["trim5_key"], agg["trim10_key"]
    fig, axes = plt.subplots(2, 2, figsize=(13, 10))

    # ── Scatter MEDIAN vs TRIM5 ──────────────────────────────────
    ax = axes[0, 0]
    ax.scatter(df["MEDIAN"], df[t5], alpha=0.35, s=18,
               color=ESTIMATOR_COLORS[t5], edgecolors="none")
    ax.plot([0, 1], [0, 1], "k--", lw=0.8, alpha=0.5, label="y = x")
    ax.set_xlabel("MEDIAN", fontsize=10)
    ax.set_ylabel(t5, fontsize=10)
    ax.set_title(f"MEDIAN vs {t5}  (MAE = {agg['mae_trim5']:.4f})", fontsize=10)
    ax.set_xlim(0, 1); ax.set_ylim(0, 1)
    ax.spines[["top", "right"]].set_visible(False)

    # ── Scatter MEDIAN vs TRIM10 ─────────────────────────────────
    ax = axes[0, 1]
    ax.scatter(df["MEDIAN"], df[t10], alpha=0.35, s=18,
               color=ESTIMATOR_COLORS[t10], edgecolors="none")
    ax.plot([0, 1], [0, 1], "k--", lw=0.8, alpha=0.5)
    ax.set_xlabel("MEDIAN", fontsize=10)
    ax.set_ylabel(t10, fontsize=10)
    ax.set_title(f"MEDIAN vs {t10}  (MAE = {agg['mae_trim10']:.4f})", fontsize=10)
    ax.set_xlim(0, 1); ax.set_ylim(0, 1)
    ax.spines[["top", "right"]].set_visible(False)

    # ── Histogram |MEDIAN − TRIM5| ───────────────────────────────
    ax = axes[1, 0]
    diffs = df[f"DIFF_MEDIAN_{t5}"]
    ax.hist(diffs, bins=40, color=ESTIMATOR_COLORS[t5], alpha=0.72, edgecolor="white")
    ax.axvline(MAE_EQUIVALENCE_THRESH, color="#C44E52", lw=1.8, ls="--",
               label=f"Поріг еквівалентності = {MAE_EQUIVALENCE_THRESH}")
    ax.set_xlabel(f"|MEDIAN − {t5}|", fontsize=10)
    ax.set_ylabel("SKU", fontsize=10)
    ax.set_title(
        f"Різниця між оцінювачами\nmedian diff = {diffs.median():.4f}  "
        f"max = {diffs.max():.4f}", fontsize=10,
    )
    ax.legend(fontsize=8)
    ax.spines[["top", "right"]].set_visible(False)

    # ── Box plot bootstrap STD ───────────────────────────────────
    ax = axes[1, 1]
    std_data, std_labels = [], []
    for est in ESTIMATORS:
        vals = df[f"{est}_STD"].dropna().values
        if len(vals):
            std_data.append(vals)
            std_labels.append(est)

    bp = ax.boxplot(std_data, tick_labels=std_labels, patch_artist=True,
                    medianprops=dict(color="black", linewidth=2))
    for patch, lbl in zip(bp["boxes"], std_labels):
        patch.set_facecolor(ESTIMATOR_COLORS.get(lbl, "gray"))
        patch.set_alpha(0.72)

    ax.axhline(COEF_STD_HIGH_THRESH, color="#C44E52", lw=1.5, ls="--",
               label=f"HIGH поріг = {COEF_STD_HIGH_THRESH}")
    ax.set_ylabel("Bootstrap STD", fontsize=10)
    ax.set_title("Стабільність оцінювачів\n(менший STD = стабільніший)", fontsize=10)
    ax.legend(fontsize=8)
    ax.spines[["top", "right"]].set_visible(False)

    fig.suptitle(
        f"UNIMODAL — Порівняння оцінювачів (Script 02)\n"
        f"Рекомендовано: {agg['decision']}  |  "
        f"MAE(MEDIAN vs {t5}) = {agg['mae_trim5']:.4f}",
        fontsize=11, fontweight="bold", y=1.01,
    )
    plt.tight_layout()
    out = CHARTS_DIR / "02_estimator_comparison.png"
    fig.savefig(out, dpi=150, bbox_inches="tight")
    plt.close(fig)
    print(f"  [OK] {out.name}")


def make_distributions_examples(df: pd.DataFrame, raw_df: pd.DataFrame, agg: dict) -> None:
    """
    N_EXAMPLES панелей: гістограма + KDE + вертикальні лінії для кожного оцінювача.
    Переможець — суцільна товста лінія, альтернативи — пунктир тонший.
    Відбір: по 2 приклади з кожного IQR-діапазону (різноманіття).
    """
    t5, t10 = agg["trim5_key"], agg["trim10_key"]

    # ── Відбір прикладів ──────────────────────────────────────────
    examples, used_ids = [], set()
    iqr_ranges = [(0.00, 0.05), (0.05, 0.10), (0.10, 0.15), (0.15, 0.20)]
    for low, high in iqr_ranges:
        pool = df[
            (df["FINAL_IQR"] >= low) & (df["FINAL_IQR"] < high) &
            (~df["DRUGS_ID"].isin(used_ids))
        ].sort_values("N_MARKETS", ascending=False)
        for _, row in pool.head(2).iterrows():
            examples.append(row)
            used_ids.add(row["DRUGS_ID"])
            if len(examples) >= N_EXAMPLES:
                break
        if len(examples) >= N_EXAMPLES:
            break

    # Дозаповнення до N_EXAMPLES
    for _, row in df[~df["DRUGS_ID"].isin(used_ids)].iterrows():
        if len(examples) >= N_EXAMPLES:
            break
        examples.append(row)

    n = len(examples)
    n_cols = CHART_COLS
    n_rows = math.ceil(n / n_cols)
    grouped = raw_df.groupby("DRUGS_ID")["SHARE_INTERNAL"].apply(np.array)

    fig, axes = plt.subplots(n_rows, n_cols,
                             figsize=(n_cols * 4.2, n_rows * 3.5 + 1.0))
    axes = np.array(axes).reshape(-1)

    for i, row in enumerate(examples):
        ax = axes[i]
        vals = grouped.get(row["DRUGS_ID"], np.array([]))

        # Гістограма (сіра, нейтральна)
        ax.hist(vals, bins=HIST_BINS, color="#BBBBBB", alpha=0.55,
                edgecolor="white", linewidth=0.3)

        # KDE overlay
        if len(vals) >= 5:
            try:
                kde = gaussian_kde(vals, bw_method=KDE_BANDWIDTH)
                x_g = np.linspace(0, 1, KDE_POINTS)
                scale = len(vals) * (1.0 / HIST_BINS)
                ax.plot(x_g, kde(x_g) * scale,
                        color="#444444", lw=0.9, alpha=0.45)
            except Exception:
                pass

        # Вертикальні лінії оцінювачів
        best = row["BEST_ESTIMATOR"]
        for est_name, col_name in [("MEDIAN", "MEDIAN"), (t5, t5), (t10, t10)]:
            val = row.get(col_name)
            if val is None or (isinstance(val, float) and np.isnan(val)):
                continue
            is_winner = (est_name == best)
            ax.axvline(
                float(val),
                color=ESTIMATOR_COLORS.get(est_name, "gray"),
                linewidth=2.5 if is_winner else 1.2,
                linestyle="-" if is_winner else "--",
                alpha=0.95, zorder=7,
            )

        inn  = row["INN_NAME"]
        n_m  = int(row["N_MARKETS"])
        iqr  = float(row["FINAL_IQR"])
        coef = float(row["RECOMMENDED_COEF"])

        ax.set_title(
            f"{inn}  N={n_m}\nIQR={iqr:.3f} | {best}={coef:.3f}",
            fontsize=6.5, pad=2, loc="left",
        )
        ax.set_xlim(0, 1)
        ax.tick_params(labelsize=6)
        ax.set_xlabel("SHARE_INTERNAL", fontsize=6)
        ax.set_ylabel("Ринки", fontsize=6)
        ax.spines[["top", "right"]].set_visible(False)

    for j in range(n, len(axes)):
        axes[j].set_visible(False)

    # Figure legend
    handles = [
        Line2D([0], [0], color=ESTIMATOR_COLORS["MEDIAN"], lw=2.5,
               label="MEDIAN  (суцільна = переможець)"),
        Line2D([0], [0], color=ESTIMATOR_COLORS[t5],  lw=1.2, ls="--", label=t5),
        Line2D([0], [0], color=ESTIMATOR_COLORS[t10], lw=1.2, ls="--", label=t10),
        Line2D([0], [0], color="#444444", lw=0.9, alpha=0.45, label="KDE (Silverman)"),
    ]
    fig.legend(handles=handles, loc="lower center", ncol=4, fontsize=8,
               frameon=True, bbox_to_anchor=(0.5, -0.01))

    fig.suptitle(
        "UNIMODAL — Приклади розподілів з оцінювачами (Script 02)\n"
        "По 2 приклади з кожного IQR-діапазону | "
        "Суцільна лінія = переможець | Пунктир = альтернатива",
        fontsize=9.5, fontweight="bold", y=1.01,
    )
    plt.tight_layout(rect=[0, 0.04, 1, 1])
    out = CHARTS_DIR / "02_distributions_examples.png"
    fig.savefig(out, dpi=150, bbox_inches="tight")
    plt.close(fig)
    print(f"  [OK] {out.name}")


# ════════════════════════════════════════════════════════════════════════════════
# XLSX ЗВІТ
# ════════════════════════════════════════════════════════════════════════════════

def save_xlsx(df: pd.DataFrame, agg: dict) -> None:
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    t5, t10 = agg["trim5_key"], agg["trim10_key"]

    wb = Workbook()
    hdr_fill = PatternFill("solid", fgColor="2F4F7F")
    hdr_font = Font(bold=True, color="FFFFFF", size=10)
    alt_fill = PatternFill("solid", fgColor="F0F4F8")

    def write_header(ws, cols):
        ws.append(cols)
        for cell in ws[1]:
            cell.font = hdr_font
            cell.fill = hdr_fill
            cell.alignment = Alignment(horizontal="center")

    # ── Лист 1: Analysis ────────────────────────────────────────
    ws1 = wb.active
    ws1.title = "Analysis"
    cols = [
        "DRUGS_ID", "INN_NAME", "N_MARKETS", "FINAL_IQR", "CONFIDENCE_LEVEL",
        "MEDIAN", "MEDIAN_STD",
        t5, f"{t5}_STD",
        t10, f"{t10}_STD",
        "BEST_ESTIMATOR", "RECOMMENDED_COEF",
        f"DIFF_MEDIAN_{t5}", f"DIFF_MEDIAN_{t10}",
        "OUTLIER_SENSITIVITY", "COEF_STABILITY",
    ]
    write_header(ws1, cols)

    for i, (_, row) in enumerate(df.iterrows()):
        ws1.append([row.get(c, "") for c in cols])
        if i % 2 == 1:
            for cell in ws1[ws1.max_row]:
                cell.fill = alt_fill

    widths = [12, 28, 12, 10, 18, 9, 11, 9, 11, 10, 12, 16, 17, 20, 21, 20, 16]
    for ci, w in enumerate(widths, 1):
        ws1.column_dimensions[get_column_letter(ci)].width = w

    # ── Лист 2: Summary ─────────────────────────────────────────
    ws2 = wb.create_sheet("Summary")
    write_header(ws2, ["Показник", "Значення"])

    n = agg["n_total"]
    rows = [
        ("Всього UNIMODAL SKU", n),
        ("Bootstrap ітерацій", BOOTSTRAP_N),
        ("Bootstrap частка вибірки", f"{BOOTSTRAP_FRAC * 100:.0f}%"),
        ("", ""),
        ("─── Переможець per SKU (найменший Bootstrap STD) ───", ""),
    ]
    for est in ESTIMATORS:
        cnt = agg["win_counts"].get(est, 0)
        rows.append((f"  {est} виграє", f"{cnt} SKU ({cnt / n * 100:.1f}%)"))

    rows += [
        ("", ""),
        ("─── MAE між оцінювачами ───", ""),
        (f"MAE MEDIAN vs {t5}",  f"{agg['mae_trim5']:.4f}"),
        (f"MAE MEDIAN vs {t10}", f"{agg['mae_trim10']:.4f}"),
        (f"Поріг еквівалентності (MAE)", f"< {MAE_EQUIVALENCE_THRESH}"),
        ("", ""),
        ("─── Bootstrap-стабільність ───", ""),
        ("COEF_STABILITY = HIGH",    f"{agg['stability'].get('HIGH', 0)} SKU"),
        ("COEF_STABILITY = MEDIUM",  f"{agg['stability'].get('MEDIUM', 0)} SKU"),
        ("COEF_STABILITY = LOW",     f"{agg['stability'].get('LOW', 0)} SKU"),
        ("Медіана MEDIAN_STD",       f"{agg['median_std_median']:.4f}"),
        ("", ""),
        ("─── Чутливість до викидів ───", ""),
        (f"SKU з OUTLIER_SENSITIVITY < {OUTLIER_SENSITIVITY_THRESH}",
         f"{agg['sens_ok_pct']:.1f}%"),
        ("", ""),
        ("══════ РІШЕННЯ ══════", ""),
        ("РЕКОМЕНДОВАНИЙ ОЦІНЮВАЧ", agg["decision"]),
        ("Обґрунтування",           agg["rationale"]),
    ]

    for r in rows:
        ws2.append(list(r))

    # Виділити рядок рішення
    for row in ws2.iter_rows(min_row=2):
        if "РЕКОМЕНДОВАНИЙ" in str(row[0].value or ""):
            for cell in row:
                cell.font = Font(bold=True, size=12, color="1A3E6E")

    ws2.column_dimensions["A"].width = 48
    ws2.column_dimensions["B"].width = 38

    wb.save(OUTPUT_XLSX)
    print(f"  [OK] {OUTPUT_XLSX.name}")


# ════════════════════════════════════════════════════════════════════════════════
# UNIMODAL_METHOD.md
# ════════════════════════════════════════════════════════════════════════════════

def save_method_md(agg: dict) -> None:
    t5, t10 = agg["trim5_key"], agg["trim10_key"]
    n       = agg["n_total"]
    wins    = agg["win_counts"]

    today = pd.Timestamp.today().strftime("%d.%m.%Y")

    coef_formula = (
        "COEF_1 = numpy.median(SHARE_INTERNAL_values)"
        if agg["decision"] == "MEDIAN"
        else f"COEF_1 = scipy.stats.trim_mean(SHARE_INTERNAL_values, "
             f"{float(agg['decision'].replace('TRIM', '')) / 100})"
    )

    lines = [
        "# UNIMODAL: Метод оцінки коефіцієнта субституції",
        "",
        f"Дата: {today}  |  Статус: ФІНАЛЬНИЙ",
        "",
        "---",
        "",
        "## Рішення",
        "",
        f"**РЕКОМЕНДОВАНИЙ ОЦІНЮВАЧ: `{agg['decision']}`**",
        "",
        agg["rationale"],
        "",
        "---",
        "",
        "## Результати порівняння",
        "",
        "### Переможець per SKU (найменший bootstrap STD)",
        "",
        "| Оцінювач | Виграє | % SKU |",
        "|---|---|---|",
    ]
    for est in ESTIMATORS:
        cnt = wins.get(est, 0)
        lines.append(f"| {est} | {cnt} SKU | {cnt / n * 100:.1f}% |")

    lines += [
        "",
        f"Поріг для рекомендації MEDIAN: ≥ {MEDIAN_WIN_THRESHOLD * 100:.0f}% SKU",
        "",
        "### MAE між оцінювачами",
        "",
        "| Пара | MAE | Еквівалентні? |",
        "|---|---|---|",
        f"| MEDIAN vs {t5}  | {agg['mae_trim5']:.4f}  | "
        f"{'Так' if agg['mae_trim5'] < MAE_EQUIVALENCE_THRESH else 'Ні'} "
        f"(поріг < {MAE_EQUIVALENCE_THRESH}) |",
        f"| MEDIAN vs {t10} | {agg['mae_trim10']:.4f} | "
        f"{'Так' if agg['mae_trim10'] < MAE_EQUIVALENCE_THRESH else 'Ні'} |",
        "",
        "### Bootstrap-стабільність",
        "",
        "| COEF_STABILITY | SKU |",
        "|---|---|",
        f"| HIGH   | {agg['stability'].get('HIGH', 0)} |",
        f"| MEDIUM | {agg['stability'].get('MEDIUM', 0)} |",
        f"| LOW    | {agg['stability'].get('LOW', 0)} |",
        "",
        f"Медіана MEDIAN_STD = {agg['median_std_median']:.4f}",
        "",
        "### Чутливість до викидів",
        "",
        f"SKU з OUTLIER_SENSITIVITY < {OUTLIER_SENSITIVITY_THRESH}: "
        f"{agg['sens_ok_pct']:.1f}%",
        "",
        "---",
        "",
        "## Параметри для production pipeline",
        "",
        "```python",
        "# UNIMODAL коефіцієнт субституції (один per препарат)",
        "COEF_TYPE = 'SINGLE_COEF'",
        f"ESTIMATOR = '{agg['decision']}'",
        "K         = 1",
        "",
        "# Обчислення per SKU в production pipeline:",
        coef_formula,
        "```",
        "",
        "---",
        "",
        "## Вихідні файли Script 02",
        "",
        "| Файл | Вміст |",
        "|---|---|",
        "| `data/unimodal_analysis.csv` | Per-SKU аналіз (276 рядків) |",
        "| `results/reports/unimodal_validation.xlsx` | Звіт: Analysis + Summary |",
        "| `results/charts/02_estimator_comparison.png` | Scatter + STD boxplot |",
        "| `results/charts/02_distributions_examples.png` | 8 прикладів розподілів |",
    ]

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    OUTPUT_MD.write_text("\n".join(lines), encoding="utf-8")
    print(f"  [OK] {OUTPUT_MD.name}")


# ════════════════════════════════════════════════════════════════════════════════
# MAIN
# ════════════════════════════════════════════════════════════════════════════════

def main() -> None:
    CHARTS_DIR.mkdir(parents=True, exist_ok=True)
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)

    print("Script 02: Аналіз оцінювачів (UNIMODAL)")
    print("─" * 55)

    raw_df = pd.read_csv(INPUT_FILE)
    raw_df["DRUGS_ID"] = raw_df["DRUGS_ID"].astype(str)
    print(f"  Завантажено: {len(raw_df)} рядків  |  {raw_df['DRUGS_ID'].nunique()} SKU")

    # ── Per-SKU аналіз ──────────────────────────────────────────
    print(f"\n  Bootstrap: N={BOOTSTRAP_N}, frac={BOOTSTRAP_FRAC}  ...")
    results = []
    groups  = list(raw_df.groupby("DRUGS_ID"))
    total   = len(groups)

    for i, (drugs_id, group) in enumerate(groups, 1):
        results.append(analyze_sku(drugs_id, group))
        if i % 50 == 0 or i == total:
            print(f"    {i}/{total} SKU оброблено ...")

    analysis_df = pd.DataFrame(results)
    analysis_df.to_csv(OUTPUT_CSV, index=False)
    print(f"\n  Збережено → {OUTPUT_CSV.name}  ({len(analysis_df)} рядків)")

    # ── Агрегований аналіз ──────────────────────────────────────
    agg = aggregate_analysis(analysis_df)
    t5, t10 = agg["trim5_key"], agg["trim10_key"]

    print(f"\n  Переможці (найменший bootstrap STD):")
    for est in ESTIMATORS:
        n_w = agg["win_counts"].get(est, 0)
        print(f"    {est:8s}: {n_w:3d} SKU  ({n_w / agg['n_total'] * 100:.1f}%)")

    print(f"\n  MAE MEDIAN vs {t5}:  {agg['mae_trim5']:.4f}")
    print(f"  MAE MEDIAN vs {t10}: {agg['mae_trim10']:.4f}")
    print(f"  Поріг еквівалентності: < {MAE_EQUIVALENCE_THRESH}")

    stab = agg["stability"]
    print(f"\n  COEF_STABILITY:  HIGH={stab.get('HIGH', 0)}  "
          f"MEDIUM={stab.get('MEDIUM', 0)}  LOW={stab.get('LOW', 0)}")
    print(f"  OUTLIER_SENSITIVITY < {OUTLIER_SENSITIVITY_THRESH}: "
          f"{agg['sens_ok_pct']:.1f}% SKU")

    print(f"\n  ★ РІШЕННЯ: {agg['decision']}")
    print(f"    {agg['rationale']}")

    # ── Вихідні файли ───────────────────────────────────────────
    print("\n  Генерація виходів ...")
    save_xlsx(analysis_df, agg)
    save_method_md(agg)
    make_estimator_comparison_chart(analysis_df, agg)
    make_distributions_examples(analysis_df, raw_df, agg)

    print("\nГотово. Файли збережено в results/")


if __name__ == "__main__":
    main()
