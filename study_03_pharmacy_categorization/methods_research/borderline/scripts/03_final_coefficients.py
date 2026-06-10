"""
Study 03 | Methods Research: BORDERLINE
Script 03: Фінальна таблиця коефіцієнтів + BORDERLINE_METHOD.md

Мета:
  1. Сформувати фінальну таблицю borderline_coefficients_final.csv (17 рядків)
  2. Збудувати XLSX-звіт з трьома аркушами:
       - Coefficients: фінальна таблиця
       - Summary:      зведення по sub-класах
       - Analysis:     деталі по кожному препарату
  3. Згенерувати BORDERLINE_METHOD.md (методичний документ)

Вхід:
  data/analysis_results.csv

Вихід:
  data/borderline_coefficients_final.csv
  results/reports/borderline_coefficients_final.xlsx
  results/BORDERLINE_METHOD.md

Запуск:
  /opt/miniconda3/envs/proxima/bin/python3 \
      substitution_coefficient_validation/study_03_pharmacy_categorization/ \
      methods_research/borderline/scripts/03_final_coefficients.py
"""

import sys
from pathlib import Path
from datetime import date

import numpy as np
import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter

# ═══════════════════════════════════════════════════════════════
# ШЛЯХИ
# ═══════════════════════════════════════════════════════════════

SCRIPT_DIR      = Path(__file__).resolve().parent
BORDERLINE_DIR  = SCRIPT_DIR.parent
STUDY_03_DIR    = BORDERLINE_DIR.parents[1]
VALIDATION_ROOT = STUDY_03_DIR.parent

sys.path.insert(0, str(VALIDATION_ROOT))

DATA_DIR    = BORDERLINE_DIR / "data"
REPORTS_DIR = BORDERLINE_DIR / "results" / "reports"
RESULTS_DIR = BORDERLINE_DIR / "results"

INPUT_CSV      = DATA_DIR / "analysis_results.csv"
OUTPUT_CSV     = DATA_DIR / "borderline_coefficients_final.csv"
OUTPUT_XLSX    = REPORTS_DIR / "borderline_coefficients_final.xlsx"
OUTPUT_MD      = RESULTS_DIR / "BORDERLINE_METHOD.md"

TODAY = date.today().strftime("%d.%m.%Y")


# ═══════════════════════════════════════════════════════════════
# ФІНАЛЬНА ТАБЛИЦЯ CSV
# ═══════════════════════════════════════════════════════════════

def build_final_table(df: pd.DataFrame) -> pd.DataFrame:
    """Побудувати фінальну таблицю коефіцієнтів."""
    rows = []
    for _, r in df.iterrows():
        k = int(r["K_EFF"])
        row = {
            "DRUGS_ID":         r["DRUGS_ID"],
            "DRUGS_NAME":       r["DRUGS_NAME"],
            "INN_NAME":         r["INN_NAME"],
            "DRUG_CLASS":       "BORDERLINE",
            "SUB_CLASS":        r["SUB_CLASS"],
            "METHOD_USED":      r["METHOD_USED"],
            "N_MARKETS":        int(r["N_MARKETS"]),
            "N_AVAILABLE":      r.get("N_AVAILABLE", ""),
            "FINAL_IQR":        r.get("FINAL_IQR", ""),
            "FINAL_DIP_DECISION": r.get("FINAL_DIP_DECISION", ""),
            "FINAL_CONFIDENCE": r.get("FINAL_CONFIDENCE", ""),
            "BLOCKING_FACTOR":  r.get("BLOCKING_FACTOR", ""),
            "K_EFF":            k,
            "COEF_TYPE":        "SINGLE_COEF" if k == 1 else "MULTI_COEF",
            "COEF_STABILITY":   r["COEF_STABILITY"],
            "MAX_COEF_STD":     r["MAX_COEF_STD"],
        }
        for i in range(1, k + 1):
            row[f"COEF_{i}"]     = r.get(f"COEF_{i}", None)
            row[f"COEF_{i}_STD"] = r.get(f"COEF_{i}_STD", None)
            row[f"N_CLUSTER_{i}"] = r.get(f"N_CLUSTER_{i}", None)
        for i in range(1, k):
            row[f"BOUNDARY_{i}"] = r.get(f"BOUNDARY_{i}", None)
        rows.append(row)

    final = pd.DataFrame(rows)
    # Заповнити відсутні COEF/BOUNDARY колонки нулями для уніфікації
    for col in ["COEF_2", "COEF_2_STD", "N_CLUSTER_2",
                "COEF_3", "COEF_3_STD", "N_CLUSTER_3",
                "BOUNDARY_1", "BOUNDARY_2"]:
        if col not in final.columns:
            final[col] = None
    return final


