# Study 03: Plan робіт

> **Версія:** 1.0 | **Створено:** 01.04.2026 | **Статус:** PLANNING

---

## Загальна структура

```
ФАЗА 1: Methods Research (SP4)
  ├── 1A: MULTIMODAL_SPREAD methods research      ← критичний шлях
  ├── 1B: UNIMODAL validation                     ← швидко
  ├── 1C: MULTIMODAL_PEAKS analysis               ← 3 препарати
  └── 1D: BORDERLINE strategy (після 1A)          ← залежить від 1A

ФАЗА 2: Main Pipeline SP3 (primary analysis)
  ├── 2A: Data preparation SP3
  ├── 2B: Distribution analysis
  ├── 2C: Coefficient determination
  └── 2D: Reports SP3

ФАЗА 3: Validation Pipeline SP1
  ├── 3A: Data preparation SP1
  ├── 3B–3D: Аналогічно Фазі 2 (той самий pipeline, інший dataset_key)

ФАЗА 4: Cross-Validation
  └── 4A: SP3 vs SP1 comparison + висновки
```

---

## ФАЗА 1A: MULTIMODAL_SPREAD Methods Research

**Директорія:** `methods_research/multimodal_spread/`
**Джерело даних:** SP4 (`study_02/data/sp4_coefficients.csv` + `data/classification/drug_classification.csv`)
**SKU:** 90 MULTIMODAL_SPREAD препарати

### Скрипт 01: Підготовка датасету

**Файл:** `scripts/01_prepare_dataset.py`
**Вхід:**
- `study_02/data/classification/drug_classification.csv`
- `study_02/data/sp4_coefficients.csv`

**Логіка:**
1. Фільтрувати drug_classification.csv → DRUG_CLASS == 'MULTIMODAL_SPREAD'
2. Отримати DRUGS_ID список (90 SKU)
3. Фільтрувати sp4_coefficients.csv за цим списком
4. Додати метадані: MIN_N_DECISION, FINAL_IQR, CONFIDENCE_LEVEL

**Вихід:** `data/ms_spread_dataset.csv` (~7277 рядків, 90 SKU)

---

### Скрипт 02: Аналіз розподілів

**Файл:** `scripts/02_distribution_analysis.py`
**Вхід:** `data/ms_spread_dataset.csv`

**Логіка per SKU:**
1. Гістограма SHARE_INTERNAL (bins=20)
2. KDE (Kernel Density Estimation, bandwidth=Silverman)
3. Статистики: mean, median, std, IQR, min, max, skewness, kurtosis
4. Дip Test (diptest library): p-value, статистика
5. Кількість локальних максимумів KDE (peaks)

**Вихід:**
- `data/distribution_stats.csv` — per SKU статистики
- `results/reports/distribution_analysis.xlsx` — XLSX з окремим листом per SKU
- `results/charts/distributions_grid.png` — сітка гістограм (усі 90 SKU, 9×10 субплотів)
- `results/charts/distributions_examples.png` — 12 найбільш характерних прикладів

**Мета:** Візуально зрозуміти природу SPREAD розподілів. Це визначає, який метод підходить.

---

### Скрипт 03: Метод GMM

**Файл:** `scripts/03_method_gmm.py`
**Вхід:** `data/ms_spread_dataset.csv` + `data/distribution_stats.csv`

**Логіка per SKU:**
1. Підібрати GMM для K=1..5 (GaussianMixture, covariance_type='full')
2. Записати BIC та AIC для кожного K
3. Вибрати K з мінімальним BIC (якщо ΔK > threshold)
4. Для оптимального K: CENTER_k, STD_k, WEIGHT_k
5. Межі між кластерами: posterior probability = 0.5
6. Silhouette score (якщо K > 1)
7. Стабільність: повторити 10 разів (різні init) → variance of assignments

**Вихід:**
- `data/gmm_results.csv` — per SKU: optimal_K, BIC scores, params кожного кластера
- `results/charts/gmm_bic_curves.png` — BIC vs K для прикладових SKU
- `results/charts/gmm_clusters_examples.png` — візуалізація кластерів для 12 SKU
- `results/reports/gmm_results.xlsx`

---

### Скрипт 04: Метод квантильної сегментації

**Файл:** `scripts/04_method_quantile.py`
**Вхід:** `data/ms_spread_dataset.csv`

**Логіка per SKU:**
1. Тертильна сегментація (P33, P66): LOW / MED / HIGH
2. Per group: mean, median, std, count, weight
3. Silhouette score для оцінки якості розбиття
4. Стабільність: bootstrap 100 разів → variance of boundaries

**Вихід:**
- `data/quantile_results.csv`
- `results/reports/quantile_results.xlsx`

---

### Скрипт 05: Метод порогової сегментації

**Файл:** `scripts/05_method_threshold.py`
**Вхід:** `data/ms_spread_dataset.csv`

