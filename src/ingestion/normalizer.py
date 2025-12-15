"""Alert normalization logic."""
from datetime import datetime
from typing import Dict, Any, Optional
from src.models.schemas import NormalizedAlert
from src.core.logging import logger


def normalize_alert(raw_alert: Dict[str, Any]) -> Optional[NormalizedAlert]:
    """
    Normalize a raw alert into a NormalizedAlert.
    
    Maps the data schema to the NormalizedAlert model:
    - source: resource (e.g., 'node-01')
    - metric: alert_name (e.g., 'CPUHigh')
    - value: value
    - severity: severity_score
    - timestamp: timestamp
    """
    try:
        # Parse timestamp if it's a string
        timestamp = raw_alert.get('timestamp')
        if isinstance(timestamp, str):
            timestamp = datetime.fromisoformat(timestamp.replace('Z', '+00:00'))
        elif not isinstance(timestamp, datetime):
            timestamp = datetime.now()
        
        # Map fields from data schema to NormalizedAlert
        normalized = NormalizedAlert(
            id=raw_alert.get('alert_id', ''),
            source=raw_alert.get('resource', ''),
            metric=raw_alert.get('alert_name', ''),
            value=raw_alert.get('value'),
            severity=int(raw_alert.get('severity_score', 1)),
            timestamp=timestamp,
            alert_name=raw_alert.get('alert_name', ''),
            service=raw_alert.get('service', ''),
            resource=raw_alert.get('resource', ''),
            env=raw_alert.get('env', ''),
            region=raw_alert.get('region', ''),
            description=raw_alert.get('description')
        )
        
        return normalized
    except Exception as e:
        logger.error(f"Failed to normalize alert: {e}")
        return None

