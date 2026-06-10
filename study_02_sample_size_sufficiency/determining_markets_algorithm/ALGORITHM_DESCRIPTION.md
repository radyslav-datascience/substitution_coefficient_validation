# Алгоритм визначення мінімальної кількості ринків per SKU

**Sequential Analyzer v5.0** | Study 02: Sample Size Sufficiency
Дата: 31.03.2026

---

## 1. Мета алгоритму

Визначити для кожного препарату (SKU):
1. **Мінімальну кількість ринків** (MIN_N) для надійної класифікації
2. **Тип розподілу** (DRUG_CLASS) — як саме коефіцієнти субституції розподілені між аптеками
3. **Рівень впевненості** (CONFIDENCE_LEVEL) — наскільки надійна ця класифікація

Результат визначає стратегію обробки препарату в Study 03.

---

## 2. Вхідні дані

**Джерело:** SP4 — 243 локальних ринки, per-market коефіцієнти субституції (SHARE_INTERNAL).

**Формат:** `sp4_coefficients.csv` — long format:

| Поле | Опис |
|------|------|
| DRUGS_ID | Ідентифікатор препарату |
| CLIENT_ID | Ідентифікатор ринку (аптечна мережа) |
| SHARE_INTERNAL | Коефіцієнт субституції (0.0 – 1.0) |

**Фільтр:** тільки SKU з N ≥ 20 доступних ринків (MIN_AVAILABLE_MARKETS = 20).

---

## 3. Алгоритм: Sequential Simulation

### 3.1. Загальна схема

```
Для кожного SKU:
  Повторити 15 разів (N_SHUFFLES):
    1. Перемішати порядок ринків (random shuffle)
    2. Подавати ринки по одному, накопичуючи коефіцієнти
    3. Після 15 коефіцієнтів — почати аналіз (кожні 5 нових)
    4. На кожному чекпоінті — Bootstrap аналіз (100 samples)
    5. Перевірити критерії зупинки
    6. Якщо стабілізовано АБО Early Stop АБО MAX_MARKETS → зупинити

  Агрегувати результати 15 shuffles → фінальна класифікація
```

### 3.2. Bootstrap аналіз (на кожному чекпоінті)

На момент чекпоінту є N накопичених коефіцієнтів. Виконати 100 bootstrap ітерацій:

```
Для i = 1..100 (N_BOOTSTRAP_ITERATIONS):
  1. Взяти випадкову підвибірку 80% від N коефіцієнтів (BOOTSTRAP_SAMPLE_FRACTION)
  2. Виконати Hartigan's Dip Test → рішення: unimodal / multimodal
  3. Обчислити IQR = Q75 - Q25
  4. Обчислити Median
```

**Результати чекпоінту (з 100 bootstrap samples):**

| Метрика | Формула | Значення |
|---------|---------|----------|
| DECISION_CONFIDENCE | % однакових Dip Test рішень | 0.0 – 1.0 |
| DIP_DECISION | majority vote: unimodal / multimodal | uni / multi |
| BOOTSTRAP_IQR | медіана 100 bootstrap IQRs | ≥ 0 |
| CV_IQR | std(IQRs) / mean(IQRs) | ≥ 0 |

### 3.3. Два критерії зупинки (SUFFICIENT)

Зупинка відбувається коли **ОБИДВА** критерії виконані одночасно:

| Критерій | Формула | Поріг | Що перевіряє |
|----------|---------|-------|--------------|
| **А: Dip Test confidence** | DECISION_CONFIDENCE ≥ threshold | ≥ 0.80 | Чи стабільне рішення uni/multi |
| **Б: IQR stability** | CV_IQR < threshold | < 0.20 | Чи стабільна оцінка розкиду |

Якщо обидва виконані → **SUFFICIENT = True**, зупинка на поточному N.

### 3.4. Early Stop (захист від нескінченного обчислення)

**Активується після:** N ≥ 50 ринків (EARLY_STOP_MIN_N)

**Логіка:** Порівняти поточні метрики з метриками 4 чекпоінти тому (EARLY_STOP_WINDOW = 4, що = 20 ринків):

```
delta_confidence = confidence[now] - confidence[now - 4]
delta_cv_iqr     = cv_iqr[now - 4] - cv_iqr[now]  # зменшення = покращення
```

Якщо **ОБИДВІ** дельти < EARLY_STOP_DELTA (0.05) → плато → зупинка.

**Інтерпретація:** Ні confidence, ні CV_IQR не покращуються — додавання ринків не допомагає.

### 3.5. MAX_MARKETS (hard stop)

Якщо N досягає MAX_MARKETS = 100 → безумовна зупинка.

Працює як страховка. На практиці не спрацював жодного разу (всі SKU зупинялись раніше через Early Stop або DATA_EXHAUSTED).

### 3.6. Пріоритет зупинок

```
1. SUFFICIENT (обидва критерії) → stop_reason = "STABILIZED"
2. Early Stop (плато)           → stop_reason = "EARLY_STOP"
3. MAX_MARKETS (hard stop)      → stop_reason = "HARD_STOP"
4. Вичерпані всі ринки         → stop_reason = "DATA_EXHAUSTED"
```

