# Study 03: Pharmacy Categorization — Визначення коефіцієнтів субституції

> **Версія:** 2.0 | **Оновлено:** 01.04.2026

---

## 1. ПРИЗНАЧЕННЯ

Визначити для кожного препарату конкретні коефіцієнти субституції, які будуть використовуватись у production pipeline. Study 02 відповіла на питання "скільки ринків потрібно?" та "один чи декілька коефіцієнтів?". Study 03 відповідає на питання **"які саме коефіцієнти і для кого?"**.

Рішення приймається PER SKU на основі DRUG_CLASS з Study 02.

---

## 2. ДОСЛІДНИЦЬКЕ ПИТАННЯ

> Для кожного препарату: яке значення коефіцієнта субституції (або кілька значень) найточніше описує поведінку аптек?

**Стратегія per DRUG_CLASS (з Study 02):**

| DRUG_CLASS | SKU | Стратегія | Де визначається |
|------------|-----|-----------|-----------------|
| UNIMODAL | 276 (71.5%) | Один коефіцієнт = медіана SHARE_INTERNAL | methods_research/unimodal |
| MULTIMODAL_PEAKS | 3 (0.8%) | GMM кластеризація → K коефіцієнтів | methods_research/multimodal_peaks |
| MULTIMODAL_SPREAD | 90 (23.3%) | Метод визначається через дослідження | methods_research/multimodal_spread |
| BORDERLINE | 17 (4.4%) | Консервативно як MULTIMODAL_SPREAD | methods_research/borderline |

**Кінцевий результат (фінальна таблиця per SKU):**
```
DRUGS_ID | COEF_TYPE    | K | COEF_1 | COEF_2 | COEF_3 | BOUNDARY_1 | BOUNDARY_2
4043     | SINGLE_COEF  | 1 | 0.138  |        |        |            |
12345    | MULTI_COEF   | 2 | 0.05   | 0.35   |        | 0.18       |
67890    | MULTI_COEF   | 3 | 0.02   | 0.15   | 0.42   | 0.08       | 0.28
```

---

## 3. ДЖЕРЕЛА ДАНИХ

### 3.1. Датасети та їх роль

| Датасет | Ринків | Роль в Study 03 |
|---------|--------|-----------------|
| **SP4** | 243 | Methods Research (найбільший → кращий для порівняння методів) |
| **SP3** | 144 | Основний pipeline (primary analysis) |
| **SP1** | 99 | Валідаційний pipeline (cross-dataset validation) |
| SP2 | 99 | Не використовується (retarget, інша природа даних) |

**Причина такого вибору:**
- SP4 використаний у Study 02 → надає найбільше даних для дослідження методів
- SP3 + SP1 — незалежні датасети → cross-dataset validation перевіряє стабільність результатів
- SP4 та SP3 = subsets of Res1+Res3 → часткова незалежність

### 3.2. Вхідні файли

| Файл | Де | Опис |
|------|----|------|
| `drug_classification.csv` | study_02/data/classification/ | 386 SKU: DRUG_CLASS, CONFIDENCE_LEVEL, MIN_N_DECISION, FINAL_IQR |
| `sp4_coefficients.csv` | study_02/data/ | 47138 per-market коефіцієнтів (вже готовий) |
| SP3 raw data | pharm_market_data_sufficiency_detection/subproject_03_new_markets/results/cross_market_data/ | 144 market directories |
| SP1 raw data | pharm_market_data_sufficiency_detection/subproject_01_no_pharm_points/results/cross_market_data/ | 99 market directories |

**Шляхи:** `config/paths.py` → `CROSS_MARKET_DATA["sp1"]`, `CROSS_MARKET_DATA["sp3"]`

### 3.3. Мінімальний поріг даних

Для кожного SKU в основному pipeline потрібно ≥ MIN_N_DECISION ринків (з drug_classification.csv).
Якщо SP3 або SP1 мають менше ринків для конкретного препарату — препарат позначається як DATA_INSUFFICIENT для цього датасету.

---

## 4. СТРУКТУРА ДОСЛІДЖЕННЯ

Дослідження складається з двох етапів:

### Етап 1: Methods Research (на SP4)

Визначення найкращого методу per DRUG_CLASS через окремі дослідження.
Директорія: `methods_research/`

```
methods_research/
├── multimodal_spread/      ← ГОЛОВНЕ дослідження (90 SKU, складний випадок)
├── unimodal/               ← Валідація медіани (276 SKU, тривіально)
├── multimodal_peaks/       ← GMM для 3 SKU (аналіз вручну)
└── borderline/             ← Залежить від результатів multimodal_spread
```

