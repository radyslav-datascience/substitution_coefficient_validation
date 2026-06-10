"""
Study 02: Reports v5.0 — графіки та XLSX звіт.

Читає класифікацію від 02_classification.py та raw дані від 01,
генерує візуалізації та бізнес-звіт.

Вхід:  data/classification/drug_classification.csv
       data/sequential/sequential_analysis_raw.csv
       data/sp4_coefficients.csv
Вихід: results/charts/*.png
       results/reports/sample_size_report.xlsx
"""

import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter

warnings.filterwarnings("ignore", category=FutureWarning)
warnings.filterwarnings("ignore", category=UserWarning)

# ─── Шляхи ───
STUDY_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(STUDY_ROOT.parent))

from config.paths import OUTPUT_STUDY_02
from study_02_sample_size_sufficiency.core_parameters.parameters import (
    RANDOM_SEED, MIN_OBSERVATIONS, ANALYSIS_STEP,
    N_BOOTSTRAP_ITERATIONS, BOOTSTRAP_SAMPLE_FRACTION,
    DECISION_STABILITY_THRESHOLD, DIP_TEST_ALPHA,
    IQR_CV_THRESHOLD, IQR_SPREAD_THRESHOLD,
    DECISION_CLASS_THRESHOLDS, MIN_AVAILABLE_MARKETS,
    CONFIDENCE_LOW_THRESHOLD, MAX_MARKETS,
)

import diptest

# ─── Шляхи до даних ───
DATA_DIR = STUDY_ROOT / "data"
PREPARED_CSV = DATA_DIR / "sp4_coefficients.csv"
CLASSIFICATION_CSV = DATA_DIR / "classification" / "drug_classification.csv"
RAW_CSV = DATA_DIR / "sequential" / "sequential_analysis_raw.csv"

plt.rcParams.update({
    "figure.dpi": 150, "savefig.dpi": 150,
    "font.size": 10, "axes.titlesize": 12, "axes.labelsize": 10,
})


# ══════════════════════════════════════════════════════════════════════════════
# 1. BOOTSTRAP (для convergence curves)
# ══════════════════════════════════════════════════════════════════════════════

def bootstrap_analysis(data: np.ndarray, rng: np.random.Generator):
    """Bootstrap: Dip Test + IQR для convergence curves."""
    n = len(data)
    sample_size = max(int(n * BOOTSTRAP_SAMPLE_FRACTION), min(n, MIN_OBSERVATIONS))
    decisions = []
    iqrs = []

    for _ in range(N_BOOTSTRAP_ITERATIONS):
        idx = rng.choice(n, size=sample_size, replace=True)
        sample = data[idx]
        _, p_value = diptest.diptest(sample)
        decisions.append("multimodal" if p_value < DIP_TEST_ALPHA else "unimodal")
        q75, q25 = np.percentile(sample, [75, 25])
        iqrs.append(q75 - q25)

    n_uni = decisions.count("unimodal")
    n_multi = decisions.count("multimodal")
    confidence = max(n_uni, n_multi) / len(decisions)
    iqr_arr = np.array(iqrs)
    cv_iqr = iqr_arr.std() / iqr_arr.mean() if iqr_arr.mean() > 0 else 0.0

    return confidence, cv_iqr


# ══════════════════════════════════════════════════════════════════════════════
# 2. CHARTS
# ══════════════════════════════════════════════════════════════════════════════

