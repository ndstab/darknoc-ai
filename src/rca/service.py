"""RCA service with prompt templates and mock LLM caller."""
from typing import Dict, Any
from src.models.schemas import Incident
from src.core.logging import logger


class RCAService:
    """Service for generating Root Cause Analysis narratives."""
    
    def build_context(self, incident_group) -> str:
        """
        Format alerts into a readable context string.
        
        Args:
            incident_group: List of NormalizedAlert objects or Incident object
            
        Returns:
            Formatted context string
        """
        if isinstance(incident_group, Incident):
            alerts = incident_group.alerts
        else:
            alerts = incident_group
        
        if not alerts:
            return "No alerts in incident group."
        
        context_lines = [
            f"Incident Context ({len(alerts)} alerts):",
            "=" * 60
        ]
        
        for i, alert in enumerate(alerts, 1):
            context_lines.append(
                f"\nAlert {i}:"
                f"\n  ID: {alert.id}"
                f"\n  Source: {alert.source}"
                f"\n  Entity: {alert.entity}"
                f"\n  Metric: {alert.metric}"
                f"\n  Summary: {alert.summary}"
                f"\n  Metric Value: {alert.metric_value or 'N/A'}"
                f"\n  Metric Threshold: {alert.metric_threshold or 'N/A'}"
                f"\n  Severity: {alert.severity_level} ({alert.severity})"
                f"\n  Group: {alert.group}"
                f"\n  Class: {alert.class_type}"
                f"\n  Tenant: {alert.tenant}"
                f"\n  Environment: {alert.env}"
                f"\n  Region: {alert.region or 'N/A'}"
                f"\n  Topology Node: {alert.topology_node or 'N/A'}"
                f"\n  Action: {alert.action}"
                f"\n  Timestamp: {alert.timestamp}"
                f"\n  Description: {alert.description or 'N/A'}"
            )
        
        context_lines.append("\n" + "=" * 60)
        
        return "\n".join(context_lines)
    
    def generate_narrative(self, context: str) -> str:
        """
        Generate an RCA narrative from context.
        
        This is a stub function that would call an LLM (e.g., GPT-4).
        For now, returns a placeholder string.
        
        Args:
            context: Formatted context string
            
        Returns:
            RCA narrative string
        """
        logger.info("Generating RCA narrative (mock)")
        
        # Mock LLM response
        # In production, this would call an actual LLM API
        narrative = (
            "Mock RCA: Analysis of the incident indicates that multiple alerts "
            "were correlated based on time and topology. The root cause appears "
            "to be related to resource constraints in the affected components. "
            "Recommendation: Review resource allocation and scaling policies."
        )
        
        return narrative
    
    def process_incident(self, incident: Incident) -> Incident:
        """
        Process an incident to generate RCA narrative.
        
        Args:
            incident: Incident object
            
        Returns:
            Incident with narrative populated
        """
        context = self.build_context(incident)
        narrative = self.generate_narrative(context)
        
        incident.narrative = narrative
        logger.info(f"Generated narrative for incident {incident.id}")
        
        return incident

