"""
Ц-04 прообраз | Unified Coefficient Pipeline
Script 05: Cross-Validation SP3 vs SP1

Мета:
  Перевірити стабільність обчислених коефіцієнтів при зміні набору ринків.
  SP3 = 144 нові ринки; SP1 = 99 ринків без аптечних пунктів.
  Обидва є підмножинами SP4 (243 ринки) і НЕ перетинаються.

  Логіка production-валідації:
    В продакшені ринки формуються динамічно per аптека-клієнт через SQL.
    Кожен препарат бачить 20-150 випадкових ринків з ~1500 доступних.
    Отже, різниця між SP3 та SP1 симулює зміну вибірки ринків →
    якщо алгоритм стабільний, коефіцієнти мають збігатись (r > 0.95).

Вхід:
  pipeline/data/output/sp3/drug_coefficients_final.csv
  pipeline/data/output/sp1/drug_coefficients_final.csv

Вихід:
  results/cross_validation/sp3_vs_sp1_comparison.csv   — per-drug таблиця
  results/cross_validation/cross_validation_report.xlsx — зведений звіт
  results/cross_validation/charts/                      — графіки
"""

import sys
from pathlib import Path

# ── path bootstrap ─────────────────────────────────────────────────────────
_PIPELINE_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_PIPELINE_ROOT))

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker as ticker
from scipy import stats
from openpyxl import load_workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter

import config.paths as P

# ═══════════════════════════════════════════════════════════════
# ШЛЯХИ
# ═══════════════════════════════════════════════════════════════

SP3_CSV = P.PIPELINE_ROOT / "data" / "output" / "sp3" / "drug_coefficients_final.csv"
SP1_CSV = P.PIPELINE_ROOT / "data" / "output" / "sp1" / "drug_coefficients_final.csv"

CROSS_VAL_DIR = P.STUDY_03_ROOT / "results" / "cross_validation"
CHARTS_DIR    = CROSS_VAL_DIR / "charts"
OUTPUT_CSV    = CROSS_VAL_DIR / "sp3_vs_sp1_comparison.csv"
OUTPUT_XLSX   = CROSS_VAL_DIR / "cross_validation_report.xlsx"

CROSS_VAL_DIR.mkdir(parents=True, exist_ok=True)
CHARTS_DIR.mkdir(parents=True, exist_ok=True)

# ═══════════════════════════════════════════════════════════════
# 1. ЗАВАНТАЖЕННЯ ТА ЗЛИТТЯ ДАНИХ
# ═══════════════════════════════════════════════════════════════

print("═" * 60)
print("Script 05: Cross-Validation SP3 vs SP1")
print("═" * 60)

sp3_raw = pd.read_csv(SP3_CSV)
sp1_raw = pd.read_csv(SP1_CSV)
print(f"SP3 завантажено: {len(sp3_raw)} рядків")
print(f"SP1 завантажено: {len(sp1_raw)} рядків")

# Фільтруємо тільки COMPUTED
sp3 = sp3_raw[sp3_raw["STATUS"] == "COMPUTED"].copy()
sp1 = sp1_raw[sp1_raw["STATUS"] == "COMPUTED"].copy()
print(f"\nCOMPUTED SP3: {len(sp3)} | SP1: {len(sp1)}")

# Inner join — препарати з достатніми даними в ОБОХ датасетах
sp3_idx = sp3.set_index("DRUGS_ID")
sp1_idx = sp1.set_index("DRUGS_ID")
m = sp3_idx.join(sp1_idx, lsuffix="_sp3", rsuffix="_sp1", how="inner")
print(f"Inner join (обидва COMPUTED): {len(m)} препаратів")

# Тільки в SP3 (недостатньо ринків у SP1)
sp3_only_ids = set(sp3["DRUGS_ID"]) - set(sp1["DRUGS_ID"])
sp1_only_ids = set(sp1["DRUGS_ID"]) - set(sp3["DRUGS_ID"])
print(f"Тільки в SP3 COMPUTED: {len(sp3_only_ids)} (нижче порогу у SP1)")
print(f"Тільки в SP1 COMPUTED: {len(sp1_only_ids)}")

