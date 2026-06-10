"""
Study 03 | Methods Research: UNIMODAL
Script 03: Фінальна таблиця коефіцієнтів

Мета:
  Сформувати фінальну таблицю коефіцієнтів субституції для 276 UNIMODAL препаратів
  у форматі, готовому до production pipeline (Фаза 2).

  Рішення зі Script 02: ESTIMATOR = MEDIAN.
  Всі оцінювачі еквівалентні (MAE < 0.02), медіана обирається як стандарт.

  Формат аналогічний до SPREAD spread_coefficients_final:
    - Основна таблиця: COEF_1, COEF_1_STD, N_MARKETS, WEIGHT (завжди 100%)
    - Summary: розподіл стабільності, IQR, медіани коефіцієнтів
    - Технічні деталі: порівняння оцінювачів (для аудиту)

Вхід:
  data/unimodal_analysis.csv  ← Script 02

Вихід:
  data/unimodal_coefficients_final.csv
  results/reports/unimodal_coefficients_final.xlsx  (3 листи)
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import (
    Font, PatternFill, Alignment, Border, Side
)
from openpyxl.utils import get_column_letter

# ═══════════════════════════════════════════════════════════════
# ШЛЯХИ
# ═══════════════════════════════════════════════════════════════

BASE_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE_DIR))

from config.parameters import TRIM_FRACS

DATA_DIR    = BASE_DIR / "data"
REPORTS_DIR = BASE_DIR / "results" / "reports"

INPUT_FILE  = DATA_DIR / "unimodal_analysis.csv"
OUTPUT_CSV  = DATA_DIR / "unimodal_coefficients_final.csv"
OUTPUT_XLSX = REPORTS_DIR / "unimodal_coefficients_final.xlsx"

# Метод (рішення зі Script 02)
ESTIMATOR   = "MEDIAN"
COEF_TYPE   = "SINGLE_COEF"
K           = 1

TRIM5_KEY  = f"TRIM{int(TRIM_FRACS[0] * 100)}"
TRIM10_KEY = f"TRIM{int(TRIM_FRACS[1] * 100)}"


# ════════════════════════════════════════════════════════════════════════════════
# ФОРМУВАННЯ ФІНАЛЬНОЇ ТАБЛИЦІ
# ════════════════════════════════════════════════════════════════════════════════

def build_final_df(src: pd.DataFrame) -> pd.DataFrame:
    """
    Формує фінальну таблицю коефіцієнтів.
    Структура: один рядок per SKU, аналогічно SPREAD spread_coefficients_final.
    """
    rows = []
    for _, row in src.iterrows():
        rows.append({
            "DRUGS_ID":         row["DRUGS_ID"],
            "DRUGS_NAME":       row.get("DRUGS_NAME", ""),
            "INN_NAME":         row["INN_NAME"],
            "N_MARKETS":        int(row["N_MARKETS"]),
            "METHOD":           ESTIMATOR,
            "COEF_TYPE":        COEF_TYPE,
            "K":                K,
            # Коефіцієнт
            "COEF_1":           row["MEDIAN"],
            "COEF_1_STD":       row["MEDIAN_STD"],
            "N_1":              int(row["N_MARKETS"]),   # всі ринки в одному кластері
            "WEIGHT_1":         100.0,                   # 100% (один кластер)
            # Стабільність
            "COEF_STABILITY":   row["COEF_STABILITY"],
            # Метадані
            "FINAL_IQR":        row["FINAL_IQR"],
            "CONFIDENCE_LEVEL": row.get("CONFIDENCE_LEVEL", ""),
            "OUTLIER_SENSITIVITY": row["OUTLIER_SENSITIVITY"],
        })

    df = pd.DataFrame(rows)
    # Сортування: INN_NAME → N_MARKETS (спадання) — аналогічно SPREAD
    df = df.sort_values(["INN_NAME", "N_MARKETS"], ascending=[True, False]).reset_index(drop=True)
    return df


# ════════════════════════════════════════════════════════════════════════════════
# XLSX
# ════════════════════════════════════════════════════════════════════════════════

def save_xlsx(final_df: pd.DataFrame, src: pd.DataFrame) -> None:
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    wb = Workbook()

    # ── Стилі ───────────────────────────────────────────────────
    HDR_FILL   = PatternFill("solid", fgColor="1A3E6E")
    HDR_FONT   = Font(bold=True, color="FFFFFF", size=10)
    GRP_FILL   = PatternFill("solid", fgColor="D6E4F0")
    ALT_FILL   = PatternFill("solid", fgColor="F5F9FF")
    HIGH_FILL  = PatternFill("solid", fgColor="D4EDDA")
    MED_FILL   = PatternFill("solid", fgColor="FFF3CD")
    LOW_FILL   = PatternFill("solid", fgColor="F8D7DA")
    BOLD_FONT  = Font(bold=True, size=10)
    THIN_SIDE  = Side(style="thin", color="CCCCCC")
    THIN_BRD   = Border(bottom=THIN_SIDE)

    def write_header(ws, cols):
        ws.append(cols)
        for cell in ws[1]:
            cell.font      = HDR_FONT
            cell.fill      = HDR_FILL
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        ws.row_dimensions[1].height = 32

    # ════════════════════════════════════════════════════════════
    # Лист 1: Coefficients (головна таблиця)
    # ════════════════════════════════════════════════════════════
    ws1 = wb.active
    ws1.title = "Coefficients"

    cols1 = [
        "DRUGS_ID", "INN_NAME", "N_MARKETS",
        "COEF_1", "COEF_1_STD",
        "N_1", "WEIGHT_1 (%)",
        "COEF_STABILITY", "FINAL_IQR", "CONFIDENCE_LEVEL",
        "METHOD", "COEF_TYPE",
    ]
    write_header(ws1, cols1)

    col_map = {
        "DRUGS_ID":         "DRUGS_ID",
        "INN_NAME":         "INN_NAME",
        "N_MARKETS":        "N_MARKETS",
        "COEF_1":           "COEF_1",
        "COEF_1_STD":       "COEF_1_STD",
        "N_1":              "N_1",
        "WEIGHT_1 (%)":     "WEIGHT_1",
        "COEF_STABILITY":   "COEF_STABILITY",
        "FINAL_IQR":        "FINAL_IQR",
        "CONFIDENCE_LEVEL": "CONFIDENCE_LEVEL",
        "METHOD":           "METHOD",
        "COEF_TYPE":        "COEF_TYPE",
    }

    prev_inn = None
    for i, (_, row) in enumerate(final_df.iterrows()):
        values = [row[col_map[c]] for c in cols1]
        ws1.append(values)
        r = ws1.max_row

        # Чергування кольорів по INN_NAME (як у SPREAD)
        curr_inn = row["INN_NAME"]
        if curr_inn != prev_inn:
            grp_toggle = not (prev_inn is None) and (i > 0)
            prev_inn = curr_inn
            grp_toggle = not getattr(ws1, "_grp_toggle", False)
            ws1._grp_toggle = grp_toggle

        fill = GRP_FILL if getattr(ws1, "_grp_toggle", False) else ALT_FILL

        # Підсвічування COEF_STABILITY
        stab = row["COEF_STABILITY"]
        stab_fill = HIGH_FILL if stab == "HIGH" else (
            MED_FILL if stab == "MEDIUM" else LOW_FILL
        )

        for ci, cell in enumerate(ws1[r], 1):
            cell.fill   = fill
            cell.border = THIN_BRD
            cell.alignment = Alignment(horizontal="center")
            # Підсвітлення колонки COEF_STABILITY (col 8)
            if ci == 8:
                cell.fill = stab_fill
            # Виділити COEF_1 жирним
            if ci == 4:
                cell.font = BOLD_FONT

    # Ширини колонок
    widths1 = [12, 30, 12, 10, 11, 8, 12, 16, 10, 18, 10, 14]
    for ci, w in enumerate(widths1, 1):
        ws1.column_dimensions[get_column_letter(ci)].width = w

    # Заморозити перший рядок
    ws1.freeze_panes = "A2"

    # ════════════════════════════════════════════════════════════
    # Лист 2: Summary
    # ════════════════════════════════════════════════════════════
    ws2 = wb.create_sheet("Summary")
    write_header(ws2, ["Показник", "Значення"])

    n = len(final_df)
    stab_counts = final_df["COEF_STABILITY"].value_counts()
    conf_counts = final_df["CONFIDENCE_LEVEL"].value_counts()

    summary_rows = [
        ("══ ЗАГАЛЬНА ІНФОРМАЦІЯ ══", ""),
        ("Всього UNIMODAL SKU",       n),
        ("Метод оцінювача",           ESTIMATOR),
        ("COEF_TYPE",                 COEF_TYPE),
        ("K (кластерів)",             K),
        ("", ""),
        ("══ МЕДІАНИ КОЕФІЦІЄНТІВ ══", ""),
        ("COEF_1 median",             round(final_df["COEF_1"].median(), 4)),
        ("COEF_1 min",                round(final_df["COEF_1"].min(), 4)),
        ("COEF_1 max",                round(final_df["COEF_1"].max(), 4)),
        ("COEF_1_STD median",         round(final_df["COEF_1_STD"].median(), 4)),
        ("", ""),
        ("══ BOOTSTRAP СТАБІЛЬНІСТЬ ══", ""),
        ("COEF_STABILITY = HIGH",     f"{stab_counts.get('HIGH', 0)} SKU  "
                                      f"({stab_counts.get('HIGH', 0) / n * 100:.1f}%)"),
        ("COEF_STABILITY = MEDIUM",   f"{stab_counts.get('MEDIUM', 0)} SKU"),
        ("COEF_STABILITY = LOW",      f"{stab_counts.get('LOW', 0)} SKU"),
        ("", ""),
        ("══ IQR РОЗПОДІЛ ══", ""),
        ("FINAL_IQR median",          round(final_df["FINAL_IQR"].median(), 4)),
        ("FINAL_IQR min",             round(final_df["FINAL_IQR"].min(), 4)),
        ("FINAL_IQR max",             round(final_df["FINAL_IQR"].max(), 4)),
        ("0.00–0.05",                 int(((final_df["FINAL_IQR"] < 0.05)).sum())),
        ("0.05–0.10",                 int(((final_df["FINAL_IQR"] >= 0.05) &
                                           (final_df["FINAL_IQR"] < 0.10)).sum())),
        ("0.10–0.15",                 int(((final_df["FINAL_IQR"] >= 0.10) &
                                           (final_df["FINAL_IQR"] < 0.15)).sum())),
        ("0.15–0.20",                 int(((final_df["FINAL_IQR"] >= 0.15)).sum())),
        ("", ""),
        ("══ CONFIDENCE LEVEL (Study 02) ══", ""),
    ]
    for cl in ["CONFIDENT", "LOW_CONFIDENCE", "BORDERLINE"]:
        cnt = conf_counts.get(cl, 0)
        summary_rows.append((f"  {cl}", f"{cnt} SKU ({cnt / n * 100:.1f}%)"))

    for r in summary_rows:
        ws2.append(list(r))
        last = ws2.max_row
        if "══" in str(r[0]):
            for cell in ws2[last]:
                cell.font = Font(bold=True, size=10, color="1A3E6E")
                cell.fill = GRP_FILL

    ws2.column_dimensions["A"].width = 38
    ws2.column_dimensions["B"].width = 28
    ws2.freeze_panes = "A2"

    # ════════════════════════════════════════════════════════════
    # Лист 3: Estimator Comparison (технічні деталі для аудиту)
    # ════════════════════════════════════════════════════════════
    ws3 = wb.create_sheet("Estimator Comparison")

    cols3 = [
        "DRUGS_ID", "INN_NAME", "N_MARKETS",
        "MEDIAN", "MEDIAN_STD",
        TRIM5_KEY, f"{TRIM5_KEY}_STD",
        TRIM10_KEY, f"{TRIM10_KEY}_STD",
        "BEST_ESTIMATOR",
        f"DIFF_MEDIAN_{TRIM5_KEY}", f"DIFF_MEDIAN_{TRIM10_KEY}",
        "OUTLIER_SENSITIVITY",
        "COEF_STABILITY",
    ]
    write_header(ws3, cols3)

    # Сортування src аналогічно final_df (INN_NAME → N_MARKETS desc)
    src_sorted = src.copy()
    src_sorted["DRUGS_ID"] = src_sorted["DRUGS_ID"].astype(str)
    src_sorted = src_sorted.sort_values(
        ["INN_NAME", "N_MARKETS"], ascending=[True, False]
    ).reset_index(drop=True)

    for i, (_, row) in enumerate(src_sorted.iterrows()):
        ws3.append([row.get(c, "") for c in cols3])
        r = ws3.max_row
        fill = GRP_FILL if i % 2 == 0 else ALT_FILL
        for cell in ws3[r]:
            cell.fill   = fill
            cell.border = THIN_BRD
            cell.alignment = Alignment(horizontal="center")

        # Підсвітити BEST_ESTIMATOR якщо не MEDIAN (для уваги)
        best = row.get("BEST_ESTIMATOR", "")
        if best != "MEDIAN":
            ws3.cell(row=r, column=10).fill = MED_FILL

    widths3 = [12, 30, 12, 9, 10, 9, 10, 10, 11, 16, 20, 21, 20, 16]
    for ci, w in enumerate(widths3, 1):
        ws3.column_dimensions[get_column_letter(ci)].width = w
    ws3.freeze_panes = "A2"

    wb.save(OUTPUT_XLSX)
    print(f"  [OK] {OUTPUT_XLSX.name}  (3 листи: Coefficients | Summary | Estimator Comparison)")


# ════════════════════════════════════════════════════════════════════════════════
# MAIN
# ════════════════════════════════════════════════════════════════════════════════

def main() -> None:
    print("Script 03: Фінальна таблиця коефіцієнтів (UNIMODAL)")
    print("─" * 55)

    src = pd.read_csv(INPUT_FILE)
    src["DRUGS_ID"] = src["DRUGS_ID"].astype(str)
    print(f"  Завантажено: {len(src)} SKU  |  метод: {ESTIMATOR}")

    # ── Фінальна таблиця ────────────────────────────────────────
    final_df = build_final_df(src)

    # ── CSV ─────────────────────────────────────────────────────
    final_df.to_csv(OUTPUT_CSV, index=False)
    print(f"  Збережено → {OUTPUT_CSV.name}  ({len(final_df)} рядків)")

    # ── Summary до консолі ──────────────────────────────────────
    print()
    print("  Медіани коефіцієнтів:")
    print(f"    COEF_1 median: {final_df['COEF_1'].median():.4f}  "
          f"STD median: {final_df['COEF_1_STD'].median():.4f}")
    print(f"    COEF_1 min: {final_df['COEF_1'].min():.4f}  "
          f"max: {final_df['COEF_1'].max():.4f}")

    stab = final_df["COEF_STABILITY"].value_counts()
    print(f"\n  COEF_STABILITY:")
    for lvl in ["HIGH", "MEDIUM", "LOW"]:
        cnt = stab.get(lvl, 0)
        print(f"    {lvl:8s}: {cnt:3d} SKU  ({cnt / len(final_df) * 100:.1f}%)")

    # ── XLSX ────────────────────────────────────────────────────
    print()
    save_xlsx(final_df, src)

    print("\nГотово. Файли збережено в data/ та results/reports/")


if __name__ == "__main__":
    main()
