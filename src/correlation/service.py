"""Correlation engine for grouping alerts based on multiple criteria."""
from datetime import datetime, timedelta
from typing import List, Set, Dict, Optional
import networkx as nx
from src.models.schemas import NormalizedAlert
from src.core.config import settings
from src.core.logging import logger
from src.mocks.generator import get_mock_topology
from src.correlation.group_finalizer import GroupFinalizer


class CorrelationService:
    """Service for correlating and grouping alerts using multiple strategies."""
    
    def __init__(
        self, 
        correlation_window_minutes: int = None,
        use_embeddings: bool = None,
        embedding_threshold: float = None,
        finalization_inactivity_minutes: int = None,
        max_group_size: int = None
    ):
        """
        Initialize the correlation service.
        
        Args:
            correlation_window_minutes: Time window for correlation (defaults to config)
            use_embeddings: Whether to use ML-based embeddings for grouping (defaults to config)
            embedding_threshold: Minimum similarity threshold for embedding-based grouping (defaults to config)
            finalization_inactivity_minutes: Time without new alerts before finalization (defaults to config)
            max_group_size: Maximum alerts in a group before auto-finalization (defaults to config)
        """
        self.correlation_window = timedelta(
            minutes=correlation_window_minutes or settings.correlation_window_minutes
        )
        self.topology = get_mock_topology()
        
        # Embedding service (lazy initialization)
        self.use_embeddings = use_embeddings if use_embeddings is not None else settings.use_embeddings
        self.embedding_threshold = embedding_threshold or settings.embedding_threshold
        self._embedding_service = None
        
        # Track which groups were matched via embeddings (for strategy detection)
        self._embedding_matched_groups: Set[str] = set()
        
        if self.use_embeddings:
            try:
                from src.correlation.embedding_service import EmbeddingService
                self._embedding_service = EmbeddingService(model_name=settings.embedding_model)
                logger.info(f"Embedding service initialized for ML-based grouping (model: {settings.embedding_model}, threshold: {self.embedding_threshold})")
            except ImportError as e:
                logger.warning(f"Failed to initialize embedding service: {e}. Continuing without embeddings.")
                self.use_embeddings = False
        
        # Group finalization
        self.finalizer = GroupFinalizer(
            inactivity_window_minutes=finalization_inactivity_minutes or settings.finalization_inactivity_minutes,
            max_group_size=max_group_size or settings.max_group_size,
            min_group_size=settings.min_group_size_for_finalization
        )
        self.finalized_groups: List[List[NormalizedAlert]] = []
    
    def group_alerts(self, buffer: List[NormalizedAlert]) -> List[List[NormalizedAlert]]:
        """
        Group alerts using hybrid correlation strategies (rule-based + ML-based).
        
        Grouping strategies (in priority order):
        1. Same dedup_key (deduplication key grouping - highest priority)
        2. Same entity + same class (entity-level incidents by class type)
        3. Same tenant + same env + same region + same class (very specific tenant incidents)
        4. ML-based embeddings (if enabled and all rules fail)
        
        Note: Rules are intentionally minimal and specific to allow embeddings to handle
        most grouping work. Only 3 rules catch obvious exact matches.
        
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
            
            # Define correlation window (bidirectional: check if alerts are within window of each other)
            window_start = alert.timestamp - self.correlation_window
            window_end = alert.timestamp + self.correlation_window
            
            # First, try to find existing group using rule-based strategies
            matched_group = None
            matched_strategy = None
            
            # Check existing groups for rule-based matches
            # Skip finalized groups
            # Use alert timestamp as reference to avoid timezone issues
            current_time = alert.timestamp
            for group in groups:
                # Check if group is finalized (should not accept new alerts)
                if not self.finalizer.should_accept_new_alert(group, alert, current_time):
                    continue
                
                # Check if any alert in group is within correlation window (bidirectional)
                group_alerts_in_window = [
                    a for a in group
                    if abs((a.timestamp - alert.timestamp).total_seconds()) <= self.correlation_window.total_seconds()
                ]
                
                if not group_alerts_in_window:
                    continue
                
                # Try rule-based matching with any alert in the group
                for other_alert in group_alerts_in_window:
                    if self._are_alerts_related_by_rules(alert, other_alert):
                        matched_group = group
                        matched_strategy = self._get_grouping_strategy([alert, other_alert])
                        break
                
                if matched_group:
                    break
            
            # If rule-based failed, try embeddings (only if enabled)
            if not matched_group and self.use_embeddings and self._embedding_service:
                # Get candidate groups within time window (bidirectional)
                # Skip finalized groups
                candidate_groups = [
                    group for group in groups
                    if (self.finalizer.should_accept_new_alert(group, alert, current_time) and
                        any(abs((a.timestamp - alert.timestamp).total_seconds()) <= self.correlation_window.total_seconds() for a in group))
                ]
                
                # Filter candidate groups by tenant and source compatibility
                # Alerts from different tenants or sources should not be grouped via embeddings
                compatible_groups = []
                for group in candidate_groups:
                    if not group:
                        continue
                    
                    # Get tenant and source from first alert in group (groups should be homogeneous)
                    group_tenant = group[0].tenant if group[0].tenant else None
                    group_source = group[0].source if group[0].source else None
                    
                    alert_tenant = alert.tenant if alert.tenant else None
                    alert_source = alert.source if alert.source else None
                    
                    # Alerts must have same tenant and source to be grouped via embeddings
                    tenant_match = (not alert_tenant and not group_tenant) or (alert_tenant == group_tenant)
                    source_match = (not alert_source and not group_source) or (alert_source == group_source)
                    
                    if tenant_match and source_match:
                        compatible_groups.append(group)
                    else:
                        logger.debug(
                            f"Alert {alert.id[:20]} incompatible with group "
                            f"(tenant: {alert_tenant} != {group_tenant} or "
                            f"source: {alert_source} != {group_source})"
                        )
                
                if compatible_groups:
                    logger.debug(
                        f"Checking {len(compatible_groups)} compatible groups via embeddings "
                        f"for alert {alert.id[:20]} (tenant: {alert.tenant}, source: {alert.source})"
                    )
                    result = self._embedding_service.find_best_group(
                        alert,
                        compatible_groups,  # Use filtered groups
                        threshold=self.embedding_threshold,
                        use_centroid=True  # Use centroid for performance
                    )
                    
                    if result:
                        matched_group, similarity, method = result
                        matched_strategy = f"embedding_{method}"
                        # Track that this group was matched via embeddings
                        group_id = id(matched_group)  # Use memory address as group identifier
                        self._embedding_matched_groups.add(group_id)
                        logger.info(
                            f"Alert {alert.id[:20]} matched group via embedding "
                            f"({method}, similarity: {similarity:.3f}, "
                            f"tenant: {alert.tenant}, source: {alert.source})"
                        )
                    else:
                        logger.debug(
                            f"Alert {alert.id[:20]} did not match any group via embeddings "
                            f"(checked {len(compatible_groups)} compatible groups, similarity < {self.embedding_threshold})"
                        )
                else:
                    logger.debug(
                        f"Alert {alert.id[:20]} has no compatible groups for embedding matching "
                        f"(tenant: {alert.tenant}, source: {alert.source})"
                    )
            
            # Add to matched group or create new group
            if matched_group:
                matched_group.append(alert)
                processed.add(alert.id)
                # Invalidate centroid cache for the group
                if self._embedding_service:
                    self._embedding_service.invalidate_group_cache(matched_group)
                
                logger.debug(
                    f"Alert {alert.id[:20]} added to existing group "
                    f"(strategy: {matched_strategy}, group size: {len(matched_group)})"
                )
            else:
                # Create new group
                new_group = [alert]
                groups.append(new_group)
                processed.add(alert.id)
                logger.debug(
                    f"Created new group for alert {alert.id[:20]} "
                    f"(no matches found via rules or embeddings)"
                )
        
        # Check for finalized groups and separate them
        # Use the latest alert timestamp as current time to avoid timezone issues
        if buffer:
            current_time = max(a.timestamp for a in buffer)
        else:
            current_time = datetime.now()
        
        finalized = self.finalizer.get_finalized_groups(groups, current_time)
        
        # Remove finalized groups from active groups
        active_groups = [g for g in groups if g not in finalized]
        
        # Store finalized groups
        self.finalized_groups.extend(finalized)
        
        # Log finalized groups
        for group in finalized:
            state = self.finalizer.update_group_state(group, current_time)
            logger.info(
                f"Group finalized: {state['group_id'][:20]}, "
                f"size: {state['size']}, "
                f"reason: {state['finalization_reason']}, "
                f"time range: {group[0].timestamp} to {group[-1].timestamp}"
            )
        
        # Log final grouping summary
        for group in active_groups:
            if len(group) > 1:
                strategy = self._get_grouping_strategy(group)
                state = self.finalizer.update_group_state(group, current_time)
                logger.debug(
                    f"Active group with {len(group)} alerts "
                    f"(time range: {group[0].timestamp} to {group[-1].timestamp}, "
                    f"strategy: {strategy}, "
                    f"time since last alert: {state['time_since_last_alert'].total_seconds()/60:.1f} min)"
                )
        
        return active_groups  # Return only active (non-finalized) groups
    
    def _are_alerts_related_by_rules(self, alert1: NormalizedAlert, alert2: NormalizedAlert) -> bool:
        """
        Check if two alerts are related using rule-based strategies only.
        This is separated from embedding-based matching for clarity.
        """
        return self._are_alerts_related(alert1, alert2)
    
    def _are_alerts_related(self, alert1: NormalizedAlert, alert2: NormalizedAlert) -> bool:
        """
        Check if two alerts are related using balanced rule-based strategies.
        
        Reduced to 3 specific rules to allow embeddings to handle most grouping:
        1. Same dedup_key (exact deduplication - highest priority)
        2. Same entity + same class (entity-level incidents by class type)
        3. Same tenant + same env + same region + same class (very specific tenant incidents)
        
        All other correlations will fall through to embedding-based grouping.
        This ensures most grouping happens via embeddings while rules catch obvious cases.
        
        Args:
            alert1: First alert
            alert2: Second alert
            
        Returns:
            True if alerts are related by rules
        """
        # Strategy 1: Same dedup_key (exact deduplication - highest priority)
        if alert1.dedup_key and alert2.dedup_key:
            if alert1.dedup_key == alert2.dedup_key:
                logger.debug(f"Alerts {alert1.id[:20]} and {alert2.id[:20]} related by dedup_key: {alert1.dedup_key}")
                return True
        
        # Strategy 2: Same entity + same class (entity-level incidents by class type)
        # This groups alerts of the same class type on the same entity
        if (alert1.entity and alert2.entity and
            alert1.entity == alert2.entity and
            alert1.class_type and alert2.class_type and
            alert1.class_type == alert2.class_type):
            logger.debug(f"Alerts {alert1.id[:20]} and {alert2.id[:20]} related by entity + class: {alert1.entity}/{alert1.class_type}")
            return True
        
        # Strategy 3: Same tenant + same env + same region + same class
        # This groups alerts of the same class type in the same tenant environment
        # Very specific: requires all 4 fields to match
        if (alert1.tenant and alert2.tenant and
            alert1.tenant == alert2.tenant and
            alert1.env and alert2.env and
            alert1.env == alert2.env and
            alert1.region and alert2.region and
            alert1.region == alert2.region and
            alert1.class_type and alert2.class_type and
            alert1.class_type == alert2.class_type):
            logger.debug(f"Alerts {alert1.id[:20]} and {alert2.id[:20]} related by tenant + env + region + class: {alert1.tenant}/{alert1.env}/{alert1.region}/{alert1.class_type}")
            return True
        
        # All other cases fall through to embedding-based grouping
        return False
    
    def _get_grouping_strategy(self, group: List[NormalizedAlert]) -> str:
        """
        Identify which grouping strategy was used for a group.
        
        Checks if group was matched via embeddings first, then falls back
        to rule-based strategy detection.
        """
        if len(group) < 2:
            return "single"
        
        # Check if this group was matched via embeddings
        group_id = id(group)
        if group_id in self._embedding_matched_groups:
            return "embedding_centroid"
        
        # Otherwise, check rule-based strategies (only 3 strict rules now)
        alert1 = group[0]
        alert2 = group[1]
        
        if alert1.dedup_key and alert2.dedup_key and alert1.dedup_key == alert2.dedup_key:
            return "dedup_key"
        if (alert1.entity and alert2.entity and alert1.entity == alert2.entity and
            alert1.class_type and alert2.class_type and alert1.class_type == alert2.class_type):
            return "entity_class"
        if (alert1.tenant and alert2.tenant and alert1.tenant == alert2.tenant and
            alert1.env and alert2.env and alert1.env == alert2.env and
            alert1.region and alert2.region and alert1.region == alert2.region and
            alert1.class_type and alert2.class_type and alert1.class_type == alert2.class_type):
            return "tenant_env_region_class"
        
        # If we get here and it's a multi-alert group, it must have been embeddings
        return "embedding_centroid"
    
    def get_finalized_groups(self) -> List[List[NormalizedAlert]]:
        """
        Get groups that have been finalized and are ready for RCA processing.
        
        Returns:
            List of finalized groups. After calling this, the finalized groups
            are cleared from internal storage (to avoid duplicates).
        """
        finalized = self.finalized_groups.copy()
        self.finalized_groups.clear()  # Clear after retrieval
        logger.info(f"Retrieved {len(finalized)} finalized groups for RCA processing")
        return finalized
    
    def get_group_state(self, group: List[NormalizedAlert]) -> Dict:
        """
        Get current state information for a group.
        
        Args:
            group: Group to check
            
        Returns:
            Dict with state information (is_finalized, size, etc.)
        """
        # Use the latest alert timestamp as current time to avoid timezone issues
        if group:
            current_time = max(a.timestamp for a in group)
        else:
            current_time = datetime.now()
        return self.finalizer.update_group_state(group, current_time)