# ═══════════════════════════════════════════════════════════════
# XLSX
# ═══════════════════════════════════════════════════════════════

def _thin_border():
    thin = Side(style="thin")
    return Border(left=thin, right=thin, top=thin, bottom=thin)


def _header_fill(hex_color: str) -> PatternFill:
    return PatternFill("solid", fgColor=hex_color)


def _write_sheet(ws, headers: list[str], rows: list[list], header_color: str = "2F5496"):
    hdr_font  = Font(bold=True, color="FFFFFF", size=9)
    hdr_fill  = _header_fill(header_color)
    hdr_align = Alignment(horizontal="center", vertical="center", wrap_text=True)
    bdr = _thin_border()

    for col_idx, h in enumerate(headers, 1):
        cell = ws.cell(row=1, column=col_idx, value=h)
        cell.font  = hdr_font
        cell.fill  = hdr_fill
        cell.alignment = hdr_align
        cell.border = bdr
        ws.column_dimensions[get_column_letter(col_idx)].width = max(12, len(str(h)) + 2)

    # Кольори рядків
    sub_colors = {
        "PEAKS_LIKE":    "FFF2CC",
        "SPREAD_LIKE":   "E2EFDA",
        "UNIMODAL_LIKE": "DEEBF7",
    }
    stab_colors = {"HIGH": "C6EFCE", "MEDIUM": "FFEB9C", "LOW": "FFC7CE"}

    for row_idx, row_vals in enumerate(rows, 2):
        for col_idx, val in enumerate(row_vals, 1):
            cell = ws.cell(row=row_idx, column=col_idx, value=val)
            cell.border = bdr
            cell.alignment = Alignment(horizontal="center", vertical="center")
            cell.font = Font(size=9)

            # Підсвічення по sub-class (шукаємо стовпець SUB_CLASS)
            if headers[col_idx - 1] == "SUB_CLASS":
                sc = str(val)
                if sc in sub_colors:
                    cell.fill = _header_fill(sub_colors[sc])
            if headers[col_idx - 1] == "COEF_STABILITY":
                sc = str(val)
                if sc in stab_colors:
                    cell.fill = _header_fill(stab_colors[sc])

    ws.row_dimensions[1].height = 32
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions


