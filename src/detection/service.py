"""Detection engine for deduplication logic."""
from datetime import datetime, timedelta
from typing import List, Dict, Tuple, Optional
from src.models.schemas import NormalizedAlert
from src.core.config import settings
from src.core.logging import logger
from src.core.rules import get_rule_loader


class DetectionService:
    """Service for detecting and deduplicating alerts."""
    
    def __init__(self, deduplication_window_minutes: int = None, rules_file_path: Optional[str] = None):
        """
        Initialize the detection service.
        
        Args:
            deduplication_window_minutes: Time window for deduplication (defaults to rules file)
            rules_file_path: Optional path to rules file (defaults to config)
        """
        # Load rules
        self.rule_loader = get_rule_loader(rules_file_path or settings.rules_file_path)
        
        # Use window from rules file, or override if explicitly provided
        if deduplication_window_minutes is not None:
            self.deduplication_window = timedelta(minutes=deduplication_window_minutes)
        else:
            self.deduplication_window = timedelta(minutes=self.rule_loader.get_deduplication_window())
        
        # Get deduplication strategies from rules
        self.strategies = self.rule_loader.get_deduplication_strategies()
        logger.info(
            f"DetectionService initialized with {len(self.strategies)} deduplication strategies "
            f"(window: {self.deduplication_window.total_seconds()/60:.1f} minutes)"
        )
        
        self.active_alerts_buffer: List[NormalizedAlert] = []
    
    def _matches_strategy(self, alert1: NormalizedAlert, alert2: NormalizedAlert, strategy: Dict) -> bool:
        """
        Check if two alerts match according to a strategy.
        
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
            # Get field values from alerts
            val1 = getattr(alert1, field, None)
            val2 = getattr(alert2, field, None)
            
            # Check if field exists in alert schema
            if not hasattr(alert1, field) or not hasattr(alert2, field):
                logger.warning(f"Field '{field}' not found in alert schema, skipping")
                if require_all:
                    return False
                continue
            
            # Handle empty values - empty strings and None are considered "not set"
            # For require_all_fields=True, all fields must be non-empty and match
            if require_all:
                if val1 is None or val1 == "" or val2 is None or val2 == "":
                    return False
            
            # For exact matching
            if val1 == val2:
                matches.append(True)
            else:
                matches.append(False)
        
        # All fields must match if require_all_fields is True
        if require_all:
            return all(matches) and len(matches) == len(fields)
        else:
            # At least one field must match
            return any(matches)
    
    def check_deduplication(
        self, 
        new_alert: NormalizedAlert, 
        active_alerts_buffer: List[NormalizedAlert]
    ) -> Tuple[bool, NormalizedAlert]:
        """
        Check if an alert is a duplicate within the deduplication window.
        
        Uses dynamic rules from YAML configuration file. Strategies are evaluated
        in priority order until a match is found.
        
        Args:
            new_alert: The new alert to check
            active_alerts_buffer: Buffer of active alerts
            
        Returns:
            Tuple of (is_duplicate: bool, existing_alert: NormalizedAlert or new_alert)
        """
        window_start = new_alert.timestamp - self.deduplication_window
        
        # Evaluate strategies in priority order
        for strategy in self.strategies:
            strategy_name = strategy.get('name', 'unknown')
            
            for existing_alert in active_alerts_buffer:
                # Check if existing alert is within time window
                if existing_alert.timestamp < window_start:
                    continue
                
                # Check if alerts match according to this strategy
                if self._matches_strategy(new_alert, existing_alert, strategy):
                    logger.debug(
                        f"Duplicate alert detected: {new_alert.id} matches {existing_alert.id} "
                        f"(strategy: {strategy_name}, fields: {strategy.get('fields')})"
                    )
                    return True, existing_alert
        
        # Not a duplicate
        return False, new_alert
    
    def process_alert(self, alert: NormalizedAlert) -> Tuple[bool, NormalizedAlert]:
        """
        Process an alert through the detection pipeline.
        
        Args:
            alert: Alert to process
            
        Returns:
            Tuple of (is_duplicate: bool, alert: NormalizedAlert)
        """
        # Clean up old alerts from buffer
        self._cleanup_buffer(alert.timestamp)
        
        # Check for duplicates
        is_duplicate, processed_alert = self.check_deduplication(alert, self.active_alerts_buffer)
        
        # Add to buffer if not duplicate
        if not is_duplicate:
            self.active_alerts_buffer.append(processed_alert)
            # Log only at debug level to reduce noise
            logger.debug(f"New alert detected: {processed_alert.id} ({processed_alert.source}/{processed_alert.metric})")
        else:
            logger.debug(f"Duplicate alert filtered: {alert.id}")
        
        return is_duplicate, processed_alert
    
    def _cleanup_buffer(self, current_time: datetime):
        """Remove alerts older than the deduplication window from the buffer."""
        cutoff_time = current_time - self.deduplication_window
        self.active_alerts_buffer = [
            alert for alert in self.active_alerts_buffer
            if alert.timestamp >= cutoff_time
        ]

