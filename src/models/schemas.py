"""Pydantic schemas for Alerts and Incidents."""
from datetime import datetime
from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field
import uuid


class NormalizedAlert(BaseModel):
    """
    Normalized alert model after ingestion and processing.

    This schema is aligned with the CSV data in
    `data/synthetic_alarms_normalized_*.csv`.
    """

    # Core identifiers
    id: str = Field(
        default_factory=lambda: str(uuid.uuid4()),
        description="Internal unique alert identifier",
    )
    alert_id: str = Field(
        ...,
        alias="alertId",
        description="External alert identifier (e.g., 'RouterAlert-699')",
    )

    # Time
    timestamp: datetime = Field(..., description="Alert timestamp")

    # Normalized fields used by detection/correlation
    source: str = Field(
        ...,
        description="Logical source of the alert (mapped from deviceId)",
    )
    metric: str = Field(
        ...,
        description="Metric or alarm type (mapped from alarmName)",
    )

    # Severity
    severity_level: str = Field(
        ...,
        description="Severity label from source system (e.g., 'Critical', 'Major', 'Warning')",
    )
    severity: int = Field(
        ...,
        ge=1,
        le=10,
        description="Normalized severity score (1-10), derived from severity_level",
    )

    # Descriptive fields
    name: str = Field(..., description="Alarm name (alarmName)")
    description: Optional[str] = Field(None, description="Alert description")
    status: str = Field(..., description="Current status (e.g., Investigating, Closed)")
    category: str = Field(..., description="Category (e.g., Router, Server, Gateway)")
    technology: Optional[str] = Field(
        None, description="Technology (e.g., MPLS, 5G, GPON)"
    )

    # Device information
    device_ip_address: str = Field(..., alias="deviceIpAddress")
    device_id: str = Field(..., alias="deviceId")
    device_manufacturer: Optional[str] = Field(
        None, alias="deviceManufacturer", description="Device vendor/manufacturer"
    )

    # Location
    location_city: Optional[str] = Field(None, alias="locationCity")
    location_building: Optional[str] = Field(None, alias="locationBuilding")
    location_floor: Optional[str] = Field(None, alias="locationFloor")
    location_rack: Optional[str] = Field(None, alias="locationRack")

    # Ownership / workflow
    assigned_team: Optional[str] = Field(None, alias="assignedTeam")
    assigned_owner: Optional[str] = Field(None, alias="assignedOwner")

    # Flags
    acknowledged: bool = Field(..., description="Whether the alert has been acknowledged")
    service_affecting: bool = Field(
        ..., alias="serviceAffecting", description="Whether the alert is service affecting"
    )
    is_escalated: bool = Field(..., alias="isEscalated")

    # Business context
    customer_name: Optional[str] = Field(None, alias="customerName")
    source_system: Optional[str] = Field(
        None,
        alias="source",
        description="Upstream source system (e.g., Syslog, CloudWatch, ITSM Integration)",
    )

    class Config:
        populate_by_name = True
        json_schema_extra = {
            "example": {
                "id": "3d45eea61c0628",
                "alertId": "RouterAlert-699",
                "timestamp": "2025-12-15T15:48:50.686Z",
                "alarmName": "Connection Lost",
                "description": "Device RTRHHM7BB45 connection lost",
                "severity": "Critical",
                "status": "Investigating",
                "category": "Router",
                "technology": "MPLS",
                "deviceIpAddress": "141.1.67.141",
                "deviceId": "RTRHHM7BB45",
                "deviceManufacturer": "MikroTik",
                "locationCity": "Mumbai",
                "locationBuilding": "Data Center 1",
                "locationFloor": "Floor 10",
                "locationRack": "Rack-45",
                "assignedTeam": "Database Admin",
                "assignedOwner": "Mike Johnson",
                "acknowledged": True,
                "serviceAffecting": False,
                "isEscalated": False,
                "customerName": "Retail Chain",
                "source": "Syslog",
                # Derived/normalized fields:
                "source_system": "Syslog",
                "source": "RTRHHM7BB45",
                "metric": "Connection Lost",
                "severity_level": "Critical",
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

