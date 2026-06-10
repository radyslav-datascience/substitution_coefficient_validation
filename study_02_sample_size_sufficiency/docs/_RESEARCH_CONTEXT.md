# Study 02: Sample Size Sufficiency — Мінімальна вибірка per SKU

> **Версія:** 5.0 | **Створено:** 24.03.2026 | **Оновлено:** 31.03.2026

---

## 1. ПРИЗНАЧЕННЯ

Визначення мінімальної кількості локальних ринків (N) per SKU, необхідної для того, щоб надійно визначити тип препарату: UNIMODAL, MULTIMODAL_PEAKS або MULTIMODAL_SPREAD. Результат використовується в production-логіці для оптимізації обчислювальних ресурсів та передається в Study 03 для визначення конкретних коефіцієнтів.

---

## 2. ДОСЛІДНИЦЬКЕ ПИТАННЯ

> Яка мінімальна кількість локальних ринків потрібна для кожного препарату, щоб надійно визначити його тип розподілу коефіцієнтів субституції?

**Контекст (Study 01):** Медіана коефіцієнта стабільна між дослідженнями (r > 0.997), але розкид навколо медіани великий (IQR ~14 п.п., домінантний клас ~37% ринків). Одного числа недостатньо для per-аптека рекомендацій. Тому питання не "коли медіана стабільна?", а "коли ми можемо надійно визначити тип препарату?".

---

## 3. ДЖЕРЕЛА ДАНИХ

**Основне джерело:** SP4 (subproject_04_combined) — 243 ринки (найбільший датасет).

**Ключові вхідні файли:**
```
SP4/results/cross_market_data/market_substitution_{CLIENT_ID}/sub_coef_{CLIENT_ID}.csv
```
Містять per-market SHARE_INTERNAL per drug.

**Підготовлені дані (створюються скриптом 00):**
```
study_02/data/sp4_coefficients.csv
```
Long format: DRUGS_ID, DRUGS_NAME, INN_ID, INN_NAME, NFC1_ID, CLIENT_ID, SHARE_INTERNAL

**Шляхи:** `config/paths.py` → `CROSS_MARKET_DATA["sp4"]`, `SUB_COEF_DIR_PATTERN`

---

## 4. МЕТОДОЛОГІЯ

### 4.1. Підготовка даних (скрипт 00)
1. Завантажити всі `sub_coef_*.csv` з SP4 (243 файли)
2. Зберегти в `data/sp4_coefficients.csv` (long format) — створюється один раз
3. Для аналізу: per DRUGS_ID зібрати масив значень SHARE_INTERNAL
4. Відфільтрувати SKU з N_available >= MIN_AVAILABLE_MARKETS (20)

### 4.2. Три класи препаратів

| Клас | Критерій | Бізнес-сенс |
|------|---------|-------------|
| **UNIMODAL** | Dip Test: unimodal І IQR ≤ 0.20 | Один коефіцієнт, надійний |
| **MULTIMODAL_PEAKS** | Dip Test: multimodal | Декілька піків → K коефіцієнтів |
| **MULTIMODAL_SPREAD** | Dip Test: unimodal АЛЕ IQR > 0.20 | Широкий розкид → потрібна сегментація |

**Обґрунтування MULTIMODAL_SPREAD:** Dip Test не бачить окремих піків, але IQR > 20 п.п. означає, що один коефіцієнт хибний для >30-40% ринків. Бізнес-логіка вимагає сегментації, навіть якщо статистичний тест не бачить мультимодальність.

**Еталонні приклади (SP4):**
- Drug 99353: Dip p=0.996, IQR=0.064 → **UNIMODAL**
- Drug 149164: Dip p=0.888, IQR=0.236 → **MULTIMODAL_SPREAD**
- Drug 134048: Dip p=0.027, IQR=0.310 → **MULTIMODAL_PEAKS**

### 4.3. Sequential Analyzer (основний метод)

Імітує production pipeline, де ринки надходять послідовно per drug.

Для кожного SKU виконати N_SHUFFLES (15) повторів:

