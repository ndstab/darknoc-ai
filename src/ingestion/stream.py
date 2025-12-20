"""Alert stream generator from data files."""
import os
from pathlib import Path
from typing import Iterator, Dict, Any
import pandas as pd
from src.core.config import settings
from src.core.logging import logger


def generate_stream(data_file: str = None) -> Iterator[Dict[str, Any]]:
    """
    Generate a stream of alerts from the data file.

    Supports both CSV and Excel, but defaults to the synthetic alerts CSV:
    `data/synthetic-alerts-*.csv`.

    Args:
        data_file: Optional path to data file (defaults to config)

    Yields:
        Dictionary representing a raw alert row.
    """
    # Default to the synthetic alerts CSV file
    if data_file is None:
        # Find the most recent synthetic alerts file in data directory
        project_root = Path(__file__).parent.parent.parent
        data_dir = project_root / "data"
        if data_dir.exists():
            csv_files = [f for f in data_dir.glob("synthetic-alerts-*.csv")]
            if csv_files:
                # Use the most recent file (by filename, which includes timestamp)
                csv_files.sort(reverse=True)
                file_path = str(csv_files[0])
            else:
                # Fallback to default filename
                file_path = str(data_dir / "synthetic-alerts-1765991868096.csv")
        else:
            # Fallback if data directory doesn't exist
            file_path = "data/synthetic-alerts-1765991868096.csv"
    else:
        file_path = data_file

    try:
        _, ext = os.path.splitext(file_path.lower())

        if ext == ".csv":
            df = pd.read_csv(file_path)
        else:
            df = pd.read_excel(file_path)

        # Ensure timestamp column exists and is datetime
        # New CSV uses 'occurred_at' instead of 'timestamp'
        timestamp_col = "occurred_at" if "occurred_at" in df.columns else "timestamp"
        if timestamp_col in df.columns and df[timestamp_col].dtype == "object":
            df[timestamp_col] = pd.to_datetime(df[timestamp_col], errors="coerce")

        # Sort by timestamp if present
        if timestamp_col in df.columns:
            df = df.sort_values(timestamp_col)

        logger.info(f"Loading {len(df)} alerts from {file_path}")

        for _, row in df.iterrows():
            # Yield the row as-is (dict)
            yield dict(row)

    except Exception as e:
        logger.error(f"Error generating alert stream: {e}")
        # Fallback: yield empty stream
        return

