# MULTIMODAL_SPREAD: Метод визначення коефіцієнта субституції

Дата: 12.04.2026  |  Статус: ФІНАЛЬНИЙ (Scripts 01–08 завершено)

---

## Контекст: що таке MULTIMODAL_SPREAD

**Визначення (Study 02):** Dip Test = unimodal (немає статистично значущих піків), IQR > 0.20 (широкий розподіл SHARE_INTERNAL по ринках).

**Що це означає на практиці:** розподіл коефіцієнтів субституції по аптеках широкий, але без чітких "горбів". Аптеки цього ринку поводяться дуже по-різному — від майже нульової до майже повної внутрішньої субституції — без природних кластерів.

**Ключова відмінність від MULTIMODAL_PEAKS:** KDE-крива показує один широкий "горб", а не кілька окремих піків. Кластери, що виявляє GMM — алгоритмічні сегменти цього широкого розподілу, а не природні піки.

**Розмір вибірки:** 90 SKU, 7 277 рядків (ринків). Per SKU: min=20, median=62, max=223.

---

## Рішення

**ГІБРИДНИЙ МЕТОД: GMM якщо K>1 і stability≥0.90, інакше — адаптивна порогова сегментація.**

---

## Обґрунтування

| Метрика | GMM | Квантилі P33/P66 | Порогова (адаптивна) |
|---|---|---|---|
| Coverage (≥2 групи) | 24.4% | 100% | 94.4% |
| Silhouette median | 0.549 | 0.445 | 0.490 |
| Between-cluster distance | 0.326 | 0.204 | 0.308 |
| Порожні групи | 75.6% | 0% | 5.6% |

**Чому не тільки GMM:** 75.6% SKU дають K=1 — для них GMM не знаходить кластерів.

**Чому не квантилі:** between-cluster distance (0.204) значно нижчий за порогову (0.308). Межі P33/P66 механічні, без бізнес-змісту.

**Чому гібрид:** GMM знаходить природні кластери там де вони є (24.4% SKU), порогова сегментація коректно обробляє решту з вищим Silhouette та кращою роздільністю.

**Критичний висновок:** COEF_i = **медіана значень у кластері**, а НЕ GMM center. GMM center — математичний центр гауссіана, який може не збігатися з типовим значенням реальних спостережень (перевірено на ДРОТАВЕРИН K=3: розбіжність center vs median = 0.276).

---

## Алгоритм для production pipeline

```
КРОК 1: Визначення методу сегментації
  Run GMM(K=1..5, n_init=10, covariance_type='full', seed=42)
  IF optimal_K > 1 AND stability >= 0.90:
      METHOD = GMM
      Assign markets: cluster = argmax(posterior_probability)
      BOUNDARY_i = posterior=0.5 crossing між сусідніми кластерами
  ELSE:
      METHOD = THRESHOLD
      Спробувати пороги по черзі: (0.10,0.40) → (0.20,0.50) → (0.30,0.60) → (0.25,0.75)
      Зупинитись на першому наборі де всі групи непорожні
      BOUNDARY_i = threshold values

КРОК 2: Валідація кластерів (однаково для GMM і THRESHOLD)
  Для кожного кластера i:
      IF WEIGHT_i < 5% АБО COUNT_i < 3 ринків:
          Злити з найближчим сусіднім кластером за значенням COEF
  IF після злиття K=1:
      COEF_TYPE = SINGLE_COEF

КРОК 3: Витяг коефіцієнтів
  For each cluster i (sorted за зростанням SHARE_INTERNAL):
      COEF_i = MEDIAN(SHARE_INTERNAL значень у кластері i)
      // ВАЖЛИВО: медіана кластера, НЕ GMM center

КРОК 4: Bootstrap-валідація
  Фіксуємо BOUNDARY_i з Кроку 1.
  n_boot=100 разів: вибірка 80% ринків → медіана per кластер.
  COEF_i_STD = STD bootstrap-оцінок.
  COEF_STABILITY = HIGH (<0.05) / MEDIUM (<0.10) / LOW (>=0.10)

КРОК 5: Призначення аптеки до кластера (production)
  IF METHOD = GMM:
      posteriors = gmm.predict_proba([SHARE_INTERNAL_p])
      cluster = argmax(posteriors)
  IF METHOD = THRESHOLD:
      IF SHARE_INTERNAL_p <= BOUNDARY_1:   cluster = LOW  → COEF_1
      ELIF SHARE_INTERNAL_p <= BOUNDARY_2: cluster = MED  → COEF_2
      ELSE:                                cluster = HIGH → COEF_3
```

---

## Параметри

```python
# GMM
GMM_MAX_K              = 5
GMM_N_INIT             = 10
GMM_COV_TYPE           = "full"
GMM_BIC_DELTA_THRESH   = 10.0
GMM_STABILITY_THRESH   = 0.90

# Валідація кластерів
MIN_CLUSTER_WEIGHT     = 0.05    # 5% ринків
MIN_CLUSTER_MARKETS    = 3       # мін. абсолютна кількість ринків

# Порогова сегментація
PRIMARY_THRESHOLDS     = (0.10, 0.40)
FALLBACK_THRESHOLDS    = [(0.20, 0.50), (0.30, 0.60), (0.25, 0.75)]

# Bootstrap
BOOTSTRAP_N            = 100
BOOTSTRAP_FRAC         = 0.80
COEF_STD_HIGH_THRESH   = 0.05
COEF_STD_MEDIUM_THRESH = 0.10

RANDOM_SEED            = 42
```

---

## Результати на SP4 (90 SKU)

| Показник | Значення |
|---|---|
| METHOD = GMM | 19 SKU (21.1%) |
| METHOD = THRESHOLD | 71 SKU (78.9%) |
| K=1 після злиття | 7 SKU (7.8%) |
| K=2 | 54 SKU (60.0%) |
| K=3 | 26 SKU (28.9%) |
| K=4 | 3 SKU (3.3%) |
| COEF_STABILITY = HIGH | 89 SKU (98.9%) |
| COEF_STABILITY = MEDIUM | 1 SKU (1.1%) |
| COEF_1 median | 0.239 |
| COEF_2 median | 0.612 |
| COEF_3 median | 0.611 |

---

## Відкриті питання для Фаз 2–4

1. **Стабільність GMM меж між датасетами:** чи збігаються BOUNDARY_i для SP4 vs SP3 vs SP1 для одних і тих самих препаратів? (Фаза 4: cross-validation)

2. **7 SKU з K=1 після злиття:** при більшій вибірці SP3/SP1 можливе виявлення окремого LOW-кластера. Рекомендація: перевірити АРГИНІН 134046 окремо.

3. **BORDERLINE препарати (17 SKU, Фаза 1D):** застосувати той самий гібридний підхід і оцінити якість сегментації.

---

## Вихідні файли

| Файл | Вміст |
|---|---|
| `data/spread_coefficients_final.csv` | 90 рядків: COEF_1..5, STD, N, WEIGHT, BOUNDARY |
| `results/reports/spread_coefficients_final.xlsx` | Coefficients + Summary + Technical Details |
| `results/charts/08_cluster_examples.png` | 8 прикладів кластеризації |
| `results/charts/08_cluster_all.png` | Всі 90 SKU |
| `config/parameters.py` | Всі параметри алгоритму |