def plot_convergence_curves(classified_df, out_path):
    """Криві confidence + CV(IQR) vs N для прикладових SKU."""
    # Вибір прикладів: по 1 з кожного класу + рівня впевненості
    examples = []
    for cls in ["UNIMODAL", "MULTIMODAL_SPREAD", "MULTIMODAL_PEAKS", "BORDERLINE"]:
        subset = classified_df[classified_df["DRUG_CLASS"] == cls]
        if len(subset) >= 1:
            did = subset["DRUGS_ID"].iloc[0]
            if did not in examples:
                examples.append(did)
    # Додати LOW_CONFIDENCE якщо є
    low_conf = classified_df[classified_df["CONFIDENCE_LEVEL"] == "LOW_CONFIDENCE"]
    if len(low_conf) >= 1:
        did = low_conf["DRUGS_ID"].iloc[0]
        if did not in examples:
            examples.append(did)
    # Додати FAST якщо є
    fast = classified_df[classified_df["DECISION_SPEED_CLASS"] == "FAST"]
    if len(fast) >= 1:
        did = fast["DRUGS_ID"].iloc[0]
        if did not in examples:
            examples.append(did)

    examples = examples[:6]
    if not examples:
        return

    # Побудова кривих: читаємо SP4 дані
    sp4_df = pd.read_csv(PREPARED_CSV)
    drug_arrays = sp4_df.groupby("DRUGS_ID")["SHARE_INTERNAL"].apply(np.array).to_dict()

    n_plots = min(len(examples), 6)
    rows = (n_plots + 2) // 3
    fig, axes = plt.subplots(rows, 3, figsize=(15, 4.5 * rows))
    if rows == 1 and n_plots == 1:
        axes = [axes]
    else:
        axes = np.array(axes).flatten()

    for ax_idx, drug_id in enumerate(examples):
        ax = axes[ax_idx]
        values = drug_arrays.get(drug_id)
        if values is None:
            continue

        rng = np.random.default_rng(RANDOM_SEED + drug_id)
        n_max = min(len(values), MAX_MARKETS)
        n_points = list(range(MIN_OBSERVATIONS, n_max + 1, ANALYSIS_STEP))
        if n_points[-1] != n_max:
            n_points.append(n_max)

        confs, cvs = [], []
        for n in n_points:
            conf, cv = bootstrap_analysis(values[:n], rng)
            confs.append(conf)
            cvs.append(cv)

        info = classified_df[classified_df["DRUGS_ID"] == drug_id].iloc[0]
        ax.plot(n_points, confs, "b-o", markersize=2, linewidth=1.2, label="Confidence")
        ax.axhline(y=DECISION_STABILITY_THRESHOLD, color="red", linestyle="--",
                   alpha=0.6, linewidth=0.8, label=f"Threshold={DECISION_STABILITY_THRESHOLD}")

        ax2 = ax.twinx()
        ax2.plot(n_points, cvs, "g-s", markersize=2, linewidth=1.2, alpha=0.7,
                 label="CV(IQR)")
        ax2.axhline(y=IQR_CV_THRESHOLD, color="orange", linestyle="--",
                    alpha=0.6, linewidth=0.8)
        ax2.set_ylabel("CV(IQR)", color="green", fontsize=8)
        ax2.set_ylim(0, max(0.5, max(cvs) * 1.1) if cvs else 0.5)

        min_n = info["MIN_N_DECISION"]
        if min_n < n_max:
            ax.axvline(x=min_n, color="purple", linestyle=":", alpha=0.7,
                       label=f"MIN_N={min_n}")

        conf_level = info.get("CONFIDENCE_LEVEL", "")
        speed = info.get("DECISION_SPEED_CLASS", "")
        subtitle = f"{info['DRUG_CLASS']} | {conf_level}"
        if speed:
            subtitle += f" | {speed}"

        ax.set_title(f"DRUG {drug_id}\n{subtitle}", fontsize=9)
        ax.set_xlabel("N markets", fontsize=8)
        ax.set_ylabel("Confidence", color="blue", fontsize=8)
        ax.set_ylim(0.4, 1.05)
        ax.legend(fontsize=6, loc="lower left")
        ax.grid(alpha=0.3)

    for i in range(len(examples), len(axes)):
        axes[i].set_visible(False)

    fig.suptitle("Convergence: Confidence & CV(IQR) vs N markets", fontsize=14, y=1.02)
    fig.tight_layout()
    fig.savefig(out_path, bbox_inches="tight")
    plt.close(fig)
    print(f"  -> {out_path.name}")


