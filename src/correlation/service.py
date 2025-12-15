"""Correlation engine for grouping alerts based on time and topology."""
from datetime import datetime, timedelta
from typing import List, Set, Dict
import networkx as nx
from src.models.schemas import NormalizedAlert
from src.core.config import settings
from src.core.logging import logger
from src.mocks.generator import get_mock_topology


class CorrelationService:
    """Service for correlating and grouping alerts."""
    
    def __init__(self, correlation_window_minutes: int = None):
        """
        Initialize the correlation service.
        
        Args:
            correlation_window_minutes: Time window for correlation (defaults to config)
        """
        self.correlation_window = timedelta(
            minutes=correlation_window_minutes or settings.correlation_window_minutes
        )
        self.topology = get_mock_topology()
    
    def group_alerts(self, buffer: List[NormalizedAlert]) -> List[List[NormalizedAlert]]:
        """
        Group alerts that share a source OR are connected in topology 
        AND occur within the correlation window.
        
        Args:
            buffer: List of alerts to group
            
        Returns:
            List of alert groups (each group is a list of NormalizedAlert)
        """
        if not buffer:
            return []
        
        # Sort alerts by timestamp
        sorted_alerts = sorted(buffer, key=lambda a: a.timestamp)
        
        groups: List[List[NormalizedAlert]] = []
        processed: Set[str] = set()
        
        for alert in sorted_alerts:
            if alert.id in processed:
                continue
            
            # Start a new group with this alert
            group = [alert]
            processed.add(alert.id)
            
            # Find all related alerts within the correlation window
            window_end = alert.timestamp + self.correlation_window
            
            for other_alert in sorted_alerts:
                if other_alert.id in processed:
                    continue
                
                if other_alert.timestamp > window_end:
                    break
                
                # Check if alerts are related:
                # 1. Same source, OR
                # 2. Connected in topology
                if self._are_alerts_related(alert, other_alert):
                    group.append(other_alert)
                    processed.add(other_alert.id)
                    # Extend window if needed
                    if other_alert.timestamp + self.correlation_window > window_end:
                        window_end = other_alert.timestamp + self.correlation_window
            
            if group:
                groups.append(group)
                logger.info(
                    f"Created alert group with {len(group)} alerts "
                    f"(time range: {group[0].timestamp} to {group[-1].timestamp})"
                )
        
        return groups
    
    def _are_alerts_related(self, alert1: NormalizedAlert, alert2: NormalizedAlert) -> bool:
        """
        Check if two alerts are related based on source or topology.
        
        Args:
            alert1: First alert
            alert2: Second alert
            
        Returns:
            True if alerts are related
        """
        # Same source
        if alert1.source == alert2.source:
            return True
        
        # Connected in topology
        if self.topology.has_node(alert1.source) and self.topology.has_node(alert2.source):
            # Check if there's a path between the sources
            try:
                if nx.has_path(self.topology, alert1.source, alert2.source):
                    return True
            except Exception:
                pass
        
        return False

