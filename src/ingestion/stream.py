"""Alert stream generator from data files."""
import os
import json
from pathlib import Path
from typing import Iterator, Dict, Any, Optional
import pandas as pd
from src.core.config import settings
from src.core.logging import logger


def generate_stream(data_file: str = None) -> Iterator[Dict[str, Any]]:
    """
    Generate a stream of alerts from the data file.

    Supports multiple formats:
    - CSV files (.csv)
    - Excel files (.xlsx, .xls)
    - JSON files (.json) - array of objects
    - JSONL files (.jsonl) - one JSON object per line

    Defaults to finding the latest synthetic-alerts CSV or sample_alarms JSONL.

    Args:
        data_file: Optional path to data file (defaults to config)

    Yields:
        Dictionary representing a raw alert/alarm.
    """
    if data_file is None:
        project_root = Path(__file__).parent.parent.parent
        data_dir = project_root / "data"
        darknoc_demo_dir = project_root / "darknoc-demo" / "alarms"
        
        # Try to find data files in priority order
        file_path = None
        
        # 1. Check for CSV files in data/
        if data_dir.exists():
            csv_files = [f for f in data_dir.glob("synthetic-alerts-*.csv")]
            if csv_files:
                csv_files.sort(reverse=True)
                file_path = str(csv_files[0])
        
        # 2. Check for JSONL files in darknoc-demo/alarms/
        if not file_path and darknoc_demo_dir.exists():
            jsonl_files = [f for f in darknoc_demo_dir.glob("*.jsonl")]
            if jsonl_files:
                jsonl_files.sort(reverse=True)
                file_path = str(jsonl_files[0])
        
        # 3. Fallback to default
        if not file_path:
            file_path = str(darknoc_demo_dir / "sample_alarms_50.jsonl") if darknoc_demo_dir.exists() else "alarms/sample_alarms_50.jsonl"
    else:
        file_path = data_file

    try:
        _, ext = os.path.splitext(file_path.lower())
        
        # Handle JSONL files (one JSON object per line)
        if ext == ".jsonl":
            logger.info(f"Loading JSONL file: {file_path}")
            count = 0
            with open(file_path, 'r', encoding='utf-8') as f:
                for line_num, line in enumerate(f, 1):
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        alert = json.loads(line)
                        count += 1
                        yield alert
                    except json.JSONDecodeError as e:
                        logger.warning(f"Skipping invalid JSON on line {line_num}: {e}")
                        continue
            logger.info(f"Loaded {count} alerts from JSONL file")
            return
        
        # Handle JSON files (array of objects or single object)
        elif ext == ".json":
            logger.info(f"Loading JSON file: {file_path}")
            with open(file_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            
            # Handle array of objects
            if isinstance(data, list):
                logger.info(f"Loading {len(data)} alerts from JSON array")
                for alert in data:
                    yield alert
            # Handle single object
            elif isinstance(data, dict):
                logger.info("Loading single alert from JSON object")
                yield data
            else:
                logger.error(f"JSON file must contain an object or array of objects, got {type(data)}")
                return
        
        # Handle CSV files
        elif ext == ".csv":
            df = pd.read_csv(file_path)
            timestamp_col = "occurred_at" if "occurred_at" in df.columns else "timestamp"
            if timestamp_col in df.columns and df[timestamp_col].dtype == "object":
                df[timestamp_col] = pd.to_datetime(df[timestamp_col], errors="coerce")
            
            if timestamp_col in df.columns:
                df = df.sort_values(timestamp_col)
            
            logger.info(f"Loading {len(df)} alerts from CSV file")
            for _, row in df.iterrows():
                yield dict(row)
        
        # Handle Excel files
        elif ext in [".xlsx", ".xls"]:
            df = pd.read_excel(file_path)
            timestamp_col = "occurred_at" if "occurred_at" in df.columns else "timestamp"
            if timestamp_col in df.columns and df[timestamp_col].dtype == "object":
                df[timestamp_col] = pd.to_datetime(df[timestamp_col], errors="coerce")
            
            if timestamp_col in df.columns:
                df = df.sort_values(timestamp_col)
            
            logger.info(f"Loading {len(df)} alerts from Excel file")
            for _, row in df.iterrows():
                yield dict(row)
        
        else:
            logger.error(f"Unsupported file format: {ext}. Supported: .csv, .xlsx, .xls, .json, .jsonl")
            return

    except FileNotFoundError:
        logger.error(f"File not found: {file_path}")
        return
    except Exception as e:
        logger.error(f"Error generating alert stream from {file_path}: {e}")
        return

