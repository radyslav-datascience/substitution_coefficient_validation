"""
Study 03 | Methods Research: MULTIMODAL_PEAKS
Script 03: Фінальна таблиця коефіцієнтів + PEAKS_METHOD.md

Мета:
  Сформувати фінальну таблицю коефіцієнтів субституції для 3 MULTIMODAL_PEAKS
  препаратів у форматі, готовому до production pipeline (Фаза 2).

  Рішення зі Script 02: METHOD = GMM (єдиний метод для PEAKS).
  K_EFF = 2 для всіх 3 препаратів (після злиття малих кластерів).
  COEF_i = медіана кластера (НЕ GMM center).

  Формат аналогічний до SPREAD spread_coefficients_final та UNIMODAL:
    - Основна таблиця: COEF_1..K, COEF_i_STD, N_i, WEIGHT_i, BOUNDARY_i
    - Summary: стабільність, IQR, характеристики кластерів
    - GMM Details: технічні деталі (BIC, GMM center vs median)

  Додатково генерується PEAKS_METHOD.md — документ рішення (аналог
  SPREAD_METHOD.md та UNIMODAL_METHOD.md).

Вхід:
  data/gmm_results.csv  ← Script 02

Вихід:
  data/peaks_coefficients_final.csv
  results/reports/peaks_coefficients_final.xlsx  (3 листи)
  results/PEAKS_METHOD.md
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter

# ═══════════════════════════════════════════════════════════════
# ШЛЯХИ
# ═══════════════════════════════════════════════════════════════

BASE_DIR    = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE_DIR))

DATA_DIR    = BASE_DIR / "data"
REPORTS_DIR = BASE_DIR / "results" / "reports"
RESULTS_DIR = BASE_DIR / "results"

INPUT_FILE  = DATA_DIR  / "gmm_results.csv"
OUTPUT_CSV  = DATA_DIR  / "peaks_coefficients_final.csv"
OUTPUT_XLSX = REPORTS_DIR / "peaks_coefficients_final.xlsx"
OUTPUT_MD   = RESULTS_DIR / "PEAKS_METHOD.md"

# Метод (рішення зі Script 02)
METHOD    = "GMM"
COEF_TYPE = "MULTI_COEF"


# ════════════════════════════════════════════════════════════════════════════════
# ФОРМУВАННЯ ФІНАЛЬНОЇ ТАБЛИЦІ
# ════════════════════════════════════════════════════════════════════════════════

def build_final_df(src: pd.DataFrame) -> pd.DataFrame:
    """
    Формує фінальну таблицю коефіцієнтів.
    Один рядок per SKU. Структура аналогічна SPREAD spread_coefficients_final.
    """
    rows = []
    for _, row in src.iterrows():
        k_eff = int(row["K_EFF"])

        r = {
            "DRUGS_ID":         row["DRUGS_ID"],
            "DRUGS_NAME":       row.get("DRUGS_NAME", ""),
            "INN_NAME":         row["INN_NAME"],
            "N_MARKETS":        int(row["N_MARKETS"]),
            "METHOD":           METHOD,
            "COEF_TYPE":        COEF_TYPE,
            "K":                k_eff,
            "COEF_STABILITY":   row["COEF_STABILITY"],
            "FINAL_IQR":        row["FINAL_IQR"],
            "CONFIDENCE_LEVEL": row.get("CONFIDENCE_LEVEL", ""),
            "SILHOUETTE":       row.get("SILHOUETTE"),
            "STABILITY":        row["STABILITY"],
        }

        # Коефіцієнти та межі per кластер
        for i in range(1, k_eff + 1):
            r[f"COEF_{i}"]     = row.get(f"COEF_{i}")
            r[f"COEF_{i}_STD"] = row.get(f"COEF_{i}_STD")
            r[f"COEF_{i}_P10"] = row.get(f"COEF_{i}_P10")
            r[f"COEF_{i}_P90"] = row.get(f"COEF_{i}_P90")
            r[f"N_{i}"]        = row.get(f"N_{i}")
            r[f"WEIGHT_{i}"]   = row.get(f"WEIGHT_{i}")

        for i in range(1, k_eff):
            r[f"BOUNDARY_{i}"] = row.get(f"BOUNDARY_{i}")

        rows.append(r)

    df = pd.DataFrame(rows)
    df = df.sort_values(["INN_NAME", "N_MARKETS"], ascending=[True, False]).reset_index(drop=True)
    return df


# ════════════════════════════════════════════════════════════════════════════════
# XLSX
# ════════════════════════════════════════════════════════════════════════════════

def save_xlsx(final_df: pd.DataFrame, src: pd.DataFrame) -> None:
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    wb = Workbook()

    # ── Стилі ───────────────────────────────────────────────
    HDR_FILL  = PatternFill("solid", fgColor="1A3E6E")
    HDR_FONT  = Font(bold=True, color="FFFFFF", size=10)
    ALT_FILL  = PatternFill("solid", fgColor="F5F9FF")
    GRP_FILL  = PatternFill("solid", fgColor="D6E4F0")
    HIGH_FILL = PatternFill("solid", fgColor="D4EDDA")
    MED_FILL  = PatternFill("solid", fgColor="FFF3CD")
    LOW_FILL  = PatternFill("solid", fgColor="F8D7DA")
    BOLD_FONT = Font(bold=True, size=10)
    THIN_BRD  = Border(bottom=Side(style="thin", color="CCCCCC"))

    # Кольори COEF колонок per кластер
    COEF_COLORS = {1: "1A5276", 2: "6E2F8A", 3: "1E8449", 4: "7D6608"}

    stab_fills = {"HIGH": HIGH_FILL, "MEDIUM": MED_FILL, "LOW": LOW_FILL}

    def write_header(ws, cols, col_colors=None):
        ws.append(cols)
        for ci, cell in enumerate(ws[1], 1):
            color = (col_colors or {}).get(cols[ci - 1], "1A3E6E")
            cell.font      = HDR_FONT
            cell.fill      = PatternFill("solid", fgColor=color)
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        ws.row_dimensions[1].height = 36

    # ════════════════════════════════════════════════════════
    # Лист 1: Coefficients (головна таблиця)
    # ════════════════════════════════════════════════════════
    ws1 = wb.active
    ws1.title = "Coefficients"

    # Максимальний K у датасеті
    max_k = final_df.apply(lambda r: r["K"], axis=1).max()

    base_cols = ["DRUGS_ID", "INN_NAME", "N_MARKETS", "METHOD", "K"]
    coef_cols = []
    for i in range(1, max_k + 1):
        for c in [f"COEF_{i}", f"COEF_{i}_STD", f"N_{i}", f"WEIGHT_{i} (%)"]:
            coef_cols.append(c)
    bound_cols = [f"BOUNDARY_{i}" for i in range(1, max_k)]
    meta_cols  = ["COEF_STABILITY", "SILHOUETTE", "STABILITY", "FINAL_IQR", "CONFIDENCE_LEVEL"]

    cols1 = base_cols + coef_cols + bound_cols + meta_cols

    # Кольори заголовків
    hdr_colors = {
        "DRUGS_ID": "2C3E50", "INN_NAME": "2C3E50", "N_MARKETS": "2C3E50",
        "METHOD": "2C3E50", "K": "2C3E50",
        "COEF_STABILITY": "922B21", "SILHOUETTE": "2C3E50",
        "STABILITY": "2C3E50", "FINAL_IQR": "2C3E50", "CONFIDENCE_LEVEL": "2C3E50",
    }
    for i in range(1, max_k + 1):
        c = COEF_COLORS.get(i, "2C3E50")
        for col in [f"COEF_{i}", f"COEF_{i}_STD", f"N_{i}", f"WEIGHT_{i} (%)"]:
            hdr_colors[col] = c
        hdr_colors[f"BOUNDARY_{i}"] = "784212"

    # Маппінг заголовок → фактична колонка в final_df
    col_map = {c: c.replace(" (%)", "") for c in cols1}

    write_header(ws1, cols1, hdr_colors)

    for i_row, (_, row) in enumerate(final_df.iterrows()):
        values = []
        for c in cols1:
            actual = col_map[c]
            v = row.get(actual)
            values.append(None if (isinstance(v, float) and pd.isna(v)) or v is None else v)
        ws1.append(values)
        r = ws1.max_row

        fill = GRP_FILL if i_row % 2 == 0 else ALT_FILL
        stab = row.get("COEF_STABILITY", "")
        stab_fill = stab_fills.get(stab, ALT_FILL)

        for ci, cell in enumerate(ws1[r], 1):
            cell.border    = THIN_BRD
            cell.alignment = Alignment(horizontal="center")
            col_name = cols1[ci - 1]
            if col_name == "COEF_STABILITY":
                cell.fill = stab_fill
            else:
                cell.fill = fill
            if col_name in [f"COEF_{i}" for i in range(1, max_k + 1)]:
                cell.font = BOLD_FONT

    # Ширини
    widths1 = {
        "DRUGS_ID": 10, "INN_NAME": 20, "N_MARKETS": 10, "METHOD": 8, "K": 5,
        "COEF_STABILITY": 16, "SILHOUETTE": 11, "STABILITY": 11,
        "FINAL_IQR": 10, "CONFIDENCE_LEVEL": 18,
    }
    for i in range(1, max_k + 1):
        widths1.update({f"COEF_{i}": 9, f"COEF_{i}_STD": 10, f"N_{i}": 7, f"WEIGHT_{i} (%)": 12})
        widths1[f"BOUNDARY_{i}"] = 12

    for ci, c in enumerate(cols1, 1):
        ws1.column_dimensions[get_column_letter(ci)].width = widths1.get(c, 10)
    ws1.freeze_panes = "A2"

    # ════════════════════════════════════════════════════════
    # Лист 2: Summary
    # ════════════════════════════════════════════════════════
    ws2 = wb.create_sheet("Summary")
    write_header(ws2, ["Показник", "Значення"])

    n = len(final_df)
    stab_counts = final_df["COEF_STABILITY"].value_counts()

    summary_rows = [
        ("══ ЗАГАЛЬНА ІНФОРМАЦІЯ ══", ""),
        ("Всього MULTIMODAL_PEAKS SKU", n),
        ("Метод",                 METHOD),
        ("COEF_TYPE",             COEF_TYPE),
        ("K_EFF",                 "2 (для всіх 3 SKU)"),
        ("", ""),
        ("══ КОЕФІЦІЄНТИ ══", ""),
        ("COEF_1 (LOW кластер) — медіана",  round(final_df["COEF_1"].dropna().median(), 4)),
        ("COEF_1 мін/макс",      f"{final_df['COEF_1'].dropna().min():.4f} / {final_df['COEF_1'].dropna().max():.4f}"),
        ("COEF_2 (HIGH кластер) — медіана", round(final_df["COEF_2"].dropna().median(), 4)),
        ("COEF_2 мін/макс",      f"{final_df['COEF_2'].dropna().min():.4f} / {final_df['COEF_2'].dropna().max():.4f}"),
        ("COEF_1_STD медіана",   round(final_df["COEF_1_STD"].dropna().median(), 4) if final_df["COEF_1_STD"].notna().any() else "—"),
        ("COEF_2_STD медіана",   round(final_df["COEF_2_STD"].dropna().median(), 4) if final_df["COEF_2_STD"].notna().any() else "—"),
        ("", ""),
        ("══ СТАБІЛЬНІСТЬ ══", ""),
        ("COEF_STABILITY = HIGH",   f"{stab_counts.get('HIGH', 0)} SKU ({stab_counts.get('HIGH', 0)/n*100:.1f}%)"),
        ("COEF_STABILITY = MEDIUM", f"{stab_counts.get('MEDIUM', 0)} SKU"),
        ("COEF_STABILITY = LOW",    f"{stab_counts.get('LOW', 0)} SKU"),
        ("GMM STABILITY медіана",   round(final_df["STABILITY"].median(), 4)),
        ("SILHOUETTE медіана",       round(final_df["SILHOUETTE"].dropna().median(), 4)),
        ("", ""),
        ("══ РОЗПОДІЛ КЛАСТЕРІВ ══", ""),
    ]

    for _, row in final_df.iterrows():
        inn = row["INN_NAME"]
        k   = row["K"]
        for i in range(1, k + 1):
            coef = row.get(f"COEF_{i}", "—")
            n_i  = row.get(f"N_{i}", "?")
            w_i  = row.get(f"WEIGHT_{i}", "?")
            std  = row.get(f"COEF_{i}_STD")
            std_str = f"  STD={std:.4f}" if std is not None and not (isinstance(std, float) and np.isnan(std)) else ""
            summary_rows.append((
                f"  {inn} — Cluster {i}",
                f"COEF={coef:.4f}{std_str}  n={n_i}  weight={w_i}%"
            ))

    for r in summary_rows:
        ws2.append(list(r))
        last = ws2.max_row
        if "══" in str(r[0]):
            for cell in ws2[last]:
                cell.font = Font(bold=True, size=10, color="1A3E6E")
                cell.fill = GRP_FILL

    ws2.column_dimensions["A"].width = 38
    ws2.column_dimensions["B"].width = 42
    ws2.freeze_panes = "A2"

    # ════════════════════════════════════════════════════════
    # Лист 3: GMM Details (технічні деталі для аудиту)
    # ════════════════════════════════════════════════════════
    ws3 = wb.create_sheet("GMM Details")

    gmm_cols_base = ["DRUGS_ID", "INN_NAME", "N_MARKETS", "OPTIMAL_K", "K_EFF",
                     "STABILITY", "SILHOUETTE"]
    coef_detail = []
    for i in range(1, max_k + 1):
        for c in [f"COEF_{i}", f"COEF_{i}_STD", f"GMM_CENTER_{i}", f"N_{i}", f"WEIGHT_{i}"]:
            if c in src.columns and src[c].notna().any():
                coef_detail.append(c)
    bound_detail = [f"BOUNDARY_{i}" for i in range(1, max_k)
                    if f"BOUNDARY_{i}" in src.columns and src[f"BOUNDARY_{i}"].notna().any()]
    bic_cols = [f"BIC_K{k}" for k in range(1, 5) if f"BIC_K{k}" in src.columns]

    cols3 = gmm_cols_base + coef_detail + bound_detail + bic_cols + ["COEF_STABILITY", "WARNINGS"]
    cols3 = [c for c in cols3 if c in src.columns]

    write_header(ws3, cols3)

    src_sorted = src.sort_values(["INN_NAME", "N_MARKETS"], ascending=[True, False]).reset_index(drop=True)
    for i, (_, row) in enumerate(src_sorted.iterrows()):
        ws3.append([None if pd.isna(row.get(c)) else row.get(c) for c in cols3])
        r = ws3.max_row
        fill = GRP_FILL if i % 2 == 0 else ALT_FILL
        stab = row.get("COEF_STABILITY", "")
        for ci, cell in enumerate(ws3[r], 1):
            cell.border    = THIN_BRD
            cell.alignment = Alignment(horizontal="center")
            cell.fill = stab_fills.get(stab, fill) if cols3[ci - 1] == "COEF_STABILITY" else fill

        # Підсвітити COEF vs GMM_CENTER різниці якщо > 0.05
        for i_k in range(1, max_k + 1):
            coef_c   = f"COEF_{i_k}"
            gmm_c    = f"GMM_CENTER_{i_k}"
            if coef_c in cols3 and gmm_c in cols3:
                coef_v = row.get(coef_c)
                gmm_v  = row.get(gmm_c)
                if coef_v is not None and gmm_v is not None and not np.isnan(float(coef_v or float("nan"))) and not np.isnan(float(gmm_v or float("nan"))):
                    if abs(float(coef_v) - float(gmm_v)) > 0.05:
                        ci_gmm = cols3.index(gmm_c) + 1
                        ws3.cell(r, ci_gmm).fill = MED_FILL

    for ci in range(1, len(cols3) + 1):
        ws3.column_dimensions[get_column_letter(ci)].width = 14
    ws3.column_dimensions["B"].width = 20
    ws3.freeze_panes = "A2"

    wb.save(OUTPUT_XLSX)
    print(f"  [OK] {OUTPUT_XLSX.name}  (3 листи: Coefficients | Summary | GMM Details)")


# ════════════════════════════════════════════════════════════════════════════════
# PEAKS_METHOD.md
# ════════════════════════════════════════════════════════════════════════════════

def save_peaks_method_md(final_df: pd.DataFrame, src: pd.DataFrame) -> None:
    """Генерує PEAKS_METHOD.md — документ методичного рішення."""
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    n = len(final_df)

    # Per-drug таблиця
    drug_rows = []
    for _, row in src.sort_values("INN_NAME").iterrows():
        k_eff = int(row["K_EFF"])
        coefs = [f"COEF_{i}={row.get(f'COEF_{i}', '—'):.4f}" for i in range(1, k_eff + 1)
                 if row.get(f"COEF_{i}") is not None]
        n_vals = [f"n_{i}={int(row.get(f'N_{i}', 0))}" for i in range(1, k_eff + 1)
                  if row.get(f"N_{i}") is not None]
        drug_rows.append(
            f"| {row['INN_NAME']} | {int(row['N_MARKETS'])} | "
            f"{int(row['OPTIMAL_K'])} | {k_eff} | "
            f"{row['STABILITY']:.3f} | "
            f"{row['SILHOUETTE']:.3f} | "
            f"{', '.join(coefs)} | "
            f"{row['COEF_STABILITY']} |"
        )

    md = f"""# MULTIMODAL_PEAKS: Метод визначення коефіцієнта субституції

