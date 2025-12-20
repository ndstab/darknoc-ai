"""Group finalization logic to determine when groups should stop accepting new alerts."""
from datetime import datetime, timedelta
from typing import List, Dict, Optional, Tuple
from src.models.schemas import NormalizedAlert
from src.core.logging import logger


class GroupFinalizer:
    """
    Manages group lifecycle and determines when groups should be finalized
    (stop accepting new alerts and move to RCA processing).
    
    Finalization rules are loaded from YAML config and evaluated using OR logic
    (any rule triggered = group finalized).
    """
    
    def __init__(self, rules: Optional[List[Dict]] = None):
        """
        Initialize group finalizer with rules.
        
        Args:
            rules: List of finalization rules from YAML config.
                   If None, will load from rule loader.
        """
        self.rules = rules or self._load_default_rules()
        
        # Track group state: group_id -> state dict
        self.group_states: Dict[str, Dict] = {}
        
        # Track finalized groups separately (these won't accept new alerts)
        self.finalized_group_ids: set = set()
        
        # Store finalized groups data
        self.finalized_groups_data: Dict[str, Dict] = {}
        
        logger.info(
            f"GroupFinalizer initialized with {len(self.rules)} finalization rules "
            f"(OR logic: any rule triggers finalization)"
        )
        for rule in self.rules:
            logger.info(f"  - {rule['name']}: {rule.get('description', 'No description')}")
    
    def _load_default_rules(self) -> List[Dict]:
        """Load default finalization rules if none provided."""
        return [
            {'name': 'max_size', 'enabled': True, 'threshold': 100},
            {'name': 'inactivity_timeout', 'enabled': True, 'threshold_minutes': 15}
        ]
    
    def _get_group_id(self, group: List[NormalizedAlert]) -> str:
        """Generate a stable ID for a group based on first alert."""
        if not group:
            return "empty"
        return f"group-{group[0].id[:20]}"
    
    def _get_severity_as_int(self, severity_level: str) -> int:
        """Convert severity level string to integer (1=critical, 5=info)."""
        severity_map = {
            'critical': 1,
            'major': 2,
            'error': 2,
            'minor': 3,
            'warning': 4,
            'info': 5
        }
        return severity_map.get(severity_level.lower(), 5)
    
    def _check_max_size_rule(self, group: List[NormalizedAlert], rule: Dict) -> Tuple[bool, str]:
        """Check if group has reached maximum size."""
        threshold = rule.get('threshold', 100)
        group_size = len(group)
        
        if group_size >= threshold:
            return True, f"max_size ({group_size} >= {threshold})"
        return False, ""
    
    def _check_severe_alerts_count_rule(self, group: List[NormalizedAlert], rule: Dict) -> Tuple[bool, str]:
        """Check if group has enough severe alerts."""
        threshold = rule.get('threshold', 3)
        severity_levels = rule.get('severity_levels', [1, 2])  # default: critical, major
        
        severe_count = 0
        for alert in group:
            alert_severity = self._get_severity_as_int(alert.severity_level)
            if alert_severity in severity_levels:
                severe_count += 1
        
        if severe_count >= threshold:
            return True, f"severe_alerts_count ({severe_count} severe alerts >= {threshold})"
        return False, ""
    
    def _check_time_since_first_alert_rule(
        self, 
        group: List[NormalizedAlert], 
        current_time: datetime,
        rule: Dict
    ) -> Tuple[bool, str]:
        """Check if enough time has passed since first alert."""
        threshold_minutes = rule.get('threshold_minutes', 30)
        threshold = timedelta(minutes=threshold_minutes)
        
        if not group:
            return False, ""
        
        first_alert_time = min(a.timestamp for a in group)
        time_since_first = current_time - first_alert_time
        
        if time_since_first >= threshold:
            return True, f"time_since_first_alert ({time_since_first.total_seconds()/60:.1f} min >= {threshold_minutes} min)"
        return False, ""
    
    def _check_inactivity_timeout_rule(
        self, 
        group: List[NormalizedAlert], 
        current_time: datetime,
        rule: Dict
    ) -> Tuple[bool, str]:
        """Check if group has been inactive for too long."""
        threshold_minutes = rule.get('threshold_minutes', 15)
        threshold = timedelta(minutes=threshold_minutes)
        
        if not group:
            return False, ""
        
        last_alert_time = max(a.timestamp for a in group)
        time_since_last = current_time - last_alert_time
        
        if time_since_last >= threshold:
            return True, f"inactivity_timeout ({time_since_last.total_seconds()/60:.1f} min >= {threshold_minutes} min)"
        return False, ""
    
    def _evaluate_finalization_rules(
        self, 
        group: List[NormalizedAlert], 
        current_time: datetime
    ) -> Tuple[bool, str]:
        """
        Evaluate all finalization rules using OR logic.
        
        Args:
            group: List of alerts in the group
            current_time: Current timestamp
            
        Returns:
            Tuple of (should_finalize, reason)
        """
        if not group:
            return False, ""
        
        rule_handlers = {
            'max_size': self._check_max_size_rule,
            'severe_alerts_count': self._check_severe_alerts_count_rule,
            'time_since_first_alert': self._check_time_since_first_alert_rule,
            'inactivity_timeout': self._check_inactivity_timeout_rule,
        }
        
        for rule in self.rules:
            rule_name = rule.get('name')
            if rule_name not in rule_handlers:
                continue
            
            handler = rule_handlers[rule_name]
            
            # Some handlers need current_time
            if rule_name in ['time_since_first_alert', 'inactivity_timeout']:
                triggered, reason = handler(group, current_time, rule)
            else:
                triggered, reason = handler(group, rule)
            
            if triggered:
                return True, reason
        
        return False, ""
    
    def update_group_state(
        self, 
        group: List[NormalizedAlert],
        current_time: datetime
    ) -> Dict:
        """
        Update state for a group and check if it should be finalized.
        
        Args:
            group: List of alerts in the group
            current_time: Current timestamp
            
        Returns:
            Dict with state information
        """
        if not group:
            return {'is_finalized': False}
        
        group_id = self._get_group_id(group)
        last_alert_time = max(a.timestamp for a in group)
        first_alert_time = min(a.timestamp for a in group)
        
        # Check if already finalized
        if group_id in self.finalized_group_ids:
            state = self.finalized_groups_data.get(group_id, {})
            return {
                'group_id': group_id,
                'is_finalized': True,
                'last_alert_time': state.get('last_alert_time', last_alert_time),
                'first_alert_time': state.get('first_alert_time', first_alert_time),
                'time_since_last_alert': current_time - state.get('last_alert_time', last_alert_time),
                'size': state.get('size', len(group)),
                'current_size': len(group),
                'finalization_reason': state.get('finalization_reason', 'already_finalized'),
                'first_seen': state.get('first_seen', first_alert_time),
            }
        
        # Initialize group state if new
        if group_id not in self.group_states:
            self.group_states[group_id] = {
                'first_seen': first_alert_time,
                'last_alert_time': last_alert_time,
                'is_finalized': False,
                'finalization_reason': None,
                'size_at_finalization': None
            }
        else:
            # Update last alert time
            self.group_states[group_id]['last_alert_time'] = last_alert_time
        
        state = self.group_states[group_id]
        time_since_last = current_time - last_alert_time
        group_size = len(group)
        
        # Evaluate finalization rules (OR logic)
        should_finalize, finalization_reason = self._evaluate_finalization_rules(group, current_time)
        
        if should_finalize and not state['is_finalized']:
            state['is_finalized'] = True
            state['finalization_reason'] = finalization_reason
            state['size_at_finalization'] = group_size
            
            # Add to finalized set
            self.finalized_group_ids.add(group_id)
            self.finalized_groups_data[group_id] = {
                'group_id': group_id,
                'first_seen': state['first_seen'],
                'first_alert_time': first_alert_time,
                'last_alert_time': last_alert_time,
                'finalization_reason': finalization_reason,
                'size': group_size,
                'finalized_at': current_time
            }
            
            logger.info(
                f"Group {group_id[:30]} FINALIZED: {finalization_reason} "
                f"(size: {group_size}, duration: {(last_alert_time - first_alert_time).total_seconds()/60:.1f} min)"
            )
        
        return {
            'group_id': group_id,
            'is_finalized': state['is_finalized'],
            'last_alert_time': last_alert_time,
            'first_alert_time': first_alert_time,
            'time_since_last_alert': time_since_last,
            'size': state.get('size_at_finalization') or group_size,
            'current_size': group_size,
            'finalization_reason': state.get('finalization_reason'),
            'first_seen': state.get('first_seen', first_alert_time)
        }
    
    def is_group_finalized(self, group: List[NormalizedAlert]) -> bool:
        """Check if a group is already finalized."""
        if not group:
            return False
        group_id = self._get_group_id(group)
        return group_id in self.finalized_group_ids
    
    def get_finalized_groups(
        self, 
        all_groups: List[List[NormalizedAlert]],
        current_time: datetime
    ) -> List[List[NormalizedAlert]]:
        """
        Get list of groups that should be finalized.
        
        Args:
            all_groups: All current groups
            current_time: Current timestamp
            
        Returns:
            List of newly finalized groups ready for RCA processing
        """
        newly_finalized = []
        
        for group in all_groups:
            group_id = self._get_group_id(group)
            
            # Skip if already processed as finalized
            if group_id in self.finalized_group_ids:
                # Check if this is a new finalization
                if self.finalized_groups_data.get(group_id, {}).get('finalized_at') == current_time:
                    newly_finalized.append(group)
                continue
            
            # Evaluate finalization
            state = self.update_group_state(group, current_time)
            if state['is_finalized']:
                newly_finalized.append(group)
        
        return newly_finalized
    
    def should_accept_new_alert(
        self,
        group: List[NormalizedAlert],
        new_alert: NormalizedAlert,
        current_time: datetime
    ) -> bool:
        """
        Check if a group should accept a new alert.
        
        Args:
            group: Existing group
            new_alert: New alert to potentially add
            current_time: Current timestamp
            
        Returns:
            True if group should accept the alert, False if group is finalized
        """
        if not group:
            return True
        
        group_id = self._get_group_id(group)
        
        # If group is already finalized, reject new alerts
        if group_id in self.finalized_group_ids:
            logger.debug(
                f"Rejecting alert {new_alert.id[:20]} for finalized group {group_id[:30]}"
            )
            return False
        
        return True
    
    def get_all_finalized_groups_data(self) -> Dict[str, Dict]:
        """
        Get data for all finalized groups.
        
        Returns:
            Dict mapping group_id to finalization data
        """
        return self.finalized_groups_data.copy()
    
    def get_finalization_stats(self) -> Dict:
        """
        Get statistics about finalized groups.
        
        Returns:
            Dict with finalization statistics
        """
        total_finalized = len(self.finalized_group_ids)
        
        reason_counts = {}
        total_alerts = 0
        
        for group_data in self.finalized_groups_data.values():
            reason = group_data.get('finalization_reason', 'unknown')
            # Extract rule name from reason (format: "rule_name (details)")
            rule_name = reason.split('(')[0].strip() if '(' in reason else reason
            reason_counts[rule_name] = reason_counts.get(rule_name, 0) + 1
            total_alerts += group_data.get('size', 0)
        
        return {
            'total_finalized_groups': total_finalized,
            'total_alerts_in_finalized_groups': total_alerts,
            'finalization_reasons': reason_counts
        }
    
    def reset_group(self, group: List[NormalizedAlert]):
        """Reset finalization state for a group (useful for testing)."""
        group_id = self._get_group_id(group)
        if group_id in self.group_states:
            self.group_states[group_id]['is_finalized'] = False
            self.group_states[group_id]['finalization_reason'] = None
        self.finalized_group_ids.discard(group_id)
        self.finalized_groups_data.pop(group_id, None)
