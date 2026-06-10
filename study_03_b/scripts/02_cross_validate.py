"""
Study 03b | SPREAD Method Revision
Script 02: Крос-валідація SP3 vs SP1 per варіант

Мета:
  Для кожного варіанту методу порівняти коефіцієнти SP3 vs SP1
  на препаратах, що пройшли COMPUTED в обох датасетах.

Метрики per варіант:
  - Pearson r (COEF_1)        → основний критерій (r ≥ 0.95 → STABLE)
  - K_EFF match rate          → частка препаратів з однаковою кількістю сегментів
  - COEF_TYPE match rate      → частка SINGLE/MULTI збігів
  - MAE (COEF_1)              → середнє абсолютне відхилення
  - Median abs diff (COEF_1)  → медіанне відхилення

Вихід:
  results/comparison/cross_validation_summary.csv   — одна строка per варіант
  results/comparison/per_drug_comparison.csv        — деталізація per препарат
  results/comparison/cross_validation_report.xlsx   — форматований XLSX звіт

Запуск:
  /opt/miniconda3/envs/proxima/bin/python \
      substitution_coefficient_validation/study_03_b/scripts/02_cross_validate.py
"""

import sys
from pathlib import Path

STUDY_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(STUDY_ROOT))

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from scipy import stats
from openpyxl import load_workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter

import config.paths      as P
import config.parameters as C

# ═══════════════════════════════════════════════════════════════
# 1. ЗАВАНТАЖЕННЯ РЕЗУЛЬТАТІВ
# ═══════════════════════════════════════════════════════════════

def load_variant(variant_name: str, dataset: str) -> pd.DataFrame:
    path = P.variant_output_dir(variant_name, dataset) / "spread_results.csv"
    if not path.exists():
        raise FileNotFoundError(f"Не знайдено: {path}")
    df = pd.read_csv(path)
    df["DRUGS_ID"] = df["DRUGS_ID"].astype(str)
    return df


# ═══════════════════════════════════════════════════════════════
# 2. КРОС-ВАЛІДАЦІЯ ОДНОГО ВАРІАНТУ
# ═══════════════════════════════════════════════════════════════