**Пріоритет:** multimodal_spread → unimodal → multimodal_peaks → borderline

### Етап 2: Main Pipeline (SP3 + SP1)

Після вибору методів — запуск основного pipeline на SP3 (primary) та SP1 (validation).
Директорія: `scripts/` + `data/{sp3,sp1}/` + `results/{sp3,sp1}/`

**Cross-validation:** порівняння результатів SP3 vs SP1 в `results/cross_validation/`.

---

## 5. МЕТОДОЛОГІЯ PER DRUG_CLASS

### 5.1. UNIMODAL (276 SKU)

**Метод (очікуваний):** Медіана SHARE_INTERNAL як єдиний коефіцієнт.

**Перевірки в unimodal methods_research:**
- Медіана vs trimmed mean (5%, 10%) — чи є різниця?
- Стабільність медіани між SP4/SP3/SP1 для однакових SKU
- Чи є UNIMODAL препарати з великим STD_SHARE_INTERNAL, де медіана може бути нестабільною?

**CONFIDENCE_LEVEL як метадата:** Порівняти стабільність медіани для CONFIDENT vs LOW_CONFIDENCE UNIMODAL препаратів.

### 5.2. MULTIMODAL_PEAKS (3 SKU)

**Метод:** GMM з BIC для вибору оптимального K ∈ {2, 3, 4, 5}.

**Процедура:**
- Побудувати KDE для візуального аналізу
- Підібрати GMM для K=1..5, вибрати K з мінімальним BIC
- Параметри кластера: CENTER_k, STD_k, WEIGHT_k
- Межа між кластерами: posterior probability = 0.5 (Метод 3)

**Примітка:** Тільки 3 препарати — аналіз майже вручну. Кожен буде проаналізований індивідуально.

### 5.3. MULTIMODAL_SPREAD (90 SKU) — головний виклик

**Проблема:** Dip Test каже "unimodal" (немає чітких піків), але IQR > 0.20. Аптеки "розмазані" по всьому діапазону без природних кластерів.

**Три методи для тестування:**

| Метод | Ідея | Переваги | Ризики |
|-------|------|---------|--------|
| **GMM** | Знайти приховані кластери навіть без чітких піків, K вибрати за BIC | Гнучкий, теоретично обґрунтований | Може видати K=1 (немає кластерів) або нестабільні кластери |
| **Квантильна сегментація** | Розбити на LOW/MED/HIGH за P33/P66 (тертилі) або P25/P75 (квартилі) | Простий, стабільний, відтворюваний | Штучні межі, не відображає природну структуру |
| **Порогова сегментація** | Фіксовані пороги (наприклад, ≤0.1, 0.1-0.4, >0.4) на основі бізнес-логіки | Легко пояснити, узгоджений між препаратами | Пороги можуть не підходити для всіх SKU |

**Порядок дослідження:**
1. Візуалізація розподілів 10-15 SPREAD препаратів → виявити природу даних
2. Тест методу GMM → оцінити Silhouette, BIC, стабільність кластерів
3. Тест методу квантильної сегментації → оцінити рівномірність груп
4. Тест порогової сегментації → оцінити бізнес-логіку
5. Порівняння методів → рекомендація

### 5.4. BORDERLINE (17 SKU)

**Метод (попередній):** Застосувати метод, обраний для MULTIMODAL_SPREAD.

**Окреме дослідження borderline methods_research:**
- Порівняти профілі 17 BORDERLINE препаратів з MULTIMODAL_SPREAD
- Перевірити, чи відрізняється поведінка при низькому confidence
- Уточнити стратегію (або ж як SPREAD, або окремий підхід)

---

## 6. РОЛЬ CONFIDENCE_LEVEL

CONFIDENCE_LEVEL з Study 02 **не використовується як фільтр чи параметр методу**.
Використовується як **метадата для пост-фактум аналізу**:

- Після отримання результатів: чи стабільніші коефіцієнти між SP3/SP1 для CONFIDENT препаратів?
- Чи більше розбіжностей для LOW_CONFIDENCE?
- Якщо так → CONFIDENCE_LEVEL стає частиною production decision (наприклад, "LOW_CONFIDENCE препарати отримують ширший confidence interval")

---

## 7. CROSS-DATASET VALIDATION

**Концепція:** Запустити однаковий pipeline на SP3 і SP1 незалежно → порівняти результати.

**Метрики порівняння:**
- Кореляція COEF_1 між SP3 і SP1 (r > 0.95 = відмінна стабільність)
- Медіанна різниця коефіцієнтів (має бути < 5 п.п.)
- % препаратів з однаковим COEF_TYPE (SINGLE vs MULTI) між датасетами
- % препаратів з однаковим K (кількістю кластерів)

