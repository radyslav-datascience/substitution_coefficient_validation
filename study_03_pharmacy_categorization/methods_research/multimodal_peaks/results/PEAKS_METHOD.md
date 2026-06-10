# MULTIMODAL_PEAKS: Метод визначення коефіцієнта субституції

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
| ДЕЗЛОРАТАДИН | 31 | 3 | 2 | 1.000 | 0.729 | COEF_1=0.6439, COEF_2=0.9794 | HIGH |
| ДИКЛОФЕНАК | 78 | 2 | 2 | 1.000 | 0.500 | COEF_1=0.0000, COEF_2=0.3458 | HIGH |
| ТРОКСЕРУТИН | 30 | 2 | 2 | 1.000 | 0.729 | COEF_1=0.0000, COEF_2=0.4163 | HIGH |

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
| SILHOUETTE медіана | 0.7285 |
| COEF_STABILITY = HIGH | 3 SKU (100%) |
| COEF_1 (LOW кластер) медіана | 0.0 |
| COEF_1_STD медіана | 0.0 |
| COEF_2 (HIGH кластер) медіана | 0.4163 |
| COEF_2_STD медіана | 0.0071 |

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