**Логіка per SKU:**
1. Фіксовані пороги на основі бізнес-логіки: LOW (≤0.1), MED (0.1–0.4), HIGH (>0.4)
2. Per group: mean, median, std, count, weight
3. Silhouette score для оцінки якості розбиття
4. Перевірка: якщо якась група порожня → препарат отримує менше сегментів

**Вихід:**
- `data/threshold_results.csv`
- `results/reports/threshold_results.xlsx`

---

### Скрипт 06: Порівняння методів

**Файл:** `scripts/06_method_comparison.py`
**Вхід:** `data/gmm_results.csv` + `data/quantile_results.csv` + `data/threshold_results.csv` + `data/distribution_stats.csv`

**Метрики порівняння:**

| Метрика | Опис |
|---------|------|
| Silhouette score | Якість кластерів (вище = краще) |
| Within-cluster variance | Однорідність всередині групи |
| Between-cluster distance | Розділеність груп |
| Boundary stability | Стабільність меж (bootstrap variance) |
| % SKU з K=1 (no split) | Якщо GMM каже K=1 → метод не допоміг |
| Interpretability score | Суб'єктивна оцінка зрозумілості |

**Вихід:**
- `results/reports/method_comparison.xlsx`
- `results/charts/method_comparison.png`
- `SPREAD_METHOD.md` — текстовий висновок з рекомендацією методу (GMM / квантилі / порогова)

---

## ФАЗА 1B: UNIMODAL Validation

**Директорія:** `methods_research/unimodal/`
**SKU:** 276 UNIMODAL препарати

### Скрипт 01: Підготовка + аналіз

**Файл:** `scripts/01_unimodal_analysis.py`

**Перевірки:**
1. Медіана SHARE_INTERNAL (поточний кандидат) vs trimmed mean 5% та 10%
2. Різниця між ними: median, MAE
3. Стабільність медіани: скільки ринків потрібно, щоб медіана стабілізувалась (bootstrap)?
4. Outlier-стійкість: як змінюється медіана при вилученні 5% крайніх значень?

**Вихід:**
- `data/unimodal_analysis.csv`
- `results/reports/unimodal_validation.xlsx`
- `UNIMODAL_METHOD.md` — підтвердження або зміна методу

---

## ФАЗА 1C: MULTIMODAL_PEAKS Analysis

**Директорія:** `methods_research/multimodal_peaks/`
**SKU:** 3 препарати (аналіз майже індивідуальний)

### Скрипт 01: Підготовка + GMM

**Файл:** `scripts/01_peaks_analysis.py`

**Логіка:**
1. KDE для кожного з 3 препаратів
2. GMM K=1..5, BIC → вибір оптимального K
3. Межі: posterior probability = 0.5
4. Візуалізація: 3 окремих детальних графіки

**Вихід:**
- `data/peaks_results.csv`
- `results/charts/peaks_drug_XXXXX.png` × 3
- `PEAKS_METHOD.md` — параметри та метод per drug

---

## ФАЗА 1D: BORDERLINE Strategy

**Директорія:** `methods_research/borderline/`
**SKU:** 17 BORDERLINE препарати
**Залежить від:** Результатів Фази 1A

### Скрипт 01: Порівняльний аналіз

**Файл:** `scripts/01_borderline_analysis.py`

**Логіка:**
1. Профілі 17 BORDERLINE препаратів (гістограми, статистики)
2. Порівняти профілі з MULTIMODAL_SPREAD
3. Застосувати обраний в 1A метод → оцінити якість
4. Висновок: чи BORDERLINE веде себе як SPREAD, або потрібен окремий підхід?

**Вихід:**
- `BORDERLINE_STRATEGY.md` — стратегія для основного pipeline

---

## ФАЗА 2: Main Pipeline SP3

**Директорія:** `scripts/` + `data/sp3/` + `results/sp3/`

### 00_data_preparation.py (dataset_key="sp3")

**Вхід:** SP3 cross_market_data (144 ринки)
**Аналогічно** study_02/scripts/00_data_preparation.py, але:
- Параметр `DATASET_KEY = "sp3"` → `CROSS_MARKET_DATA["sp3"]`
- Вихід: `data/sp3/coefficients.csv`

### 01_distribution_analysis.py (dataset_key="sp3")

- Завантажити drug_classification.csv (DRUG_CLASS per SKU)
- Per SKU: перевірити N_available в SP3 ≥ MIN_N_DECISION
- Позначити DATA_INSUFFICIENT якщо ні
- Базова статистика по SHARE_INTERNAL

**Вихід:** `data/sp3/distribution_stats.csv`

### 02_coefficient_determination.py (dataset_key="sp3")

- Застосувати методи з Фази 1 per DRUG_CLASS:
  - UNIMODAL → медіана (або trimmed mean якщо обрано в 1B)
  - MULTIMODAL_PEAKS → GMM параметри з 1C
  - MULTIMODAL_SPREAD → метод з 1A
  - BORDERLINE → метод з 1D