1. Випадково перемішати порядок ринків
2. Подавати коефіцієнти по одному, накопичуючи дані
3. Після накопичення MIN_OBSERVATIONS (15) — почати аналіз
4. Кожні ANALYSIS_STEP (5) нових коефіцієнтів:

   **a) Bootstrap аналіз (100 samples, 80% даних кожен):**
   - Для кожного sample: Dip Test + IQR + Median

   **b) Метрики:**
   - DECISION_CONFIDENCE = max(pct_uni, pct_multi)
   - CV_IQR = std(bootstrap_IQRs) / mean(bootstrap_IQRs)
   - IQR_VALUE = median(bootstrap_IQRs)

   **c) Критерій зупинки (обидва мають виконуватись одночасно):**
   - Критерій А: DECISION_CONFIDENCE ≥ 0.80
   - Критерій Б: CV_IQR < 0.20
   - SUFFICIENT = A І Б

   **d) Early Stop (захист від марних обчислень):**
   - Активується після N ≥ 50 ринків
   - Перевіряє прогрес за останні 4 чекпоінти (20 ринків)
   - Якщо НІ confidence, НІ CV_IQR не покращились на ≥ 0.05 → зупинка

   **e) Hard Stop:**
   - Примусова зупинка при N = min(N_AVAILABLE, MAX_MARKETS=100)

### 4.4. Чому два критерії зупинки?

**Критерій А (Dip Test confidence)** — гарантує стабільність бінарного рішення uni/multi.

**Критерій Б (IQR stability)** — гарантує, що ми побачили повну картину розподілу, включаючи хвости. Без нього аналізатор може зупинитись надто рано для MULTIMODAL_SPREAD препаратів, і Study 03 отримає неповні дані.

**Bootstrap CV для IQR** — вимірює "наскільки точно ми знаємо IQR при поточному N". CV < 20% означає, що при повторній вибірці IQR змінюється менше ніж на 20%.

### 4.5. Early Stop та MAX_MARKETS — захист обчислювальних ресурсів

**Проблема:** Деякі препарати ніколи не стабілізуються (BORDERLINE розподіли, або недостатньо доступних ринків). Без обмежень алгоритм витрачатиме ресурси марно.

**Early Stop** — детекція плато. Якщо за останні 20 ринків жоден з двох критеріїв не покращився на δ=0.05 — зупиняємось достроково. Не діє до N=50, щоб не переривати нормальний процес стабілізації.

**MAX_MARKETS=100** — жорсткий ліміт. Покриває 96% препаратів, що здатні стабілізуватись (90-й перцентиль MIN_N = 80, 95-й = 90).

### 4.6. Класифікація впевненості (для нестабілізованих)

Препарати, що не стабілізувались (early stop або hard stop), отримують класифікацію на основі останнього стану:

| Confidence | Рівень | Дія |
|-----------|--------|-----|
| ≥ 0.80 (стабілізувався) | **CONFIDENT** | Повна довіра до DRUG_CLASS |
| 0.70–0.79 (majority vote) | **LOW_CONFIDENCE** | DRUG_CLASS за більшістю, але потребує обережності |
| < 0.70 | **BORDERLINE** | Розподіл об'єктивно на межі, потрібна окрема обробка |

### 4.7. Обґрунтування методів

| Метод | Чому обраний | Альтернативи (відхилені) |
|-------|-------------|-------------------------|
| **Dip Test** | Швидкий (~0.001 сек), непараметричний | Silverman (повільніший), Bimodality Coef. (менш надійний) |
| **Bootstrap** | Дає confidence, а не тільки "так/ні" | Single test (немає міри впевненості) |
| **IQR** | Робастний, інтерпретований бізнесом | STD (чутливий до outliers), MAD (менш інтуїтивний) |
| **Early Stop** | Захист від марних обчислень | Фіксований MAX (не адаптивний) |

### 4.8. Агрегація результатів

Per SKU, по всіх shuffles:
- `MIN_N_DECISION` = медіана точки зупинки
- `FINAL_DIP_DECISION` = unimodal / multimodal (консенсус)
- `FINAL_CONFIDENCE` = медіана confidence при зупинці
- `FINAL_CV_IQR` = медіана CV_IQR при зупинці
- `FINAL_IQR` = медіана IQR при зупинці
- `DRUG_CLASS` = UNIMODAL / MULTIMODAL_PEAKS / MULTIMODAL_SPREAD / BORDERLINE
- `CONFIDENCE_LEVEL` = CONFIDENT / LOW_CONFIDENCE / BORDERLINE
- `DECISION_SPEED_CLASS` = FAST / MODERATE / SLOW (тільки для CONFIDENT)

