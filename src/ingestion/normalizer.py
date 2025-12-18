"""Alert normalization logic."""
from datetime import datetime
from typing import Dict, Any, Optional
import math

from src.models.schemas import NormalizedAlert
from src.core.logging import logger


_SEVERITY_MAP = {
    "critical": 10,
    "error": 8,
    "major": 8,  # Legacy support
    "warning": 3,
    "minor": 5,  # Legacy support
    "info": 1,
}


def _parse_timestamp(value: Any) -> datetime:
    """Parse timestamp from CSV/JSON into a datetime."""
    if isinstance(value, datetime):
        return value
    if isinstance(value, str):
        # Handle ISO8601 with or without Z
        try:
            return datetime.fromisoformat(value.replace("Z", "+00:00"))
        except Exception:
            logger.error(f"Failed to parse timestamp: {value}")
    return datetime.now()


def _to_bool(value: Any) -> bool:
    """Convert CSV value to boolean."""
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    if isinstance(value, str):
        return value.strip().lower() in {"true", "1", "yes", "y"}
    return False


def _to_float(value: Any) -> Optional[float]:
    """Convert CSV value to float."""
    if value is None:
        return None
    if isinstance(value, float):
        # Check for NaN
        if math.isnan(value):
            return None
        return value
    if isinstance(value, int):
        return float(value)
    if isinstance(value, str):
        try:
            return float(value.strip())
        except (ValueError, AttributeError):
            return None
    return None


def _to_str_or_none(value: Any) -> Optional[str]:
    """Convert CSV value to string or None, handling NaN values."""
    if value is None:
        return None
    if isinstance(value, float) and math.isnan(value):
        return None
    if isinstance(value, str):
        return value.strip() if value.strip() else None
    return str(value) if value else None


def _map_severity_level(level: Any) -> int:
    """Map severity label (Critical/Major/Warning/...) to numeric score."""
    if not isinstance(level, str):
        return 1
    key = level.strip().lower()
    return _SEVERITY_MAP.get(key, 1)


def normalize_alert(raw_alert: Dict[str, Any]) -> Optional[NormalizedAlert]:
    """
    Normalize a raw alert into a NormalizedAlert.

    Expected raw schema (from synthetic-alerts CSV):
    - id (alert identifier)
    - action (trigger, update, resolve)
    - occurred_at (timestamp)
    - dedup_key (deduplication key)
    - severity (critical, error, warning, info)
    - summary (alert summary)
    - source (source system/service)
    - group (group category)
    - class (class type)
    - entity (entity name)
    - tenant (tenant name)
    - env (environment: dev, prod, staging)
    - topology_node (topology node identifier)
    - region (geographic region)
    - tags (semicolon-separated tags)
    - metric_value (metric value)
    - metric_threshold (metric threshold)
    """
    try:
        # Parse timestamp from occurred_at
        timestamp = _parse_timestamp(raw_alert.get("occurred_at"))

        # Map severity
        severity_level = str(raw_alert.get("severity") or "info").lower()
        severity_score = _map_severity_level(severity_level)

        # Core identifiers
        alert_id = str(raw_alert.get("id") or "")
        summary = str(raw_alert.get("summary") or "")
        source = str(raw_alert.get("source") or "")
        dedup_key = str(raw_alert.get("dedup_key") or "")
        action = str(raw_alert.get("action") or "trigger").lower()

        # Determine status from action
        status_map = {
            "trigger": "Open",
            "update": "Investigating",
            "resolve": "Resolved",
        }
        status = status_map.get(action, "Open")

        # Group and class
        group = str(raw_alert.get("group") or "")
        class_type = str(raw_alert.get("class") or "")

        # Entity and tenant
        entity = str(raw_alert.get("entity") or "")
        tenant = str(raw_alert.get("tenant") or "")
        env = str(raw_alert.get("env") or "")

        # Topology and location
        topology_node = _to_str_or_none(raw_alert.get("topology_node"))
        region = _to_str_or_none(raw_alert.get("region"))

        # Tags
        tags = _to_str_or_none(raw_alert.get("tags"))

        # Metric values
        metric_value = _to_float(raw_alert.get("metric_value"))
        metric_threshold = _to_float(raw_alert.get("metric_threshold"))

        normalized = NormalizedAlert(
            # Core IDs/time
            id=alert_id,
            alertId=alert_id,
            timestamp=timestamp,
            # Action
            action=action,
            # Deduplication
            dedup_key=dedup_key,
            # Detection/correlation keys
            source=source,
            metric=summary,  # Use summary as metric for detection
            # Severity
            severity_level=severity_level,
            severity=severity_score,
            # Descriptive
            summary=summary,
            name=summary,
            description=summary,
            status=status,
            # Grouping and classification
            group=group,
            class_type=class_type,
            entity=entity,
            tenant=tenant,
            env=env,
            # Topology and location
            topology_node=topology_node,
            region=region,
            # Tags
            tags=tags,
            # Metric information
            metric_value=metric_value,
            metric_threshold=metric_threshold,
            # Legacy fields for backward compatibility
            category=group,  # Map group to category for compatibility
            deviceId=entity,  # Map entity to deviceId for compatibility
            customerName=tenant,  # Map tenant to customerName for compatibility
        )

        return normalized
    except Exception as e:
        logger.error(f"Failed to normalize alert: {e} | raw={raw_alert}")
        return None

