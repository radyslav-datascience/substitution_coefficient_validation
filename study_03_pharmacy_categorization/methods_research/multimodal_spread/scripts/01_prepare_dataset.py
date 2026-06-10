"""
Study 03 | Methods Research: MULTIMODAL_SPREAD
Script 01: Підготовка датасету + Pipeline Funnel

Мета:
  1. Витягти 90 MULTIMODAL_SPREAD SKU з SP4 коефіцієнтів → ms_spread_dataset.csv
  2. Побудувати повну воронку препаратів від входу SP4 до поточної вибірки
     → pipeline_funnel.csv + pipeline_funnel.xlsx

Джерела даних (всі читаються динамічно, без хардкоду чисел):
  - SP4/results/substitution_research/01_preparation/all_drugs_list.csv
  - SP4/results/substitution_research/01_preparation/researched_drugs_list.csv
  - SP4/results/substitution_research/01_preparation/coverage_analysis.csv
  - SP4/results/substitution_research/02_statistics_and_filter/02_02_valid_data_filter/valid_drugs.csv
  - SP4/results/substitution_research/02_statistics_and_filter/02_02_valid_data_filter/rejected_drugs.csv
  - study_02/data/sp4_coefficients.csv
  - study_02/data/classification/drug_classification.csv
  - study_02/core_parameters/parameters.py  (MIN_AVAILABLE_MARKETS)

Вихід:
  - methods_research/multimodal_spread/data/ms_spread_dataset.csv
  - methods_research/multimodal_spread/data/pipeline_funnel.csv
  - study_03/results/reports/pipeline_funnel.xlsx

Запуск:
  /opt/miniconda3/envs/proxima/bin/python \
      substitution_coefficient_validation/study_03_pharmacy_categorization/ \
      methods_research/multimodal_spread/scripts/01_prepare_dataset.py
"""

import sys
from pathlib import Path
import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter

# ═══════════════════════════════════════════════════════════════
# ШЛЯХИ
# ═══════════════════════════════════════════════════════════════

SCRIPT_DIR       = Path(__file__).resolve().parent
MS_SPREAD_DIR    = SCRIPT_DIR.parent                          # methods_research/multimodal_spread/
STUDY_03_DIR     = MS_SPREAD_DIR.parents[1]                   # study_03_pharmacy_categorization/
VALIDATION_ROOT  = STUDY_03_DIR.parent                        # substitution_coefficient_validation/

# Підключаємо конфіг шляхів
sys.path.insert(0, str(VALIDATION_ROOT))
from config.paths import PREPARATION, VALID_DATA_FILTER, STUDY_02_ROOT, STUDY_03_ROOT

# Вхідні файли — SP4 субпроект
SP4_ALL_DRUGS       = PREPARATION["sp4"]    / "all_drugs_list.csv"
SP4_RESEARCHED      = PREPARATION["sp4"]    / "researched_drugs_list.csv"
SP4_COVERAGE        = PREPARATION["sp4"]    / "coverage_analysis.csv"
SP4_VALID           = VALID_DATA_FILTER["sp4"] / "valid_drugs.csv"
SP4_REJECTED        = VALID_DATA_FILTER["sp4"] / "rejected_drugs.csv"

# Вхідні файли — Study 02
SP4_COEFFICIENTS    = STUDY_02_ROOT / "data" / "sp4_coefficients.csv"
CLASSIFICATION_CSV  = STUDY_02_ROOT / "data" / "classification" / "drug_classification.csv"

# Параметри Study 02
sys.path.insert(0, str(STUDY_02_ROOT))
from core_parameters.parameters import MIN_AVAILABLE_MARKETS

# Вихідні файли
MS_DATA_DIR      = MS_SPREAD_DIR / "data"
STUDY_03_REPORTS = STUDY_03_ROOT / "results" / "reports"

OUTPUT_DATASET   = MS_DATA_DIR / "ms_spread_dataset.csv"
OUTPUT_FUNNEL_CSV  = MS_DATA_DIR / "pipeline_funnel.csv"
OUTPUT_FUNNEL_XLSX = STUDY_03_REPORTS / "pipeline_funnel.xlsx"

# ═══════════════════════════════════════════════════════════════
# КОНСТАНТИ
# ═══════════════════════════════════════════════════════════════

TARGET_CLASS = "MULTIMODAL_SPREAD"

META_COLS = [
    "MIN_N_DECISION",
    "FINAL_IQR",
    "CONFIDENCE_LEVEL",
    "N_AVAILABLE",
    "MEDIAN_SHARE_INTERNAL",
    "STD_SHARE_INTERNAL",
]

