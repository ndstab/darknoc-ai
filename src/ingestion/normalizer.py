"""Alert normalization logic."""
from datetime import datetime
from typing import Dict, Any, Optional

from src.models.schemas import NormalizedAlert
from src.core.logging import logger


_SEVERITY_MAP = {
    "critical": 10,
    "major": 8,
    "minor": 5,
    "warning": 3,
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


def _map_severity_level(level: Any) -> int:
    """Map severity label (Critical/Major/Warning/...) to numeric score."""
    if not isinstance(level, str):
        return 1
    key = level.strip().lower()
    return _SEVERITY_MAP.get(key, 1)


def normalize_alert(raw_alert: Dict[str, Any]) -> Optional[NormalizedAlert]:
    """
    Normalize a raw alert into a NormalizedAlert.

    Expected raw schema (from CSV):
    - id
    - alertId
    - timestamp
    - alarmName
    - description
    - severity
    - status
    - category
    - technology
    - deviceIpAddress
    - deviceId
    - deviceManufacturer
    - locationCity
    - locationBuilding
    - locationFloor
    - locationRack
    - assignedTeam
    - assignedOwner
    - acknowledged
    - serviceAffecting
    - isEscalated
    - customerName
    - source
    """
    try:
        timestamp = _parse_timestamp(raw_alert.get("timestamp"))

        severity_level = raw_alert.get("severity") or "Info"
        severity_score = _map_severity_level(severity_level)

        alarm_name = raw_alert.get("alarmName") or ""
        device_id = raw_alert.get("deviceId") or ""

        normalized = NormalizedAlert(
            # Core IDs/time
            id=str(raw_alert.get("id") or ""),
            alertId=str(raw_alert.get("alertId") or ""),
            timestamp=timestamp,
            # Detection/correlation keys
            source=raw_alert.get("source") or "",
            metric=alarm_name,
            # Severity
            severity_level=str(severity_level),
            severity=severity_score,
            # Descriptive
            name=alarm_name,
            description=raw_alert.get("description"),
            status=raw_alert.get("status") or "",
            category=raw_alert.get("category") or "",
            technology=raw_alert.get("technology"),
            # Device
            deviceIpAddress=str(raw_alert.get("deviceIpAddress") or ""),
            deviceId=device_id,
            deviceManufacturer=raw_alert.get("deviceManufacturer"),
            # Location
            locationCity=raw_alert.get("locationCity"),
            locationBuilding=raw_alert.get("locationBuilding"),
            locationFloor=raw_alert.get("locationFloor"),
            locationRack=raw_alert.get("locationRack"),
            # Ownership
            assignedTeam=raw_alert.get("assignedTeam"),
            assignedOwner=raw_alert.get("assignedOwner"),
            # Flags
            acknowledged=_to_bool(raw_alert.get("acknowledged")),
            serviceAffecting=_to_bool(raw_alert.get("serviceAffecting")),
            isEscalated=_to_bool(raw_alert.get("isEscalated")),
            # Business context
            customerName=raw_alert.get("customerName"),
        )

        return normalized
    except Exception as e:
        logger.error(f"Failed to normalize alert: {e} | raw={raw_alert}")
        return None

