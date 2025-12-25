"""Alert normalization logic."""
from datetime import datetime
from typing import Dict, Any, Optional
import math

from src.models.schemas import NormalizedAlert
from src.core.logging import logger


_SEVERITY_MAP = {
    "critical": 10,
    "error": 8,
    "major": 8,  
    "warning": 3,
    "minor": 5,  
    "info": 1,
}

# Map darknoc severity levels to normalized scores
_DARKNOC_SEVERITY_MAP = {
    "CRITICAL": 10,
    "MAJOR": 8,
    "MINOR": 5,
    "WARNING": 3,
    "INFO": 1,
}


def _parse_timestamp(value: Any) -> datetime:
    """Parse timestamp from CSV/JSON into a datetime."""
    if isinstance(value, datetime):
        return value
    if isinstance(value, str):
        try:
            return datetime.fromisoformat(value.replace("Z", "+00:00"))
        except Exception:
            logger.error(f"Failed to parse timestamp: {value}")
    return datetime.now()


def _to_float(value: Any) -> Optional[float]:
    """Convert CSV value to float."""
    if value is None:
        return None
    if isinstance(value, float):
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
    """Convert CSV value to string or None."""
    if value is None:
        return None
    if isinstance(value, float) and math.isnan(value):
        return None
    if isinstance(value, str):
        return value.strip() if value.strip() else None
    return str(value) if value else None


def _map_severity_level(level: Any) -> int:
    """Map severity label to numeric score."""
    if not isinstance(level, str):
        return 1
    key = level.strip().lower()
    return _SEVERITY_MAP.get(key, 1)