def cross_validate_variant(variant_name: str) -> tuple[dict, pd.DataFrame]:
    """
    Порівнює SP3 vs SP1 для одного варіанту.
    Повертає (summary_dict, per_drug_df).
    """
    sp3 = load_variant(variant_name, "sp3")
    sp1 = load_variant(variant_name, "sp1")

    sp3_c = sp3[sp3["STATUS"] == "COMPUTED"].set_index("DRUGS_ID")
    sp1_c = sp1[sp1["STATUS"] == "COMPUTED"].set_index("DRUGS_ID")

    m = sp3_c.join(sp1_c, lsuffix="_sp3", rsuffix="_sp1", how="inner")
    n_both = len(m)

    # ─── COEF_1 кореляція ────────────────────────────────────
    c1_sp3 = m["COEF_1_sp3"]
    c1_sp1 = m["COEF_1_sp1"]
    valid  = c1_sp3.notna() & c1_sp1.notna()

    if valid.sum() >= 3:
        r, pval = stats.pearsonr(c1_sp3[valid], c1_sp1[valid])
    else:
        r, pval = float("nan"), float("nan")

    abs_diff = (c1_sp3[valid] - c1_sp1[valid]).abs()
    mae      = float(abs_diff.mean())
    med_diff = float(abs_diff.median())

    # ─── K_EFF та COEF_TYPE стабільність ────────────────────
    k_match  = (m["K_EFF_sp3"] == m["K_EFF_sp1"]).sum()
    ct_match = (m["COEF_TYPE_sp3"] == m["COEF_TYPE_sp1"]).sum()

    # ─── Coverage ────────────────────────────────────────────
    n_sp3_computed = (sp3["STATUS"] == "COMPUTED").sum()
    n_sp1_computed = (sp1["STATUS"] == "COMPUTED").sum()

    # ─── Аналіз злиттів у "обох" препаратів ─────────────────
    merged_sp3 = (m["MERGE_LOG_sp3"].fillna("") != "").sum()
    merged_sp1 = (m["MERGE_LOG_sp1"].fillna("") != "").sum()

    cfg = C.SPREAD_VARIANTS[variant_name]
    stable = (not np.isnan(r)) and r >= C.CROSS_VAL_R_THRESHOLD

    summary = {
        "VARIANT":          variant_name,
        "LABEL":            cfg["label"],
        "METHOD":           cfg["method"],
        "THRESHOLDS":       str(cfg["thresholds"]),
        "N_both_computed":  n_both,
        "N_sp3_computed":   n_sp3_computed,
        "N_sp1_computed":   n_sp1_computed,
        "COEF_1_pearson_r": round(r, 4) if not np.isnan(r) else None,
        "COEF_1_pvalue":    round(pval, 4) if not np.isnan(pval) else None,
        "COEF_1_MAE":       round(mae, 4),
        "COEF_1_median_diff": round(med_diff, 4),
        "K_EFF_match":      int(k_match),
        "K_EFF_diff":       int(n_both - k_match),
        "K_EFF_match_pct":  round(k_match / n_both * 100, 1) if n_both > 0 else None,
        "CT_match":         int(ct_match),
        "CT_diff":          int(n_both - ct_match),
        "CT_match_pct":     round(ct_match / n_both * 100, 1) if n_both > 0 else None,
        "merged_sp3":       int(merged_sp3),
        "merged_sp1":       int(merged_sp1),
        "STABLE":           stable,
    }

    # ─── Per-drug таблиця ────────────────────────────────────
    rows = []
    for drug_id, row in m.iterrows():
        c1_diff = None
        if pd.notna(row["COEF_1_sp3"]) and pd.notna(row["COEF_1_sp1"]):
            c1_diff = round(float(row["COEF_1_sp3"]) - float(row["COEF_1_sp1"]), 6)

        rows.append({
            "VARIANT":        variant_name,
            "DRUGS_ID":       drug_id,
            "DRUGS_NAME":     row["DRUGS_NAME_sp3"],
            "INN_NAME":       row["INN_NAME_sp3"],
            "K_EFF_sp3":      row["K_EFF_sp3"],
            "K_EFF_sp1":      row["K_EFF_sp1"],
            "K_EFF_MATCH":    row["K_EFF_sp3"] == row["K_EFF_sp1"],
            "COEF_TYPE_sp3":  row["COEF_TYPE_sp3"],
            "COEF_TYPE_sp1":  row["COEF_TYPE_sp1"],
            "CT_MATCH":       row["COEF_TYPE_sp3"] == row["COEF_TYPE_sp1"],
            "COEF_1_sp3":     row["COEF_1_sp3"],
            "COEF_1_sp1":     row["COEF_1_sp1"],
            "COEF_1_diff":    c1_diff,
            "COEF_1_abs_diff": abs(c1_diff) if c1_diff is not None else None,
            "COEF_2_sp3":     row.get("COEF_2_sp3"),
            "COEF_2_sp1":     row.get("COEF_2_sp1"),
            "MERGE_LOG_sp3":  row.get("MERGE_LOG_sp3"),
            "MERGE_LOG_sp1":  row.get("MERGE_LOG_sp1"),
            "N_MARKETS_sp3":  row["N_MARKETS_sp3"],
            "N_MARKETS_sp1":  row["N_MARKETS_sp1"],
            "FINAL_IQR":      row.get("FINAL_IQR_sp3"),
        })

    per_drug_df = pd.DataFrame(rows)
    return summary, per_drug_df


# ═══════════════════════════════════════════════════════════════
# 3. ГРАФІКИ
# ═══════════════════════════════════════════════════════════════

