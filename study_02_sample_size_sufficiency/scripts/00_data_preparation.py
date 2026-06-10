"""
Study 02: Data Preparation — збір per-market коефіцієнтів з SP4.

Збирає всі sub_coef_*.csv з SP4 (243 ринки) в один файл long format.
Запускається один раз. При зміні джерела даних — перезапустити.

Вхід: SP4/results/cross_market_data/market_substitution_*/sub_coef_*.csv
Вихід: data/sp4_coefficients.csv
"""

import sys
from pathlib import Path

import pandas as pd

# ─── Шляхи ───
STUDY_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(STUDY_ROOT.parent))

from config.paths import (
    CROSS_MARKET_DATA, SUB_COEF_DIR_PATTERN, SUB_COEF_FILE_PATTERN,
)
from study_02_sample_size_sufficiency.core_parameters.parameters import (
    SOURCE_STUDY_KEY,
)

DATA_DIR = STUDY_ROOT / "data"
OUTPUT_CSV = DATA_DIR / "sp4_coefficients.csv"

COLS_TO_READ = [
    "CLIENT_ID", "DRUGS_ID", "DRUGS_NAME",
    "INN_ID", "INN_NAME", "NFC1_ID", "SHARE_INTERNAL",
]


def main():
    print("=" * 60)
    print("Study 02: Data Preparation")
    print("=" * 60)

    sp4_cross = CROSS_MARKET_DATA[SOURCE_STUDY_KEY]
    print(f"\nДжерело: {sp4_cross}")

    # Збір даних
    frames = []
    market_dirs = sorted(sp4_cross.glob(SUB_COEF_DIR_PATTERN))
    print(f"Знайдено market directories: {len(market_dirs)}")

    for i, market_dir in enumerate(market_dirs, 1):
        for csv_file in market_dir.glob(SUB_COEF_FILE_PATTERN):
            df = pd.read_csv(csv_file, usecols=COLS_TO_READ)
            df = df.dropna(subset=["SHARE_INTERNAL"])
            frames.append(df)
        if i % 50 == 0:
            print(f"  [{i}/{len(market_dirs)}] прочитано...")

    combined = pd.concat(frames, ignore_index=True)
    combined = combined.sort_values(["DRUGS_ID", "CLIENT_ID"]).reset_index(drop=True)

    # Збереження
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    combined.to_csv(OUTPUT_CSV, index=False)

    # Статистика
    n_drugs = combined["DRUGS_ID"].nunique()
    n_markets = combined["CLIENT_ID"].nunique()

    print(f"\n{'='*60}")
    print(f"РЕЗУЛЬТАТ")
    print(f"{'='*60}")
    print(f"  Файл:      {OUTPUT_CSV}")
    print(f"  Рядків:     {len(combined)}")
    print(f"  Препаратів: {n_drugs}")
    print(f"  Ринків:     {n_markets}")
    print(f"{'='*60}")


if __name__ == "__main__":
    main()
