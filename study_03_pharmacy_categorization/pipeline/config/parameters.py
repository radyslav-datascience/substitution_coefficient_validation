"""
Ц-04 прообраз | Unified Coefficient Pipeline
Централізований конфігуратор параметрів — єдине джерело правди.

Структура:
  Секція 1: Спільні параметри (всі методи)
  Секція 2: UNIMODAL-specific
  Секція 3: SPREAD-specific (GMM + THRESHOLD fallback)
  Секція 4: PEAKS-specific (GMM only)
  Секція 5: BORDERLINE-specific (sub-класифікація + per-sub метод)
  Секція 6: Фільтрація вхідних даних

Префікси:
  SPREAD_*      → параметри для MULTIMODAL_SPREAD
  PEAKS_*       → параметри для MULTIMODAL_PEAKS
  BL_*          → параметри для BORDERLINE
  (без префіксу) → спільні для всіх або для UNIMODAL
"""

# ═══════════════════════════════════════════════════════════════
# 1. СПІЛЬНІ ПАРАМЕТРИ
# ═══════════════════════════════════════════════════════════════

RANDOM_SEED = 42
# Фіксований seed для відтворюваності всіх стохастичних операцій.

# ─── Bootstrap (однаковий для всіх методів) ──────────────────
BOOTSTRAP_N    = 100   # Кількість bootstrap ітерацій
BOOTSTRAP_FRAC = 0.80  # Частка ринків у кожній вибірці (без повернення)

# ─── Критерії стабільності COEF ──────────────────────────────
COEF_STD_HIGH_THRESH   = 0.05  # max STD < 0.05  → COEF_STABILITY = "HIGH"
COEF_STD_MEDIUM_THRESH = 0.10  # max STD < 0.10  → "MEDIUM";  ≥ 0.10 → "LOW"

# ─── Обмеження кластерів (GMM та THRESHOLD) ──────────────────
MIN_CLUSTER_WEIGHT  = 0.05  # мінімальна частка ринків у кластері (5%)
MIN_CLUSTER_MARKETS = 3     # мінімальна абсолютна кількість ринків у кластері

# ─── Якість кластеризації ─────────────────────────────────────
SILHOUETTE_MIN_WARN = 0.20  # silhouette < 0.20 → WARNING (перекриваючі кластери)

# ─── GMM загальні ─────────────────────────────────────────────
GMM_COV_TYPE         = "full"  # тип коваріаційної матриці (найгнучкіший)
GMM_BIC_DELTA_THRESH = 10.0   # ΔBIC > 10 → перехід до K+1 (Jeffrey scale: "strong")

# ─── Візуалізація (загальна) ──────────────────────────────────
HIST_BINS     = 15   # стовпців гістограми
KDE_POINTS    = 300  # точок для KDE кривої
KDE_BANDWIDTH = "silverman"

# ═══════════════════════════════════════════════════════════════
# 2. UNIMODAL
# ═══════════════════════════════════════════════════════════════
# Метод: COEF_1 = median(SHARE_INTERNAL). Без кластеризації.
# Джерело параметрів: methods_research/unimodal/config/parameters.py
# ─────────────────────────────────────────────────────────────

# Немає специфічних параметрів понад спільні.
# COEF_1 = median → детерміноване, без гіперпараметрів.

# ═══════════════════════════════════════════════════════════════
# 3. MULTIMODAL_SPREAD
# ═══════════════════════════════════════════════════════════════
# Метод: GMM; якщо GMM_STABILITY < порогу → THRESHOLD fallback.
# Джерело: methods_research/multimodal_spread/config/parameters.py

SPREAD_GMM_MAX_K            = 5     # K від 1 до 5 (SP4 research: K≤3 реально)
SPREAD_GMM_N_INIT           = 10    # кількість ініціалізацій EM
SPREAD_N_STABILITY_RUNS     = 10    # запусків для GMM stability оцінки
SPREAD_GMM_STABILITY_THRESH = 0.90  # поріг: GMM_STABILITY ≥ 0.90 → GMM; інакше → THRESHOLD