def plot_scatter_grid(all_per_drug: dict[str, pd.DataFrame], out_dir: Path):
    """2×2 scatter COEF_1 SP3 vs SP1 для кожного варіанту."""
    variants = list(all_per_drug.keys())
    fig, axes = plt.subplots(2, 2, figsize=(12, 10))
    fig.suptitle("Study 03b: Cross-Validation SP3 vs SP1 — COEF_1 scatter per варіант",
                 fontsize=13, fontweight="bold")

    for ax, var in zip(axes.flatten(), variants):
        df  = all_per_drug[var].dropna(subset=["COEF_1_sp3", "COEF_1_sp1"])
        cfg = C.SPREAD_VARIANTS[var]
        x   = df["COEF_1_sp3"].values
        y   = df["COEF_1_sp1"].values

        if len(x) >= 3:
            r, _ = stats.pearsonr(x, y)
            color_r = "#16A34A" if r >= C.CROSS_VAL_R_THRESHOLD else "#DC2626"
        else:
            r = float("nan")
            color_r = "#6B7280"

        k_matched   = df["K_EFF_MATCH"]
        ax.scatter(x[k_matched],  y[k_matched],  color="#2563EB", alpha=0.65, s=45,
                   label=f"K_EFF збігається (n={k_matched.sum()})")
        ax.scatter(x[~k_matched], y[~k_matched], color="#F59E0B", alpha=0.65, s=45,
                   marker="^", label=f"K_EFF різниться (n={(~k_matched).sum()})")

        lo = max(0, min(x.min(), y.min()) - 0.03)
        hi = min(1, max(x.max(), y.max()) + 0.03)
        ax.plot([lo, hi], [lo, hi], "k--", lw=1, alpha=0.3)
        ax.set_xlim(lo, hi); ax.set_ylim(lo, hi)
        ax.set_xlabel("COEF_1 (SP3)", fontsize=9)
        ax.set_ylabel("COEF_1 (SP1)", fontsize=9)
        ax.set_title(cfg["label"], fontsize=9, fontweight="bold")
        r_str = f"{r:.4f}" if not np.isnan(r) else "N/A"
        ax.text(0.05, 0.92, f"r = {r_str}", transform=ax.transAxes,
                fontsize=11, color=color_r, fontweight="bold")
        ax.legend(fontsize=7, loc="lower right")
        ax.grid(True, alpha=0.25)

    plt.tight_layout()
    path = out_dir / "01_coef1_scatter_grid.png"
    fig.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    print(f"  ✓ {path.name}")


def plot_r_comparison(summary_df: pd.DataFrame, out_dir: Path):
    """Bar chart: Pearson r per варіант."""
    fig, ax = plt.subplots(figsize=(9, 5))

    labels = [C.SPREAD_VARIANTS[v]["label"] for v in summary_df["VARIANT"]]
    r_vals = summary_df["COEF_1_pearson_r"].fillna(0).values
    colors = ["#16A34A" if r >= C.CROSS_VAL_R_THRESHOLD else "#DC2626" for r in r_vals]

    bars = ax.bar(range(len(labels)), r_vals, color=colors, alpha=0.8, edgecolor="white")
    ax.axhline(C.CROSS_VAL_R_THRESHOLD, color="black", linestyle="--", lw=1.5,
               label=f"Критерій r = {C.CROSS_VAL_R_THRESHOLD}")
    ax.set_xticks(range(len(labels)))
    ax.set_xticklabels(labels, rotation=12, ha="right", fontsize=9)
    ax.set_ylabel("Pearson r (COEF_1, SP3 vs SP1)")
    ax.set_title("Порівняння варіантів: стабільність COEF_1 при зміні вибірки ринків",
                 fontsize=11, fontweight="bold")
    ax.set_ylim(0, 1.05)
    ax.legend(fontsize=9)

    for bar, r in zip(bars, r_vals):
        ax.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 0.02,
                f"{r:.3f}", ha="center", va="bottom", fontsize=10, fontweight="bold")

    ax.grid(True, axis="y", alpha=0.3)
    plt.tight_layout()
    path = out_dir / "02_r_comparison_bar.png"
    fig.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    print(f"  ✓ {path.name}")