def plot_drug_class_distribution(classified_df, out_path):
    """Розподіл DRUG_CLASS + pie chart CONFIDENCE_LEVEL."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 5.5))

    # Bar: DRUG_CLASS
    class_order = ["UNIMODAL", "MULTIMODAL_PEAKS", "MULTIMODAL_SPREAD", "BORDERLINE"]
    color_cls = {
        "UNIMODAL": "#4CAF50", "MULTIMODAL_PEAKS": "#FF9800",
        "MULTIMODAL_SPREAD": "#F44336", "BORDERLINE": "#9E9E9E",
    }
    counts = [len(classified_df[classified_df["DRUG_CLASS"] == c]) for c in class_order]
    bars = ax1.bar(class_order, counts,
                   color=[color_cls[c] for c in class_order], edgecolor="white")
    for bar, val in zip(bars, counts):
        if val > 0:
            pct = val / len(classified_df) * 100
            ax1.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 1,
                     f"{val} ({pct:.1f}%)", ha="center", fontsize=10, fontweight="bold")
    ax1.set_title("Drug Class Distribution")
    ax1.set_ylabel("Count SKU")
    ax1.tick_params(axis="x", rotation=15)

    # Pie: CONFIDENCE_LEVEL
    conf_order = ["CONFIDENT", "LOW_CONFIDENCE", "BORDERLINE"]
    conf_colors = {"CONFIDENT": "#4CAF50", "LOW_CONFIDENCE": "#FFC107", "BORDERLINE": "#F44336"}
    cc = classified_df["CONFIDENCE_LEVEL"].value_counts()
    labels, sizes, colors = [], [], []
    for s in conf_order:
        if s in cc.index:
            labels.append(f"{s}\n({cc[s]})")
            sizes.append(cc[s])
            colors.append(conf_colors[s])

    if sizes:
        ax2.pie(sizes, labels=labels, colors=colors, autopct="%1.1f%%",
                startangle=90, textprops={"fontsize": 9})
    ax2.set_title("Confidence Level Distribution")

    fig.suptitle("Sequential Analyzer v5.0 Results", fontsize=14)
    fig.tight_layout()
    fig.savefig(out_path, bbox_inches="tight")
    plt.close(fig)
    print(f"  -> {out_path.name}")


def plot_min_markets_histogram(classified_df, out_path):
    """Гістограма MIN_N_DECISION по всіх SKU з розфарбуванням."""
    fig, ax = plt.subplots(figsize=(10, 6))
    data = classified_df["MIN_N_DECISION"].values
    bins = np.arange(0, max(data) + 10, 5)

    _, bins_out, patches = ax.hist(data, bins=bins, edgecolor="white", alpha=0.8)
    for patch, left in zip(patches, bins_out[:-1]):
        if left <= DECISION_CLASS_THRESHOLDS["FAST"]:
            patch.set_facecolor("#4CAF50")
        elif left <= DECISION_CLASS_THRESHOLDS["MODERATE"]:
            patch.set_facecolor("#FFC107")
        elif left <= DECISION_CLASS_THRESHOLDS["SLOW"]:
            patch.set_facecolor("#FF9800")
        else:
            patch.set_facecolor("#F44336")

    median_val = np.median(data)
    ax.axvline(x=median_val, color="blue", linestyle="-.", linewidth=2,
               label=f"Median = {median_val:.0f}")
    ax.axvline(x=MAX_MARKETS, color="red", linestyle="--", linewidth=1.5,
               alpha=0.7, label=f"MAX_MARKETS = {MAX_MARKETS}")
    ax.set_xlabel("MIN_N_DECISION (markets)")
    ax.set_ylabel("Count SKU")
    ax.set_title("Distribution of Minimum Markets Needed per SKU")
    ax.legend()
    ax.grid(alpha=0.3, axis="y")
    fig.tight_layout()
    fig.savefig(out_path, bbox_inches="tight")
    plt.close(fig)
    print(f"  -> {out_path.name}")


def plot_confidence_level_summary(classified_df, out_path):
    """Візуалізація розподілу по CONFIDENCE_LEVEL та DRUG_CLASS."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 5.5))

    # Stacked bar: DRUG_CLASS per CONFIDENCE_LEVEL
    conf_levels = ["CONFIDENT", "LOW_CONFIDENCE", "BORDERLINE"]
    classes = ["UNIMODAL", "MULTIMODAL_PEAKS", "MULTIMODAL_SPREAD", "BORDERLINE"]
    color_cls = {
        "UNIMODAL": "#4CAF50", "MULTIMODAL_PEAKS": "#FF9800",
        "MULTIMODAL_SPREAD": "#F44336", "BORDERLINE": "#9E9E9E",
    }

    x = np.arange(len(conf_levels))
    bottom = np.zeros(len(conf_levels))
    for cls in classes:
        counts = []
        for cl in conf_levels:
            mask = (classified_df["CONFIDENCE_LEVEL"] == cl) & (classified_df["DRUG_CLASS"] == cls)
            counts.append(mask.sum())
        if sum(counts) > 0:
            ax1.bar(x, counts, bottom=bottom, label=cls,
                    color=color_cls[cls], edgecolor="white")
            for i, c in enumerate(counts):
                if c > 0:
                    ax1.text(x[i], bottom[i] + c / 2, str(c),
                             ha="center", va="center", fontsize=9, fontweight="bold")
            bottom += counts

    ax1.set_xticks(x)
    ax1.set_xticklabels(conf_levels, fontsize=9)
    ax1.set_ylabel("Count SKU")
    ax1.set_title("Drug Class by Confidence Level")
    ax1.legend(fontsize=8)

    # Speed class для CONFIDENT
    confident_df = classified_df[classified_df["CONFIDENCE_LEVEL"] == "CONFIDENT"]
    if len(confident_df) > 0:
        speed_order = ["FAST", "MODERATE", "SLOW"]
        speed_colors = {"FAST": "#4CAF50", "MODERATE": "#FFC107", "SLOW": "#FF9800"}
        sc = confident_df["DECISION_SPEED_CLASS"].value_counts()
        labels, sizes, colors = [], [], []
        for s in speed_order:
            if s in sc.index:
                labels.append(f"{s}\n({sc[s]})")
                sizes.append(sc[s])
                colors.append(speed_colors[s])
        if sizes:
            ax2.pie(sizes, labels=labels, colors=colors, autopct="%1.1f%%",
                    startangle=90, textprops={"fontsize": 9})
    ax2.set_title("Speed Class (CONFIDENT only)")

    fig.suptitle("Classification Summary", fontsize=14)
    fig.tight_layout()
    fig.savefig(out_path, bbox_inches="tight")
    plt.close(fig)
    print(f"  -> {out_path.name}")