# ═══════════════════════════════════════════════════════════════
# 2. PER-DRUG COMPARISON TABLE
# ═══════════════════════════════════════════════════════════════

COEF_COLS = ["COEF_1", "COEF_2", "COEF_3"]

rows = []
for drug_id, row in m.iterrows():
    cls = row["DRUG_CLASS_sp3"]

    coef_diffs = {}
    for c in COEF_COLS:
        v3 = row.get(f"{c}_sp3")
        v1 = row.get(f"{c}_sp1")
        if pd.notna(v3) and pd.notna(v1):
            coef_diffs[f"{c}_diff"] = round(float(v3) - float(v1), 6)
            coef_diffs[f"{c}_abs_diff"] = round(abs(float(v3) - float(v1)), 6)
        else:
            coef_diffs[f"{c}_diff"] = None
            coef_diffs[f"{c}_abs_diff"] = None

    k_match   = int(row["K_EFF_sp3"]) == int(row["K_EFF_sp1"]) if pd.notna(row["K_EFF_sp3"]) and pd.notna(row["K_EFF_sp1"]) else None
    ct_match  = row["COEF_TYPE_sp3"] == row["COEF_TYPE_sp1"]
    mth_match = row["METHOD_USED_sp3"] == row["METHOD_USED_sp1"]

    entry = {
        "DRUGS_ID":        drug_id,
        "DRUGS_NAME":      row["DRUGS_NAME_sp3"],
        "INN_NAME":        row["INN_NAME_sp3"],
        "DRUG_CLASS":      cls,
        "BL_SUB_CLASS":    row.get("BL_SUB_CLASS_sp3"),
        "K_EFF_sp3":       row["K_EFF_sp3"],
        "K_EFF_sp1":       row["K_EFF_sp1"],
        "K_EFF_MATCH":     k_match,
        "COEF_TYPE_sp3":   row["COEF_TYPE_sp3"],
        "COEF_TYPE_sp1":   row["COEF_TYPE_sp1"],
        "CT_MATCH":        ct_match,
        "METHOD_sp3":      row["METHOD_USED_sp3"],
        "METHOD_sp1":      row["METHOD_USED_sp1"],
        "METHOD_MATCH":    mth_match,
        "N_MARKETS_sp3":   row["N_MARKETS_sp3"],
        "N_MARKETS_sp1":   row["N_MARKETS_sp1"],
        "COEF_1_sp3":      row.get("COEF_1_sp3"),
        "COEF_1_sp1":      row.get("COEF_1_sp1"),
        "COEF_2_sp3":      row.get("COEF_2_sp3"),
        "COEF_2_sp1":      row.get("COEF_2_sp1"),
        "COEF_3_sp3":      row.get("COEF_3_sp3"),
        "COEF_3_sp1":      row.get("COEF_3_sp1"),
        **coef_diffs,
    }
    rows.append(entry)

comp_df = pd.DataFrame(rows)
comp_df.to_csv(OUTPUT_CSV, index=False)
print(f"\n✓ Per-drug comparison CSV: {OUTPUT_CSV}")

# ═══════════════════════════════════════════════════════════════
# 3. СТАТИСТИКА PER CLASS
# ═══════════════════════════════════════════════════════════════

CLASS_ORDER = ["UNIMODAL", "MULTIMODAL_SPREAD", "MULTIMODAL_PEAKS", "BORDERLINE"]

