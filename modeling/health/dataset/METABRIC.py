from __future__ import annotations

import gzip
import shutil
from pathlib import Path
from typing import Optional

import pandas as pd
import requests
from tqdm import tqdm


# ============================================================
# Configuration
# ============================================================

OUTPUT_DIR = Path("tcga_brca_data")

EXPRESSION_URL = (
    "https://tcga.xenahubs.net/download/"
    "TCGA.BRCA.sampleMap/HiSeqV2.gz"
)

CLINICAL_URL = (
    "https://tcga.xenahubs.net/download/"
    "TCGA.BRCA.sampleMap/BRCA_clinicalMatrix"
)

EXPRESSION_GZ = OUTPUT_DIR / "HiSeqV2.gz"
EXPRESSION_TSV = OUTPUT_DIR / "HiSeqV2.tsv"
CLINICAL_TSV = OUTPUT_DIR / "BRCA_clinicalMatrix.tsv"

FINAL_CSV = OUTPUT_DIR / "tcga_brca_pam50_expression.csv"
X_CSV = OUTPUT_DIR / "tcga_brca_X.csv"
Y_CSV = OUTPUT_DIR / "tcga_brca_y.csv"
SUMMARY_FILE = OUTPUT_DIR / "dataset_summary.txt"


# Keep only the four main PAM50 cancer subtypes.
# Change this to False if you also want Normal-like samples.
KEEP_FOUR_MAIN_SUBTYPES = True


# ============================================================
# Download
# ============================================================

def download_file(url: str, output_path: Path) -> None:
    """
    Download a file with a progress bar.
    """
    output_path.parent.mkdir(parents=True, exist_ok=True)

    if output_path.exists() and output_path.stat().st_size > 0:
        print(f"Already downloaded: {output_path}")
        return

    print(f"\nDownloading:\n{url}")

    try:
        with requests.get(
            url,
            stream=True,
            timeout=120,
        ) as response:
            response.raise_for_status()

            total_size = int(
                response.headers.get("content-length", 0)
            )

            with open(output_path, "wb") as file_handle:
                with tqdm(
                    total=total_size,
                    unit="B",
                    unit_scale=True,
                    unit_divisor=1024,
                    desc=output_path.name,
                ) as progress_bar:

                    for chunk in response.iter_content(
                        chunk_size=1024 * 1024
                    ):
                        if not chunk:
                            continue

                        file_handle.write(chunk)
                        progress_bar.update(len(chunk))

    except requests.RequestException as exc:
        if output_path.exists():
            output_path.unlink()

        raise RuntimeError(
            f"Could not download:\n{url}\n\nReason: {exc}"
        ) from exc


def decompress_gzip(
    compressed_path: Path,
    output_path: Path,
) -> None:
    """
    Decompress a .gz file.
    """
    if output_path.exists() and output_path.stat().st_size > 0:
        print(f"Already decompressed: {output_path}")
        return

    print(f"\nDecompressing: {compressed_path.name}")

    with gzip.open(compressed_path, "rb") as input_file:
        with open(output_path, "wb") as output_file:
            shutil.copyfileobj(input_file, output_file)


# ============================================================
# Identifier handling
# ============================================================

def normalize_sample_id(sample_id: object) -> str:
    """
    Normalize TCGA sample IDs.

    Example:
        TCGA-A1-A0SB-01A-11R-A144-07
        becomes
        TCGA-A1-A0SB-01A
    """
    value = str(sample_id).strip().replace(".", "-")

    parts = value.split("-")

    if len(parts) >= 4:
        return "-".join(parts[:4])

    return value


def get_patient_id(sample_id: object) -> str:
    """
    Convert a TCGA sample ID to a patient ID.

    Example:
        TCGA-A1-A0SB-01A
        becomes
        TCGA-A1-A0SB
    """
    normalized = normalize_sample_id(sample_id)
    parts = normalized.split("-")

    if len(parts) >= 3:
        return "-".join(parts[:3])

    return normalized