### 4.9. Класифікація швидкості стабілізації (тільки для CONFIDENT)
- **FAST**: MIN_N_DECISION ≤ 25
- **MODERATE**: 26–50
- **SLOW**: 51–100

### 4.10. Діагностика нестабілізованих

Для кожного нестабілізованого препарату зберігається:
- `BLOCKING_FACTOR` = CONFIDENCE / IQR_CV / BOTH (який критерій не виконується)
- `STOP_REASON` = EARLY_STOP / HARD_STOP / DATA_EXHAUSTED (причина зупинки)
- `FINAL_CONFIDENCE`, `FINAL_CV_IQR` (останні значення метрик)

---

## 5. ПАРАМЕТРИ

Всі параметри винесені в `core_parameters/parameters.py`.
Детальний опис кожного параметра — в `docs/_PARAMETERS_GUIDE.md`.

| Параметр | Значення | Опис |
|----------|----------|------|
| RANDOM_SEED | 42 | Відтворюваність |
| SOURCE_STUDY_KEY | "sp4" | Джерело даних |
| MIN_AVAILABLE_MARKETS | 20 | Мін. ринків для включення SKU |
| MIN_OBSERVATIONS | 15 | Мін. коефіцієнтів до початку аналізу |
| ANALYSIS_STEP | 5 | Крок перевірки |
| N_BOOTSTRAP_ITERATIONS | 100 | Bootstrap samples за перевірку |
| BOOTSTRAP_SAMPLE_FRACTION | 0.8 | Частка даних в bootstrap sample |
| N_SHUFFLES | 15 | Повторів simulation per SKU |
| DECISION_STABILITY_THRESHOLD | 0.80 | ≥80% bootstraps однакове рішення |
| DIP_TEST_ALPHA | 0.05 | p-value поріг Dip Test |
| IQR_CV_THRESHOLD | 0.20 | CV(IQR) < 20% → IQR стабільний |
| IQR_SPREAD_THRESHOLD | 0.20 | IQR > 20 п.п. → MULTIMODAL_SPREAD |
| MAX_MARKETS | 100 | Жорсткий ліміт ринків per SKU |
| EARLY_STOP_MIN_N | 50 | Early stop не діє до 50 ринків |
| EARLY_STOP_WINDOW | 4 | Вікно перевірки прогресу (чекпоінти) |
| EARLY_STOP_DELTA | 0.05 | Мін. покращення за вікно |
| CONFIDENCE_LOW_THRESHOLD | 0.70 | Поріг для BORDERLINE |

---

## 6. PIPELINE

### Скрипти

| Скрипт | Призначення | Час |
|--------|-------------|-----|
| `00_data_preparation.py` | Збір CSV з SP4 → sp4_coefficients.csv | ~1 хв |
| `01_sequential_analyzer.py` | Bootstrap + Dip Test → raw + aggregated | ~20 хв |
| `02_classification.py` | Класифікація + діагностика | секунди |
| `03_reports.py` | Графіки + XLSX звіт | секунди |

### Проміжні файли

```
data/
  sp4_coefficients.csv                  ← від 00
  sequential/
    sequential_analysis_raw.csv         ← від 01 (per shuffle × per checkpoint)
    drug_aggregated.csv                 ← від 01 (per drug, агреговано)
  classification/
    drug_classification.csv             ← від 02 (фінальна класифікація)
    unstable_diagnostics.csv            ← від 02 (діагностика нестабілізованих)
```

### Вихідні файли

```
results/
  charts/
    convergence_curves.png              ← від 03
    drug_class_distribution.png         ← від 03
    min_markets_histogram.png           ← від 03
    confidence_level_summary.png        ← від 03
  reports/
    sample_size_report.xlsx             ← від 03
  conclusions/
    sample_size_conclusions.txt         ← пишеться дослідником
```

### Принцип декомпозиції

Зміна порогів класифікації (02) або оформлення звітів (03) **не потребує перезапуску** обчислювально важкого аналізатора (01). Це дозволяє ітеративно налаштовувати пороги за секунди.

