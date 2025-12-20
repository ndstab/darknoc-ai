"""Correlation engine for grouping alerts based on multiple criteria."""
from datetime import datetime, timedelta
from typing import List, Set, Dict, Optional
import networkx as nx
from src.models.schemas import NormalizedAlert
from src.core.config import settings
from src.core.logging import logger
from src.core.rules import get_rule_loader
from src.topology.loader import get_topology
from src.correlation.group_finalizer import GroupFinalizer


class CorrelationService:
    """Service for correlating and grouping alerts using multiple strategies."""
    
    def __init__(
        self, 
        correlation_window_minutes: int = None,
        use_embeddings: bool = None,
        embedding_threshold: float = None,
        rules_file_path: Optional[str] = None
    ):
        """
        Initialize the correlation service.
        """
        self.rule_loader = get_rule_loader(rules_file_path or settings.rules_file_path)
        
        if correlation_window_minutes is not None:
            self.correlation_window = timedelta(minutes=correlation_window_minutes)
        else:
            self.correlation_window = timedelta(minutes=self.rule_loader.get_grouping_window())
        
        self.strategies = self.rule_loader.get_grouping_strategies()
        logger.info(
            f"CorrelationService initialized with {len(self.strategies)} grouping strategies "
            f"(window: {self.correlation_window.total_seconds()/60:.1f} minutes)"
        )
        
        self.topology = get_topology()
        
        self.use_embeddings = use_embeddings if use_embeddings is not None else settings.use_embeddings
        self.embedding_threshold = embedding_threshold or settings.embedding_threshold
        self._embedding_service = None
        
        self._embedding_matched_groups: Set[str] = set()
        
        if self.use_embeddings:
            try:
                from src.correlation.embedding_service import EmbeddingService
                self._embedding_service = EmbeddingService(model_name=settings.embedding_model)
                logger.info(f"Embedding service initialized for ML-based grouping (model: {settings.embedding_model}, threshold: {self.embedding_threshold})")
            except ImportError as e:
                logger.warning(f"Failed to initialize embedding service: {e}. Continuing without embeddings.")
                self.use_embeddings = False
        
        # Group finalization with rules from YAML
        finalization_rules = self.rule_loader.get_finalization_rules()
        self.finalizer = GroupFinalizer(rules=finalization_rules)
        
        # Store finalized groups (for later processing by context builder/RCA)
        self.finalized_groups: List[List[NormalizedAlert]] = []
        
        # Track all finalized groups persistently (even after retrieval)
        self.all_finalized_groups: List[List[NormalizedAlert]] = []
    
    def group_alerts(self, buffer: List[NormalizedAlert]) -> List[List[NormalizedAlert]]:
        """
        Group alerts using hybrid correlation strategies (rule-based + ML-based).
        
        Grouping strategies are loaded dynamically from rules.yaml file.
        Strategies are evaluated in priority order until a match is found.
        If no rule-based strategy matches, ML-based embeddings are used (if enabled).
        
        Note: Rules can be modified in config/rules.yaml without code changes.
        
        Args:
            buffer: List of alerts to group
            
        Returns:
            List of alert groups (each group is a list of NormalizedAlert)
        """
        if not buffer:
            return []
        
        sorted_alerts = sorted(buffer, key=lambda a: a.timestamp)
        
        groups: List[List[NormalizedAlert]] = []
        processed: Set[str] = set()
        
        for alert in sorted_alerts:
            if alert.id in processed:
                continue
            
            window_start = alert.timestamp - self.correlation_window
            window_end = alert.timestamp + self.correlation_window
            
            matched_group = None
            matched_strategy = None
            
            current_time = alert.timestamp
            for group in groups:
                if not self.finalizer.should_accept_new_alert(group, alert, current_time):
                    continue
                    
                group_alerts_in_window = [
                    a for a in group
                    if abs((a.timestamp - alert.timestamp).total_seconds()) <= self.correlation_window.total_seconds()
                ]
                
                if not group_alerts_in_window:
                    continue
                
                for other_alert in group_alerts_in_window:
                    if self._are_alerts_related_by_rules(alert, other_alert):
                        matched_group = group
                        matched_strategy = self._get_grouping_strategy([alert, other_alert])
                        break
                
                if matched_group:
                    break
            
            if not matched_group and self.use_embeddings and self._embedding_service:
                candidate_groups = [
                    group for group in groups
                    if (self.finalizer.should_accept_new_alert(group, alert, current_time) and
                        any(abs((a.timestamp - alert.timestamp).total_seconds()) <= self.correlation_window.total_seconds() for a in group))
                ]
                
                compatible_groups = []
                for group in candidate_groups:
                    if not group:
                        continue
                    
                    group_tenant = group[0].tenant if group[0].tenant else None
                    group_source = group[0].source if group[0].source else None
                    
                    alert_tenant = alert.tenant if alert.tenant else None
                    alert_source = alert.source if alert.source else None
                    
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
                        compatible_groups,  
                        threshold=self.embedding_threshold,
                        use_centroid=True  
                    )
                    
                    if result:
                        matched_group, similarity, method = result
                        matched_strategy = f"embedding_{method}"
                        group_id = id(matched_group)  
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
            
            if matched_group:
                matched_group.append(alert)
                processed.add(alert.id)
                if self._embedding_service:
                    self._embedding_service.invalidate_group_cache(matched_group)
                
                logger.debug(
                    f"Alert {alert.id[:20]} added to existing group "
                    f"(strategy: {matched_strategy}, group size: {len(matched_group)})"
                )
            else:
                new_group = [alert]
                groups.append(new_group)
                processed.add(alert.id)
                logger.debug(
                    f"Created new group for alert {alert.id[:20]} "
                    f"(no matches found via rules or embeddings)"
                )
        
        if buffer:
            current_time = max(a.timestamp for a in buffer)
        else:
            current_time = datetime.now()
        
        # Get newly finalized groups
        newly_finalized = self.finalizer.get_finalized_groups(groups, current_time)
        
        # Separate active groups from finalized ones
        active_groups = [g for g in groups if not self.finalizer.is_group_finalized(g)]
        
        # Store newly finalized groups for retrieval
        self.finalized_groups.extend(newly_finalized)
        
        # Also keep a persistent copy of all finalized groups
        self.all_finalized_groups.extend(newly_finalized)
        
        if newly_finalized:
            logger.info(f"=" * 80)
            logger.info(f"FINALIZING {len(newly_finalized)} GROUPS (OR logic: any rule triggered)")
            logger.info(f"=" * 80)
        
        for idx, group in enumerate(newly_finalized, 1):
            state = self.finalizer.update_group_state(group, current_time)
            
            # Sort group by timestamp for accurate time range
            sorted_group = sorted(group, key=lambda a: a.timestamp)
            first_alert_time = state.get('first_alert_time', sorted_group[0].timestamp)
            last_alert_time = state.get('last_alert_time', sorted_group[-1].timestamp)
            time_span = (last_alert_time - first_alert_time).total_seconds() / 60
            time_since_first = (current_time - first_alert_time).total_seconds() / 60
            
            entities = list(set([a.entity for a in group if a.entity]))
            tenants = list(set([a.tenant for a in group if a.tenant]))
            sources = list(set([a.source for a in group if a.source]))
            classes = list(set([a.class_type for a in group if a.class_type]))
            group_categories = list(set([a.group for a in group if a.group]))
            
            logger.info(f"  [{idx}/{len(newly_finalized)}] Finalized Group Details:")
            logger.info(f"    Group ID: {state['group_id'][:30]}")
            logger.info(f"    Size: {state['size']} alerts")
            logger.info(f"    Finalization Reason: {state['finalization_reason']}")
            logger.info(f"    Time Range: {first_alert_time} to {last_alert_time}")
            logger.info(f"    Time Span: {time_span:.2f} min (from first to last alert)")
            logger.info(f"    Time Since First Alert: {time_since_first:.2f} min")
            logger.info(f"    Characteristics:")
            logger.info(f"      Entities ({len(entities)}): {entities[:3]}{'...' if len(entities) > 3 else ''}")
            logger.info(f"      Tenants ({len(tenants)}): {tenants}")
            logger.info(f"      Sources ({len(sources)}): {sources[:3]}{'...' if len(sources) > 3 else ''}")
            logger.info(f"      Classes ({len(classes)}): {classes}")
            logger.info(f"      Groups ({len(group_categories)}): {group_categories[:3]}{'...' if len(group_categories) > 3 else ''}")
            logger.info(f"    Ready for context building and RCA processing")
        
        if newly_finalized:
            logger.info(f"=" * 80)
        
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
        
        return active_groups  
    
    def _are_alerts_related_by_rules(self, alert1: NormalizedAlert, alert2: NormalizedAlert) -> bool:
        """
        Check if two alerts are related using rule-based strategies only.
        This is separated from embedding-based matching for clarity.
        """
        return self._are_alerts_related(alert1, alert2)
    
    def _matches_strategy(self, alert1: NormalizedAlert, alert2: NormalizedAlert, strategy: Dict) -> bool:
        """
        Check if two alerts match according to a grouping strategy.
        
        Args:
            alert1: First alert
            alert2: Second alert
            strategy: Strategy dictionary from rules
            
        Returns:
            True if alerts match according to strategy
        """
        fields = strategy.get('fields', [])
        require_all = strategy.get('require_all_fields', True)
        match_type = strategy.get('match_type', 'exact')
        
        if match_type != 'exact':
            logger.warning(f"Unsupported match_type '{match_type}', using 'exact'")
        
        matches = []
        for field in fields:
            val1 = getattr(alert1, field, None)
            val2 = getattr(alert2, field, None)
            
            if not hasattr(alert1, field) or not hasattr(alert2, field):
                logger.warning(f"Field '{field}' not found in alert schema, skipping")
                if require_all:
                    return False
                continue
            
            if field == 'topology_node' and (not val1 or val1 == "" or not val2 or val2 == ""):
                if require_all:
                    return False
                continue
            
            if require_all and (val1 is None or val1 == "" or val2 is None or val2 == ""):
                return False
            
            if val1 == val2:
                matches.append(True)
            else:
                matches.append(False)
        
        if require_all:
            return all(matches) and len(matches) == len(fields)
        else:
            return any(matches)
    
    def _are_alerts_related(self, alert1: NormalizedAlert, alert2: NormalizedAlert) -> bool:
        """
        Check if two alerts are related using dynamic rule-based strategies from YAML.
        
        Strategies are evaluated in priority order until a match is found.
        
        Args:
            alert1: First alert
            alert2: Second alert
            
        Returns:
            True if alerts are related by rules
        """
        for strategy in self.strategies:
            if self._matches_strategy(alert1, alert2, strategy):
                strategy_name = strategy.get('name', 'unknown')
                fields = strategy.get('fields', [])
                field_values = [f"{f}={getattr(alert1, f, None)}" for f in fields]
                logger.debug(
                    f"Alerts {alert1.id[:20]} and {alert2.id[:20]} related by "
                    f"{strategy_name}: {', '.join(field_values)}"
                )
                return True
        
        return False
    
    def _get_grouping_strategy(self, group: List[NormalizedAlert]) -> str:
        """
        Identify which grouping strategy was used for a group.
        
        """
        if len(group) < 2:
            return "single"
        
        group_id = id(group)
        if group_id in self._embedding_matched_groups:
            return "embedding_centroid"
        
        alert1 = group[0]
        alert2 = group[1]
        
        for strategy in self.strategies:
            if self._matches_strategy(alert1, alert2, strategy):
                return strategy.get('name', 'unknown')
        
        return "embedding_centroid"
    
    def get_finalized_groups(self) -> List[List[NormalizedAlert]]:
        """
        Get groups that have been newly finalized and are ready for RCA processing.
        
        Returns:
            List of finalized groups. After calling this, the finalized groups
            are cleared from internal storage (to avoid duplicates).
        """
        finalized = self.finalized_groups.copy()
        self.finalized_groups.clear()  
        if finalized:
            logger.info(f"Retrieved {len(finalized)} finalized groups for RCA processing")
        return finalized
    
    def get_all_finalized_groups(self) -> List[List[NormalizedAlert]]:
        """
        Get all groups that have ever been finalized (for summary/reporting).
        
        Returns:
            List of all finalized groups (persistent, not cleared).
        """
        return self.all_finalized_groups.copy()
    
    def get_finalization_stats(self) -> Dict:
        """
        Get statistics about finalized groups.
        
        Returns:
            Dict with finalization statistics from the finalizer.
        """
        return self.finalizer.get_finalization_stats()
    
    def get_group_state(self, group: List[NormalizedAlert]) -> Dict:
        """
        Get current state information for a group.
        
        Args:
            group: Group to check
            
        Returns:
            Dict with state information (is_finalized, size, etc.)
        """
        if group:
            current_time = max(a.timestamp for a in group)
        else:
            current_time = datetime.now()
        return self.finalizer.update_group_state(group, current_time)
    
    def is_group_finalized(self, group: List[NormalizedAlert]) -> bool:
        """
        Check if a group is finalized.
        
        Args:
            group: Group to check
            
        Returns:
            True if group is finalized
        """
        return self.finalizer.is_group_finalized(group)