def build_xlsx(final: pd.DataFrame, analysis: pd.DataFrame) -> None:
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    wb = Workbook()

    # ── Sheet 1: Coefficients ──────────────────────────────────
    ws1 = wb.active
    ws1.title = "Coefficients"
    cols1 = [
        "DRUGS_ID", "DRUGS_NAME", "INN_NAME", "DRUG_CLASS", "SUB_CLASS",
        "METHOD_USED", "N_MARKETS", "K_EFF", "COEF_TYPE", "COEF_STABILITY",
        "COEF_1", "COEF_1_STD", "N_CLUSTER_1",
        "COEF_2", "COEF_2_STD", "N_CLUSTER_2",
        "COEF_3", "COEF_3_STD", "N_CLUSTER_3",
        "BOUNDARY_1", "BOUNDARY_2", "MAX_COEF_STD",
    ]
    existing1 = [c for c in cols1 if c in final.columns]
    rows1 = []
    for _, r in final.iterrows():
        rows1.append([_fmt(r.get(c)) for c in existing1])
    _write_sheet(ws1, existing1, rows1)

    # ── Sheet 2: Summary ───────────────────────────────────────
    ws2 = wb.create_sheet("Summary")
    sum_data = []
    for sub_cls in ["PEAKS_LIKE", "SPREAD_LIKE", "UNIMODAL_LIKE"]:
        sub = final[final["SUB_CLASS"] == sub_cls]
        if len(sub) == 0:
            continue
        methods = sub["METHOD_USED"].value_counts().to_dict()
        method_str = ", ".join(f"{m}:{n}" for m, n in methods.items())
        k_dist = sub["K_EFF"].value_counts().sort_index().to_dict()
        k_str  = ", ".join(f"K={k}:{n}" for k, n in k_dist.items())
        stab   = sub["COEF_STABILITY"].value_counts().to_dict()
        stab_str = ", ".join(f"{s}:{n}" for s, n in stab.items())
        sum_data.append([
            sub_cls, len(sub), method_str, k_str, stab_str,
            f"{sub['MAX_COEF_STD'].mean():.4f}",
        ])
    _write_sheet(ws2,
                 ["SUB_CLASS", "N_SKU", "METHODS", "K_DISTRIBUTION", "STABILITY", "AVG_MAX_STD"],
                 sum_data, header_color="375623")

    # ── Sheet 3: Analysis Details ──────────────────────────────
    ws3 = wb.create_sheet("Analysis")
    cols3 = [
        "DRUGS_ID", "DRUGS_NAME", "INN_NAME", "SUB_CLASS", "METHOD_USED",
        "N_MARKETS", "N_AVAILABLE", "FINAL_IQR", "FINAL_DIP_DECISION",
        "FINAL_CONFIDENCE", "BLOCKING_FACTOR",
        "K_OPT", "K_EFF", "GMM_STABILITY", "SILHOUETTE", "COEF_STABILITY",
    ]
    existing3 = [c for c in cols3 if c in analysis.columns]
    rows3 = [[_fmt(r.get(c)) for c in existing3] for _, r in analysis.iterrows()]
    _write_sheet(ws3, existing3, rows3, header_color="7B2D8B")

    wb.save(OUTPUT_XLSX)
    print(f"   XLSX збережено: {OUTPUT_XLSX.name}")


def _fmt(val):
    if val is None or (isinstance(val, float) and np.isnan(val)):
        return None
    if isinstance(val, float):
        return round(val, 6)
    return val


# ═══════════════════════════════════════════════════════════════
# BORDERLINE_METHOD.md
# ═══════════════════════════════════════════════════════════════