# ══════════════════════════════════════════════════════════════════════════════
# 3. XLSX REPORT
# ══════════════════════════════════════════════════════════════════════════════

def write_xlsx_report(classified_df, out_path):
    """XLSX бізнес-звіт з 3 аркушами."""
    wb = Workbook()
    hdr_font = Font(bold=True, size=11, color="FFFFFF")
    hdr_fill = PatternFill("solid", fgColor="4472C4")
    center = Alignment(horizontal="center", vertical="center")
    cls_colors = {
        "UNIMODAL": "C6EFCE", "MULTIMODAL_PEAKS": "FCE4D6",
        "MULTIMODAL_SPREAD": "FFC7CE", "BORDERLINE": "D9D9D9",
        "CONFIDENT": "C6EFCE", "LOW_CONFIDENCE": "FFF2CC", "BORDERLINE_CONF": "FFC7CE",
        "FAST": "C6EFCE", "MODERATE": "FFF2CC", "SLOW": "FCE4D6",
    }

    total = len(classified_df)
    confident = (classified_df["CONFIDENCE_LEVEL"] == "CONFIDENT").sum()
    low_conf = (classified_df["CONFIDENCE_LEVEL"] == "LOW_CONFIDENCE").sum()
    borderline = (classified_df["CONFIDENCE_LEVEL"] == "BORDERLINE").sum()

    # ── Sheet 1: Summary ──
    ws = wb.active
    ws.title = "Summary"
    rows = [
        ["Study 02: Sequential Analyzer v5.0 — Summary"],
        [],
        ["Metric", "Value"],
        ["Total SKU analyzed", total],
        ["Median MIN_N_DECISION", int(classified_df["MIN_N_DECISION"].median())],
        ["Mean MIN_N_DECISION", round(classified_df["MIN_N_DECISION"].mean(), 1)],
        [],
        ["Confidence Level", "Count", "%"],
        ["CONFIDENT", confident, f"{confident/total*100:.1f}%"],
        ["LOW_CONFIDENCE", low_conf, f"{low_conf/total*100:.1f}%"],
        ["BORDERLINE", borderline, f"{borderline/total*100:.1f}%"],
        [],
        ["Drug Class", "Count", "%"],
    ]
    for cls in ["UNIMODAL", "MULTIMODAL_PEAKS", "MULTIMODAL_SPREAD", "BORDERLINE"]:
        cnt = (classified_df["DRUG_CLASS"] == cls).sum()
        rows.append([cls, cnt, f"{cnt/total*100:.1f}%"])

    if confident > 0:
        rows.extend([[], ["Speed Class (CONFIDENT)", "Count", "%"]])
        conf_df = classified_df[classified_df["CONFIDENCE_LEVEL"] == "CONFIDENT"]
        for cls in ["FAST", "MODERATE", "SLOW"]:
            cnt = (conf_df["DECISION_SPEED_CLASS"] == cls).sum()
            rows.append([cls, cnt, f"{cnt/confident*100:.1f}%"])

    for r in rows:
        ws.append(r)
    ws.merge_cells("A1:C1")
    ws["A1"].font = Font(bold=True, size=14)
    ws.column_dimensions["A"].width = 30
    ws.column_dimensions["B"].width = 20
    ws.column_dimensions["C"].width = 15

    # ── Sheet 2: Per Drug ──
    ws2 = wb.create_sheet("Per Drug")
    columns = [
        "DRUGS_ID", "DRUGS_NAME", "INN_NAME", "N_AVAILABLE",
        "MIN_N_DECISION", "DRUG_CLASS", "CONFIDENCE_LEVEL",
        "DECISION_SPEED_CLASS", "FINAL_CONFIDENCE", "FINAL_CV_IQR",
        "FINAL_IQR", "FINAL_DIP_DECISION", "BLOCKING_FACTOR",
        "DOMINANT_STOP_REASON", "MEDIAN_SHARE_INTERNAL", "STD_SHARE_INTERNAL",
    ]
    for ci, cn in enumerate(columns, 1):
        cell = ws2.cell(row=1, column=ci, value=cn)
        cell.font = hdr_font
        cell.fill = hdr_fill
        cell.alignment = center

    for ri, (_, row) in enumerate(classified_df.iterrows(), 2):
        for ci, cn in enumerate(columns, 1):
            val = row.get(cn, "")
            if pd.isna(val):
                val = ""
            cell = ws2.cell(row=ri, column=ci, value=val)
            cell.alignment = center
            if cn == "DRUG_CLASS" and val in cls_colors:
                cell.fill = PatternFill("solid", fgColor=cls_colors[val])
            if cn == "CONFIDENCE_LEVEL":
                color_key = val if val != "BORDERLINE" else "BORDERLINE_CONF"
                if color_key in cls_colors:
                    cell.fill = PatternFill("solid", fgColor=cls_colors[color_key])
            if cn == "DECISION_SPEED_CLASS" and val in cls_colors:
                cell.fill = PatternFill("solid", fgColor=cls_colors[val])

    for ci in range(1, len(columns) + 1):
        ws2.column_dimensions[get_column_letter(ci)].width = 20

    # ── Sheet 3: Diagnostics ──
    ws3 = wb.create_sheet("Diagnostics")
    unstable = classified_df[classified_df["CONFIDENCE_LEVEL"] != "CONFIDENT"]
    ws3.append(["Діагностика нестабілізованих препаратів"])
    ws3.append([f"Всього: {len(unstable)} SKU з {total}"])
    ws3.append([])

    diag_cols = [
        "DRUGS_ID", "DRUGS_NAME", "N_AVAILABLE", "MIN_N_DECISION",
        "CONFIDENCE_LEVEL", "DRUG_CLASS", "FINAL_CONFIDENCE", "FINAL_CV_IQR",
        "BLOCKING_FACTOR", "DOMINANT_STOP_REASON",
    ]
    ws3.append(diag_cols)
    for ci in range(1, len(diag_cols) + 1):
        c = ws3.cell(row=4, column=ci)
        c.font = hdr_font
        c.fill = hdr_fill

    for _, row in unstable.sort_values("FINAL_CONFIDENCE", ascending=False).iterrows():
        ws3.append([row.get(c, "") for c in diag_cols])

    ws3.merge_cells("A1:J1")
    ws3["A1"].font = Font(bold=True, size=13)
    for ci in range(1, len(diag_cols) + 1):
        ws3.column_dimensions[get_column_letter(ci)].width = 20

    wb.save(out_path)
    print(f"  -> {out_path.name}")


