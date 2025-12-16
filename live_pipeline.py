"""
Live pipeline runner to stream alerts from the CSV and see grouping in real time.

This uses:
- src.mocks.generator.generate_stream  -> reads CSV rows
- src.ingestion.normalizer.normalize_alert -> maps rows to NormalizedAlert
- src.detection.DetectionService      -> deduplication
- src.correlation.CorrelationService  -> grouping using data-driven topology

Run with:
    source env/bin/activate
    python live_pipeline.py
"""
import time
from datetime import datetime
from typing import List

from src.mocks.generator import generate_stream
from src.ingestion.normalizer import normalize_alert
from src.detection.service import DetectionService
from src.correlation.service import CorrelationService
from src.models.schemas import NormalizedAlert
from src.core.logging import logger


def run_live_pipeline(
    max_alerts: int = 200,
    sleep_seconds: float = 0,
) -> None:
    """
    Stream alerts from the data file, run detection + correlation,
    and print grouping info as it evolves.
    """
    detection = DetectionService()
    correlation = CorrelationService()

    processed: List[NormalizedAlert] = []
    alert_count = 0

    logger.info(
        f"Starting live pipeline run (max_alerts={max_alerts}, sleep={sleep_seconds}s)"
    )

    for raw in generate_stream():
        if alert_count >= max_alerts:
            break

        normalized = normalize_alert(raw)
        if not normalized:
            continue

        alert_count += 1
        is_dup, alert = detection.process_alert(normalized)

        if is_dup:
            print(
                f"[{alert.timestamp}] DUPLICATE "
                f"{alert.alert_id} | {alert.source}/{alert.metric} | "
                f"severity={alert.severity_level}"
            )
        else:
            processed.append(alert)
            print(
                f"[{alert.timestamp}] NEW       "
                f"{alert.alert_id} | {alert.source}/{alert.metric} | "
                f"severity={alert.severity_level}"
            )

            # Re-run correlation on all non-duplicate alerts seen so far
            groups = correlation.group_alerts(processed)
            print(f"  -> active groups: {len(groups)}")

            # Show a short summary of the last group that contains this alert
            for g_idx, group in enumerate(groups, 1):
                if any(a.id == alert.id for a in group):
                    sources = {a.source for a in group}
                    metrics = {a.metric for a in group}
                    sev_max = max(a.severity for a in group)
                    print(
                        f"     group#{g_idx}: size={len(group)}, "
                        f"sources={list(sources)}, metrics={list(metrics)}, "
                        f"max_severity={sev_max}"
                    )
                    break

        # Simulate real-time streaming
        if sleep_seconds > 0:
            time.sleep(sleep_seconds)

    logger.info(
        f"Live pipeline finished: processed={len(processed)} alerts "
        f"(total seen={alert_count})"
    )


if __name__ == "__main__":
    print("=" * 80)
    print("Dark NOC - Live Pipeline Runner")
    print("=" * 80)
    print(f"Start time: {datetime.now().isoformat()}")
    run_live_pipeline()
    print("=" * 80)
    print("Done.")
    print("=" * 80)