---

## 4. Агрегація per SKU (з 15 shuffles)

### 4.1. Базові метрики

| Поле | Формула | Опис |
|------|---------|------|
| MIN_N_DECISION | медіана N_STOP по shuffles | Мінімальна кількість ринків |
| FINAL_DIP_DECISION | majority vote по shuffles | unimodal / multimodal |
| FINAL_IQR | медіана IQR при зупинці | Розкид між аптеками |
| FINAL_CV_IQR | медіана CV_IQR при зупинці | Точність оцінки IQR |
| PCT_SUFFICIENT | % shuffles де SUFFICIENT=True | Частка стабілізованих повторів |
| DOMINANT_STOP_REASON | найчастіша причина зупинки | STABILIZED / EARLY_STOP / ... |

### 4.2. Класифікація DRUG_CLASS

```
ЯКЩО confidence < CONFIDENCE_LOW_THRESHOLD (0.70):
    DRUG_CLASS = "BORDERLINE"

ІНАКШЕ ЯКЩО FINAL_DIP_DECISION == "multimodal":
    DRUG_CLASS = "MULTIMODAL_PEAKS"

ІНАКШЕ ЯКЩО FINAL_IQR > IQR_SPREAD_THRESHOLD (0.20):
    DRUG_CLASS = "MULTIMODAL_SPREAD"

ІНАКШЕ:
    DRUG_CLASS = "UNIMODAL"
```

**Де confidence** = max(PCT_UNIMODAL, PCT_MULTIMODAL) — частка найпопулярнішого класу серед shuffles.

### 4.3. Рівень впевненості CONFIDENCE_LEVEL

| Рівень | Умова | Значення |
|--------|-------|----------|
| CONFIDENT | PCT_SUFFICIENT ≥ DECISION_STABILITY_THRESHOLD (0.80) | Повна довіра: ≥80% shuffles стабілізовані |
| LOW_CONFIDENCE | confidence ≥ 0.70, але PCT_SUFFICIENT < 0.80 | Є тенденція, не всі повтори сходяться |
| BORDERLINE | confidence < 0.70 | Класифікація ненадійна |

### 4.4. Швидкість стабілізації DECISION_SPEED_CLASS

Тільки для CONFIDENT препаратів:

| Клас | MIN_N_DECISION | Значення |
|------|---------------|----------|
| FAST | ≤ 25 | Стабілізується дуже швидко |
| MODERATE | 26 – 50 | Типовий діапазон |
| SLOW | 51 – 100 | Потребує багато ринків |

---

## 5. Діагностика нестабілізованих

Для препаратів з CONFIDENCE_LEVEL ≠ CONFIDENT:

### 5.1. BLOCKING_FACTOR (що заважає стабілізації)

| Фактор | Умова | Значення |
|--------|-------|----------|
| IQR_CV | CV_IQR ≥ 0.20, confidence ≥ 0.80 | Точність IQR — головна проблема |
| CONFIDENCE | CV_IQR < 0.20, confidence < 0.80 | Dip Test не може визначитись |
| BOTH | CV_IQR ≥ 0.20, confidence < 0.80 | Обидва критерії не виконані |
| PCT_SUFFICIENT_LOW | CV_IQR < 0.20, confidence ≥ 0.80, але PCT_SUFFICIENT < 0.80 | Нестабільність між shuffles |

### 5.2. STOP_REASON (чому зупинились)

| Причина | Значення | Рекомендація |
|---------|----------|-------------|
| STABILIZED | Обидва критерії виконані | Все ОК |
| EARLY_STOP | Плато — більше ринків не допоможе | Розглянути як є |
| DATA_EXHAUSTED | Закінчились ринки (N < MAX_MARKETS) | Потрібно більше даних |
| HARD_STOP | Досягнуто MAX_MARKETS | Рідкісний випадок |

---

## 6. Вихідні класи та їх обробка в Study 03

| DRUG_CLASS | % SKU | Стратегія Study 03 |
|------------|-------|-------------------|
| UNIMODAL | 71.5% | Один коефіцієнт (медіана SHARE_INTERNAL) для всіх аптек |
| MULTIMODAL_PEAKS | 0.8% | GMM кластеризація → K коефіцієнтів для K груп аптек |
| MULTIMODAL_SPREAD | 23.3% | Сегментація аптек → групові коефіцієнти |
| BORDERLINE | 4.4% | Обробка як MULTIMODAL_SPREAD (консервативний підхід) |

---

## 7. Параметри алгоритму

Всі параметри зберігаються в `core_parameters/parameters.py`.