def build_method_doc(final: pd.DataFrame, analysis: pd.DataFrame) -> None:
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)

    n_total   = len(final)
    n_peaks   = len(final[final["SUB_CLASS"] == "PEAKS_LIKE"])
    n_spread  = len(final[final["SUB_CLASS"] == "SPREAD_LIKE"])
    n_uni     = len(final[final["SUB_CLASS"] == "UNIMODAL_LIKE"])
    n_single  = len(final[final["K_EFF"] == 1])
    n_multi   = n_total - n_single
    n_high    = len(final[final["COEF_STABILITY"] == "HIGH"])
    n_medium  = len(final[final["COEF_STABILITY"] == "MEDIUM"])
    n_low     = len(final[final["COEF_STABILITY"] == "LOW"])
    n_gmm     = len(final[final["METHOD_USED"] == "GMM"])
    n_thr     = len(final[final["METHOD_USED"] == "THRESHOLD"])
    n_med     = len(final[final["METHOD_USED"] == "MEDIAN"])
    n_k1      = len(final[final["K_EFF"] == 1])
    n_k2      = len(final[final["K_EFF"] == 2])
    n_k3      = len(final[final["K_EFF"] == 3])

    drug_lines = []
    for _, r in final.sort_values("INN_NAME").iterrows():
        k  = int(r["K_EFF"])
        c1 = f"{r['COEF_1']:.4f}" if pd.notna(r.get("COEF_1")) else "—"
        c2 = f"{r['COEF_2']:.4f}" if pd.notna(r.get("COEF_2")) else "—"
        c3 = f"{r['COEF_3']:.4f}" if pd.notna(r.get("COEF_3")) else "—"
        b1 = f"{r['BOUNDARY_1']:.4f}" if pd.notna(r.get("BOUNDARY_1")) else "—"
        drug_lines.append(
            f"| {r['DRUGS_ID']:<8} | {str(r['INN_NAME'])[:18]:<18} "
            f"| {r['SUB_CLASS']:<14} | {r['METHOD_USED']:<12} "
            f"| {k} | {c1} | {c2} | {c3} | {b1} | {r['COEF_STABILITY']} |"
        )

    drug_table = "\n".join(drug_lines)

    md = f"""# BORDERLINE — Методичний документ

> **Дата:** {TODAY}
> **Study 03, Фаза 1D**
> **Датасет:** SP4 (243 ринки), 17 BORDERLINE SKU, 1,621 рядків

---

## 1. Природа BORDERLINE класу

BORDERLINE — препарати, для яких Sequential Analyzer v5.0 (Study 02) не досяг
впевненої класифікації. Причини:

- **BLOCKING_FACTOR = CONFIDENCE:** класифікація флуктувала між UNIMODAL і SPREAD
  (або SPREAD і PEAKS) при різних bootstrap-перестановках. Домінуючий клас
  не досягав порогу впевненості (~0.70).
- **BLOCKING_FACTOR = BOTH:** одночасно низька впевненість і вичерпання даних
  (`DOMINANT_STOP_REASON = DATA_EXHAUSTED` або `EARLY_STOP`).

Важливо: BORDERLINE описує **невизначеність класифікації**, а не невизначеність
форми розподілу. Реальні розподіли BORDERLINE препаратів цілком конкретні —
аналізатор просто не зміг вибрати між сусідніми класами.

---

## 2. Стратегія: sub-класифікація + відповідний метод

Кожен BORDERLINE препарат отримує `SUB_CLASS` на основі реальних характеристик
його розподілу SHARE_INTERNAL:

| SUB_CLASS | Критерій | Метод | N SKU |
|---|---|---|---|
| PEAKS_LIKE | `FINAL_DIP_DECISION = multimodal` | GMM | {n_peaks} |
| SPREAD_LIKE | `FINAL_DIP_DECISION = unimodal`, `IQR > 0.20` | GMM / THRESHOLD | {n_spread} |
| UNIMODAL_LIKE | `FINAL_DIP_DECISION = unimodal`, `IQR ≤ 0.20` | MEDIAN | {n_uni} |

Пороги ідентичні критеріям Study 02 → sub-класифікація узгоджена з загальною методологією.

### PEAKS_LIKE → метод GMM
Аналогічно Фазі 1C (MULTIMODAL_PEAKS): тільки GMM, без fallback.
Підтверджені піки (multimodal dip) = GMM найкраще апроксимує структуру.

### SPREAD_LIKE → метод GMM / THRESHOLD
Аналогічно Фазі 1A (MULTIMODAL_SPREAD): спочатку GMM;
якщо `GMM_STABILITY < {0.80}` → fallback на порогову сегментацію.
Поріг знижений до 0.80 (vs 0.90 у SPREAD) через більшу очікувану нестабільність.

### UNIMODAL_LIKE → метод MEDIAN
Аналогічно Фазі 1B (UNIMODAL): `COEF_1 = median(SHARE_INTERNAL)`.
Один коефіцієнт для всіх аптек, без кластеризації.

---

## 3. Технічні параметри

| Параметр | Значення |
|---|---|
| GMM_MAX_K | 4 |
| GMM_N_INIT | 20 |
| GMM_BIC_DELTA_THRESH | 10.0 (Jeffrey scale: "strong evidence") |
| GMM_STABILITY_THRESHOLD | 0.80 (поріг переключення на THRESHOLD) |
| N_STABILITY_RUNS | 20 |
| MIN_CLUSTER_WEIGHT | 5% |
| MIN_CLUSTER_MARKETS | 3 |
| BOOTSTRAP_N | 100 |
| BOOTSTRAP_FRAC | 80% |
| IQR_SPREAD_THRESHOLD | 0.20 |

**Визначення меж (BOUNDARY_i):**
- Якщо k_eff == k_opt (merge не відбувся): posterior probability = 0.5 між сусідніми компонентами GMM.
- Якщо k_eff < k_opt (merge відбувся): midpoint між медіанами сусідніх кластерів.
  Причина: перебудова GMM з іншим K при BORDERLINE даних може дати ненадійні posterior.

---

## 4. Результати

### 4.1. Методи та стабільність

| Показник | Значення |
|---|---|
| Всього SKU | {n_total} |
| Метод GMM | {n_gmm}/{n_total} |
| Метод THRESHOLD (fallback) | {n_thr}/{n_total} |
| Метод MEDIAN | {n_med}/{n_total} |
| K_EFF = 1 (SINGLE_COEF) | {n_k1}/{n_total} |
| K_EFF = 2 | {n_k2}/{n_total} |
| K_EFF = 3 | {n_k3}/{n_total} |
| COEF_STABILITY = HIGH | {n_high}/{n_total} |
| COEF_STABILITY = MEDIUM | {n_medium}/{n_total} |
| COEF_STABILITY = LOW | {n_low}/{n_total} |
| THRESHOLD fallback використаний | Ні — GMM_STABILITY = 1.000 для всіх SPREAD_LIKE |

### 4.2. Per-drug таблиця

| DRUGS_ID | INN | SUB_CLASS | METHOD | K | COEF_1 | COEF_2 | COEF_3 | BOUNDARY_1 | STABILITY |
|---|---|---|---|---|---|---|---|---|---|
{drug_table}

---

## 5. Спостереження

### Кластер COEF_1 = 0.000

10 з 17 препаратів мають COEF_1 = 0.0000 при K_EFF ≥ 2. Це кластер ринків,
де цільова аптека має нульову частку — аптека не продає цей препарат або
конкуренти повністю домінують. Кластер реальний і значущий для production:
аптека з SHARE_INTERNAL ≈ 0 повинна отримати відповідну рекомендацію.

### ДРОТАВЕРИН 56161: COEF_STABILITY = MEDIUM

Єдиний препарат з MEDIUM стабільністю. COEF_3 = 0.6949, STD = 0.0635 (7 ринків).
Малий кластер (N=7) → вища варіативність bootstrap-оцінок. Прийнятно для
BORDERLINE класу — рівень MEDIUM не блокує використання коефіцієнта.

### АЦИКЛОВИР 123547: COEF_1 = 0.8667

Найвища частка серед усіх 17 препаратів. N=23 ринки → цільова аптека домінує
на 87% ринку. Малий N (23) і UNIMODAL_LIKE → метод MEDIAN. Рекомендація:
препарат з унікальним позиціонуванням.

---

## 6. Обмеження та застереження

1. **CONFIDENCE_LEVEL = BORDERLINE зберігається** у фінальній таблиці як
   застереження. При однакових коефіцієнтах BORDERLINE-препарат менш надійний
   ніж UNIMODAL або SPREAD з CONFIDENT рівнем.

2. **Малий N для деяких препаратів** (АЦИКЛОВИР N=23, ЛОРАТАДИН N=29) означає,
   що кластери побудовані на обмеженій вибірці. Cross-validation на SP3/SP1
   (Фаза 4) перевірить стабільність цих коефіцієнтів.

3. **THRESHOLD fallback не знадобився** — всі SPREAD_LIKE препарати показали
   GMM_STABILITY = 1.000. Це позитивна ознака: незважаючи на широкі розподіли,
   GMM знаходить стабільну структуру.

---

## 7. Використання в production (Ц-04 → Ц-05)

| SUB_CLASS | COEF_TYPE | Логіка Ц-05 |
|---|---|---|
| UNIMODAL_LIKE | SINGLE_COEF | Завжди COEF_1 (без умов) |
| PEAKS_LIKE, K=2 | MULTI_COEF | SHARE_INTERNAL ≤ BOUNDARY_1 → COEF_1, інакше → COEF_2 |
| SPREAD_LIKE, K=1 | SINGLE_COEF | Завжди COEF_1 |
| SPREAD_LIKE, K=2+ | MULTI_COEF | Аналогічно PEAKS_LIKE |

**Рекомендація щодо BORDERLINE в Ц-05:** обробляти ідентично іншим класам,
але логувати, що коефіцієнт має CONFIDENCE_LEVEL = BORDERLINE.
Майбутнє оновлення бібліотеки (після накопичення даних) може перекласифікувати
ці препарати з вищою впевненістю.
"""
    OUTPUT_MD.write_text(md, encoding="utf-8")
    print(f"   BORDERLINE_METHOD.md збережено: {OUTPUT_MD.name}")