def _normalize_darknoc_alarm(raw_alarm: Dict[str, Any]) -> Optional[NormalizedAlert]:
    """
    Normalize a darknoc.alarm.v1 format alarm.
    
    Expected schema:
    - schema_version: "darknoc.alarm.v1"
    - event_type: "ALARM"
    - event_id: UUID
    - event_time, ingest_time: ISO timestamps
    - source: {system, vendor, collector_id}
    - tenant: {enterprise_id, enterprise_name, site_id, site_name}
    - severity: {level, score, confidence}
    - state: {status, first_seen, last_seen, occurrence_count}
    - alarm: {alarm_code, alarm_family, title, description, probable_symptom}
    - ci_refs: [{ci_type, ci_id, resolver_keys, role}]
    - topology_hints: {physical, domain, service}
    - normalized_evidence: {kpis, dimensions, attributes}
    - dedupe: {fingerprint, grouping_keys}
    """
    try:
        # Extract core fields
        event_id = str(raw_alarm.get("event_id", ""))
        event_time = _parse_timestamp(raw_alarm.get("event_time"))
        ingest_time = _parse_timestamp(raw_alarm.get("ingest_time")) if raw_alarm.get("ingest_time") else None
        
        # Source information
        source_dict = raw_alarm.get("source", {})
        source_system = source_dict.get("system", "") if isinstance(source_dict, dict) else ""
        source_vendor = source_dict.get("vendor", "") if isinstance(source_dict, dict) else ""
        source_collector_id = source_dict.get("collector_id", "") if isinstance(source_dict, dict) else ""
        source = source_system or source_vendor or "unknown"
        
        # Tenant information
        tenant_dict = raw_alarm.get("tenant", {})
        tenant_enterprise_id = tenant_dict.get("enterprise_id", "") if isinstance(tenant_dict, dict) else ""
        tenant_enterprise_name = tenant_dict.get("enterprise_name", "") if isinstance(tenant_dict, dict) else ""
        site_id = tenant_dict.get("site_id", "") if isinstance(tenant_dict, dict) else ""
        site_name = tenant_dict.get("site_name", "") if isinstance(tenant_dict, dict) else ""
        tenant = tenant_enterprise_id or "unknown"
        
        # Severity
        severity_dict = raw_alarm.get("severity", {})
        severity_level_raw = severity_dict.get("level", "INFO") if isinstance(severity_dict, dict) else "INFO"
        severity_level = severity_level_raw.upper()
        severity_score_raw = _to_float(severity_dict.get("score")) if isinstance(severity_dict, dict) else None
        severity_confidence = _to_float(severity_dict.get("confidence")) if isinstance(severity_dict, dict) else None
        severity = _DARKNOC_SEVERITY_MAP.get(severity_level, 1)
        
        # State
        state_dict = raw_alarm.get("state", {})
        state_status = state_dict.get("status", "FIRING") if isinstance(state_dict, dict) else "FIRING"
        first_seen = _parse_timestamp(state_dict.get("first_seen")) if isinstance(state_dict, dict) and state_dict.get("first_seen") else None
        last_seen = _parse_timestamp(state_dict.get("last_seen")) if isinstance(state_dict, dict) and state_dict.get("last_seen") else None
        occurrence_count = state_dict.get("occurrence_count") if isinstance(state_dict, dict) else None
        
        # Alarm details
        alarm_dict = raw_alarm.get("alarm", {})
        alarm_code = alarm_dict.get("alarm_code", "") if isinstance(alarm_dict, dict) else ""
        alarm_family = alarm_dict.get("alarm_family", "") if isinstance(alarm_dict, dict) else ""
        title = alarm_dict.get("title", "") if isinstance(alarm_dict, dict) else ""
        description = alarm_dict.get("description", "") if isinstance(alarm_dict, dict) else ""
        probable_symptom = alarm_dict.get("probable_symptom", "") if isinstance(alarm_dict, dict) else ""
        summary = title or description or alarm_code or "Unknown alarm"
        
        # CI references
        ci_refs = raw_alarm.get("ci_refs", [])
        primary_ci = None
        primary_ci_id = None
        primary_ci_type = None
        if ci_refs and isinstance(ci_refs, list) and len(ci_refs) > 0:
            primary_ci = next((c for c in ci_refs if c.get("role") == "PRIMARY"), ci_refs[0])
            if primary_ci:
                primary_ci_id = primary_ci.get("ci_id", "")
                primary_ci_type = primary_ci.get("ci_type", "")
        entity = primary_ci_id or alarm_code or "unknown"
        
        # Deduplication
        dedupe_dict = raw_alarm.get("dedupe", {})
        dedupe_fingerprint = dedupe_dict.get("fingerprint", "") if isinstance(dedupe_dict, dict) else ""
        dedupe_grouping_keys = dedupe_dict.get("grouping_keys", []) if isinstance(dedupe_dict, dict) else []
        dedup_key = dedupe_fingerprint or event_id
        
        # Topology hints
        topology_hints = raw_alarm.get("topology_hints", {})
        
        # Normalized evidence and KPIs
        normalized_evidence = raw_alarm.get("normalized_evidence", {})
        kpis = normalized_evidence.get("kpis", []) if isinstance(normalized_evidence, dict) else []
        
        # Extract metric value from KPIs if available
        metric_value = None
        metric_threshold = None
        if kpis and isinstance(kpis, list) and len(kpis) > 0:
            # Use first KPI value as metric value
            first_kpi = kpis[0]
            if isinstance(first_kpi, dict):
                metric_value = _to_float(first_kpi.get("value"))
        
        # Raw payload
        raw_payload = raw_alarm.get("raw", {})
        
        return NormalizedAlert(
            id=event_id,
            alertId=event_id,
            event_id=event_id,
            timestamp=event_time,
            ingest_time=ingest_time,
            action="trigger",  # Default for darknoc format
            status=state_status,
            dedup_key=dedup_key,
            dedupe_fingerprint=dedupe_fingerprint,
            dedupe_grouping_keys=dedupe_grouping_keys if dedupe_grouping_keys else None,
            source=source,
            source_system=source_system or None,
            source_vendor=source_vendor or None,
            source_collector_id=source_collector_id or None,
            metric=alarm_code or summary,
            alarm_code=alarm_code or None,
            alarm_family=alarm_family or None,
            summary=summary,
            name=title or summary,
            description=description or None,
            probable_symptom=probable_symptom or None,
            severity_level=severity_level.lower(),
            severity=severity,
            severity_score=severity_score_raw,
            severity_confidence=severity_confidence,
            tenant=tenant,
            tenant_enterprise_id=tenant_enterprise_id or None,
            tenant_enterprise_name=tenant_enterprise_name or None,
            site_id=site_id or None,
            site_name=site_name or None,
            entity=entity,
            primary_ci_id=primary_ci_id or None,
            primary_ci_type=primary_ci_type or None,
            ci_refs=ci_refs if ci_refs else None,
            topology_hints=topology_hints if topology_hints else None,
            metric_value=metric_value,
            metric_threshold=metric_threshold,
            normalized_evidence=normalized_evidence if normalized_evidence else None,
            kpis=kpis if kpis else None,
            raw=raw_payload if raw_payload else None,
            state_status=state_status,
            first_seen=first_seen,
            last_seen=last_seen,
            occurrence_count=occurrence_count,
            group=alarm_family or None,  # Use alarm_family as group
        )
    except Exception as e:
        logger.error(f"Failed to normalize darknoc alarm: {e} | raw={raw_alarm}")
        return None