def get_sample_type_code(sample_id: object) -> Optional[int]:
    """
    Extract the TCGA sample-type code.

    Common examples:
        01 = Primary Solid Tumor
        11 = Solid Tissue Normal
    """
    normalized = normalize_sample_id(sample_id)
    parts = normalized.split("-")

    if len(parts) < 4:
        return None

    sample_part = parts[3]

    try:
        return int(sample_part[:2])
    except ValueError:
        return None


def is_primary_tumor(sample_id: object) -> bool:
    """
    Retain only sample-type code 01.
    """
    return get_sample_type_code(sample_id) == 1


# ============================================================
# Expression loading
# ============================================================

def load_expression(expression_path: Path) -> pd.DataFrame:
    """
    Load UCSC Xena gene-expression data.

    Input format:
        rows = genes
        columns = samples

    Output format:
        rows = samples
        columns = genes
    """
    print("\nReading expression data...")

    expression = pd.read_csv(
        expression_path,
        sep="\t",
        low_memory=False,
    )

    print("Original expression shape:", expression.shape)

    gene_column = expression.columns[0]

    expression = expression.rename(
        columns={gene_column: "GENE"}
    )

    expression["GENE"] = (
        expression["GENE"]
        .astype(str)
        .str.strip()
    )

    expression = expression[
        expression["GENE"].notna()
        & (expression["GENE"] != "")
        & (expression["GENE"].str.lower() != "nan")
    ].copy()

    sample_columns = [
        column
        for column in expression.columns
        if column != "GENE"
    ]

    expression[sample_columns] = expression[
        sample_columns
    ].apply(
        pd.to_numeric,
        errors="coerce",
    )

    # If multiple rows have the same gene name, average them.
    expression = (
        expression
        .groupby("GENE", sort=False)
        .mean(numeric_only=True)
    )

    # Transpose to samples × genes.
    X = expression.T

    X.index = [
        normalize_sample_id(sample_id)
        for sample_id in X.index
    ]

    X.index.name = "SAMPLE_ID"

    # Retain primary tumors only.
    primary_mask = [
        is_primary_tumor(sample_id)
        for sample_id in X.index
    ]

    X = X.loc[primary_mask].copy()

    print("Primary-tumor expression shape:", X.shape)

    # Merge duplicate aliquots belonging to the same tumor sample.
    duplicate_count = int(X.index.duplicated().sum())

    if duplicate_count > 0:
        print(
            f"Merging {duplicate_count} duplicate sample IDs "
            "using the mean."
        )
        X = X.groupby(level=0).mean()

    # Remove genes with no valid measurements.
    X = X.dropna(axis=1, how="all")

    missing_count = int(X.isna().sum().sum())

    if missing_count > 0:
        print(
            f"Imputing {missing_count:,} missing expression "
            "values with gene medians."
        )

        gene_medians = X.median(axis=0)
        X = X.fillna(gene_medians)

    X = X.dropna(axis=1, how="any")

    # Remove constant genes.
    gene_variance = X.var(axis=0)

    nonconstant_genes = gene_variance[
        gene_variance > 0
    ].index

    removed_constant = X.shape[1] - len(nonconstant_genes)

    X = X[nonconstant_genes]

    print("Removed constant genes:", removed_constant)
    print("Final expression shape:", X.shape)

    return X


# ============================================================
# Clinical loading and PAM50 detection
# ============================================================

def find_pam50_column(clinical: pd.DataFrame) -> str:
    """
    Find the PAM50 subtype column automatically.
    """
    preferred_names = [
        "PAM50Call_RNAseq",
        "PAM50Call_RNAseq_RNA",
        "PAM50_mRNA",
        "PAM50",
        "PAM50 subtype",
        "PAM50_Subtype",
        "BRCA_Subtype_PAM50",
    ]

    normalized_columns = {
        str(column).lower()
        .replace(" ", "")
        .replace("_", "")
        .replace("-", ""): column
        for column in clinical.columns
    }

    for preferred_name in preferred_names:
        key = (
            preferred_name.lower()
            .replace(" ", "")
            .replace("_", "")
            .replace("-", "")
        )

        if key in normalized_columns:
            return normalized_columns[key]

    # Broader fallback.
    for column in clinical.columns:
        column_lower = str(column).lower()

        if "pam50" in column_lower:
            return column

    candidate_columns = [
        column
        for column in clinical.columns
        if (
            "subtype" in str(column).lower()
            or "intrinsic" in str(column).lower()
        )
    ]

    raise KeyError(
        "No PAM50 column was found.\n\n"
        "Possible subtype columns:\n"
        + "\n".join(map(str, candidate_columns))
        + "\n\nAll clinical columns:\n"
        + "\n".join(map(str, clinical.columns))
    )


