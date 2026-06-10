# UNIMODAL: Метод визначення коефіцієнта субституції

Дата: 12.04.2026  |  Статус: ФІНАЛЬНИЙ (Scripts 01–03 завершено)

---

## Контекст: що таке UNIMODAL

**Визначення (Study 02):** Dip Test = unimodal (немає статистично значущих піків), IQR ≤ 0.20 (вузький, сконцентрований розподіл SHARE_INTERNAL по ринках).

**Що це означає на практиці:** аптеки цього ринку поводяться відносно однорідно — коефіцієнти субституції згруповані навколо одного значення. Один коефіцієнт на препарат є статистично обґрунтованим.

**Ключова відмінність від MULTIMODAL_SPREAD:** IQR ≤ 0.20 (вузький) проти IQR > 0.20 (широкий). Сегментація на LOW/MED/HIGH для UNIMODAL не має сенсу — групи будуть занадто близькими.

**Розмір вибірки:** 276 SKU, 36 973 рядки (ринків). Per SKU: min=20, median=134, max=231.

---

## Рішення

**МЕДІАНА: COEF_1 = median(SHARE_INTERNAL) по всіх ринках препарату.**

---

## Обґрунтування

| Оцінювач | Виграє (найменший bootstrap STD) | % SKU |
|---|---|---|
| MEDIAN | 122 SKU | 44.2% |
| TRIM5 (5%) | 42 SKU | 15.2% |
| TRIM10 (10%) | 112 SKU | 40.6% |

| Пара | MAE | Еквівалентні? (поріг < 0.02) |
|---|---|---|
| MEDIAN vs TRIM5 | 0.0120 | Так |
| MEDIAN vs TRIM10 | 0.0086 | Так |

**Чому медіана:** MEDIAN не виграє у більшості SKU (44.2% < порогу 70%), але MAE між усіма оцінювачами < 0.02 — вони практично еквівалентні. За замовчуванням обирається медіана як найпростіший та найстандартніший робастний оцінювач.

**Підтверджуючі факти:**
- 276/276 SKU (100%) мають COEF_STABILITY = HIGH (bootstrap STD < 0.05)
- 100% SKU мають OUTLIER_SENSITIVITY < 0.01 (розподіл стійкий до викидів)
- Медіана MEDIAN_STD = 0.0049 — надзвичайно стабільна оцінка (для порівняння: у SPREAD = 0.011)

---

## Алгоритм для production pipeline

```
КРОК 1: Визначення коефіцієнта
  COEF_TYPE = SINGLE_COEF
  K         = 1
  COEF_1    = median(SHARE_INTERNAL_values)

КРОК 2: Валідація (необов'язкова, але рекомендована)
  N_MARKETS = кількість ринків для цього препарату
  IF N_MARKETS < 20:
      позначити як DATA_INSUFFICIENT (не обчислювати)
  COEF_STABILITY = HIGH якщо bootstrap STD < 0.05

КРОК 3: Призначення аптеки (production)
  INPUT: pharmacy_p, drug_x, observed SHARE_INTERNAL_p
  → Повернути COEF_1 для drug_x (однаковий для всіх аптек цього препарату)
  // Для UNIMODAL немає розбиття на кластери — один коефіцієнт на препарат
```

---

## Параметри

```python
# Оцінювач
ESTIMATOR   = "MEDIAN"
COEF_TYPE   = "SINGLE_COEF"
K           = 1

# Bootstrap (для валідації стабільності)
BOOTSTRAP_N            = 100
BOOTSTRAP_FRAC         = 0.80
COEF_STD_HIGH_THRESH   = 0.05
COEF_STD_MEDIUM_THRESH = 0.10

# Чутливість до викидів
OUTLIER_TRIM_FRAC      = 0.05

RANDOM_SEED            = 42
```

---

## Результати на SP4 (276 SKU)

| Показник | Значення |
|---|---|
| COEF_1 median | 0.7990 |
| COEF_1 min | 0.0000 |
| COEF_1 max | 0.9857 |
| COEF_1_STD median | 0.0049 |
| COEF_STABILITY = HIGH | 276 SKU (100%) |
| OUTLIER_SENSITIVITY < 0.01 | 276 SKU (100%) |
| MAE MEDIAN vs TRIM5 | 0.0120 |
| MAE MEDIAN vs TRIM10 | 0.0086 |

---

## Відкриті питання для Фаз 2–4

1. **Стабільність медіани між датасетами:** чи збігаються COEF_1 для SP4 vs SP3 vs SP1 для одних і тих самих препаратів? (Фаза 4: cross-validation, очікуємо r > 0.95)

2. **SKU з COEF_1 ≈ 0:** є препарати з медіаною близькою до 0 (мін = 0.000). Перевірити чи це не помилка даних або специфіка конкретного ринку.

3. **BORDERLINE препарати (17 SKU, Фаза 1D):** деякі BORDERLINE можуть поводитись як UNIMODAL — перевірити після Фази 1D чи застосовувати медіану і для них.

---

## Вихідні файли

| Файл | Вміст |
|---|---|
| `data/unimodal_dataset.csv` | 36 973 рядки: сирі дані 276 SKU |
| `data/unimodal_analysis.csv` | 276 рядків: порівняння оцінювачів + bootstrap STD |
| `data/unimodal_coefficients_final.csv` | 276 рядків: фінальна таблиця COEF_1 для pipeline |
| `results/reports/unimodal_validation.xlsx` | Analysis + Summary |
| `results/reports/unimodal_coefficients_final.xlsx` | Coefficients + Summary + Estimator Comparison |
| `results/charts/02_estimator_comparison.png` | Scatter + STD boxplot |
| `results/charts/02_distributions_examples.png` | 8 прикладів розподілів |
| `config/parameters.py` | Всі параметри алгоритму |