def normalize_alert(raw_alert: Dict[str, Any]) -> Optional[NormalizedAlert]:
    """
    Normalize a raw alert into a NormalizedAlert.
    
    Supports two formats:
    1. darknoc.alarm.v1 format (new format from darknoc-demo)
    2. Legacy CSV format (for backward compatibility)
    
    Auto-detects format based on presence of schema_version or event_id fields.
    """
    try:
        # Check if this is the new darknoc.alarm.v1 format
        if raw_alert.get("schema_version") == "darknoc.alarm.v1" or raw_alert.get("event_id"):
            return _normalize_darknoc_alarm(raw_alert)
        
        # Legacy CSV format
        timestamp = _parse_timestamp(raw_alert.get("occurred_at"))

        severity_level = str(raw_alert.get("severity") or "info").lower()
        severity_score = _map_severity_level(severity_level)

        alert_id = str(raw_alert.get("id") or "")
        summary = str(raw_alert.get("summary") or "")
        source = str(raw_alert.get("source") or "")
        dedup_key = str(raw_alert.get("dedup_key") or "")
        action = str(raw_alert.get("action") or "trigger").lower()

        status_map = {
            "trigger": "Open",
            "update": "Investigating",
            "resolve": "Resolved",
        }
        status = status_map.get(action, "Open")

        group = str(raw_alert.get("group") or "")
        class_type = str(raw_alert.get("class") or "")

        entity = str(raw_alert.get("entity") or "")
        tenant = str(raw_alert.get("tenant") or "")
        env = str(raw_alert.get("env") or "")

        topology_node = _to_str_or_none(raw_alert.get("topology_node"))
        region = _to_str_or_none(raw_alert.get("region"))

        tags = _to_str_or_none(raw_alert.get("tags"))

        metric_value = _to_float(raw_alert.get("metric_value"))
        metric_threshold = _to_float(raw_alert.get("metric_threshold"))

        return NormalizedAlert(
            id=alert_id,
            alertId=alert_id,
            timestamp=timestamp,
            action=action,
            dedup_key=dedup_key,
            source=source,
            metric=summary,  
            severity_level=severity_level,
            severity=severity_score,
            summary=summary,
            name=summary,
            description=summary,
            status=status,
            group=group,
            class_type=class_type,
            entity=entity,
            tenant=tenant,
            env=env,
            topology_node=topology_node,
            region=region,
            tags=tags,
            metric_value=metric_value,
            metric_threshold=metric_threshold,
        )
    except Exception as e:
        logger.error(f"Failed to normalize alert: {e} | raw={raw_alert}")
        return None

