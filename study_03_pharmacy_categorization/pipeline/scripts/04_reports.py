"""
Ц-04 прообраз | Unified Coefficient Pipeline
Script 04: Звіти — XLSX + графіки + summary

Мета:
  Сформувати фінальні артефакти з drug_coefficients_final.csv:
    1. drug_coefficients_final.xlsx — головна таблиця (форматована)
    2. pipeline_summary.xlsx        — зведений звіт (статистики)
    3. charts/04_coef_overview.png  — розподіл COEF_1 per клас (violin + strip)
    4. charts/04_stability.png      — матриця стабільності per клас

Вхід:
  data/output/drug_coefficients_final.csv

Вихід:
  results/reports/drug_coefficients_final.xlsx
  results/reports/pipeline_summary.xlsx
  results/charts/04_coef_overview.png
  results/charts/04_stability.png

Запуск:
  /opt/miniconda3/envs/proxima/bin/python3 \
      substitution_coefficient_validation/study_03_pharmacy_categorization/ \
      pipeline/scripts/04_reports.py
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
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from openpyxl import Workbook
from openpyxl.styles import (
    Font, PatternFill, Alignment, Border, Side, numbers
)
from openpyxl.utils import get_column_letter

# ═══════════════════════════════════════════════════════════════
# 1. ЗАВАНТАЖЕННЯ ДАНИХ
# ═══════════════════════════════════════════════════════════════

print("=" * 60)
print("Script 04 — Формування звітів")
print(f"Датасет : {cfg.CURRENT_DATASET_LABEL}")
print("=" * 60)

if not cfg.LIBRARY_CSV.exists():
    raise FileNotFoundError(
        f"Не знайдено: {cfg.LIBRARY_CSV}\n"
        "Спочатку запустіть Script 03."
    )

df = pd.read_csv(cfg.LIBRARY_CSV)
print(f"\n[load] Рядків: {len(df)} | COMPUTED: {(df['STATUS']=='COMPUTED').sum()}")

cfg.CHARTS_DIR.mkdir(parents=True, exist_ok=True)
cfg.REPORTS_DIR.mkdir(parents=True, exist_ok=True)

# ═══════════════════════════════════════════════════════════════
# 2. КОЛЬОРОВА СХЕМА
# ═══════════════════════════════════════════════════════════════

# XLSX кольори (openpyxl hex без #)
COLORS = {
    "header":            "1F4E79",   # темно-синій
    "header_font":       "FFFFFF",
    P.CLASS_UNIMODAL:    "E8F5E9",   # зелений
    P.CLASS_SPREAD:      "E3F2FD",   # блакитний
    P.CLASS_PEAKS:       "FFF3E0",   # помаранчевий
    P.CLASS_BORDERLINE:  "F3E5F5",   # ліловий
    "INSUFFICIENT":      "FAFAFA",   # світло-сірий
    "HIGH":              "C8E6C9",
    "MEDIUM":            "FFF9C4",
    "LOW":               "FFCDD2",
    "section_header":    "CFD8DC",
}

# Matplotlib кольори per клас
MPL_COLORS = {
    P.CLASS_UNIMODAL:   "#4CAF50",
    P.CLASS_SPREAD:     "#2196F3",
    P.CLASS_PEAKS:      "#FF9800",
    P.CLASS_BORDERLINE: "#9C27B0",
}


# ═══════════════════════════════════════════════════════════════
# 3. XLSX — ГОЛОВНА ТАБЛИЦЯ КОЕФІЦІЄНТІВ
# ═══════════════════════════════════════════════════════════════

def build_coef_xlsx(df: pd.DataFrame, out_path: Path) -> None:
    """
    Аркуш 1: Coefficients — форматована таблиця.
    Аркуш 2: By Class     — зведення per DRUG_CLASS.
    Аркуш 3: Metadata     — параметри запуску.
    """
    wb = Workbook()

    # ─── Аркуш 1: Coefficients ────────────────────────────────
    ws = wb.active
    ws.title = "Coefficients"

    # Заголовки
    DISPLAY_COLS = [
        "DRUGS_ID", "DRUGS_NAME", "INN_NAME",
        "DRUG_CLASS", "BL_SUB_CLASS",
        "STATUS", "METHOD_USED",
        "K_EFF", "GMM_STABILITY", "COEF_STABILITY",
        "COEF_TYPE",
        "COEF_1", "COEF_2", "COEF_3", "COEF_4",
        "BOUNDARY_1", "BOUNDARY_2", "BOUNDARY_3",
        "N_MARKETS", "DATASET",
    ]
    # Тільки ті що є
    display = [c for c in DISPLAY_COLS if c in df.columns]

    # Ширина стовпців (приблизна)
    col_widths = {
        "DRUGS_ID": 10, "DRUGS_NAME": 55, "INN_NAME": 22,
        "DRUG_CLASS": 22, "BL_SUB_CLASS": 15,
        "STATUS": 14, "METHOD_USED": 12,
        "K_EFF": 7, "GMM_STABILITY": 15, "COEF_STABILITY": 16,
        "COEF_TYPE": 14,
        "COEF_1": 9, "COEF_2": 9, "COEF_3": 9, "COEF_4": 9,
        "BOUNDARY_1": 12, "BOUNDARY_2": 12, "BOUNDARY_3": 12,
        "N_MARKETS": 11, "DATASET": 8,
    }

    header_fill = PatternFill("solid", fgColor=COLORS["header"])
    header_font = Font(bold=True, color=COLORS["header_font"], size=10)
    center_align = Alignment(horizontal="center", vertical="center", wrap_text=False)

    for col_idx, col_name in enumerate(display, start=1):
        cell = ws.cell(row=1, column=col_idx, value=col_name)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = center_align
        ws.column_dimensions[get_column_letter(col_idx)].width = col_widths.get(col_name, 12)

    ws.row_dimensions[1].height = 20
    ws.freeze_panes = "A2"

    # Рядки даних
    for row_idx, (_, row) in enumerate(df[display].iterrows(), start=2):
        drug_class = str(row.get("DRUG_CLASS", ""))
        status     = str(row.get("STATUS", "COMPUTED"))
        stab       = str(row.get("COEF_STABILITY", ""))

        # Фон рядка за класом / статусом
        if status == "INSUFFICIENT":
            row_color = COLORS["INSUFFICIENT"]
        else:
            row_color = COLORS.get(drug_class, "FFFFFF")

        row_fill = PatternFill("solid", fgColor=row_color)

        for col_idx, col_name in enumerate(display, start=1):
            val  = row[col_name]
            cell = ws.cell(row=row_idx, column=col_idx, value=val if pd.notna(val) else None)
            cell.fill = row_fill
            cell.alignment = Alignment(horizontal="left" if col_name in ("DRUGS_NAME", "INN_NAME")
                                       else "center", vertical="center")

            # Підсвітка COEF_STABILITY
            if col_name == "COEF_STABILITY" and stab in COLORS:
                cell.fill = PatternFill("solid", fgColor=COLORS[stab])
                cell.font = Font(bold=True)

            # Числовий формат для коефіцієнтів
            if col_name.startswith("COEF_") or col_name.startswith("BOUNDARY_"):
                cell.number_format = "0.0000"
            if col_name == "GMM_STABILITY":
                cell.number_format = "0.000"

    # ─── Аркуш 2: By Class ────────────────────────────────────
    ws2 = wb.create_sheet("By Class")
    computed = df[df["STATUS"] == "COMPUTED"]

    headers2 = ["DRUG_CLASS", "N_DRUGS", "GMM", "THRESHOLD", "MEDIAN",
                "HIGH_STAB", "MEDIUM_STAB", "LOW_STAB",
                "AVG_COEF_1", "MED_N_MARKETS"]

    for col_idx, h in enumerate(headers2, start=1):
        cell = ws2.cell(row=1, column=col_idx, value=h)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = center_align
        ws2.column_dimensions[get_column_letter(col_idx)].width = 14

    for row_idx, cls in enumerate(P.ALL_CLASSES, start=2):
        sub = computed[computed["DRUG_CLASS"] == cls]
        n   = len(sub)
        ws2.cell(row=row_idx, column=1, value=cls)
        ws2.cell(row=row_idx, column=2, value=n)
        ws2.cell(row=row_idx, column=3, value=int((sub["METHOD_USED"] == "GMM").sum()))
        ws2.cell(row=row_idx, column=4, value=int((sub["METHOD_USED"] == "THRESHOLD").sum()))
        ws2.cell(row=row_idx, column=5, value=int((sub["METHOD_USED"] == "MEDIAN").sum()))
        ws2.cell(row=row_idx, column=6, value=int((sub["COEF_STABILITY"] == "HIGH").sum()))
        ws2.cell(row=row_idx, column=7, value=int((sub["COEF_STABILITY"] == "MEDIUM").sum()))
        ws2.cell(row=row_idx, column=8, value=int((sub["COEF_STABILITY"] == "LOW").sum()))
        avg_c1 = round(sub["COEF_1"].mean(), 4) if n > 0 and sub["COEF_1"].notna().any() else None
        ws2.cell(row=row_idx, column=9, value=avg_c1)
        med_nm = int(sub["N_MARKETS"].median()) if n > 0 else None
        ws2.cell(row=row_idx, column=10, value=med_nm)

        fill = PatternFill("solid", fgColor=COLORS.get(cls, "FFFFFF"))
        for col_idx in range(1, len(headers2) + 1):
            ws2.cell(row=row_idx, column=col_idx).fill = fill

    # ─── Аркуш 3: Metadata ────────────────────────────────────
    ws3 = wb.create_sheet("Metadata")
    meta_rows = [
        ("Параметр", "Значення"),
        ("DATASET",        cfg.SOURCE_DATASET),
        ("DATASET_LABEL",  cfg.CURRENT_DATASET_LABEL),
        ("MIN_N_MARKETS",  P.MIN_N_MARKETS),
        ("BOOTSTRAP_N",    P.BOOTSTRAP_N),
        ("BOOTSTRAP_FRAC", P.BOOTSTRAP_FRAC),
        ("SPREAD_GMM_STABILITY_THRESH", P.SPREAD_GMM_STABILITY_THRESH),
        ("BL_GMM_STABILITY_THRESH",     P.BL_GMM_STABILITY_THRESH),
        ("BL_IQR_SPREAD_THRESHOLD",     P.BL_IQR_SPREAD_THRESHOLD),
        ("GMM_BIC_DELTA_THRESH",        P.GMM_BIC_DELTA_THRESH),
        ("TOTAL_DRUGS",   len(df)),
        ("COMPUTED",      int((df["STATUS"] == "COMPUTED").sum())),
        ("INSUFFICIENT",  int((df["STATUS"] == "INSUFFICIENT").sum())),
    ]
    for r_idx, (k, v) in enumerate(meta_rows, start=1):
        ws3.cell(row=r_idx, column=1, value=k).font = Font(bold=(r_idx == 1))
        ws3.cell(row=r_idx, column=2, value=v)
    ws3.column_dimensions["A"].width = 32
    ws3.column_dimensions["B"].width = 22

    wb.save(out_path)
    print(f"[xlsx] {out_path.name} → {len(df)} рядків, 3 аркуші")


# ═══════════════════════════════════════════════════════════════
# 4. XLSX — PIPELINE SUMMARY
# ═══════════════════════════════════════════════════════════════

def build_summary_xlsx(df: pd.DataFrame, out_path: Path) -> None:
    """Зведений звіт: загальна статистика + per-class деталі."""
    wb = Workbook()
    ws = wb.active
    ws.title = "Pipeline Summary"

    header_fill = PatternFill("solid", fgColor=COLORS["header"])
    header_font = Font(bold=True, color=COLORS["header_font"], size=11)
    section_fill = PatternFill("solid", fgColor=COLORS["section_header"])

    def write_header(row: int, text: str) -> None:
        cell = ws.cell(row=row, column=1, value=text)
        cell.fill = section_fill
        cell.font = Font(bold=True, size=11)
        ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=4)

    def write_kv(row: int, key: str, val) -> None:
        ws.cell(row=row, column=1, value=key).font = Font(bold=True)
        ws.cell(row=row, column=2, value=val)

    # ─── Загальна статистика ───────────────────────────────────
    r = 1
    write_header(r, "▌ Загальна статистика"); r += 1
    write_kv(r, "Датасет",           cfg.CURRENT_DATASET_LABEL); r += 1
    write_kv(r, "Всього препаратів", len(df)); r += 1
    write_kv(r, "COMPUTED",          int((df["STATUS"] == "COMPUTED").sum())); r += 1
    write_kv(r, "INSUFFICIENT",      int((df["STATUS"] == "INSUFFICIENT").sum())); r += 1
    r += 1

    # ─── Per-class ────────────────────────────────────────────
    write_header(r, "▌ Розподіл по класах"); r += 1
    for h_col, h_txt in zip([1, 2, 3, 4],
                             ["Клас", "N_DRUGS", "HIGH_STAB%", "MULTI_COEF%"]):
        cell = ws.cell(row=r, column=h_col, value=h_txt)
        cell.fill = header_fill
        cell.font = header_font
    r += 1

    computed = df[df["STATUS"] == "COMPUTED"]
    for cls in P.ALL_CLASSES:
        sub = computed[computed["DRUG_CLASS"] == cls]
        n   = len(sub)
        high_pct  = round(100 * (sub["COEF_STABILITY"] == "HIGH").sum() / n,  1) if n > 0 else 0
        multi_pct = round(100 * (sub["COEF_TYPE"] == "MULTI_COEF").sum() / n, 1) if n > 0 else 0
        ws.cell(row=r, column=1, value=cls)
        ws.cell(row=r, column=2, value=n)
        ws.cell(row=r, column=3, value=high_pct)
        ws.cell(row=r, column=4, value=multi_pct)
        fill = PatternFill("solid", fgColor=COLORS.get(cls, "FFFFFF"))
        for c in range(1, 5):
            ws.cell(row=r, column=c).fill = fill
        r += 1

    r += 1

    # ─── Stability breakdown ─────────────────────────────────
    write_header(r, "▌ Stability breakdown (COMPUTED)"); r += 1
    for h_col, h_txt in zip([1, 2, 3, 4], ["Stability", "N", "%", ""]):
        cell = ws.cell(row=r, column=h_col, value=h_txt)
        cell.fill = header_fill
        cell.font = header_font
    r += 1
    n_computed = len(computed)
    for stab in ["HIGH", "MEDIUM", "LOW"]:
        cnt = int((computed["COEF_STABILITY"] == stab).sum())
        pct = round(100 * cnt / n_computed, 1) if n_computed > 0 else 0
        ws.cell(row=r, column=1, value=stab)
        ws.cell(row=r, column=2, value=cnt)
        ws.cell(row=r, column=3, value=pct)
        ws.cell(row=r, column=1).fill = PatternFill("solid", fgColor=COLORS.get(stab, "FFFFFF"))
        r += 1

    r += 1

    # ─── Method breakdown ────────────────────────────────────
    write_header(r, "▌ Method breakdown (COMPUTED)"); r += 1
    for method in ["GMM", "THRESHOLD", "MEDIAN"]:
        cnt = int((computed["METHOD_USED"] == method).sum())
        pct = round(100 * cnt / n_computed, 1) if n_computed > 0 else 0
        ws.cell(row=r, column=1, value=method)
        ws.cell(row=r, column=2, value=cnt)
        ws.cell(row=r, column=3, value=f"{pct}%")
        r += 1

    ws.column_dimensions["A"].width = 30
    ws.column_dimensions["B"].width = 12
    ws.column_dimensions["C"].width = 10
    ws.column_dimensions["D"].width = 10

    wb.save(out_path)
    print(f"[xlsx] {out_path.name} → pipeline summary")


# ═══════════════════════════════════════════════════════════════
# 5. ГРАФІКИ
# ═══════════════════════════════════════════════════════════════

def plot_coef_overview(df: pd.DataFrame, out_path: Path) -> None:
    """
    Розподіл COEF_1 per DRUG_CLASS.
    Violin plot + individual dots + медіана.
    """
    computed = df[df["STATUS"] == "COMPUTED"].copy()
    computed = computed.dropna(subset=["COEF_1"])
    classes  = [c for c in P.ALL_CLASSES if c in computed["DRUG_CLASS"].values]

    if not classes:
        print("[warn] Немає даних для coef_overview — пропущено")
        return

    fig, ax = plt.subplots(figsize=(max(8, len(classes) * 2.5), 5))

    positions  = list(range(len(classes)))
    data_parts = [computed[computed["DRUG_CLASS"] == cls]["COEF_1"].values for cls in classes]

    # Violin
    vp = ax.violinplot(data_parts, positions=positions,
                       showmedians=False, showextrema=False)
    for i, (body, cls) in enumerate(zip(vp["bodies"], classes)):
        body.set_facecolor(MPL_COLORS.get(cls, "#666"))
        body.set_alpha(0.55)

    # Strip (jitter)
    rng = np.random.default_rng(42)
    for i, (data, cls) in enumerate(zip(data_parts, classes)):
        jitter = rng.uniform(-0.12, 0.12, size=len(data))
        ax.scatter(np.full(len(data), i) + jitter, data,
                   alpha=0.4, s=20, color=MPL_COLORS.get(cls, "#666"), zorder=3)

    # Медіана
    medians = [np.median(d) if len(d) > 0 else None for d in data_parts]
    for i, med in enumerate(medians):
        if med is not None:
            ax.hlines(med, i - 0.25, i + 0.25, color="black", lw=2.5, zorder=4)

    ax.set_xticks(positions)
    ax.set_xticklabels(
        [f"{cls}\n(n={len(d)})" for cls, d in zip(classes, data_parts)],
        fontsize=9
    )
    ax.set_ylabel("COEF_1 (медіана кластера 1)", fontsize=10)
    ax.set_ylim(0, 1.05)
    ax.set_title(f"Розподіл COEF_1 per DRUG_CLASS — {cfg.CURRENT_DATASET_LABEL}",
                 fontsize=11)
    ax.grid(axis="y", alpha=0.3)
    plt.tight_layout()
    plt.savefig(out_path, dpi=130, bbox_inches="tight")
    plt.close()
    print(f"[chart] {out_path.name}")


def plot_stability_matrix(df: pd.DataFrame, out_path: Path) -> None:
    """
    Матриця: DRUG_CLASS × COEF_STABILITY (bar chart stacked).
    """
    computed = df[df["STATUS"] == "COMPUTED"].copy()
    classes  = [c for c in P.ALL_CLASSES if c in computed["DRUG_CLASS"].values]
    stab_cats = ["HIGH", "MEDIUM", "LOW"]
    stab_colors = [COLORS["HIGH"], COLORS["MEDIUM"], COLORS["LOW"]]
    # Convert hex to matplotlib format
    stab_mpl = ["#C8E6C9", "#FFF9C4", "#FFCDD2"]

    counts = {cls: {s: int((computed[computed["DRUG_CLASS"] == cls]["COEF_STABILITY"] == s).sum())
                    for s in stab_cats}
              for cls in classes}

    if not classes:
        print("[warn] Немає даних для stability_matrix — пропущено")
        return

    fig, ax = plt.subplots(figsize=(max(8, len(classes) * 2.2), 4))
    x       = np.arange(len(classes))
    width   = 0.5
    bottom  = np.zeros(len(classes))

    for stab, color in zip(stab_cats, stab_mpl):
        vals = np.array([counts[cls][stab] for cls in classes])
        bars = ax.bar(x, vals, width, bottom=bottom, label=stab,
                      color=color, edgecolor="white", linewidth=0.8)
        for bar, val in zip(bars, vals):
            if val > 0:
                cy = bar.get_y() + bar.get_height() / 2
                ax.text(bar.get_x() + bar.get_width() / 2, cy,
                        str(val), ha="center", va="center", fontsize=9, fontweight="bold")
        bottom += vals

    ax.set_xticks(x)
    ax.set_xticklabels(classes, fontsize=9)
    ax.set_ylabel("Кількість препаратів", fontsize=10)
    ax.set_title(f"COEF_STABILITY per DRUG_CLASS — {cfg.CURRENT_DATASET_LABEL}",
                 fontsize=11)
    ax.legend(title="COEF_STABILITY", loc="upper right", fontsize=9)
    ax.grid(axis="y", alpha=0.3)
    plt.tight_layout()
    plt.savefig(out_path, dpi=130, bbox_inches="tight")
    plt.close()
    print(f"[chart] {out_path.name}")


# ═══════════════════════════════════════════════════════════════
# 6. ЗАПУСК
# ═══════════════════════════════════════════════════════════════

print()
build_coef_xlsx(df, cfg.LIBRARY_XLSX)
build_summary_xlsx(df, cfg.SUMMARY_XLSX)
plot_coef_overview(df, cfg.CHARTS_DIR / "04_coef_overview.png")
plot_stability_matrix(df, cfg.CHARTS_DIR / "04_stability.png")

print("\n" + "=" * 60)
print(f"Артефакти збережено в:")
print(f"  {cfg.REPORTS_DIR.relative_to(PIPELINE_ROOT)}/")
print(f"  {cfg.CHARTS_DIR.relative_to(PIPELINE_ROOT)}/")
print("=" * 60)
print("Script 04 завершено.\n")