**Threshold для висновку:** Якщо 90%+ препаратів дають однаковий COEF_TYPE → метод стабільний.

---

## 8. ВІДКРИТЕ ПИТАННЯ → STUDY 04

> Як класифікувати НОВУ аптеку (яка не була в дослідженні) до конкретної групи?

Це питання виноситься в **Study 04**. Study 03 визначає коефіцієнти для ВІДОМИХ ринків. Cross-dataset validation (SP3 vs SP1) перевіряє генералізацію методу, що є непрямим підтвердженням його застосовності до нових даних.

---

## 9. PIPELINE SCRIPTS

### Main Pipeline (параметризований по dataset_key)

| Скрипт | Вхід | Вихід |
|--------|------|-------|
| `scripts/00_data_preparation.py` | dataset_key (sp3/sp1), cross_market_data | `data/{sp3/sp1}/coefficients.csv` |
| `scripts/01_distribution_analysis.py` | coefficients.csv + drug_classification.csv | `data/{sp3/sp1}/distribution_stats.csv` |
| `scripts/02_coefficient_determination.py` | distribution_stats.csv + методи з methods_research | `data/{sp3/sp1}/drug_coefficients.csv` |
| `scripts/03_reports.py` | drug_coefficients.csv | charts + XLSX + conclusions |
| `scripts/04_cross_validation.py` | sp3/drug_coefficients.csv + sp1/drug_coefficients.csv | results/cross_validation/ |

### Methods Research Scripts

**multimodal_spread/**

| Скрипт | Призначення |
|--------|-------------|
| `01_prepare_dataset.py` | Витягти 90 SPREAD SKU з SP4 → ms_spread_dataset.csv |
| `02_distribution_analysis.py` | Гістограми, KDE, stats → XLSX + charts |
| `03_method_gmm.py` | GMM + BIC → cluster results |
| `04_method_quantile.py` | Квантильна сегментація → results |
| `05_method_threshold.py` | Порогова сегментація (≤0.1 / 0.1–0.4 / >0.4) → results |
| `06_method_comparison.py` | Порівняння всіх 3 методів → рекомендація |

---

## 10. ВИХІДНІ ФАЙЛИ

### Per Dataset (sp3/ та sp1/)

| Файл | Тип | Опис |
|------|-----|------|
| `data/{ds}/coefficients.csv` | CSV | Per market коефіцієнти (аналог sp4_coefficients.csv) |
| `data/{ds}/distribution_stats.csv` | CSV | Per SKU: stats, dip_pvalue, IQR, n_markets |
| `data/{ds}/drug_coefficients.csv` | CSV | **Фінальна таблиця:** DRUGS_ID, COEF_TYPE, K, COEF_1..N, BOUNDARY_1..N |
| `results/{ds}/charts/` | PNG | Graphіки per dataset |
| `results/{ds}/reports/categorization_report.xlsx` | XLSX | Бізнес-звіт per dataset |
| `results/{ds}/conclusions/categorization_conclusions.txt` | TXT | Висновки per dataset |

### Cross-Validation

| Файл | Тип | Опис |
|------|-----|------|
| `results/cross_validation/sp3_vs_sp1_comparison.csv` | CSV | Per SKU: coefs SP3 та SP1, різниці, статус |
| `results/cross_validation/cross_validation_report.xlsx` | XLSX | Зведений звіт валідації |
| `results/cross_validation/cross_validation_summary.txt` | TXT | Висновок: чи стабільний метод? |

---

## 11. ЗАЛЕЖНОСТІ

| Залежність | Джерело | Що використовується |
|------------|---------|---------------------|
| drug_classification.csv | Study 02 | DRUG_CLASS, CONFIDENCE_LEVEL, MIN_N_DECISION per SKU |
| sp4_coefficients.csv | Study 02 | Готовий датасет для methods_research |
| config/paths.py | Shared config | Шляхи до SP1, SP3 raw data |
| Study 01 висновок | Study 01 | Підтвердження: розподіли стабільні між датасетами (r > 0.95) |

---

## 12. ВЕРСІЙНА ІСТОРІЯ

| Версія | Дата | Зміни |
|--------|------|-------|
| v1.0 | 24.03.2026 | Початкова концепція |
| v2.0 | 01.04.2026 | Повна переробка: методи per DRUG_CLASS, methods_research, cross-dataset validation, SP4+SP3+SP1 стратегія, CONFIDENCE_LEVEL як metadata, Study 04 для нових аптек |
