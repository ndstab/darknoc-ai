"""Pydantic schemas for Alerts and Incidents."""
from datetime import datetime
from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field
import uuid


class RawAlarm(BaseModel):
    """
    Raw alarm schema matching darknoc.alarm.v1 format.
    This is the incoming alarm format from the ingestion pipeline.
    """
    schema_version: str = Field(..., description="Schema version (e.g., darknoc.alarm.v1)")
    event_type: str = Field(..., description="Event type (e.g., ALARM)")
    event_id: str = Field(..., description="Unique event identifier (UUID)")
    event_time: datetime = Field(..., description="Event timestamp")
    ingest_time: datetime = Field(..., description="Ingestion timestamp")
    
    source: Dict[str, Any] = Field(..., description="Source information: {system, vendor, collector_id}")
    tenant: Dict[str, Any] = Field(..., description="Tenant information: {enterprise_id, enterprise_name, site_id, site_name}")
    severity: Dict[str, Any] = Field(..., description="Severity: {level, score, confidence}")
    state: Dict[str, Any] = Field(..., description="State: {status, first_seen, last_seen, occurrence_count}")
    alarm: Dict[str, Any] = Field(..., description="Alarm details: {alarm_code, alarm_family, title, description, probable_symptom}")
    ci_refs: List[Dict[str, Any]] = Field(default_factory=list, description="CI references: [{ci_type, ci_id, resolver_keys, role}]")
    topology_hints: Dict[str, Any] = Field(default_factory=dict, description="Topology hints: {physical, domain, service}")
    normalized_evidence: Dict[str, Any] = Field(default_factory=dict, description="Normalized evidence: {kpis, dimensions, attributes}")
    raw: Dict[str, Any] = Field(default_factory=dict, description="Raw payload: {format, payload}")
    dedupe: Dict[str, Any] = Field(default_factory=dict, description="Deduplication info: {fingerprint, grouping_keys}")


