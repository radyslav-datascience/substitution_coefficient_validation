# BORDERLINE — Методичний документ

> **Дата:** 14.04.2026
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
| PEAKS_LIKE | `FINAL_DIP_DECISION = multimodal` | GMM | 3 |
| SPREAD_LIKE | `FINAL_DIP_DECISION = unimodal`, `IQR > 0.20` | GMM / THRESHOLD | 12 |
| UNIMODAL_LIKE | `FINAL_DIP_DECISION = unimodal`, `IQR ≤ 0.20` | MEDIAN | 2 |

Пороги ідентичні критеріям Study 02 → sub-класифікація узгоджена з загальною методологією.

### PEAKS_LIKE → метод GMM
Аналогічно Фазі 1C (MULTIMODAL_PEAKS): тільки GMM, без fallback.
Підтверджені піки (multimodal dip) = GMM найкраще апроксимує структуру.

### SPREAD_LIKE → метод GMM / THRESHOLD
Аналогічно Фазі 1A (MULTIMODAL_SPREAD): спочатку GMM;
якщо `GMM_STABILITY < 0.8` → fallback на порогову сегментацію.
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
| Всього SKU | 17 |
| Метод GMM | 15/17 |
| Метод THRESHOLD (fallback) | 0/17 |
| Метод MEDIAN | 2/17 |
| K_EFF = 1 (SINGLE_COEF) | 6/17 |
| K_EFF = 2 | 4/17 |
| K_EFF = 3 | 7/17 |
| COEF_STABILITY = HIGH | 16/17 |
| COEF_STABILITY = MEDIUM | 1/17 |
| COEF_STABILITY = LOW | 0/17 |
| THRESHOLD fallback використаний | Ні — GMM_STABILITY = 1.000 для всіх SPREAD_LIKE |

### 4.2. Per-drug таблиця

| DRUGS_ID | INN | SUB_CLASS | METHOD | K | COEF_1 | COEF_2 | COEF_3 | BOUNDARY_1 | STABILITY |
|---|---|---|---|---|---|---|---|---|---|
| 123547   | АЦИКЛОВИР          | UNIMODAL_LIKE  | MEDIAN       | 1 | 0.8667 | — | — | — | HIGH |
| 379544   | ДИКЛОФЕНАК         | SPREAD_LIKE    | GMM          | 3 | 0.0000 | 0.4066 | 1.0000 | 0.0480 | HIGH |
| 73965    | ДИКЛОФЕНАК         | SPREAD_LIKE    | GMM          | 3 | 0.0000 | 0.2563 | 0.5155 | 0.0036 | HIGH |
| 699977   | ДИКЛОФЕНАК         | SPREAD_LIKE    | GMM          | 3 | 0.0000 | 0.1925 | 0.5000 | 0.0040 | HIGH |
| 379546   | ДИКЛОФЕНАК         | UNIMODAL_LIKE  | MEDIAN       | 1 | 0.1841 | — | — | — | HIGH |
| 282637   | ДИКЛОФЕНАК         | SPREAD_LIKE    | GMM          | 1 | 0.6501 | — | — | — | HIGH |
| 56161    | ДРОТАВЕРИН         | SPREAD_LIKE    | GMM          | 3 | 0.0000 | 0.2331 | 0.6949 | 0.0030 | MEDIUM |
| 1014022  | ДРОТАВЕРИН         | PEAKS_LIKE     | GMM          | 2 | 0.0000 | 0.1345 | — | 0.0033 | HIGH |
| 127356   | ДРОТАВЕРИН         | SPREAD_LIKE    | GMM          | 1 | 0.5646 | — | — | — | HIGH |
| 80121    | ЛОРАТАДИН          | SPREAD_LIKE    | GMM          | 3 | 0.0000 | 0.1726 | 0.7047 | 0.0057 | HIGH |
| 412196   | МЕСАЛАЗИН          | PEAKS_LIKE     | GMM          | 2 | 0.0000 | 0.3212 | — | 0.0030 | HIGH |
| 196792   | МЕСАЛАЗИН          | SPREAD_LIKE    | GMM          | 3 | 0.0000 | 0.4560 | 1.0000 | 0.0035 | HIGH |
| 78985    | МЕСАЛАЗИН          | SPREAD_LIKE    | GMM          | 2 | 0.0000 | 0.3966 | — | 0.0325 | HIGH |
| 32929    | МЕСАЛАЗИН          | SPREAD_LIKE    | GMM          | 1 | 0.2252 | — | — | — | HIGH |
| 89669    | РЕБАМИПИД          | PEAKS_LIKE     | GMM          | 2 | 0.0000 | 0.1443 | — | 0.0722 | HIGH |
| 233883   | ТРОКСЕРУТИН        | SPREAD_LIKE    | GMM          | 3 | 0.0000 | 0.6305 | 0.8844 | 0.0145 | HIGH |
| 229233   | ТРОКСЕРУТИН        | SPREAD_LIKE    | GMM          | 1 | 0.2738 | — | — | — | HIGH |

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