Дата: 12.04.2026  |  Статус: ФІНАЛЬНИЙ (Scripts 01–03 завершено)

---

## Контекст: що таке MULTIMODAL_PEAKS

**Визначення (Study 02):** Dip Test = multimodal (статистично значущі піки підтверджені послідовним bootstrap-тестом Hartigans' Dip). IQR > 0.20 (широкий розподіл). Найменша група: 3 SKU.

**Що це означає на практиці:** аптеки цього ринку чітко розподіляються на кластери зі статистично значущою різницею в поведінці. Наявність піків підтверджена незалежно від методу сегментації — природні групи присутні в даних.

**Ключова відмінність від MULTIMODAL_SPREAD:** Dip Test = multimodal (PEAKS) vs unimodal (SPREAD). Для PEAKS GMM знаходить реальні природні піки, а не штучно сегментує широкий розподіл.

**Розмір вибірки:** 3 SKU, 139 рядків (ринків). Per SKU: min=30, median=31, max=78.

---

## Рішення

**GMM (Gaussian Mixture Model): COEF_i = median(кластер_i) по всіх ринках кластера.**

K_EFF = 2 для всіх 3 препаратів (два кластери після злиття малих).

---

## Обґрунтування

| Препарат | N | K_opt (BIC) | K_eff | Stability | Silhouette | COEF_STABILITY |
|---|---|---|---|---|---|---|
{chr(10).join(drug_rows)}

**Чому GMM без threshold-fallback:** для PEAKS піки підтверджені статистично (Dip Test = multimodal). Немає необхідності в адаптивній пороговій сегментації — GMM знаходить природні кластери.

**Чому COEF = медіана кластера, а не GMM center:**
- GMM center = параметр Gaussian (математичний пік), може не відповідати типовому спостереженню при широких або частково перекриваючихся кластерах.
- COEF = медіана є робастним оцінювачем "типового ринку" в кластері.
- Для ДИКЛОФЕНАК Cluster 1: всі 22 ринки мають SHARE_INTERNAL ≈ 0, тому і GMM center≈0 і медіана=0.0000 збігаються.

**Підтверджуючі факти:**
- 3/3 SKU (100%) STABILITY = 1.000 (ідеальна відтворюваність GMM)
- Silhouette: 0.500–0.729 (від помірної до доброї якості кластеризації)
- 3/3 SKU (100%) COEF_STABILITY = HIGH (bootstrap STD < 0.05)

**Особливий випадок — ДЕЗЛОРАТАДИН:** BIC обрав K=3, але один кластер мав weight < 5% (ризик перенавчання при N=31) → злитий до K_eff=2. Фінальні 2 кластери мають чіткий Silhouette=0.729.

---

## Алгоритм для production pipeline

```
КРОК 1: GMM підбір K
  Перебрати K=1..4, вибрати K_opt за BIC (ΔBIC > 10 → перейти до K+1)
  Перевірити STABILITY ≥ 0.85 (якщо менше → WARNING у лог)

КРОК 2: Призначення ринків до кластерів
  Для кожного ринку: LABEL = argmax posterior GMM_K_opt
  Перевірити: якщо кластер має WEIGHT < 5% АБО COUNT < 3 → злити з найближчим

КРОК 3: Обчислення коефіцієнтів
  COEF_i = median(SHARE_INTERNAL_values в кластері i)
  K_eff = кількість кластерів після злиття

КРОК 4: Призначення аптеки (production)
  INPUT: pharmacy_p, drug_x, observed SHARE_INTERNAL_p
  IF SHARE_INTERNAL_p ≤ BOUNDARY_1 → повернути COEF_1
  ELSE → повернути COEF_2
  // Для K_eff=2: одна межа BOUNDARY_1 = posterior=0.5 між кластерами
```

---

## Параметри

```python
# GMM
GMM_MAX_K              = 4
GMM_N_INIT             = 20
GMM_COV_TYPE           = "full"
GMM_BIC_DELTA_THRESH   = 10.0

# Стабільність GMM
N_STABILITY_RUNS            = 20
GMM_STABILITY_WARN_THRESHOLD = 0.85

# Якість кластерів
MIN_CLUSTER_WEIGHT    = 0.05
MIN_CLUSTER_MARKETS   = 3
SILHOUETTE_MIN_WARN   = 0.20

# Bootstrap
BOOTSTRAP_N            = 100
BOOTSTRAP_FRAC         = 0.80
COEF_STD_HIGH_THRESH   = 0.05
COEF_STD_MEDIUM_THRESH = 0.10

RANDOM_SEED            = 42
```

---

## Результати на SP4 (3 SKU)

| Показник | Значення |
|---|---|
| Всього SKU | 3 |
| K_EFF | 2 (всі 3 SKU) |
| STABILITY медіана | 1.000 |
| SILHOUETTE медіана | {round(final_df["SILHOUETTE"].dropna().median(), 4)} |
| COEF_STABILITY = HIGH | 3 SKU (100%) |
| COEF_1 (LOW кластер) медіана | {round(final_df["COEF_1"].dropna().median(), 4)} |
| COEF_1_STD медіана | {round(final_df["COEF_1_STD"].dropna().median(), 4)} |
| COEF_2 (HIGH кластер) медіана | {round(final_df["COEF_2"].dropna().median(), 4)} |
| COEF_2_STD медіана | {round(final_df["COEF_2_STD"].dropna().median(), 4)} |

**Характеристика кластерів:**
- **ДИКЛОФЕНАК**: Cluster 1 (n=22, 28%): COEF=0.0000 — ринки без внутрішньої субституції; Cluster 2 (n=56, 72%): COEF=0.3458
- **ДЕЗЛОРАТАДИН**: Cluster 1 (n=21, 68%): COEF=0.6439; Cluster 2 (n=10, 32%): COEF=0.9794 — всі ринки з HIGH субституцією
- **ТРОКСЕРУТИН**: Cluster 1 (n=10, 33%): COEF=0.0000 — ринки без субституції; Cluster 2 (n=20, 67%): COEF=0.4163

---

## Відкриті питання для Фаз 2–4

1. **COEF=0.000 кластери (ДИКЛОФЕНАК, ТРОКСЕРУТИН):** Верифікувати чи 0% внутрішньої субституції є реальною бізнес-поведінкою чи артефактом даних (аптеки де препарат не купується взагалі).

2. **Стабільність між датасетами (Фаза 4):** при N=30-31 очікуємо вищу варіацію COEF_i між SP4/SP3/SP1 ніж для UNIMODAL (N=134 median). Перевірити r > 0.85 (знижений поріг vs 0.95 для UNIMODAL).

3. **ДЕЗЛОРАТАДИН K_opt=3 → K_eff=2:** третій кластер виявився мікро-кластером. Якщо в SP3 з'явиться більше даних — перевірити чи K=3 стане стабільним.

4. **Два кластери vs бізнес-логіка SPREAD (LOW/MED/HIGH):** для PEAKS K_eff=2, тому маємо лише 2 коефіцієнти (а не 3 як у SPREAD). Узгодити з бізнес-командою чи це прийнятно для Фази 2.

---

## Вихідні файли

| Файл | Вміст |
|---|---|
| `data/peaks_dataset.csv` | 139 рядків: сирі дані 3 SKU |
| `data/gmm_results.csv` | 3 рядки: GMM параметри, кластери, COEF_i, bootstrap |
| `data/peaks_coefficients_final.csv` | 3 рядки: фінальна таблиця COEF_i для pipeline |
| `results/reports/gmm_results.xlsx` | GMM Results + Per-Drug Detail |
| `results/reports/peaks_coefficients_final.xlsx` | Coefficients + Summary + GMM Details |
| `results/charts/02_gmm_overview.png` | GMM компоненти + BOUNDARY + COEF (1×3) |
| `results/charts/02_bic_curves.png` | BIC vs K для 3 препаратів |
| `config/parameters.py` | Всі параметри алгоритму |
"""

    OUTPUT_MD.write_text(md, encoding="utf-8")
    print(f"  [OK] {OUTPUT_MD.name}")


# ════════════════════════════════════════════════════════════════════════════════
# MAIN
# ════════════════════════════════════════════════════════════════════════════════

def main() -> None:
    print("Script 03: Фінальна таблиця коефіцієнтів (MULTIMODAL_PEAKS)")
    print("─" * 60)

    src = pd.read_csv(INPUT_FILE)
    src["DRUGS_ID"] = src["DRUGS_ID"].astype(str)
    print(f"  Завантажено: {len(src)} SKU  |  метод: {METHOD}")

    # ── Фінальна таблиця ────────────────────────────────────
    final_df = build_final_df(src)

    # ── CSV ─────────────────────────────────────────────────
    final_df.to_csv(OUTPUT_CSV, index=False)
    print(f"  Збережено → {OUTPUT_CSV.name}  ({len(final_df)} рядків)")

    # ── Summary до консолі ──────────────────────────────────
    print()
    for _, row in final_df.iterrows():
        inn   = row["INN_NAME"]
        k_eff = int(row["K"])
        print(f"  {inn}  (N={row['N_MARKETS']}, K_eff={k_eff}, {row['COEF_STABILITY']}):")
        for i in range(1, k_eff + 1):
            coef = row.get(f"COEF_{i}")
            std  = row.get(f"COEF_{i}_STD")
            n_i  = row.get(f"N_{i}")
            w_i  = row.get(f"WEIGHT_{i}")
            std_str = f"  STD={std:.4f}" if std is not None and not (isinstance(std, float) and np.isnan(std)) else ""
            print(f"    Cluster {i}: COEF={coef:.4f}{std_str}  n={n_i}  weight={w_i}%")
        bnd = [row.get(f"BOUNDARY_{i}") for i in range(1, k_eff) if row.get(f"BOUNDARY_{i}") is not None]
        if bnd:
            print(f"    Boundary: {[round(b, 4) for b in bnd]}")

    stab = final_df["COEF_STABILITY"].value_counts()
    print(f"\n  COEF_STABILITY:")
    for lvl in ["HIGH", "MEDIUM", "LOW"]:
        cnt = stab.get(lvl, 0)
        print(f"    {lvl:8s}: {cnt:3d} SKU  ({cnt / len(final_df) * 100:.1f}%)")

    # ── XLSX ────────────────────────────────────────────────
    print()
    save_xlsx(final_df, src)

    # ── PEAKS_METHOD.md ─────────────────────────────────────
    save_peaks_method_md(final_df, src)

    print("\nГотово. Файли збережено.")
    print("Фаза 1C (MULTIMODAL_PEAKS) завершена.")
    print("Наступний крок: Фаза 1D (BORDERLINE — 17 SKU)")


if __name__ == "__main__":
    main()
