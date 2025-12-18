"""Group finalization logic to determine when groups should stop accepting new alerts."""
from datetime import datetime, timedelta
from typing import List, Dict, Optional
from src.models.schemas import NormalizedAlert
from src.core.logging import logger


class GroupFinalizer:
    """
    Manages group lifecycle and determines when groups should be finalized
    (stop accepting new alerts and move to RCA processing).
    """
    
    def __init__(
        self,
        inactivity_window_minutes: int = 15,
        max_group_size: int = 100,
        min_group_size: int = 1
    ):
        """
        Initialize group finalizer.
        
        Args:
            inactivity_window_minutes: Time without new alerts before finalization
            max_group_size: Maximum alerts in a group before auto-finalization
            min_group_size: Minimum alerts required for finalization (1 = allow standalone)
        """
        self.inactivity_window = timedelta(minutes=inactivity_window_minutes)
        self.max_group_size = max_group_size
        self.min_group_size = min_group_size
        
        # Track group state: group_id -> (last_alert_time, is_finalized)
        self.group_states: Dict[str, Dict] = {}
    
    def _get_group_id(self, group: List[NormalizedAlert]) -> str:
        """Generate a stable ID for a group based on first alert."""
        if not group:
            return "empty"
        # Use first alert ID as base for group ID
        return f"group-{group[0].id[:20]}"
    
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
            Dict with state information:
            {
                'group_id': str,
                'is_finalized': bool,
                'last_alert_time': datetime,
                'time_since_last_alert': timedelta,
                'size': int,
                'finalization_reason': Optional[str]
            }
        """
        if not group:
            return {'is_finalized': False}
        
        group_id = self._get_group_id(group)
        last_alert_time = max(a.timestamp for a in group)
        
        # Initialize or update group state
        if group_id not in self.group_states:
            self.group_states[group_id] = {
                'first_seen': min(a.timestamp for a in group),
                'last_alert_time': last_alert_time,
                'is_finalized': False,
                'finalization_reason': None
            }
        else:
            # Update last alert time
            self.group_states[group_id]['last_alert_time'] = last_alert_time
        
        state = self.group_states[group_id]
        time_since_last = current_time - last_alert_time
        group_size = len(group)
        
        # Check finalization criteria
        is_finalized = state['is_finalized']
        finalization_reason = state.get('finalization_reason')
        
        if not is_finalized:
            # Check if group should be finalized
            if group_size >= self.max_group_size:
                is_finalized = True
                finalization_reason = f"max_size_reached ({group_size} >= {self.max_group_size})"
                state['is_finalized'] = True
                state['finalization_reason'] = finalization_reason
                logger.info(
                    f"Group {group_id[:20]} finalized: {finalization_reason}"
                )
            
            elif group_size >= self.min_group_size and time_since_last >= self.inactivity_window:
                is_finalized = True
                finalization_reason = f"inactivity_timeout ({time_since_last.total_seconds()/60:.1f} min >= {self.inactivity_window.total_seconds()/60:.1f} min)"
                state['is_finalized'] = True
                state['finalization_reason'] = finalization_reason
                logger.info(
                    f"Group {group_id[:20]} finalized: {finalization_reason}"
                )
        
        return {
            'group_id': group_id,
            'is_finalized': is_finalized,
            'last_alert_time': last_alert_time,
            'time_since_last_alert': time_since_last,
            'size': group_size,
            'finalization_reason': finalization_reason,
            'first_seen': state.get('first_seen', last_alert_time)
        }
    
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
            List of finalized groups ready for RCA processing
        """
        finalized = []
        
        for group in all_groups:
            state = self.update_group_state(group, current_time)
            if state['is_finalized']:
                finalized.append(group)
        
        return finalized
    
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
        state = self.update_group_state(group, current_time)
        return not state['is_finalized']
    
    def reset_group(self, group: List[NormalizedAlert]):
        """Reset finalization state for a group (useful for testing)."""
        group_id = self._get_group_id(group)
        if group_id in self.group_states:
            self.group_states[group_id]['is_finalized'] = False
            self.group_states[group_id]['finalization_reason'] = None

