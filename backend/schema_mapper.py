"""
Dynamic Schema Mapper for the Automated BI Dashboard.

Reads a pandas DataFrame and produces a rich schema object optimized
for Gemini API prompts. Ensures the LLM always has accurate, detailed
knowledge of the user's dataset regardless of column names or types.

Usage (standalone):
    python schema_mapper.py path/to/file.csv

Usage (as module):
    from schema_mapper import generate_schema, schema_to_prompt
    schema = generate_schema(df)
    prompt_fragment = schema_to_prompt(schema)
"""

import sys
import json
import pandas as pd
import numpy as np


def generate_schema(df: pd.DataFrame) -> list[dict]:
    """
    Analyse a DataFrame and return a list of column descriptors.
    Each descriptor contains:
      - name: column name
      - dtype: pandas dtype string
      - semantic_type: inferred high-level type (numeric, categorical, datetime, boolean, text)
      - nullable: whether the column contains nulls
      - null_pct: percentage of null values
      - unique_count: number of unique values
      - sample_values: up to 5 representative non-null values
      - stats: (only for numeric) min, max, mean, median, std
    """
    schema = []

    for col in df.columns:
        series = df[col]
        desc = {
            "name": col,
            "dtype": str(series.dtype),
            "nullable": bool(series.isnull().any()),
            "null_pct": round(float(series.isnull().mean() * 100), 1),
            "unique_count": int(series.nunique()),
        }

        # Infer semantic type
        if pd.api.types.is_bool_dtype(series):
            desc["semantic_type"] = "boolean"
        elif pd.api.types.is_numeric_dtype(series):
            desc["semantic_type"] = "numeric"
            desc["stats"] = {
                "min": _safe_val(series.min()),
                "max": _safe_val(series.max()),
                "mean": _safe_val(series.mean()),
                "median": _safe_val(series.median()),
                "std": _safe_val(series.std()),
            }
        elif pd.api.types.is_datetime64_any_dtype(series):
            desc["semantic_type"] = "datetime"
        else:
            # Try parsing as date
            try:
                parsed = pd.to_datetime(series.dropna().head(20), errors="coerce")
                if parsed.notna().mean() > 0.8:
                    desc["semantic_type"] = "datetime"
                elif series.nunique() < len(series) * 0.5 and series.nunique() < 100:
                    desc["semantic_type"] = "categorical"
                else:
                    desc["semantic_type"] = "text"
            except Exception:
                if series.nunique() < len(series) * 0.5 and series.nunique() < 100:
                    desc["semantic_type"] = "categorical"
                else:
                    desc["semantic_type"] = "text"

        # Sample values (up to 5 unique non-null)
        samples = series.dropna().unique()
        desc["sample_values"] = [_safe_val(v) for v in samples[:5]]

        schema.append(desc)

    return schema


def schema_to_prompt(schema: list[dict]) -> str:
    """
    Convert the schema into a compact, Gemini-optimised prompt fragment.
    """
    lines = ["Dataset Schema:", f"Total columns: {len(schema)}", ""]

    for col in schema:
        header = f"• {col['name']} ({col['semantic_type']}, dtype={col['dtype']})"
        details = []
        details.append(f"  Nulls: {col['null_pct']}% | Unique: {col['unique_count']}")

        if "stats" in col:
            s = col["stats"]
            details.append(
                f"  Range: [{s['min']} → {s['max']}], "
                f"Mean: {s['mean']}, Median: {s['median']}, Std: {s['std']}"
            )

        if col["sample_values"]:
            samples_str = ", ".join(str(v) for v in col["sample_values"][:5])
            details.append(f"  Samples: [{samples_str}]")

        lines.append(header)
        lines.extend(details)

    return "\n".join(lines)


def _safe_val(v):
    """Convert numpy/pandas types to JSON-safe Python types."""
    if v is None or (isinstance(v, float) and np.isnan(v)):
        return None
    if isinstance(v, (np.integer,)):
        return int(v)
    if isinstance(v, (np.floating,)):
        return round(float(v), 4)
    if isinstance(v, (np.bool_,)):
        return bool(v)
    if isinstance(v, pd.Timestamp):
        return v.isoformat()
    return str(v)


# ── Standalone CLI ──────────────────────────────────────────────────
if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python schema_mapper.py <path_to_csv>")
        sys.exit(1)

    filepath = sys.argv[1]
    df = pd.read_csv(filepath)
    schema = generate_schema(df)

    print("═══ Schema JSON ═══")
    print(json.dumps(schema, indent=2, default=str))
    print("\n═══ Gemini Prompt Fragment ═══")
    print(schema_to_prompt(schema))