class_stats = []
for cls in CLASS_ORDER:
    sub = comp_df[comp_df["DRUG_CLASS"] == cls].copy()
    if len(sub) == 0:
        continue

    c1_sp3 = sub["COEF_1_sp3"].dropna()
    c1_sp1 = sub["COEF_1_sp1"].dropna()
    valid_idx = c1_sp3.index.intersection(c1_sp1.index)

    if len(valid_idx) >= 3:
        r, pval = stats.pearsonr(c1_sp3[valid_idx], c1_sp1[valid_idx])
    else:
        r, pval = np.nan, np.nan

    k_match_n  = sub["K_EFF_MATCH"].sum() if sub["K_EFF_MATCH"].notna().any() else np.nan
    ct_match_n = sub["CT_MATCH"].sum()
    mae        = sub["COEF_1_abs_diff"].mean()
    med_diff   = sub["COEF_1_abs_diff"].median()

    class_stats.append({
        "DRUG_CLASS":        cls,
        "N_both_computed":   len(sub),
        "COEF_1_pearson_r":  round(r, 4) if not np.isnan(r) else "N/A",
        "COEF_1_pearson_p":  round(pval, 4) if not np.isnan(pval) else "N/A",
        "K_EFF_match":       int(k_match_n) if not np.isnan(k_match_n) else "N/A",
        "K_EFF_diff":        int(len(sub) - k_match_n) if not np.isnan(k_match_n) else "N/A",
        "CT_match":          int(ct_match_n),
        "CT_diff":           int(len(sub) - ct_match_n),
        "COEF_1_MAE":        round(mae, 4) if not np.isnan(mae) else "N/A",
        "COEF_1_median_diff":round(med_diff, 4) if not np.isnan(med_diff) else "N/A",
        "STABLE":            r >= 0.95 if not np.isnan(r) else False,
    })

stats_df = pd.DataFrame(class_stats)

print("\n── Cross-Validation Results ──────────────────────────────")
for _, row in stats_df.iterrows():
    stable = "✓ STABLE" if row["STABLE"] else "✗ UNSTABLE"
    print(f"  {row['DRUG_CLASS']:20s}  N={row['N_both_computed']:4d}  "
          f"r={row['COEF_1_pearson_r']}  K_diff={row['K_EFF_diff']}/{row['N_both_computed']}  "
          f"CT_diff={row['CT_diff']}/{row['N_both_computed']}  MAE={row['COEF_1_MAE']}  {stable}")

# ═══════════════════════════════════════════════════════════════
# 4. COVERAGE SUMMARY
# ═══════════════════════════════════════════════════════════════

coverage_rows = []
for cls in CLASS_ORDER:
    sp3_cls = sp3_raw[sp3_raw["DRUG_CLASS"] == cls]
    sp1_cls = sp1_raw[sp1_raw["DRUG_CLASS"] == cls]
    sp3_computed = sp3_cls[sp3_cls["STATUS"] == "COMPUTED"]
    sp1_computed = sp1_cls[sp1_cls["STATUS"] == "COMPUTED"]
    both_ids = set(sp3_computed["DRUGS_ID"]) & set(sp1_computed["DRUGS_ID"])
    coverage_rows.append({
        "DRUG_CLASS":       cls,
        "N_total_drugs":    len(sp3_cls),
        "SP3_computed":     len(sp3_computed),
        "SP1_computed":     len(sp1_computed),
        "Both_computed":    len(both_ids),
        "SP3_insufficient": len(sp3_cls[sp3_cls["STATUS"] == "INSUFFICIENT"]),
        "SP1_insufficient": len(sp1_cls[sp1_cls["STATUS"] == "INSUFFICIENT"]),
    })
coverage_df = pd.DataFrame(coverage_rows)

# ═══════════════════════════════════════════════════════════════
# 5. ГРАФІКИ
# ═══════════════════════════════════════════════════════════════