**Вихід:** `data/sp3/drug_coefficients.csv` (фінальна таблиця коефіцієнтів)

### 03_reports.py (dataset_key="sp3")

- 4 графіки: розподіл COEF_TYPE, гістограма COEF_1, coverage stats, якість кластерів
- XLSX: Summary, Per Drug, Method Stats
- TXT висновки

---

## ФАЗА 3: Validation Pipeline SP1

**Аналогічно Фазі 2, але** `dataset_key="sp1"` та `data/sp1/`, `results/sp1/`.

Ті самі скрипти з параметром — не дублювати код.

---

## ФАЗА 4: Cross-Validation

**Файл:** `scripts/04_cross_validation.py`
**Вхід:** `data/sp3/drug_coefficients.csv` + `data/sp1/drug_coefficients.csv`

**Аналіз per SKU:**
1. Порівняти COEF_TYPE між SP3 і SP1 (% збігу)
2. Порівняти K між SP3 і SP1 (% збігу)
3. Для SINGLE_COEF: кореляція COEF_1 + медіанна різниця
4. Для MULTI_COEF: порівняти cluster centers + boundaries
5. CONFIDENCE_LEVEL post-analysis: чи стабільніші CONFIDENT препарати?

**Threshold для висновку:**
- Відмінний результат: ≥ 90% однаковий COEF_TYPE + r > 0.95 для COEF_1
- Прийнятний: ≥ 80% + r > 0.90
- Слабкий: < 80% або r < 0.90 → потрібно переглянути метод

**Вихід:**
- `results/cross_validation/sp3_vs_sp1_comparison.csv`
- `results/cross_validation/cross_validation_report.xlsx`
- `results/cross_validation/cross_validation_summary.txt`

---

## Порядок виконання

```
Крок 1:  ФАЗА 1A → scripts 01, 02                (підготовка + візуалізація SPREAD)
Крок 2:  ФАЗА 1A → scripts 03, 04, 05            (GMM + квантилі + порогова сегментація)
Крок 3:  ФАЗА 1A → script 06                     (порівняння + рекомендація)
Крок 4:  ФАЗА 1B → script 01                     (UNIMODAL validation)
Крок 5:  ФАЗА 1C → script 01                     (PEAKS analysis)
Крок 6:  ФАЗА 1D → script 01                     (BORDERLINE strategy)
Крок 7:  ФАЗА 2 → scripts 00..03                 (SP3 pipeline)
Крок 8:  ФАЗА 3 → scripts 00..03 (dataset_key=sp1)  (SP1 pipeline)
Крок 9:  ФАЗА 4 → cross-validation                (порівняння SP3 vs SP1)
```

---

## Очікувані результати

| Результат | Де | Значення |
|-----------|----|----------|
| SPREAD_METHOD.md | methods_research/multimodal_spread/ | Яким методом обробляти SPREAD |
| UNIMODAL_METHOD.md | methods_research/unimodal/ | Медіана чи trimmed mean? |
| PEAKS_METHOD.md | methods_research/multimodal_peaks/ | Параметри GMM для 3 SKU |
| BORDERLINE_STRATEGY.md | methods_research/borderline/ | Стратегія для BORDERLINE |
| drug_coefficients.csv (SP3) | data/sp3/ | Фінальна таблиця коефіцієнтів, primary |
| drug_coefficients.csv (SP1) | data/sp1/ | Фінальна таблиця коефіцієнтів, validation |
| cross_validation_summary.txt | results/cross_validation/ | Висновок про стабільність методу |

---

## Parameters (попередні, до core_parameters/parameters.py)

| Параметр | Значення | Призначення |
|----------|----------|-------------|
| STUDY_02_CLASSIFICATION | шлях до drug_classification.csv | Джерело DRUG_CLASS |
| STUDY_02_SP4_COEFFICIENTS | шлях до sp4_coefficients.csv | Джерело для methods_research |
| PRIMARY_DATASET | "sp3" | Основний датасет |
| VALIDATION_DATASET | "sp1" | Валідаційний датасет |
| GMM_MAX_K | 5 | Максимальне K для GMM |
| GMM_N_INIT | 10 | Кількість ініціалізацій GMM |
| GMM_COVARIANCE_TYPE | "full" | Тип коваріації GMM |
| QUANTILE_SEGMENTS | 3 | Кількість сегментів для квантилів |
| BOOTSTRAP_ITERATIONS | 100 | Для оцінки стабільності меж |
| MIN_CLUSTER_SIZE | 0.05 | Мінімальна вага кластера (5% аптек) |
| BOUNDARY_METHOD | "posterior" | Метод меж: posterior / midpoint / intersection |
| CROSS_VALIDATION_THRESHOLD | 0.90 | Поріг збігу COEF_TYPE для висновку |