class NormalizedAlert(BaseModel):
    """
    Normalized alert model after ingestion and processing.

    This schema supports both:
    1. New darknoc.alarm.v1 format (from darknoc-demo)
    2. Legacy CSV format (for backward compatibility)
    """

    # Core identifiers
    id: str = Field(..., description="Alert identifier (event_id or legacy id)")
    alert_id: str = Field(..., alias="alertId", description="Alert identifier (same as id)")
    event_id: Optional[str] = Field(None, description="Event ID from darknoc.alarm.v1 format")

    # Timestamps
    timestamp: datetime = Field(..., description="Alert timestamp (event_time or occurred_at)")
    ingest_time: Optional[datetime] = Field(None, description="Ingestion timestamp")

    # Status and action
    action: str = Field(default="trigger", description="Alert action: trigger, update, or resolve")
    status: str = Field(default="FIRING", description="Current status (FIRING, RESOLVED, etc.)")

    # Deduplication
    dedup_key: Optional[str] = Field(None, description="Deduplication key for grouping similar alerts")
    dedupe_fingerprint: Optional[str] = Field(None, description="Deduplication fingerprint from darknoc format")
    dedupe_grouping_keys: Optional[List[str]] = Field(None, description="Grouping keys for deduplication")

    # Source information
    source: str = Field(..., description="Source system/service (e.g., prometheus, syslog, controller)")
    source_system: Optional[str] = Field(None, description="Source system from darknoc format")
    source_vendor: Optional[str] = Field(None, description="Source vendor from darknoc format")
    source_collector_id: Optional[str] = Field(None, description="Collector ID from darknoc format")

    # Alarm details
    metric: str = Field(..., description="Metric or alert type (alarm_code or summary)")
    alarm_code: Optional[str] = Field(None, description="Alarm code from darknoc format")
    alarm_family: Optional[str] = Field(None, description="Alarm family (SERVICE, CORE, RAN, etc.)")
    summary: str = Field(..., description="Alert summary/description (title or summary)")
    name: str = Field(..., description="Alert name (same as summary)")
    description: Optional[str] = Field(None, description="Alert description")
    probable_symptom: Optional[str] = Field(None, description="Probable symptom from darknoc format")

    # Severity
    severity_level: str = Field(..., description="Severity label (CRITICAL, MAJOR, MINOR, WARNING, INFO)")
    severity: int = Field(..., ge=1, le=10, description="Normalized severity score (1-10)")
    severity_score: Optional[float] = Field(None, description="Severity score from darknoc format (0-1)")
    severity_confidence: Optional[float] = Field(None, description="Severity confidence from darknoc format")

    # Tenant and environment
    tenant: str = Field(..., description="Tenant name (enterprise_id or tenant)")
    tenant_enterprise_id: Optional[str] = Field(None, description="Enterprise ID from darknoc format")
    tenant_enterprise_name: Optional[str] = Field(None, description="Enterprise name from darknoc format")
    site_id: Optional[str] = Field(None, description="Site ID from darknoc format")
    site_name: Optional[str] = Field(None, description="Site name from darknoc format")
    env: Optional[str] = Field(None, description="Environment (dev, prod, staging)")

    # Entity and topology
    entity: str = Field(..., description="Entity name (primary CI or entity)")
    primary_ci_id: Optional[str] = Field(None, description="Primary CI ID from ci_refs")
    primary_ci_type: Optional[str] = Field(None, description="Primary CI type from ci_refs")
    ci_refs: Optional[List[Dict[str, Any]]] = Field(None, description="All CI references")
    topology_node: Optional[str] = Field(None, description="Topology node identifier (legacy)")
    topology_hints: Optional[Dict[str, Any]] = Field(None, description="Topology hints from darknoc format")

    # Grouping and classification
    group: Optional[str] = Field(None, description="Group category (e.g., security, database, infrastructure)")
    class_type: Optional[str] = Field(None, alias="class", description="Class type (legacy)")

    # Location
    region: Optional[str] = Field(None, description="Geographic region (e.g., us-east-1, ap-south-1)")

    # Metrics and evidence
    metric_value: Optional[float] = Field(None, description="Metric value")
    metric_threshold: Optional[float] = Field(None, description="Metric threshold")
    normalized_evidence: Optional[Dict[str, Any]] = Field(None, description="Normalized evidence from darknoc format")
    kpis: Optional[List[Dict[str, Any]]] = Field(None, description="KPIs from normalized_evidence")

    # Additional metadata
    tags: Optional[str] = Field(None, description="Semicolon-separated tags (legacy)")
    raw: Optional[Dict[str, Any]] = Field(None, description="Raw payload from darknoc format")
    
    # State information
    state_status: Optional[str] = Field(None, description="State status from darknoc format")
    first_seen: Optional[datetime] = Field(None, description="First seen timestamp")
    last_seen: Optional[datetime] = Field(None, description="Last seen timestamp")
    occurrence_count: Optional[int] = Field(None, description="Occurrence count")


    class Config:
        populate_by_name = True
        json_schema_extra = {
            "example": {
                "id": "d89854cc-499e-4b1e-9f32-0515bf0e0761",
                "alertId": "d89854cc-499e-4b1e-9f32-0515bf0e0761",
                "event_id": "d89854cc-499e-4b1e-9f32-0515bf0e0761",
                "timestamp": "2025-12-25T10:00:17.250000+05:30",
                "source": "prometheus",
                "metric": "DNN_UNREACHABLE",
                "alarm_code": "DNN_UNREACHABLE",
                "alarm_family": "SERVICE",
                "severity_level": "major",
                "severity": 8,
                "summary": "Dnn Unreachable",
                "name": "Dnn Unreachable",
                "status": "FIRING",
                "tenant": "ENT_TCS",
                "entity": "SVC:ENT_TCS:SITE_BLR_01:SLICE-B",
                "primary_ci_id": "SVC:ENT_TCS:SITE_BLR_01:SLICE-B",
                "primary_ci_type": "Service",
            }
        }


class Incident(BaseModel):
    """Incident model representing a correlated group of alerts."""

    id: str = Field(
        default_factory=lambda: str(uuid.uuid4()),
        description="Unique incident identifier",
    )
    alerts: List[NormalizedAlert] = Field(
        ..., description="List of correlated alerts"
    )
    topology_graph: Dict[str, Any] = Field(
        ..., description="JSON representation of topology graph"
    )
    narrative: Optional[str] = Field(
        None, description="RCA narrative generated by LLM"
    )
    created_at: datetime = Field(
        default_factory=datetime.now, description="Incident creation timestamp"
    )

    max_severity: Optional[int] = Field(
        None, description="Maximum severity among alerts in the incident"
    )
    customers: Optional[List[str]] = Field(
        None, description="Unique customer names involved in this incident"
    )

    class Config:
        json_schema_extra = {
            "example": {
                "id": "inc-001",
                "alerts": [],
                "topology_graph": {},
                "narrative": "Mock RCA: Connection lost on RTRHHM7BB45 affecting Retail Chain.",
                "created_at": "2025-12-15T15:49:00.000Z",
                "max_severity": 10,
                "customers": ["Retail Chain"],
            }
        }