def scatter_coef1(cls_name, df_sub, ax, r_val):
    """Scatter plot COEF_1 SP3 vs SP1 for one class."""
    valid = df_sub.dropna(subset=["COEF_1_sp3", "COEF_1_sp1"])
    x = valid["COEF_1_sp3"].values
    y = valid["COEF_1_sp1"].values

    ax.scatter(x, y, alpha=0.65, s=40, color="#2563EB", edgecolors="white", linewidths=0.5)
    lo = min(x.min(), y.min()) - 0.03
    hi = max(x.max(), y.max()) + 0.03
    ax.plot([lo, hi], [lo, hi], "k--", lw=1, alpha=0.4, label="y=x")
    ax.set_xlim(lo, hi); ax.set_ylim(lo, hi)
    ax.set_xlabel("COEF_1 (SP3)", fontsize=9)
    ax.set_ylabel("COEF_1 (SP1)", fontsize=9)
    ax.set_title(f"{cls_name}  (N={len(valid)})", fontsize=10, fontweight="bold")
    color = "#16A34A" if r_val >= 0.95 else "#DC2626"
    ax.text(0.05, 0.92, f"r = {r_val:.4f}", transform=ax.transAxes,
            fontsize=10, color=color, fontweight="bold")
    ax.grid(True, alpha=0.3)

# ── 5.1 Overview scatter (2x2) ────────────────────────────────
fig, axes = plt.subplots(2, 2, figsize=(12, 10))
fig.suptitle("Cross-Validation SP3 vs SP1: COEF_1 scatter per клас", fontsize=13, fontweight="bold")
axes_flat = axes.flatten()

for i, cls in enumerate(CLASS_ORDER):
    ax = axes_flat[i]
    sub = comp_df[comp_df["DRUG_CLASS"] == cls]
    row_stats = stats_df[stats_df["DRUG_CLASS"] == cls]
    if len(row_stats) == 0 or len(sub) < 2:
        ax.text(0.5, 0.5, f"{cls}\nN={len(sub)} — insufficient", ha="center", va="center",
                transform=ax.transAxes, fontsize=10)
        ax.set_title(cls, fontsize=10, fontweight="bold")
        continue
    r_val = row_stats.iloc[0]["COEF_1_pearson_r"]
    if r_val == "N/A":
        r_val = 0.0
    scatter_coef1(cls, sub, ax, float(r_val))

plt.tight_layout()
fig.savefig(CHARTS_DIR / "01_coef1_scatter_overview.png", dpi=150, bbox_inches="tight")
plt.close(fig)
print(f"  ✓ chart: 01_coef1_scatter_overview.png")

# ── 5.2 SPREAD K_EFF transition heatmap ──────────────────────
spread_sub = comp_df[comp_df["DRUG_CLASS"] == "MULTIMODAL_SPREAD"].copy()
if len(spread_sub) >= 3:
    ct = pd.crosstab(spread_sub["K_EFF_sp3"].astype(int),
                     spread_sub["K_EFF_sp1"].astype(int))
    ct.index.name   = "SP3 K_EFF"
    ct.columns.name = "SP1 K_EFF"

    fig, ax = plt.subplots(figsize=(6, 5))
    im = ax.imshow(ct.values, cmap="YlOrRd", aspect="auto")
    ax.set_xticks(range(len(ct.columns))); ax.set_xticklabels(ct.columns)
    ax.set_yticks(range(len(ct.index)));   ax.set_yticklabels(ct.index)
    ax.set_xlabel("SP1 K_EFF", fontsize=10)
    ax.set_ylabel("SP3 K_EFF", fontsize=10)
    ax.set_title("MULTIMODAL_SPREAD: K_EFF transition SP3→SP1", fontsize=11, fontweight="bold")
    for ii in range(len(ct.index)):
        for jj in range(len(ct.columns)):
            v = ct.values[ii, jj]
            if v > 0:
                ax.text(jj, ii, str(v), ha="center", va="center",
                        fontsize=12, fontweight="bold",
                        color="white" if v > ct.values.max() * 0.6 else "black")
    plt.colorbar(im, ax=ax, shrink=0.8)
    plt.tight_layout()
    fig.savefig(CHARTS_DIR / "02_spread_k_eff_heatmap.png", dpi=150, bbox_inches="tight")
    plt.close(fig)
    print(f"  ✓ chart: 02_spread_k_eff_heatmap.png")