def plot_k_eff_match(summary_df: pd.DataFrame, out_dir: Path):
    """Grouped bar: K_EFF match % та COEF_TYPE match % per варіант."""
    fig, ax = plt.subplots(figsize=(9, 5))
    x = np.arange(len(summary_df))
    w = 0.35

    ax.bar(x - w/2, summary_df["K_EFF_match_pct"],  width=w,
           label="K_EFF match %",    color="#3B82F6", alpha=0.8)
    ax.bar(x + w/2, summary_df["CT_match_pct"],      width=w,
           label="COEF_TYPE match %", color="#8B5CF6", alpha=0.8)

    ax.axhline(95, color="black", linestyle="--", lw=1.2, label="95% threshold")
    ax.set_xticks(x)
    ax.set_xticklabels(
        [C.SPREAD_VARIANTS[v]["label"] for v in summary_df["VARIANT"]],
        rotation=12, ha="right", fontsize=9,
    )
    ax.set_ylabel("% препаратів зі збігом")
    ax.set_title("Стабільність структури сегментів (K_EFF та COEF_TYPE)", fontsize=11, fontweight="bold")
    ax.set_ylim(0, 110)
    ax.legend(fontsize=9)
    ax.grid(True, axis="y", alpha=0.3)
    plt.tight_layout()
    path = out_dir / "03_k_eff_match_bar.png"
    fig.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    print(f"  ✓ {path.name}")


# ═══════════════════════════════════════════════════════════════
# 4. XLSX ЗВІТ
# ═══════════════════════════════════════════════════════════════

def save_xlsx(summary_df: pd.DataFrame, per_drug_all: pd.DataFrame, out_path: Path):
    HEADER_FILL = PatternFill("solid", fgColor="1E3A5F")
    HEADER_FONT = Font(bold=True, color="FFFFFF")
    GOOD_FILL   = PatternFill("solid", fgColor="D1FAE5")
    BAD_FILL    = PatternFill("solid", fgColor="FEE2E2")
    WARN_FILL   = PatternFill("solid", fgColor="FEF3C7")
    ALT_FILL    = PatternFill("solid", fgColor="F0F4FF")

    def style_header(ws):
        for cell in ws[1]:
            cell.fill = HEADER_FILL
            cell.font = HEADER_FONT
            cell.alignment = Alignment(horizontal="center", wrap_text=True)

    def auto_width(ws, cap=42):
        for col in ws.columns:
            w = max((len(str(c.value or "")) for c in col), default=8)
            ws.column_dimensions[get_column_letter(col[0].column)].width = min(w + 2, cap)

    with pd.ExcelWriter(out_path, engine="openpyxl") as writer:

        # ── Sheet 1: Summary ──────────────────────────────────
        summary_df.to_excel(writer, sheet_name="Summary", index=False)
        ws = writer.sheets["Summary"]
        style_header(ws)
        for row in ws.iter_rows(min_row=2):
            r_val = row[8].value  # COEF_1_pearson_r (col index 8)
            try:
                r_f   = float(r_val)
                fill  = GOOD_FILL if r_f >= C.CROSS_VAL_R_THRESHOLD else \
                        (WARN_FILL if r_f >= 0.80 else BAD_FILL)
            except (TypeError, ValueError):
                fill  = ALT_FILL
            for cell in row:
                cell.fill = ALT_FILL if cell.row % 2 == 0 else PatternFill()
            row[8].fill = fill   # виділити r окремо
        auto_width(ws)

        # ── Sheet 2–5: per-drug per variant ──────────────────
        for var in C.VARIANT_NAMES:
            sub   = per_drug_all[per_drug_all["VARIANT"] == var].drop(columns="VARIANT")
            label = C.SPREAD_VARIANTS[var]["label"][:28].replace(":", "-")
            sub.to_excel(writer, sheet_name=label, index=False)
            ws = writer.sheets[label]
            style_header(ws)
            k_col = list(sub.columns).index("K_EFF_MATCH") + 1
            for row in ws.iter_rows(min_row=2):
                match_cell = row[k_col - 1]
                fill = GOOD_FILL if match_cell.value else BAD_FILL
                for cell in row:
                    cell.fill = fill
            auto_width(ws)

    print(f"  ✓ XLSX: {out_path.name}")