# ══════════════════════════════════════════════════════════════════════════════
# 4. MAIN
# ══════════════════════════════════════════════════════════════════════════════

def main():
    print("=" * 60)
    print("Study 02: Reports v5.0")
    print("=" * 60)

    # Load
    if not CLASSIFICATION_CSV.exists():
        raise FileNotFoundError(
            f"Файл {CLASSIFICATION_CSV} не знайдено. "
            f"Спочатку запустіть: python scripts/02_classification.py"
        )

    print(f"\n[1/3] Завантаження класифікації...")
    classified_df = pd.read_csv(CLASSIFICATION_CSV)
    print(f"  Завантажено: {len(classified_df)} SKU")

    # Charts
    print(f"\n[2/3] Побудова графіків...")
    for path in OUTPUT_STUDY_02.values():
        path.mkdir(parents=True, exist_ok=True)

    charts = OUTPUT_STUDY_02["charts"]
    plot_convergence_curves(classified_df, charts / "convergence_curves.png")
    plot_drug_class_distribution(classified_df, charts / "drug_class_distribution.png")
    plot_min_markets_histogram(classified_df, charts / "min_markets_histogram.png")
    plot_confidence_level_summary(classified_df, charts / "confidence_level_summary.png")

    # XLSX
    print(f"\n[3/3] Генерація XLSX звіту...")
    write_xlsx_report(classified_df, OUTPUT_STUDY_02["reports"] / "sample_size_report.xlsx")

    # Summary
    total = len(classified_df)
    confident = (classified_df["CONFIDENCE_LEVEL"] == "CONFIDENT").sum()

    print(f"\n{'='*60}")
    print("ГОТОВО")
    print(f"{'='*60}")
    print(f"  Графіків: 4")
    print(f"  XLSX звіт: sample_size_report.xlsx (3 аркуші)")
    print(f"  CONFIDENT: {confident}/{total} ({confident/total*100:.1f}%)")
    print(f"{'='*60}")


if __name__ == "__main__":
    main()