# ── 5.3 SPREAD COEF_1 scatter with color by K_EFF_MATCH ──────
if len(spread_sub) >= 3:
    valid_s = spread_sub.dropna(subset=["COEF_1_sp3", "COEF_1_sp1"])
    matched   = valid_s[valid_s["K_EFF_MATCH"] == True]
    mismatched = valid_s[valid_s["K_EFF_MATCH"] == False]

    fig, ax = plt.subplots(figsize=(7, 6))
    ax.scatter(matched["COEF_1_sp3"], matched["COEF_1_sp1"],
               color="#16A34A", alpha=0.7, s=50, label=f"K_EFF збігається (N={len(matched)})")
    ax.scatter(mismatched["COEF_1_sp3"], mismatched["COEF_1_sp1"],
               color="#DC2626", alpha=0.7, s=50, marker="^", label=f"K_EFF різниться (N={len(mismatched)})")

    lo = min(valid_s["COEF_1_sp3"].min(), valid_s["COEF_1_sp1"].min()) - 0.03
    hi = max(valid_s["COEF_1_sp3"].max(), valid_s["COEF_1_sp1"].max()) + 0.03
    ax.plot([lo, hi], [lo, hi], "k--", lw=1, alpha=0.4)
    ax.set_xlim(lo, hi); ax.set_ylim(lo, hi)
    ax.set_xlabel("COEF_1 (SP3)", fontsize=10)
    ax.set_ylabel("COEF_1 (SP1)", fontsize=10)
    ax.set_title("MULTIMODAL_SPREAD: COEF_1 scatter\n(розфарбовано за збігом K_EFF)", fontsize=11, fontweight="bold")

    r_all = stats_df.loc[stats_df["DRUG_CLASS"]=="MULTIMODAL_SPREAD", "COEF_1_pearson_r"].values
    if len(r_all) > 0 and r_all[0] != "N/A":
        ax.text(0.05, 0.92, f"r = {r_all[0]:.4f} (всі N={len(valid_s)})",
                transform=ax.transAxes, fontsize=10, color="#DC2626", fontweight="bold")
    ax.legend(fontsize=9)
    ax.grid(True, alpha=0.3)
    plt.tight_layout()
    fig.savefig(CHARTS_DIR / "03_spread_coef1_k_match.png", dpi=150, bbox_inches="tight")
    plt.close(fig)
    print(f"  ✓ chart: 03_spread_coef1_k_match.png")

# ── 5.4 Bar chart: coverage per class ────────────────────────
fig, ax = plt.subplots(figsize=(10, 5))
x = np.arange(len(coverage_df))
w = 0.25
ax.bar(x - w, coverage_df["N_total_drugs"],  width=w, label="Всього SKU",   color="#94A3B8")
ax.bar(x,     coverage_df["SP3_computed"],    width=w, label="SP3 COMPUTED", color="#3B82F6")
ax.bar(x + w, coverage_df["SP1_computed"],    width=w, label="SP1 COMPUTED", color="#F59E0B")
ax.set_xticks(x)
ax.set_xticklabels(coverage_df["DRUG_CLASS"], rotation=15, ha="right")
ax.set_ylabel("Кількість препаратів")
ax.set_title("Покриття per клас: SP3 vs SP1 COMPUTED", fontsize=12, fontweight="bold")
ax.legend()
ax.grid(True, axis="y", alpha=0.3)
plt.tight_layout()
fig.savefig(CHARTS_DIR / "04_coverage_bar.png", dpi=150, bbox_inches="tight")
plt.close(fig)
print(f"  ✓ chart: 04_coverage_bar.png")

# ═══════════════════════════════════════════════════════════════
# 6. XLSX ЗВІТ
# ═══════════════════════════════════════════════════════════════

print("\nФормування XLSX звіту...")

HEADER_FILL  = PatternFill("solid", fgColor="1E3A5F")
HEADER_FONT  = Font(bold=True, color="FFFFFF")
ALT_FILL     = PatternFill("solid", fgColor="F0F4FF")
GOOD_FILL    = PatternFill("solid", fgColor="D1FAE5")
WARN_FILL    = PatternFill("solid", fgColor="FEF3C7")
BAD_FILL     = PatternFill("solid", fgColor="FEE2E2")