| Параметр | Значення | Призначення |
|----------|----------|-------------|
| RANDOM_SEED | 42 | Відтворюваність |
| MIN_AVAILABLE_MARKETS | 20 | Мінімум ринків для входу в аналіз |
| MIN_OBSERVATIONS | 15 | Мінімум коефіцієнтів для початку bootstrap |
| ANALYSIS_STEP | 5 | Крок аналізу (нових коефіцієнтів між чекпоінтами) |
| N_BOOTSTRAP_ITERATIONS | 100 | Кількість bootstrap samples per чекпоінт |
| BOOTSTRAP_SAMPLE_FRACTION | 0.80 | Частка вибірки для bootstrap |
| N_SHUFFLES | 15 | Кількість повторів (випадкових порядків ринків) |
| DECISION_STABILITY_THRESHOLD | 0.80 | Поріг confidence для зупинки |
| DIP_TEST_ALPHA | 0.05 | Рівень значущості Dip Test |
| IQR_CV_THRESHOLD | 0.20 | Поріг CV(IQR) для зупинки |
| MAX_MARKETS | 100 | Hard stop — максимум ринків |
| EARLY_STOP_MIN_N | 50 | Мінімум ринків перед активацією Early Stop |
| EARLY_STOP_WINDOW | 4 | Кількість чекпоінтів для виявлення плато |
| EARLY_STOP_DELTA | 0.05 | Мінімальне покращення для продовження |
| IQR_SPREAD_THRESHOLD | 0.20 | Поріг IQR для MULTIMODAL_SPREAD |
| CONFIDENCE_LOW_THRESHOLD | 0.70 | Поріг для BORDERLINE класифікації |

---

## 8. Блок-схема алгоритму

```
                    ┌─────────────────────┐
                    │  Вхід: SKU з N ≥ 20 │
                    │  доступних ринків    │
                    └──────────┬──────────┘
                               │
                    ┌──────────▼──────────┐
                    │  Shuffle #1..15     │
                    │  (випадковий порядок │
                    │   ринків)           │
                    └──────────┬──────────┘
                               │
                    ┌──────────▼──────────┐
                    │  Накопичити 15      │
                    │  коефіцієнтів       │
                    └──────────┬──────────┘
                               │
                    ┌──────────▼──────────┐
              ┌────►│  Bootstrap аналіз   │
              │     │  (100 samples)      │
              │     │  → confidence       │
              │     │  → CV_IQR           │
              │     └──────────┬──────────┘
              │                │
              │     ┌──────────▼──────────┐
              │     │  confidence ≥ 0.80  │──── Так ──┐
              │     │  І CV_IQR < 0.20?   │           │
              │     └──────────┬──────────┘           │
              │                │ Ні                    │
              │     ┌──────────▼──────────┐    ┌──────▼──────┐
              │     │  N ≥ 50?            │    │ STABILIZED  │
              │     │  Early Stop check?  │    │ (зупинка)   │
              │     └──────────┬──────────┘    └─────────────┘
              │                │
              │     ┌──────────▼──────────┐
              │     │  Δconfidence < 0.05 │──── Так ──┐
              │     │  І ΔCV_IQR < 0.05?  │           │
              │     └──────────┬──────────┘           │
              │                │ Ні                    │
              │     ┌──────────▼──────────┐    ┌──────▼──────┐
              │     │  N ≥ 100?           │    │ EARLY_STOP  │
              │     │  (MAX_MARKETS)      │    │ (плато)     │
              │     └──────────┬──────────┘    └─────────────┘
              │                │
              │         Так ───┤──── Ні ──┐
              │                │          │
              │     ┌──────────▼────┐  ┌──▼─────────────┐
              │     │  HARD_STOP    │  │  Ще є ринки?   │
              │     └───────────────┘  └──┬─────────────┘
              │                           │
              │                    Так ───┤──── Ні ──┐
              │                           │          │
              └───────── +5 ринків ───────┘   ┌──────▼──────────┐
                                              │ DATA_EXHAUSTED  │
                                              └─────────────────┘
```

```
                    ┌─────────────────────────┐
                    │  Агрегація 15 shuffles   │
                    └──────────┬──────────────┘
                               │
                    ┌──────────▼──────────────┐
                    │  confidence < 0.70?      │──── Так ──► BORDERLINE
                    └──────────┬──────────────┘
                               │ Ні
                    ┌──────────▼──────────────┐
                    │  Dip Test = multimodal?  │──── Так ──► MULTIMODAL_PEAKS
                    └──────────┬──────────────┘
                               │ Ні
                    ┌──────────▼──────────────┐
                    │  IQR > 0.20?            │──── Так ──► MULTIMODAL_SPREAD
                    └──────────┬──────────────┘
                               │ Ні
                               ▼
                           UNIMODAL
```

---

## 9. Версійна історія

| Версія | Зміни |
|--------|-------|
| v1.0 | Batch GMM (~39 годин), непрактичний |
| v2.0 | Перехід на Dip Test (~0.001 сек per test) |
| v4.0 | + IQR stability + 3 класи. Проблема: всі отримували DRUG_CLASS без рівня впевненості |
| v5.0 | + Early Stop + MAX_MARKETS + CONFIDENCE_LEVEL + BORDERLINE. Чесна шкала впевненості |

---

## 10. Подальший розвиток

Після Study 03 цей документ буде доповнено:
- Алгоритмом визначення конкретних коефіцієнтів per DRUG_CLASS
- Методом сегментації аптек для MULTIMODAL_SPREAD
- Методом кластеризації для MULTIMODAL_PEAKS
- Інтеграцією з production pipeline