# Адаптивні пороги THRESHOLD (первинні + fallback)
SPREAD_PRIMARY_THRESHOLDS  = (0.10, 0.40)           # LOW/MED/HIGH: перший вибір
SPREAD_FALLBACK_THRESHOLDS = [                       # якщо первинні дають порожні групи
    (0.20, 0.50),
    (0.30, 0.60),
    (0.25, 0.75),
]

# ═══════════════════════════════════════════════════════════════
# 4. MULTIMODAL_PEAKS
# ═══════════════════════════════════════════════════════════════
# Метод: тільки GMM (Dip Test підтвердив природні піки → fallback неприйнятний).
# Джерело: methods_research/multimodal_peaks/config/parameters.py

PEAKS_GMM_MAX_K        = 4     # K від 1 до 4 (обмежено через потенційно малий N)
PEAKS_GMM_N_INIT       = 20    # більше ініціалізацій через малий N
PEAKS_N_STABILITY_RUNS = 20    # більше запусків для надійнішої оцінки
PEAKS_GMM_STAB_WARN    = 0.85  # поріг ПОПЕРЕДЖЕННЯ (не switch — тільки лог)

# ═══════════════════════════════════════════════════════════════
# 5. BORDERLINE
# ═══════════════════════════════════════════════════════════════
# Метод: sub-класифікація за IQR та Dip Test → застосування відповідного методу.
# Джерело: methods_research/borderline/config/parameters.py

# Sub-класифікація (ідентична критеріям Study 02)
BL_IQR_SPREAD_THRESHOLD = 0.20
# IQR > 0.20 AND unimodal dip → SPREAD_LIKE → GMM/THRESHOLD
# IQR ≤ 0.20 AND unimodal dip → UNIMODAL_LIKE → MEDIAN
# multimodal dip              → PEAKS_LIKE    → GMM

BL_GMM_MAX_K            = 4
BL_GMM_N_INIT           = 20
BL_N_STABILITY_RUNS     = 20
BL_GMM_STABILITY_THRESH = 0.80  # знижений vs SPREAD (0.90): вища допустима нест-ть
BL_GMM_STAB_WARN        = 0.80

# THRESHOLD fallback для BORDERLINE SPREAD_LIKE
BL_THRESHOLD_QUANTILES = [0.33, 0.67]

# ═══════════════════════════════════════════════════════════════
# 6. ФІЛЬТРАЦІЯ ВХІДНИХ ДАНИХ
# ═══════════════════════════════════════════════════════════════

MIN_N_MARKETS = 20
# Мінімальна кількість ринків per SKU у target датасеті.
# SKU з N < MIN_N_MARKETS → DATA_INSUFFICIENT (не включаються в бібліотеку).
# Узгоджено з Study 02 (MIN_AVAILABLE_MARKETS = 20).

# ═══════════════════════════════════════════════════════════════
# 7. КЛАСИ ПРЕПАРАТІВ (константи для порівняння рядків)
# ═══════════════════════════════════════════════════════════════

CLASS_UNIMODAL   = "UNIMODAL"
CLASS_SPREAD     = "MULTIMODAL_SPREAD"
CLASS_PEAKS      = "MULTIMODAL_PEAKS"
CLASS_BORDERLINE = "BORDERLINE"
ALL_CLASSES      = [CLASS_UNIMODAL, CLASS_SPREAD, CLASS_PEAKS, CLASS_BORDERLINE]

# Sub-класи BORDERLINE
BL_SUB_PEAKS_LIKE    = "PEAKS_LIKE"
BL_SUB_SPREAD_LIKE   = "SPREAD_LIKE"
BL_SUB_UNIMODAL_LIKE = "UNIMODAL_LIKE"