def style_header(ws):
    for cell in ws[1]:
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal="center", wrap_text=True)

def auto_width(ws, extra=2):
    for col in ws.columns:
        max_len = max((len(str(c.value or "")) for c in col), default=8)
        ws.column_dimensions[get_column_letter(col[0].column)].width = min(max_len + extra, 40)

with pd.ExcelWriter(OUTPUT_XLSX, engine="openpyxl") as writer:
    # Sheet 1: Summary
    stats_df.to_excel(writer, sheet_name="Summary", index=False)
    ws = writer.sheets["Summary"]
    style_header(ws)
    for row in ws.iter_rows(min_row=2):
        r_val = row[2].value  # COEF_1_pearson_r
        try:
            r_f = float(r_val)
            fill = GOOD_FILL if r_f >= 0.95 else (WARN_FILL if r_f >= 0.70 else BAD_FILL)
        except (ValueError, TypeError):
            fill = ALT_FILL
        for cell in row:
            if cell.row % 2 == 0:
                if cell.column == 3:
                    cell.fill = fill
                else:
                    cell.fill = ALT_FILL
    auto_width(ws)

    # Sheet 2: Coverage
    coverage_df.to_excel(writer, sheet_name="Coverage", index=False)
    ws = writer.sheets["Coverage"]
    style_header(ws)
    auto_width(ws)

    # Sheet 3: SPREAD detail
    spread_detail = comp_df[comp_df["DRUG_CLASS"] == "MULTIMODAL_SPREAD"].copy()
    spread_detail.to_excel(writer, sheet_name="SPREAD_detail", index=False)
    ws = writer.sheets["SPREAD_detail"]
    style_header(ws)
    k_match_col = list(spread_detail.columns).index("K_EFF_MATCH") + 1
    for row in ws.iter_rows(min_row=2):
        match_cell = row[k_match_col - 1]
        fill = GOOD_FILL if match_cell.value else BAD_FILL
        for cell in row:
            cell.fill = fill
    auto_width(ws)

    # Sheet 4: UNIMODAL detail
    uni_detail = comp_df[comp_df["DRUG_CLASS"] == "UNIMODAL"].copy()
    uni_detail.to_excel(writer, sheet_name="UNIMODAL_detail", index=False)
    ws = writer.sheets["UNIMODAL_detail"]
    style_header(ws)
    auto_width(ws)

    # Sheet 5: BORDERLINE detail
    bl_detail = comp_df[comp_df["DRUG_CLASS"] == "BORDERLINE"].copy()
    bl_detail.to_excel(writer, sheet_name="BORDERLINE_detail", index=False)
    ws = writer.sheets["BORDERLINE_detail"]
    style_header(ws)
    auto_width(ws)

    # Sheet 6: All drugs
    comp_df.to_excel(writer, sheet_name="All_drugs", index=False)
    ws = writer.sheets["All_drugs"]
    style_header(ws)
    auto_width(ws)

print(f"  ✓ XLSX звіт: {OUTPUT_XLSX}")

# ═══════════════════════════════════════════════════════════════
# 7. ПІДСУМОК
# ═══════════════════════════════════════════════════════════════

print("\n" + "═" * 60)
print("ПІДСУМОК КРОС-ВАЛІДАЦІЇ SP3 vs SP1")
print("═" * 60)
print(f"Всього препаратів (обидва COMPUTED): {len(comp_df)}")
print()
for _, row in stats_df.iterrows():
    r_val = row["COEF_1_pearson_r"]
    status = "✓ STABLE (r ≥ 0.95)" if row["STABLE"] else "✗ UNSTABLE (r < 0.95)"
    print(f"  {row['DRUG_CLASS']:22s}  N={row['N_both_computed']:4d}  r={r_val:7}  {status}")

print()
print("Файли збережено:")
print(f"  {OUTPUT_CSV}")
print(f"  {OUTPUT_XLSX}")
print(f"  {CHARTS_DIR}/*.png")
print("═" * 60)
