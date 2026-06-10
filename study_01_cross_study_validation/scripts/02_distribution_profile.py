"""
Study 01 (додатковий аналіз): Профіль розподілу коефіцієнтів субституції per SKU.

Мета: Для кожного препарату показати, як його per-market SHARE_INTERNAL
розподілений по класах (0–0.1, 0.1–0.2, ..., 0.9–1.0) у кожному з трьох
датасетів (SP1, SP3, SP4). Це дає розуміння: медіана 0.62 — це тому що
90% ринків дають ~0.6, чи тому що є два кластери (0.3 та 0.8)?

Вхід: raw sub_coef_*.csv файли з SP1, SP3, SP4.
Вихід: XLSX звіт (3 аркуші по coverage діапазонах) + 2 PNG графіки.
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from matplotlib.gridspec import GridSpec
from openpyxl import Workbook
from openpyxl.styles import Font, Alignment, PatternFill, Border, Side
from openpyxl.utils import get_column_letter

# ─── Шляхи ───
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from config.paths import (
    PROJECTS_CROSS_STUDY, CROSS_MARKET_DATA, FILES,
    STATISTICAL_ANALYSIS, OUTPUT_STUDY_01,
    PROJECT_LABELS_SHORT, PROJECT_META,
    SUB_COEF_DIR_PATTERN, SUB_COEF_FILE_PATTERN,
)

# ─── Константи ───
STUDY_KEYS = ["sp1", "sp3", "sp4"]
BIN_EDGES = [0.0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0]
BIN_LABELS = [
    "0–0.1", "0.1–0.2", "0.2–0.3", "0.3–0.4", "0.4–0.5",
    "0.5–0.6", "0.6–0.7", "0.7–0.8", "0.8–0.9", "0.9–1.0",
]

COVERAGE_THRESHOLDS = [0.90, 0.80, 0.70]
RANGE_LABELS = {
    0.90: "≥90%",
    0.80: "80–90%",
    0.70: "70–80%",
}


# ═══════════════════════════════════════════════════════════════
# 1. ЗАВАНТАЖЕННЯ RAW PER-MARKET ДАНИХ
# ═══════════════════════════════════════════════════════════════

def load_raw_share_internal(study_key: str) -> pd.DataFrame:
    """
    Завантажити SHARE_INTERNAL per drug per market з sub_coef файлів.
    Повертає DataFrame: [DRUGS_ID, CLIENT_ID, SHARE_INTERNAL].
    """
    cross_market_path = CROSS_MARKET_DATA[study_key]
    records = []

    for market_dir in sorted(cross_market_path.glob(SUB_COEF_DIR_PATTERN)):
        for sub_coef_file in market_dir.glob(SUB_COEF_FILE_PATTERN):
            df = pd.read_csv(sub_coef_file, usecols=["CLIENT_ID", "DRUGS_ID", "SHARE_INTERNAL"])
            records.append(df)

    if not records:
        raise FileNotFoundError(f"Не знайдено sub_coef файлів у {cross_market_path}")

    result = pd.concat(records, ignore_index=True)
    return result


def load_drug_metadata() -> pd.DataFrame:
    """Завантажити метадані препаратів з drug_statistics.csv (SP4 як найповніший)."""
    path = STATISTICAL_ANALYSIS["sp4"] / FILES["drug_statistics"]
    df = pd.read_csv(path, usecols=["DRUGS_ID", "DRUGS_NAME", "INN_NAME", "NFC1_ID"])
    return df.drop_duplicates(subset=["DRUGS_ID"])


# ═══════════════════════════════════════════════════════════════
# 2. ПОБУДОВА РОЗПОДІЛІВ PER SKU
# ═══════════════════════════════════════════════════════════════

def build_bin_distributions(raw_data: dict[str, pd.DataFrame]) -> dict[str, pd.DataFrame]:
    """
    Для кожного study: per drug побудувати кількість ринків у кожному bin.
    Повертає dict {study_key: DataFrame[DRUGS_ID, bin_cols..., TOTAL]}.
    """
    distributions = {}

    for key in STUDY_KEYS:
        df = raw_data[key].copy()
        df["BIN"] = pd.cut(
            df["SHARE_INTERNAL"],
            bins=BIN_EDGES,
            labels=BIN_LABELS,
            include_lowest=True,
            right=True,
        )

        pivot = (
            df.groupby(["DRUGS_ID", "BIN"], observed=False)
            .size()
            .unstack(fill_value=0)
        )
        pivot.columns = [str(c) for c in pivot.columns]
        pivot["TOTAL"] = pivot[BIN_LABELS].sum(axis=1)
        distributions[key] = pivot

    return distributions


# ═══════════════════════════════════════════════════════════════
# 3. ЕКСКЛЮЗИВНІ ДІАПАЗОНИ COVERAGE
# ═══════════════════════════════════════════════════════════════

def get_exclusive_drug_sets(raw_data: dict[str, pd.DataFrame]) -> dict[float, set]:
    """
    Визначити ексклюзивні діапазони coverage, використовуючи
    per-market дані: coverage = N_markets_with_drug / total_markets_in_study.
    Drug входить у діапазон, якщо має відповідний coverage у ВСІХ трьох study.
    """
    coverages = {}
    for key in STUDY_KEYS:
        total_markets = PROJECT_META[key]["markets"]
        drug_counts = raw_data[key].groupby("DRUGS_ID")["CLIENT_ID"].nunique()
        coverages[key] = drug_counts / total_markets

    # Мінімальний coverage серед 3 study per drug
    all_drugs = set()
    for key in STUDY_KEYS:
        all_drugs |= set(coverages[key].index)

    min_coverage = {}
    for drug_id in all_drugs:
        covs = []
        for key in STUDY_KEYS:
            if drug_id in coverages[key].index:
                covs.append(coverages[key][drug_id])
        if len(covs) == len(STUDY_KEYS):
            min_coverage[drug_id] = min(covs)

    # Ексклюзивні діапазони
    cum_90 = {d for d, c in min_coverage.items() if c >= 0.90}
    cum_80 = {d for d, c in min_coverage.items() if c >= 0.80}
    cum_70 = {d for d, c in min_coverage.items() if c >= 0.70}

    return {
        0.90: cum_90,
        0.80: cum_80 - cum_90,
        0.70: cum_70 - cum_80,
    }


# ═══════════════════════════════════════════════════════════════
# 4. XLSX ЗВІТ
# ═══════════════════════════════════════════════════════════════

def create_distribution_xlsx(
    distributions: dict[str, pd.DataFrame],
    drug_sets: dict[float, set],
    metadata: pd.DataFrame,
    output_path: Path,
):
    """
    XLSX з 3 аркушами (per coverage діапазон).
    Двохрівневий заголовок: клас субституції → SP1, SP3, SP4.
    Heatmap фарбування по значеннях.
    """
    wb = Workbook()

    # Стилі
    header_fill = PatternFill(start_color="4472C4", end_color="4472C4", fill_type="solid")
    header_font = Font(bold=True, size=10, color="FFFFFF")
    subheader_fill = PatternFill(start_color="D6E4F0", end_color="D6E4F0", fill_type="solid")
    subheader_font = Font(bold=True, size=9)
    thin_border = Border(
        left=Side(style="thin"), right=Side(style="thin"),
        top=Side(style="thin"), bottom=Side(style="thin"),
    )
    meta_cols = ["DRUGS_ID", "Препарат", "INN", "NFC1"]
    n_meta = len(meta_cols)

    for sheet_idx, threshold in enumerate(COVERAGE_THRESHOLDS):
        range_label = RANGE_LABELS[threshold]
        drug_ids = sorted(drug_sets[threshold])

        if sheet_idx == 0:
            ws = wb.active
            ws.title = f"Coverage {range_label}"
        else:
            ws = wb.create_sheet(f"Coverage {range_label}")

        if not drug_ids:
            ws.cell(row=1, column=1, value="Немає препаратів у цьому діапазоні")
            continue

        # ─── Заголовок рівень 1: merged cells per bin ───
        row1 = 1
        row2 = 2
        data_start_row = 3

        # Метадані заголовки (merge рядки 1-2)
        for c_idx, col_name in enumerate(meta_cols, 1):
            for r in [row1, row2]:
                cell = ws.cell(row=r, column=c_idx, value=col_name if r == row1 else "")
                cell.font = header_font
                cell.fill = header_fill
                cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
                cell.border = thin_border
            ws.merge_cells(start_row=row1, start_column=c_idx, end_row=row2, end_column=c_idx)

        # Bin заголовки
        col_offset = n_meta + 1
        for bin_idx, bin_label in enumerate(BIN_LABELS + ["TOTAL"]):
            start_col = col_offset + bin_idx * len(STUDY_KEYS)
            end_col = start_col + len(STUDY_KEYS) - 1

            # Рівень 1: назва класу (merged)
            cell = ws.cell(row=row1, column=start_col, value=bin_label)
            cell.font = header_font
            cell.fill = header_fill
            cell.alignment = Alignment(horizontal="center", vertical="center")
            cell.border = thin_border
            ws.merge_cells(start_row=row1, start_column=start_col, end_row=row1, end_column=end_col)

            # Рівень 2: SP1, SP3, SP4
            for sk_idx, sk in enumerate(STUDY_KEYS):
                cell = ws.cell(row=row2, column=start_col + sk_idx, value=PROJECT_LABELS_SHORT[sk])
                cell.font = subheader_font
                cell.fill = subheader_fill
                cell.alignment = Alignment(horizontal="center")
                cell.border = thin_border

        # Висота заголовків
        ws.row_dimensions[row1].height = 24
        ws.row_dimensions[row2].height = 20

        # ─── Дані ───
        meta_lookup = metadata.set_index("DRUGS_ID")

        for r_idx, drug_id in enumerate(drug_ids, data_start_row):
            # Метадані
            if drug_id in meta_lookup.index:
                meta_row = meta_lookup.loc[drug_id]
                values = [
                    drug_id,
                    meta_row.get("DRUGS_NAME", ""),
                    meta_row.get("INN_NAME", ""),
                    meta_row.get("NFC1_ID", ""),
                ]
            else:
                values = [drug_id, "", "", ""]

            for c_idx, val in enumerate(values, 1):
                cell = ws.cell(row=r_idx, column=c_idx, value=val)
                cell.border = thin_border

            # Bin values per study
            for bin_idx, bin_label in enumerate(BIN_LABELS + ["TOTAL"]):
                for sk_idx, sk in enumerate(STUDY_KEYS):
                    col = col_offset + bin_idx * len(STUDY_KEYS) + sk_idx
                    if drug_id in distributions[sk].index:
                        val = int(distributions[sk].loc[drug_id, bin_label])
                    else:
                        val = 0
                    cell = ws.cell(row=r_idx, column=col, value=val)
                    cell.border = thin_border
                    cell.alignment = Alignment(horizontal="center")

        # ─── Heatmap фарбування ───
        # Знаходимо максимум для масштабування
        max_val = 0
        for drug_id in drug_ids:
            for sk in STUDY_KEYS:
                if drug_id in distributions[sk].index:
                    for bl in BIN_LABELS:
                        v = distributions[sk].loc[drug_id, bl]
                        if v > max_val:
                            max_val = v
        if max_val == 0:
            max_val = 1

        for r_idx, drug_id in enumerate(drug_ids, data_start_row):
            for bin_idx, bin_label in enumerate(BIN_LABELS):
                for sk_idx, sk in enumerate(STUDY_KEYS):
                    col = col_offset + bin_idx * len(STUDY_KEYS) + sk_idx
                    cell = ws.cell(row=r_idx, column=col)
                    if cell.value is not None and cell.value > 0:
                        intensity = min(cell.value / max_val, 1.0)
                        green = int(200 + (1 - intensity) * 55)
                        red = int(255 - intensity * 100)
                        blue = int(255 - intensity * 100)
                        hex_color = f"{red:02X}{green:02X}{blue:02X}"
                        cell.fill = PatternFill(
                            start_color=hex_color, end_color=hex_color, fill_type="solid"
                        )

        # ─── Ширини колонок ───
        ws.column_dimensions["A"].width = 10
        ws.column_dimensions["B"].width = 40
        ws.column_dimensions["C"].width = 16
        ws.column_dimensions["D"].width = 26
        for c in range(col_offset, col_offset + (len(BIN_LABELS) + 1) * len(STUDY_KEYS)):
            ws.column_dimensions[get_column_letter(c)].width = 10

        # Заморозити панелі
        ws.freeze_panes = ws.cell(row=data_start_row, column=n_meta + 1).coordinate

    wb.save(output_path)
    print(f"  Збережено: {output_path.name}")


# ═══════════════════════════════════════════════════════════════
# 5. ГРАФІКИ
# ═══════════════════════════════════════════════════════════════

def compute_dominant_bin_pct(distributions: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """
    Per drug per study: % ринків у домінантному (найбільшому) класі.
    Повертає DataFrame з DRUGS_ID, study, dominant_pct, dominant_bin.
    """
    rows = []
    for sk in STUDY_KEYS:
        dist = distributions[sk]
        for drug_id in dist.index:
            bin_vals = dist.loc[drug_id, BIN_LABELS]
            total = dist.loc[drug_id, "TOTAL"]
            if total == 0:
                continue
            max_bin_idx = bin_vals.values.argmax()
            dominant_pct = bin_vals.values[max_bin_idx] / total * 100
            rows.append({
                "DRUGS_ID": drug_id,
                "STUDY": sk,
                "DOMINANT_PCT": dominant_pct,
                "DOMINANT_BIN": BIN_LABELS[max_bin_idx],
                "TOTAL_MARKETS": total,
            })
    return pd.DataFrame(rows)


def select_example_drugs(
    distributions: dict[str, pd.DataFrame],
    drug_sets: dict[float, set],
    dominant_df: pd.DataFrame,
) -> list[tuple[int, str, str]]:
    """
    Вибрати 6 препаратів для прикладів: 2 з кожного діапазону coverage.
    Один — з найвищою концентрацією (унімодальний), інший — з найнижчою (розмитий).
    Повертає [(drug_id, range_label, type_label), ...].
    """
    examples = []

    for threshold in COVERAGE_THRESHOLDS:
        range_label = RANGE_LABELS[threshold]
        drug_ids = drug_sets[threshold]
        if not drug_ids:
            continue

        # Середній dominant_pct по трьох study
        avg_pct = (
            dominant_df[dominant_df["DRUGS_ID"].isin(drug_ids)]
            .groupby("DRUGS_ID")["DOMINANT_PCT"]
            .mean()
            .sort_values()
        )

        if len(avg_pct) >= 2:
            # Найнижчий — розмитий
            examples.append((avg_pct.index[0], range_label, "розмитий"))
            # Найвищий — концентрований
            examples.append((avg_pct.index[-1], range_label, "концентрований"))
        elif len(avg_pct) == 1:
            examples.append((avg_pct.index[0], range_label, "єдиний"))

    return examples


def plot_example_distributions(
    raw_data: dict[str, pd.DataFrame],
    examples: list[tuple[int, str, str]],
    metadata: pd.DataFrame,
    output_path: Path,
):
    """
    Графік 1: Гістограми розподілів для прикладових препаратів.
    Кожен рядок — один препарат, 3 стовпці — SP1, SP3, SP4.
    """
    n_examples = len(examples)
    if n_examples == 0:
        print("  Немає прикладів для графіка")
        return

    fig, axes = plt.subplots(n_examples, len(STUDY_KEYS),
                             figsize=(4.5 * len(STUDY_KEYS), 3 * n_examples))
    if n_examples == 1:
        axes = axes.reshape(1, -1)

    meta_lookup = metadata.set_index("DRUGS_ID")
    bar_positions = np.arange(len(BIN_LABELS))
    colors_study = {"sp1": "#2196F3", "sp3": "#FF9800", "sp4": "#4CAF50"}

    for row_idx, (drug_id, range_label, type_label) in enumerate(examples):
        drug_name = ""
        if drug_id in meta_lookup.index:
            name = meta_lookup.loc[drug_id, "DRUGS_NAME"]
            # Скоротити довге ім'я
            drug_name = str(name)[:50] + "..." if len(str(name)) > 50 else str(name)

        for col_idx, sk in enumerate(STUDY_KEYS):
            ax = axes[row_idx, col_idx]
            drug_raw = raw_data[sk][raw_data[sk]["DRUGS_ID"] == drug_id]["SHARE_INTERNAL"]

            if len(drug_raw) == 0:
                ax.text(0.5, 0.5, "Немає даних", ha="center", va="center",
                        transform=ax.transAxes)
                continue

            # Побудувати гістограму
            counts, _ = np.histogram(drug_raw, bins=BIN_EDGES)
            total = counts.sum()
            ax.bar(bar_positions, counts, color=colors_study[sk], alpha=0.7,
                   edgecolor="white", width=0.8)

            # Підписи відсотків на стовпцях
            for bp, cnt in zip(bar_positions, counts):
                if cnt > 0 and total > 0:
                    pct = cnt / total * 100
                    ax.text(bp, cnt + 0.3, f"{pct:.0f}%", ha="center",
                            va="bottom", fontsize=6, fontweight="bold")

            ax.set_xticks(bar_positions)
            ax.set_xticklabels(BIN_LABELS, rotation=45, fontsize=6, ha="right")
            ax.set_ylabel("Ринків", fontsize=8)
            ax.grid(True, alpha=0.3, axis="y")
            # Збільшити верхню межу Y для місця під підписи
            if counts.max() > 0:
                ax.set_ylim(0, counts.max() * 1.18)

            # Заголовок
            if row_idx == 0:
                ax.set_title(PROJECT_LABELS_SHORT[sk], fontsize=11, fontweight="bold")

            # Анотація зліва
            if col_idx == 0:
                ax.annotate(
                    f"ID {drug_id}\n{range_label}, {type_label}\n{drug_name}",
                    xy=(0, 0.5), xycoords="axes fraction",
                    xytext=(-0.45, 0.5), textcoords="axes fraction",
                    fontsize=7, va="center", ha="center",
                    bbox=dict(boxstyle="round,pad=0.3", facecolor="lightyellow", alpha=0.8),
                )

    plt.suptitle(
        "Приклади розподілів SHARE_INTERNAL по класах\n(per drug × per dataset)",
        fontsize=13, fontweight="bold", y=1.01,
    )
    plt.tight_layout()
    plt.subplots_adjust(left=0.15)
    plt.savefig(output_path, dpi=150, bbox_inches="tight")
    plt.close()
    print(f"  Збережено: {output_path.name}")


def plot_concentration_overview(
    dominant_df: pd.DataFrame,
    drug_sets: dict[float, set],
    output_path: Path,
):
    """
    Графік 2: Гістограма концентрації — для кожного SKU показати
    % ринків у домінантному класі. Окремо per coverage діапазон.
    """
    fig, axes = plt.subplots(1, len(COVERAGE_THRESHOLDS),
                             figsize=(6 * len(COVERAGE_THRESHOLDS), 5))

    colors_study = {"sp1": "#2196F3", "sp3": "#FF9800", "sp4": "#4CAF50"}

    for idx, threshold in enumerate(COVERAGE_THRESHOLDS):
        ax = axes[idx]
        range_label = RANGE_LABELS[threshold]
        drug_ids = drug_sets[threshold]

        for sk in STUDY_KEYS:
            subset = dominant_df[
                (dominant_df["STUDY"] == sk) & (dominant_df["DRUGS_ID"].isin(drug_ids))
            ]
            if len(subset) == 0:
                continue
            ax.hist(
                subset["DOMINANT_PCT"], bins=np.arange(0, 105, 5),
                alpha=0.4, label=PROJECT_LABELS_SHORT[sk],
                color=colors_study[sk], edgecolor="white",
            )

        # Порогові лінії
        ax.axvline(50, color="red", linestyle="--", alpha=0.6, label="50% (потенц. мультимод.)")
        ax.axvline(80, color="green", linestyle="--", alpha=0.6, label="80% (явно унімод.)")

        ax.set_xlabel("% ринків у домінантному класі", fontsize=9)
        ax.set_ylabel("Кількість SKU", fontsize=9)
        ax.set_title(f"Coverage {range_label}\n(n={len(drug_ids)} SKU)", fontsize=11)
        ax.legend(fontsize=7, loc="upper left")
        ax.grid(True, alpha=0.3)
        ax.set_xlim(0, 105)

    plt.suptitle(
        "Концентрація розподілів: % ринків у найбільшому класі per SKU",
        fontsize=13, fontweight="bold",
    )
    plt.tight_layout()
    plt.savefig(output_path, dpi=150, bbox_inches="tight")
    plt.close()
    print(f"  Збережено: {output_path.name}")


# ═══════════════════════════════════════════════════════════════
# MAIN
# ═══════════════════════════════════════════════════════════════

def main():
    print("=" * 60)
    print("STUDY 01 (додатково): ПРОФІЛЬ РОЗПОДІЛУ КОЕФІЦІЄНТІВ")
    print("=" * 60)

    # Забезпечити існування вихідних папок
    for path in OUTPUT_STUDY_01.values():
        path.mkdir(parents=True, exist_ok=True)

    # 1. Завантаження raw per-market даних
    print("\n[1/5] Завантаження raw sub_coef файлів...")
    raw_data = {}
    for key in STUDY_KEYS:
        raw_data[key] = load_raw_share_internal(key)
        n_markets = raw_data[key]["CLIENT_ID"].nunique()
        n_drugs = raw_data[key]["DRUGS_ID"].nunique()
        print(f"  {PROJECT_LABELS_SHORT[key]}: {len(raw_data[key])} записів, "
              f"{n_markets} ринків, {n_drugs} препаратів")

    # 2. Метадані
    print("\n[2/5] Завантаження метаданих...")
    metadata = load_drug_metadata()
    print(f"  {len(metadata)} препаратів")

    # 3. Побудова розподілів
    print("\n[3/5] Побудова bin-розподілів per SKU...")
    distributions = build_bin_distributions(raw_data)
    for key in STUDY_KEYS:
        print(f"  {PROJECT_LABELS_SHORT[key]}: {len(distributions[key])} препаратів")

    # 4. Ексклюзивні діапазони coverage
    print("\n[4/5] Визначення ексклюзивних діапазонів coverage...")
    drug_sets = get_exclusive_drug_sets(raw_data)
    for threshold in COVERAGE_THRESHOLDS:
        range_label = RANGE_LABELS[threshold]
        print(f"  {range_label}: {len(drug_sets[threshold])} SKU")

    # 5. Dominant bin analysis
    print("\n[5/5] Аналіз концентрації розподілів...")
    dominant_df = compute_dominant_bin_pct(distributions)

    # Статистика
    for threshold in COVERAGE_THRESHOLDS:
        range_label = RANGE_LABELS[threshold]
        drug_ids = drug_sets[threshold]
        avg_pct = (
            dominant_df[dominant_df["DRUGS_ID"].isin(drug_ids)]
            .groupby("DRUGS_ID")["DOMINANT_PCT"]
            .mean()
        )
        if len(avg_pct) > 0:
            print(f"  {range_label}: середня концентрація = {avg_pct.mean():.1f}%, "
                  f"медіана = {avg_pct.median():.1f}%, "
                  f"<50% (мультимод. кандидати) = {(avg_pct < 50).sum()}/{len(avg_pct)}")

    # ─── Генерація результатів ───
    print("\nГенерація результатів...")

    # CSV (long format для програмного доступу)
    csv_rows = []
    for sk in STUDY_KEYS:
        dist = distributions[sk]
        for drug_id in dist.index:
            row = {"DRUGS_ID": drug_id, "STUDY": sk}
            for bl in BIN_LABELS:
                row[bl] = int(dist.loc[drug_id, bl])
            row["TOTAL"] = int(dist.loc[drug_id, "TOTAL"])
            csv_rows.append(row)
    csv_df = pd.DataFrame(csv_rows)
    csv_path = OUTPUT_STUDY_01["tables"] / "distribution_profile.csv"
    csv_df.to_csv(csv_path, index=False)
    print(f"  Збережено: {csv_path.name} ({len(csv_df)} рядків)")

    # Dominant bin CSV
    dom_path = OUTPUT_STUDY_01["tables"] / "dominant_bin_analysis.csv"
    dominant_df.to_csv(dom_path, index=False)
    print(f"  Збережено: {dom_path.name}")

    # XLSX
    xlsx_path = OUTPUT_STUDY_01["reports"] / "distribution_profile.xlsx"
    create_distribution_xlsx(distributions, drug_sets, metadata, xlsx_path)

    # Графіки
    examples = select_example_drugs(distributions, drug_sets, dominant_df)
    plot_example_distributions(
        raw_data, examples, metadata,
        OUTPUT_STUDY_01["charts"] / "distribution_examples.png",
    )
    plot_concentration_overview(
        dominant_df, drug_sets,
        OUTPUT_STUDY_01["charts"] / "concentration_overview.png",
    )

    print("\n✓ Профіль розподілу коефіцієнтів — готово.")


if __name__ == "__main__":
    main()
