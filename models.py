from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional, List
import uuid


@dataclass
class Alert:
    """Model representing a single alert."""
    alert_id: str
    timestamp: datetime
    alert_name: str
    service: str
    resource: str
    severity_score: float
    env: str
    region: str
    value: Optional[float]
    description: str


@dataclass
class Incident:
    """Model representing an enriched incident, outputted after grouping one or many alerts."""
    alert_id: str
    timestamp: datetime
    alert_name: str
    service: str
    resource: str
    severity_score: float
    env: str
    region: str
    value: Optional[float]
    description: str


@dataclass
class AlertGroup:
    """Internal model for grouping related alerts together."""
    group_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    alerts: List[Alert] = field(default_factory=list)
    start_time: Optional[datetime] = None
    end_time: Optional[datetime] = None
    confidence: float = 0.0

    def add_alert(self, alert: Alert):
        """Add an alert to the group and update timing information."""
        if not self.alerts:
            self.start_time = alert.timestamp
        self.alerts.append(alert)
        self.end_time = alert.timestamp