# ═══════════════════════════════════════════════════════════════
# ДОПОМІЖНІ ФУНКЦІЇ
# ═══════════════════════════════════════════════════════════════

def _pct(part: int, total: int) -> str:
    if total == 0:
        return "—"
    return f"{part / total * 100:.1f}%"


def build_funnel(classification: pd.DataFrame, coefs: pd.DataFrame) -> pd.DataFrame:
    """Зібрати воронку препаратів від входу SP4 до поточної вибірки."""

    # --- Дані з SP4 субпроекту ---
    all_drugs    = pd.read_csv(SP4_ALL_DRUGS)
    researched   = pd.read_csv(SP4_RESEARCHED)
    valid_old    = pd.read_csv(SP4_VALID)
    rejected_old = pd.read_csv(SP4_REJECTED)

    # --- Дані з sp4_coefficients (Study 02) ---
    n_markets_sp4   = coefs["CLIENT_ID"].nunique()
    n_coefs_rows    = len(coefs)

    # --- Дані з drug_classification (Study 02) ---
    clf_total    = len(classification)
    clf_by_class = classification["DRUG_CLASS"].value_counts().to_dict()

    # --- DRUG_CLASS breakdown ---
    n_unimodal  = clf_by_class.get("UNIMODAL", 0)
    n_spread    = clf_by_class.get("MULTIMODAL_SPREAD", 0)
    n_peaks     = clf_by_class.get("MULTIMODAL_PEAKS", 0)
    n_borderline = clf_by_class.get("BORDERLINE", 0)

    # --- Поточна вибірка ---
    n_current   = classification[classification["DRUG_CLASS"] == TARGET_CLASS]["DRUGS_ID"].nunique()

    n_all       = len(all_drugs)
    n_researched = len(researched)
    n_valid_old  = len(valid_old)
    n_rejected_old = len(rejected_old)
    n_filtered_coverage = n_all - n_researched
    n_filtered_markets  = n_researched - clf_total

    rows = [
        # (Крок, Опис, Кількість, % від входу, Джерело)
        ("1",  "Всього препаратів на вході SP4 (Phase 2)",
         n_all, _pct(n_all, n_all),
         "SP4/01_preparation/all_drugs_list.csv"),

        ("2",  f"Пройшли coverage поріг Phase 2",
         n_researched, _pct(n_researched, n_all),
         "SP4/01_preparation/researched_drugs_list.csv"),

        ("2a", f"  → відсіяно на coverage (недостатньо ринків/транзакцій)",
         -n_filtered_coverage, _pct(n_filtered_coverage, n_all),
         "різниця all − researched"),

        ("3",  f"Ринків (CLIENT_ID) у SP4 датасеті Study 02",
         n_markets_sp4, "—",
         "study_02/data/sp4_coefficients.csv"),

        ("3a", f"  Всього рядків коефіцієнтів (per market × per drug)",
         n_coefs_rows, "—",
         "study_02/data/sp4_coefficients.csv"),

        ("4",  f"Пройшли критерій N_AVAILABLE ≥ {MIN_AVAILABLE_MARKETS} ринків (Study 02)",
         clf_total, _pct(clf_total, n_all),
         "study_02/data/classification/drug_classification.csv"),

        ("4a", f"  → відсіяно (N_AVAILABLE < {MIN_AVAILABLE_MARKETS})",
         -n_filtered_markets, _pct(n_filtered_markets, n_all),
         "різниця researched − classification"),

        ("5",  "Valid за старим критерієм (COVERAGE + RELIABILITY фільтр)",
         n_valid_old, _pct(n_valid_old, n_all),
         "SP4/02_02_valid_data_filter/valid_drugs.csv"),

        ("5a", "  → Rejected за старим критерієм",
         -n_rejected_old, _pct(n_rejected_old, n_all),
         "SP4/02_02_valid_data_filter/rejected_drugs.csv"),

        ("6",  "Фінальний список для дослідження Study 02/03 (N_AVAILABLE ≥ 20)",
         clf_total, _pct(clf_total, n_all),
         "study_02/data/classification/drug_classification.csv"),

        ("6a", f"  UNIMODAL",
         n_unimodal, _pct(n_unimodal, clf_total),
         "DRUG_CLASS = UNIMODAL"),

        ("6b", f"  MULTIMODAL_SPREAD",
         n_spread, _pct(n_spread, clf_total),
         "DRUG_CLASS = MULTIMODAL_SPREAD"),

        ("6c", f"  BORDERLINE",
         n_borderline, _pct(n_borderline, clf_total),
         "DRUG_CLASS = BORDERLINE"),

        ("6d", f"  MULTIMODAL_PEAKS",
         n_peaks, _pct(n_peaks, clf_total),
         "DRUG_CLASS = MULTIMODAL_PEAKS"),

        ("7",  f"Поточна вибірка для methods_research ({TARGET_CLASS})",
         n_current, _pct(n_current, clf_total),
         "ms_spread_dataset.csv"),
    ]

    df = pd.DataFrame(rows, columns=["STEP", "DESCRIPTION", "COUNT", "PCT_OF_INPUT", "SOURCE"])
    return df