---

## 7. СТРУКТУРА ПАПОК

```
study_02_sample_size_sufficiency/
├── core_parameters/
│   ├── __init__.py
│   └── parameters.py              # Всі параметри дослідження
├── scripts/
│   ├── 00_data_preparation.py     # Збір даних з SP4
│   ├── 01_sequential_analyzer.py  # Основні обчислення
│   ├── 02_classification.py       # Класифікація + діагностика
│   └── 03_reports.py              # Графіки + XLSX
├── data/
│   ├── sp4_coefficients.csv       # Зібрані коефіцієнти (long format)
│   ├── sequential/                # Проміжні файли аналізатора
│   └── classification/            # Проміжні файли класифікації
├── results/
│   ├── charts/
│   ├── reports/
│   └── conclusions/
├── determining_markets_algorithm/
│   ├── market_sufficiency.py      # Production-ready алгоритм (після аналізу)
│   └── ALGORITHM_DESCRIPTION.md   # Детальний опис алгоритму
└── docs/
    ├── _RESEARCH_CONTEXT.md       # Цей документ
    └── _PARAMETERS_GUIDE.md       # Детальний опис параметрів
```

---

## 8. КРИТЕРІЇ УСПІХУ

| Метрика | Інтерпретація |
|---------|---------------|
| % CONFIDENT SKU | Чим більше — тим краще покриття |
| Медіана MIN_N_DECISION | Чим менше — тим дешевше в production |
| % BORDERLINE SKU | Чим менше — тим менше ручної обробки |
| Розподіл DRUG_CLASS | Інформативність для Study 03 |

---

## 9. ПРАКТИЧНЕ ЗАСТОСУВАННЯ

```
Production pipeline (per drug, асинхронно):
  Генерувати новий локальний ринок
    → DiD аналіз → новий коефіцієнт SHARE_INTERNAL
    → Подати в Sequential Analyzer
    → IF accumulated >= MIN_OBSERVATIONS (15):
        Кожні ANALYSIS_STEP (5):
          Bootstrap: Dip Test + IQR → confidence, cv_iqr
          IF confidence >= 0.80 AND cv_iqr < 0.20:
            → SUFFICIENT: зупинити генерацію ринків
            → Класифікувати: UNIMODAL / MULTIMODAL_PEAKS / MULTIMODAL_SPREAD
            → Передати дані в Study 03
          IF N >= 50 AND no progress (delta < 0.05 over 4 checkpoints):
            → EARLY STOP: класифікувати за majority vote
          IF N >= MAX_MARKETS (100):
            → HARD STOP: класифікувати за majority vote
    → ELSE: генерувати наступний ринок
```

Алгоритм буде імплементовано в `determining_markets_algorithm/market_sufficiency.py`.

---

## 10. ЗВ'ЯЗОК З ІНШИМИ ЗАДАЧАМИ

- **Study 01 → Study 02:** Висновки Study 01 обґрунтовують три класи (стабільність медіани + великий IQR → потреба у сегментації)
- **Study 02 → Study 03:** MIN_N_DECISION, DRUG_CLASS, CONFIDENCE_LEVEL, FINAL_IQR — вхідні параметри для Study 03
- **Study 03:** Для UNIMODAL → один коефіцієнт. Для MULTIMODAL_PEAKS та MULTIMODAL_SPREAD → GMM кластеризація → K коефіцієнтів
- **Study 04 (нова):** Категоризація ринків — яку аптеку до якого кластера віднести

---

## 11. ІСТОРІЯ ВЕРСІЙ

| Версія | Дата | Зміни |
|--------|------|-------|
| 1.0 | 24.03.2026 | Batch Bootstrap + GMM (~39 годин) — відхилено |
| 2.0 | 26.03.2026 | Sequential Analyzer + Bootstrap Dip Test |
| 3.0 | 28.03.2026 | Прибрано MEDIAN_STD_THRESHOLD (делеговано Study 03) |
| 4.0 | 30.03.2026 | Додано IQR в stopping criterion, три класи препаратів |
| 5.0 | 31.03.2026 | Early Stop + MAX_MARKETS + класифікація впевненості + pipeline декомпозиція |