# ═══════════════════════════════════════════════════════════════
# 5. MAIN
# ═══════════════════════════════════════════════════════════════

def main():
    print("═" * 65)
    print("Study 03b | Script 02: Крос-валідація SP3 vs SP1")
    print("═" * 65)

    P.COMPARISON_DIR.mkdir(parents=True, exist_ok=True)

    summaries    = []
    all_per_drug = {}

    for var_name in C.VARIANT_NAMES:
        print(f"\n[{var_name}]")
        summary, per_drug = cross_validate_variant(var_name)
        summaries.append(summary)
        all_per_drug[var_name] = per_drug

        r = summary["COEF_1_pearson_r"]
        status = "✓ STABLE" if summary["STABLE"] else "✗ UNSTABLE"
        print(f"  N обидва COMPUTED : {summary['N_both_computed']}")
        print(f"  COEF_1 pearson r  : {r}  {status}")
        print(f"  K_EFF match       : {summary['K_EFF_match']}/{summary['N_both_computed']} "
              f"({summary['K_EFF_match_pct']}%)")
        print(f"  COEF_TYPE match   : {summary['CT_match']}/{summary['N_both_computed']} "
              f"({summary['CT_match_pct']}%)")
        print(f"  MAE (COEF_1)      : {summary['COEF_1_MAE']}")

    summary_df   = pd.DataFrame(summaries)
    per_drug_all = pd.concat(all_per_drug.values(), ignore_index=True)

    # ── Збереження CSV ───────────────────────────────────────
    summary_df.to_csv(P.COMPARISON_DIR / "cross_validation_summary.csv", index=False)
    per_drug_all.to_csv(P.COMPARISON_DIR / "per_drug_comparison.csv", index=False)
    print(f"\n✓ CSV: cross_validation_summary.csv")
    print(f"✓ CSV: per_drug_comparison.csv")

    # ── Графіки ───────────────────────────────────────────────
    print("\n[Графіки]")
    plot_scatter_grid(all_per_drug, P.COMPARISON_DIR)
    plot_r_comparison(summary_df,   P.COMPARISON_DIR)
    plot_k_eff_match(summary_df,    P.COMPARISON_DIR)

    # ── XLSX ──────────────────────────────────────────────────
    print("\n[XLSX звіт]")
    save_xlsx(summary_df, per_drug_all, P.COMPARISON_DIR / "cross_validation_report.xlsx")

    # ── Фінальний підсумок ────────────────────────────────────
    print(f"\n{'═'*65}")
    print("ПІДСУМОК КРОС-ВАЛІДАЦІЇ")
    print(f"{'═'*65}")
    print(f"{'Варіант':<32} {'r':>7}  {'K_EFF%':>7}  {'MAE':>7}  Статус")
    print(f"{'─'*65}")
    for _, row in summary_df.iterrows():
        r_str  = f"{row['COEF_1_pearson_r']:.4f}" if row['COEF_1_pearson_r'] else "N/A"
        status = "✓ STABLE" if row["STABLE"] else "✗ UNSTABLE"
        print(f"  {row['LABEL']:<30} {r_str:>7}  "
              f"{row['K_EFF_match_pct']:>6}%  {row['COEF_1_MAE']:>7.4f}  {status}")
    print(f"{'═'*65}\n")


if __name__ == "__main__":
    main()