def save_funnel_xlsx(funnel_df: pd.DataFrame, coefs: pd.DataFrame, classification: pd.DataFrame):
    """Зберегти funnel у XLSX з форматуванням."""
    STUDY_03_REPORTS.mkdir(parents=True, exist_ok=True)

    wb = Workbook()

    # ── Лист 1: Pipeline Funnel ──────────────────────────────
    ws = wb.active
    ws.title = "Pipeline Funnel"

    # Стилі
    hdr_fill  = PatternFill("solid", fgColor="2F4F7F")
    hdr_font  = Font(bold=True, color="FFFFFF", size=10)
    grp_fill  = PatternFill("solid", fgColor="D6E4F0")
    sub_fill  = PatternFill("solid", fgColor="F8F9FA")
    bold_font = Font(bold=True, size=10)
    thin_border = Border(
        bottom=Side(style="thin", color="CCCCCC")
    )

    ws.append(["Крок", "Опис", "Кількість", "% від входу SP4", "Джерело даних"])
    for cell in ws[1]:
        cell.font = hdr_font
        cell.fill = hdr_fill
        cell.alignment = Alignment(horizontal="center")

    for _, row in funnel_df.iterrows():
        ws.append([row["STEP"], row["DESCRIPTION"],
                   row["COUNT"], row["PCT_OF_INPUT"], row["SOURCE"]])
        last = ws.max_row
        is_sub = str(row["STEP"])[-1].isalpha()
        fill = sub_fill if is_sub else grp_fill
        for cell in ws[last]:
            cell.fill = fill
            cell.border = thin_border
            if not is_sub:
                cell.font = bold_font

    ws.column_dimensions["A"].width = 6
    ws.column_dimensions["B"].width = 58
    ws.column_dimensions["C"].width = 14
    ws.column_dimensions["D"].width = 18
    ws.column_dimensions["E"].width = 50

    # ── Лист 2: DRUG_CLASS Detail ────────────────────────────
    ws2 = wb.create_sheet("DRUG_CLASS Detail")
    ws2.append(["DRUG_CLASS", "Кількість SKU", "% від дослідження",
                "CONFIDENT", "LOW_CONFIDENCE", "BORDERLINE_CI"])
    for cell in ws2[1]:
        cell.font = hdr_font
        cell.fill = hdr_fill
        cell.alignment = Alignment(horizontal="center")

    clf_total = len(classification)
    for cls in ["UNIMODAL", "MULTIMODAL_SPREAD", "MULTIMODAL_PEAKS", "BORDERLINE"]:
        sub = classification[classification["DRUG_CLASS"] == cls]
        n = len(sub)
        ci_counts = sub["CONFIDENCE_LEVEL"].value_counts()
        ws2.append([
            cls, n, f"{n/clf_total*100:.1f}%",
            ci_counts.get("CONFIDENT", 0),
            ci_counts.get("LOW_CONFIDENCE", 0),
            ci_counts.get("BORDERLINE", 0),
        ])

    ws2.column_dimensions["A"].width = 22
    for col in ["B", "C", "D", "E", "F"]:
        ws2.column_dimensions[col].width = 18

    # ── Лист 3: N_AVAILABLE Distribution ────────────────────
    ws3 = wb.create_sheet("N_AVAILABLE Distribution")
    ws3.append(["Діапазон ринків", "Кількість SKU", "% від дослідження"])
    for cell in ws3[1]:
        cell.font = hdr_font
        cell.fill = hdr_fill
        cell.alignment = Alignment(horizontal="center")

    bins   = [0,  19, 29, 49, 99, 999]
    labels = [f"< {MIN_AVAILABLE_MARKETS} (відсіяно)",
              "20–29", "30–49", "50–99", "100+"]
    # Включаємо відсіяні (з sp4_coefficients)
    all_n_available = coefs.groupby("DRUGS_ID")["CLIENT_ID"].nunique().reset_index()
    all_n_available.columns = ["DRUGS_ID", "N_AVAILABLE_ACTUAL"]
    all_n_available["BIN"] = pd.cut(
        all_n_available["N_AVAILABLE_ACTUAL"],
        bins=bins, labels=labels
    )
    bin_counts = all_n_available["BIN"].value_counts().reindex(labels, fill_value=0)
    total_with_coef = len(all_n_available)
    for label, cnt in bin_counts.items():
        ws3.append([label, cnt, f"{cnt/total_with_coef*100:.1f}%"])

    ws3.column_dimensions["A"].width = 25
    ws3.column_dimensions["B"].width = 18
    ws3.column_dimensions["C"].width = 22

    wb.save(OUTPUT_FUNNEL_XLSX)