def find_sample_id_column(clinical: pd.DataFrame) -> str:
    """
    Detect the sample identifier column.
    """
    preferred_names = [
        "sampleID",
        "sample",
        "SAMPLE_ID",
        "Sample ID",
        "_sample",
    ]

    for name in preferred_names:
        if name in clinical.columns:
            return name

    for column in clinical.columns:
        lower_name = str(column).lower()

        if "sample" in lower_name and "id" in lower_name:
            return column

    # Xena phenotype matrices commonly store the ID in
    # the first column.
    return clinical.columns[0]


def standardize_pam50_label(value: object) -> Optional[str]:
    """
    Standardize PAM50 class names.
    """
    if pd.isna(value):
        return None

    label = str(value).strip()

    if label.lower() in {
        "",
        "nan",
        "na",
        "n/a",
        "unknown",
        "not available",
        "[not available]",
    }:
        return None

    normalized = (
        label.lower()
        .replace("_", "")
        .replace("-", "")
        .replace(" ", "")
    )

    mappings = {
        "luma": "Luminal A",
        "luminala": "Luminal A",

        "lumb": "Luminal B",
        "luminalb": "Luminal B",

        "basal": "Basal-like",
        "basallike": "Basal-like",

        "her2": "HER2-enriched",
        "her2e": "HER2-enriched",
        "her2enriched": "HER2-enriched",

        "normal": "Normal-like",
        "normallike": "Normal-like",
    }

    return mappings.get(normalized, label)


def load_clinical_labels(
    clinical_path: Path,
) -> tuple[pd.DataFrame, str]:
    """
    Load PAM50 labels from the Xena clinical matrix.
    """
    print("\nReading clinical data...")

    clinical = pd.read_csv(
        clinical_path,
        sep="\t",
        low_memory=False,
    )

    print("Clinical shape:", clinical.shape)

    sample_column = find_sample_id_column(clinical)
    pam50_column = find_pam50_column(clinical)

    print("Sample ID column:", sample_column)
    print("PAM50 column:", pam50_column)

    labels = clinical[
        [sample_column, pam50_column]
    ].copy()

    labels.columns = [
        "ORIGINAL_ID",
        "LABEL",
    ]

    labels["SAMPLE_ID"] = labels[
        "ORIGINAL_ID"
    ].map(normalize_sample_id)

    labels["PATIENT_ID"] = labels[
        "ORIGINAL_ID"
    ].map(get_patient_id)

    labels["LABEL"] = labels[
        "LABEL"
    ].map(standardize_pam50_label)

    labels = labels[
        labels["LABEL"].notna()
    ].copy()

    # Prefer primary-tumor rows if the IDs contain sample codes.
    primary_mask = labels["ORIGINAL_ID"].map(
        is_primary_tumor
    )

    if primary_mask.any():
        labels = labels[primary_mask].copy()

    # Remove duplicate sample IDs.
    labels = labels.drop_duplicates(
        subset="SAMPLE_ID",
        keep="first",
    )

    if KEEP_FOUR_MAIN_SUBTYPES:
        allowed_labels = {
            "Luminal A",
            "Luminal B",
            "Basal-like",
            "HER2-enriched",
        }

        labels = labels[
            labels["LABEL"].isin(allowed_labels)
        ].copy()

    print("\nPAM50 distribution before joining:")
    print(labels["LABEL"].value_counts())

    return labels, pam50_column


# ============================================================
# Merge
# ============================================================

