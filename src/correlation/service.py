"""Correlation engine for grouping alerts based on multiple criteria."""
from datetime import datetime, timedelta
from typing import List, Set, Dict, Optional
import networkx as nx
from src.models.schemas import NormalizedAlert
from src.core.config import settings
from src.core.logging import logger
from src.mocks.generator import get_mock_topology


class CorrelationService:
    """Service for correlating and grouping alerts using multiple strategies."""
    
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
        Group alerts using multiple correlation strategies based on the new schema.
        
        Grouping strategies (in priority order):
        1. Same dedup_key (deduplication key grouping - highest priority)
        2. Same entity + same class (entity-level incidents by class)
        3. Same entity + same group (entity-level incidents by group)
        4. Same tenant + same env + same region (tenant environment incidents)
        5. Same topology_node + same class (topology-based incidents)
        6. Same source + same class (source-level grouping by class)
        7. Same region + same group (regional group incidents)
        8. Same tenant + same group (tenant-level group incidents)
        9. Topology-based correlation (connected entities via topology)
        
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
            # Window is from alert.timestamp to alert.timestamp + correlation_window
            window_start = alert.timestamp
            window_end = alert.timestamp + self.correlation_window
            
            for other_alert in sorted_alerts:
                if other_alert.id in processed:
                    continue
                
                # Skip alerts that come before the window start (already processed)
                if other_alert.timestamp < window_start:
                    continue
                
                # Check time window - alerts must be within the window
                if other_alert.timestamp > window_end:
                    # Since alerts are sorted, we can break here
                    break
                
                # Check if alerts are related using multiple strategies
                if self._are_alerts_related(alert, other_alert):
                    group.append(other_alert)
                    processed.add(other_alert.id)
                    # Extend window if needed (sliding window)
                    if other_alert.timestamp + self.correlation_window > window_end:
                        window_end = other_alert.timestamp + self.correlation_window
            
            if group:
                groups.append(group)
                # Log grouping details
                strategy = self._get_grouping_strategy(group)
                logger.debug(
                    f"Created alert group with {len(group)} alerts "
                    f"(time range: {group[0].timestamp} to {group[-1].timestamp}, "
                    f"strategy: {strategy}, "
                    f"first alert: {group[0].id[:30]}, dedup_key: {group[0].dedup_key[:30] if group[0].dedup_key else 'N/A'})"
                )
        
        return groups
    
    def _are_alerts_related(self, alert1: NormalizedAlert, alert2: NormalizedAlert) -> bool:
        """
        Check if two alerts are related using multiple correlation strategies.
        
        Priority order:
        1. Same dedup_key (highest priority - deduplication key grouping)
        2. Same entity + same class (entity-level incidents by class)
        3. Same entity + same group (entity-level incidents by group)
        4. Same tenant + same env + same region (tenant environment incidents)
        5. Same topology_node + same class (topology-based incidents)
        6. Same source + same class (source-level grouping by class)
        7. Same region + same group (regional group incidents)
        8. Same tenant + same group (tenant-level group incidents)
        9. Topology-based correlation (connected entities via topology)
        
        Args:
            alert1: First alert
            alert2: Second alert
            
        Returns:
            True if alerts are related
        """
        # Strategy 1: Same dedup_key (deduplication key grouping - highest priority)
        if alert1.dedup_key and alert2.dedup_key:
            if alert1.dedup_key == alert2.dedup_key:
                logger.debug(f"Alerts {alert1.id[:20]} and {alert2.id[:20]} related by dedup_key: {alert1.dedup_key}")
                return True
        
        # Strategy 2: Same entity + same class (entity-level incidents by class)
        if (alert1.entity and alert2.entity and
            alert1.entity == alert2.entity and
            alert1.class_type and alert2.class_type and
            alert1.class_type == alert2.class_type):
            logger.debug(f"Alerts {alert1.id[:20]} and {alert2.id[:20]} related by entity + class: {alert1.entity}/{alert1.class_type}")
            return True
        
        # Strategy 3: Same entity + same group (entity-level incidents by group)
        if (alert1.entity and alert2.entity and
            alert1.entity == alert2.entity and
            alert1.group and alert2.group and
            alert1.group == alert2.group):
            logger.debug(f"Alerts {alert1.id[:20]} and {alert2.id[:20]} related by entity + group: {alert1.entity}/{alert1.group}")
            return True
        
        # Strategy 4: Same tenant + same env + same region (tenant environment incidents)
        if (alert1.tenant and alert2.tenant and
            alert1.tenant == alert2.tenant and
            alert1.env and alert2.env and
            alert1.env == alert2.env and
            alert1.region and alert2.region and
            alert1.region == alert2.region):
            logger.debug(f"Alerts {alert1.id[:20]} and {alert2.id[:20]} related by tenant + env + region: {alert1.tenant}/{alert1.env}/{alert1.region}")
            return True
        
        # Strategy 5: Same topology_node + same class (topology-based incidents)
        if (alert1.topology_node and alert2.topology_node and
            alert1.topology_node == alert2.topology_node and
            alert1.topology_node != "" and  # Exclude empty strings
            alert1.class_type and alert2.class_type and
            alert1.class_type == alert2.class_type):
            logger.debug(f"Alerts {alert1.id[:20]} and {alert2.id[:20]} related by topology_node + class: {alert1.topology_node}/{alert1.class_type}")
            return True
        
        # Strategy 6: Same source + same class (source-level grouping by class)
        if (alert1.source and alert2.source and
            alert1.source == alert2.source and
            alert1.class_type and alert2.class_type and
            alert1.class_type == alert2.class_type):
            logger.debug(f"Alerts {alert1.id[:20]} and {alert2.id[:20]} related by source + class: {alert1.source}/{alert1.class_type}")
            return True
        
        # Strategy 7: Same region + same group (regional group incidents)
        if (alert1.region and alert2.region and
            alert1.region == alert2.region and
            alert1.group and alert2.group and
            alert1.group == alert2.group):
            logger.debug(f"Alerts {alert1.id[:20]} and {alert2.id[:20]} related by region + group: {alert1.region}/{alert1.group}")
            return True
        
        # Strategy 8: Same tenant + same group (tenant-level group incidents)
        if (alert1.tenant and alert2.tenant and
            alert1.tenant == alert2.tenant and
            alert1.group and alert2.group and
            alert1.group == alert2.group):
            logger.debug(f"Alerts {alert1.id[:20]} and {alert2.id[:20]} related by tenant + group: {alert1.tenant}/{alert1.group}")
            return True
        
        # Strategy 9: Topology-based correlation (direct entity connections only)
        # Only check for direct edges between entities, not paths through parent nodes
        # This prevents false positives from hierarchical relationships
        entity1 = alert1.entity or alert1.source
        entity2 = alert2.entity or alert2.source
        if entity1 and entity2 and self.topology.has_node(entity1) and self.topology.has_node(entity2):
            try:
                # Only check for direct edges (entity-to-entity connections)
                # Skip if either node is a parent node (starts with "region::", "group::", etc.)
                if (not entity1.startswith(("region::", "group::", "class::", "source::", "tenant::", "env::", "topo::")) and
                    not entity2.startswith(("region::", "group::", "class::", "source::", "tenant::", "env::", "topo::"))):
                    # Check for direct edge in either direction
                    if self.topology.has_edge(entity1, entity2) or self.topology.has_edge(entity2, entity1):
                        logger.debug(f"Alerts {alert1.id[:20]} and {alert2.id[:20]} related by direct topology edge: {entity1} <-> {entity2}")
                        return True
            except Exception:
                pass
        
        return False
    
    def _get_grouping_strategy(self, group: List[NormalizedAlert]) -> str:
        """Identify which grouping strategy was used for a group."""
        if len(group) < 2:
            return "single"
        
        alert1 = group[0]
        alert2 = group[1]
        
        if alert1.dedup_key and alert2.dedup_key and alert1.dedup_key == alert2.dedup_key:
            return "dedup_key"
        if (alert1.entity and alert2.entity and alert1.entity == alert2.entity and
            alert1.class_type == alert2.class_type):
            return "entity_class"
        if (alert1.entity and alert2.entity and alert1.entity == alert2.entity and
            alert1.group == alert2.group):
            return "entity_group"
        if (alert1.tenant and alert2.tenant and alert1.tenant == alert2.tenant and
            alert1.env == alert2.env and alert1.region and alert2.region and
            alert1.region == alert2.region):
            return "tenant_env_region"
        if (alert1.topology_node and alert2.topology_node and
            alert1.topology_node == alert2.topology_node and alert1.topology_node != "" and
            alert1.class_type == alert2.class_type):
            return "topology_node_class"
        if (alert1.source == alert2.source and alert1.class_type == alert2.class_type):
            return "source_class"
        if (alert1.region and alert2.region and alert1.region == alert2.region and
            alert1.group == alert2.group):
            return "region_group"
        if (alert1.tenant == alert2.tenant and alert1.group == alert2.group):
            return "tenant_group"
        return "topology"