# ═══════════════════════════════════════════════════════════════
# MAIN
# ═══════════════════════════════════════════════════════════════

def main():
    MS_DATA_DIR.mkdir(parents=True, exist_ok=True)

    # ── 1. Завантаження класифікації ────────────────────────
    print("Завантаження drug_classification.csv ...")
    classification = pd.read_csv(CLASSIFICATION_CSV)
    print(f"  Всього SKU у дослідженні: {len(classification)}")
    print(f"  DRUG_CLASS:\n{classification['DRUG_CLASS'].value_counts().to_string()}")

    # ── 2. Фільтрація MULTIMODAL_SPREAD ─────────────────────
    spread     = classification[classification["DRUG_CLASS"] == TARGET_CLASS].copy()
    spread_ids = set(spread["DRUGS_ID"].astype(str))
    print(f"\nВідфільтровано {TARGET_CLASS}: {len(spread)} SKU")

    # ── 3. Завантаження sp4_coefficients ────────────────────
    print("\nЗавантаження sp4_coefficients.csv ...")
    coefs = pd.read_csv(SP4_COEFFICIENTS)
    coefs["DRUGS_ID"] = coefs["DRUGS_ID"].astype(str)
    print(f"  Рядків: {len(coefs)}, ринків: {coefs['CLIENT_ID'].nunique()}, "
          f"унікальних SKU: {coefs['DRUGS_ID'].nunique()}")

    # ── 4. Фільтрація коефіцієнтів для SPREAD ───────────────
    coefs_spread = coefs[coefs["DRUGS_ID"].isin(spread_ids)].copy()
    missing = spread_ids - set(coefs_spread["DRUGS_ID"])
    if missing:
        print(f"  УВАГА: {len(missing)} SKU відсутні в sp4_coefficients.csv")
    else:
        print(f"  Всі {len(spread_ids)} SPREAD SKU знайдені ✓")

    # ── 5. Додавання метаданих ───────────────────────────────
    spread_meta = spread[["DRUGS_ID"] + META_COLS].copy()
    spread_meta["DRUGS_ID"] = spread_meta["DRUGS_ID"].astype(str)
    result = coefs_spread.merge(spread_meta, on="DRUGS_ID", how="left")

    n_sku  = result["DRUGS_ID"].nunique()
    n_rows = len(result)
    n_per  = result.groupby("DRUGS_ID").size()
    print(f"\nРезультуючий датасет: {n_rows} рядків, {n_sku} SKU")
    print(f"  Ринків per SKU: min={n_per.min()}, median={n_per.median():.0f}, max={n_per.max()}")

    result.to_csv(OUTPUT_DATASET, index=False)
    print(f"  Збережено → {OUTPUT_DATASET.name}")

    # ── 6. Pipeline Funnel ───────────────────────────────────
    print("\nБудуємо pipeline funnel ...")
    funnel_df = build_funnel(classification, coefs)

    funnel_df.to_csv(OUTPUT_FUNNEL_CSV, index=False)
    print(f"  CSV → {OUTPUT_FUNNEL_CSV.name}")

    save_funnel_xlsx(funnel_df, coefs, classification)
    print(f"  XLSX → {OUTPUT_FUNNEL_XLSX}")

    # ── 7. Summary ───────────────────────────────────────────
    print("\n" + "=" * 65)
    print("PIPELINE FUNNEL SUMMARY")
    print("=" * 65)
    for _, row in funnel_df.iterrows():
        indent = "  " if str(row["STEP"])[-1].isalpha() else ""
        count  = f"{row['COUNT']:+d}" if row["COUNT"] < 0 else str(row["COUNT"])
        print(f"  {indent}[{row['STEP']:>2}] {row['DESCRIPTION'][:50]:<50} "
              f"{count:>7}  {row['PCT_OF_INPUT']:>7}")
    print("=" * 65)


if __name__ == "__main__":
    main()