def merge_expression_and_labels(
    X: pd.DataFrame,
    labels: pd.DataFrame,
) -> pd.DataFrame:
    """
    Merge expression data and PAM50 labels.
    """
    expression_table = X.reset_index()

    dataset = expression_table.merge(
        labels[
            ["SAMPLE_ID", "PATIENT_ID", "LABEL"]
        ],
        on="SAMPLE_ID",
        how="inner",
        validate="one_to_one",
    )

    if dataset.empty:
        print(
            "\nExact sample matching failed. "
            "Trying patient-level matching..."
        )

        expression_table["PATIENT_ID"] = (
            expression_table["SAMPLE_ID"]
            .map(get_patient_id)
        )

        patient_labels = (
            labels[
                ["PATIENT_ID", "LABEL"]
            ]
            .drop_duplicates(
                subset="PATIENT_ID",
                keep="first",
            )
        )

        dataset = expression_table.merge(
            patient_labels,
            on="PATIENT_ID",
            how="inner",
            validate="many_to_one",
        )

    if dataset.empty:
        raise RuntimeError(
            "No matching samples were found between the "
            "expression and clinical files."
        )

    # Ensure only one sample per patient.
    dataset = dataset.drop_duplicates(
        subset="PATIENT_ID",
        keep="first",
    )

    identifier_columns = {
        "SAMPLE_ID",
        "PATIENT_ID",
        "LABEL",
    }

    gene_columns = [
        column
        for column in dataset.columns
        if column not in identifier_columns
    ]

    dataset = dataset[
        ["SAMPLE_ID", "PATIENT_ID"]
        + gene_columns
        + ["LABEL"]
    ]

    return dataset


# ============================================================
# Save
# ============================================================

def save_outputs(
    dataset: pd.DataFrame,
    pam50_column: str,
) -> None:
    """
    Save the complete dataset, feature matrix, labels, and summary.
    """
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    gene_columns = [
        column
        for column in dataset.columns
        if column not in {
            "SAMPLE_ID",
            "PATIENT_ID",
            "LABEL",
        }
    ]

    dataset.to_csv(
        FINAL_CSV,
        index=False,
    )

    dataset[
        ["SAMPLE_ID", "PATIENT_ID"] + gene_columns
    ].to_csv(
        X_CSV,
        index=False,
    )

    dataset[
        ["SAMPLE_ID", "PATIENT_ID", "LABEL"]
    ].to_csv(
        Y_CSV,
        index=False,
    )

    class_distribution = (
        dataset["LABEL"]
        .value_counts()
        .sort_values(ascending=False)
    )

    summary_lines = [
        "Dataset: TCGA-BRCA RNA-seq with PAM50 labels",
        f"Samples: {len(dataset):,}",
        f"Patients: {dataset['PATIENT_ID'].nunique():,}",
        f"Gene features: {len(gene_columns):,}",
        f"Classes: {dataset['LABEL'].nunique()}",
        f"Original PAM50 column: {pam50_column}",
        f"Four-class filtering: {KEEP_FOUR_MAIN_SUBTYPES}",
        "",
        "Class distribution:",
        class_distribution.to_string(),
        "",
        f"Complete dataset: {FINAL_CSV.resolve()}",
        f"Features: {X_CSV.resolve()}",
        f"Labels: {Y_CSV.resolve()}",
    ]

    SUMMARY_FILE.write_text(
        "\n".join(summary_lines),
        encoding="utf-8",
    )

    print("\nDataset created successfully.")
    print("Samples:", f"{len(dataset):,}")
    print("Gene features:", f"{len(gene_columns):,}")
    print("Classes:", dataset["LABEL"].nunique())

    print("\nFinal class distribution:")
    print(class_distribution)

    print("\nOutput files:")
    print(FINAL_CSV.resolve())
    print(X_CSV.resolve())
    print(Y_CSV.resolve())
    print(SUMMARY_FILE.resolve())


# ============================================================
# Main
# ============================================================

def main() -> None:
    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    download_file(
        EXPRESSION_URL,
        EXPRESSION_GZ,
    )

    download_file(
        CLINICAL_URL,
        CLINICAL_TSV,
    )

    decompress_gzip(
        EXPRESSION_GZ,
        EXPRESSION_TSV,
    )

    X = load_expression(
        EXPRESSION_TSV,
    )

    labels, pam50_column = load_clinical_labels(
        CLINICAL_TSV,
    )

    dataset = merge_expression_and_labels(
        X,
        labels,
    )

    save_outputs(
        dataset,
        pam50_column,
    )


if __name__ == "__main__":
    main()