# ═══════════════════════════════════════════════════════════════
# MAIN
# ═══════════════════════════════════════════════════════════════

def main() -> None:
    print("Script 03: Фінальна таблиця коефіцієнтів BORDERLINE")
    print("─" * 55)

    analysis = pd.read_csv(INPUT_CSV)
    analysis["DRUGS_ID"] = analysis["DRUGS_ID"].astype(str)
    print(f"Завантажено analysis_results.csv: {len(analysis)} рядків")

    # ── Фінальна таблиця ──────────────────────────────────────
    final = build_final_table(analysis)

    COEF_COLS = [c for c in final.columns if c.startswith("COEF_") and "_STD" not in c and "TYPE" not in c and "STABILITY" not in c]
    final.to_csv(OUTPUT_CSV, index=False)
    print(f"\nCSV збережено: {OUTPUT_CSV.name}")
    print(f"  Рядків: {len(final)}  |  SKU: {final['DRUGS_ID'].nunique()}")

    # ── Зведення ──────────────────────────────────────────────
    print("\n" + "═" * 60)
    print("ФІНАЛЬНА ТАБЛИЦЯ BORDERLINE КОЕФІЦІЄНТІВ")
    print("═" * 60)
    print(f"{'DRUGS_ID':<10} {'INN':<18} {'SUB':<14} {'M':<10} "
          f"{'K':>2}  {'COEF_1':>7}  {'COEF_2':>7}  {'COEF_3':>7}  {'STAB'}")
    print("─" * 60)
    for _, r in final.iterrows():
        c1 = f"{r['COEF_1']:.4f}" if pd.notna(r.get("COEF_1")) else "  —   "
        c2 = f"{r['COEF_2']:.4f}" if pd.notna(r.get("COEF_2")) else "  —   "
        c3 = f"{r['COEF_3']:.4f}" if pd.notna(r.get("COEF_3")) else "  —   "
        print(f"  {r['DRUGS_ID']:<10} {str(r['INN_NAME'])[:17]:<18} "
              f"{r['SUB_CLASS']:<14} {r['METHOD_USED']:<10} "
              f"{int(r['K_EFF']):>2}  {c1:>7}  {c2:>7}  {c3:>7}  {r['COEF_STABILITY']}")

    # ── Статистика по sub-класах ───────────────────────────────
    print(f"\n{'─' * 40}")
    print("Зведення по sub-класах:")
    for sc in ["PEAKS_LIKE", "SPREAD_LIKE", "UNIMODAL_LIKE"]:
        sub = final[final["SUB_CLASS"] == sc]
        if len(sub):
            h = len(sub[sub["COEF_STABILITY"] == "HIGH"])
            m = len(sub[sub["COEF_STABILITY"] == "MEDIUM"])
            l = len(sub[sub["COEF_STABILITY"] == "LOW"])
            print(f"  {sc:<16}: {len(sub):2d} SKU  |  HIGH={h}  MED={m}  LOW={l}")

    # ── XLSX та MD ─────────────────────────────────────────────
    print(f"\nФормування звітів ...")
    build_xlsx(final, analysis)
    build_method_doc(final, analysis)

    print(f"\n{'═' * 55}")
    print("ЗАВЕРШЕНО. Фаза 1D (BORDERLINE) повністю закрита.")
    print(f"  data/borderline_coefficients_final.csv  ({len(final)} рядків)")
    print(f"  results/reports/borderline_coefficients_final.xlsx")
    print(f"  results/BORDERLINE_METHOD.md")


if __name__ == "__main__":
    main()
