"""Pydantic schemas for Alerts and Incidents."""
from datetime import datetime
from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field
import uuid


class NormalizedAlert(BaseModel):
    """
    Normalized alert model after ingestion and processing.

    This schema is aligned with the new CSV data structure in
    `data/synthetic-alerts-*.csv`.
    """

    # Core identifiers
    id: str = Field(
        ...,
        description="Alert identifier from CSV",
    )
    alert_id: str = Field(
        ...,
        alias="alertId",
        description="Alert identifier (same as id)",
    )

    # Time
    timestamp: datetime = Field(..., description="Alert timestamp (mapped from occurred_at)")

    # Action type
    action: str = Field(
        ...,
        description="Alert action: trigger, update, or resolve",
    )

    # Deduplication key
    dedup_key: str = Field(
        ...,
        description="Deduplication key for grouping similar alerts",
    )

    # Normalized fields used by detection/correlation
    source: str = Field(
        ...,
        description="Source system/service (e.g., cache-redis, database-cluster)",
    )
    metric: str = Field(
        ...,
        description="Metric or alert type (mapped from summary)",
    )

    # Severity
    severity_level: str = Field(
        ...,
        description="Severity label (critical, error, warning, info)",
    )
    severity: int = Field(
        ...,
        ge=1,
        le=10,
        description="Normalized severity score (1-10), derived from severity_level",
    )

    # Descriptive fields
    summary: str = Field(..., description="Alert summary/description")
    name: str = Field(..., description="Alert name (same as summary)")
    description: Optional[str] = Field(None, description="Alert description (same as summary)")
    status: str = Field(default="Open", description="Current status (derived from action)")

    # Grouping and classification
    group: str = Field(..., description="Group category (e.g., security, database, infrastructure)")
    class_type: str = Field(..., alias="class", description="Class type (e.g., security, availability, performance, capacity, compliance)")
    entity: str = Field(..., description="Entity name (e.g., cache-redis-4, database-cluster-10)")
    tenant: str = Field(..., description="Tenant name (e.g., oscorp, wayne-enterprises)")
    env: str = Field(..., description="Environment (dev, prod, staging)")

    # Topology and location
    topology_node: Optional[str] = Field(None, description="Topology node identifier")
    region: Optional[str] = Field(None, description="Geographic region (e.g., us-east-1, ap-south-1)")

    # Tags
    tags: Optional[str] = Field(None, description="Semicolon-separated tags")

    # Metric information
    metric_value: Optional[float] = Field(None, description="Metric value")
    metric_threshold: Optional[float] = Field(None, description="Metric threshold")

    # Legacy fields for backward compatibility (optional)
    category: Optional[str] = Field(None, description="Category (mapped from group for compatibility)")
    technology: Optional[str] = Field(None, description="Technology (not in new schema, kept for compatibility)")
    device_id: Optional[str] = Field(None, alias="deviceId", description="Device identifier (mapped from entity for compatibility)")
    site_id: Optional[str] = Field(None, alias="siteId", description="Site identifier (not in new schema)")
    customer_name: Optional[str] = Field(None, alias="customerName", description="Customer name (mapped from tenant for compatibility)")

    class Config:
        populate_by_name = True
        json_schema_extra = {
            "example": {
                "id": "alert-1765991866473-1343-237hxahp4",
                "alertId": "alert-1765991866473-1343-237hxahp4",
                "timestamp": "2025-12-17T17:17:46.530Z",
                "action": "update",
                "dedup_key": "cache-redis-security-2",
                "source": "cache-redis",
                "metric": "Potential DDoS attack",
                "severity_level": "critical",
                "severity": 10,
                "summary": "Potential DDoS attack",
                "name": "Potential DDoS attack",
                "status": "Open",
                "group": "security",
                "class": "security",
                "entity": "cache-redis-4",
                "tenant": "oscorp",
                "env": "dev",
                "topology_node": "node-5",
                "region": "ap-south-1",
                "tags": "security;security;critical",
                "metric_value": 21.0,
                "metric_threshold": 83.0,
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

    # Optional aggregate fields derived from alerts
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

