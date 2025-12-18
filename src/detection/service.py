"""Detection engine for deduplication logic."""
from datetime import datetime, timedelta
from typing import List, Dict, Tuple
from src.models.schemas import NormalizedAlert
from src.core.config import settings
from src.core.logging import logger


class DetectionService:
    """Service for detecting and deduplicating alerts."""
    
    def __init__(self, deduplication_window_minutes: int = None):
        """
        Initialize the detection service.
        
        Args:
            deduplication_window_minutes: Time window for deduplication (defaults to config)
        """
        self.deduplication_window = timedelta(
            minutes=deduplication_window_minutes or settings.deduplication_window_minutes
        )
        self.active_alerts_buffer: List[NormalizedAlert] = []
    
    def check_deduplication(
        self, 
        new_alert: NormalizedAlert, 
        active_alerts_buffer: List[NormalizedAlert]
    ) -> Tuple[bool, NormalizedAlert]:
        """
        Check if an alert is a duplicate within the deduplication window.
        
        Logic: If an alert with the same dedup_key exists in the buffer
        within the last N minutes, mark as duplicate. If dedup_key is not available,
        fall back to source + metric matching.
        
        Args:
            new_alert: The new alert to check
            active_alerts_buffer: Buffer of active alerts
            
        Returns:
            Tuple of (is_duplicate: bool, existing_alert: NormalizedAlert or new_alert)
        """
        window_start = new_alert.timestamp - self.deduplication_window
        
        # Primary strategy: Use dedup_key if available
        if new_alert.dedup_key:
            for existing_alert in active_alerts_buffer:
                if (existing_alert.dedup_key == new_alert.dedup_key and
                    existing_alert.timestamp >= window_start):
                    logger.debug(
                        f"Duplicate alert detected: {new_alert.id} matches {existing_alert.id} "
                        f"(dedup_key: {new_alert.dedup_key})"
                    )
                    return True, existing_alert
        
        # Fallback strategy: same source AND same metric within the window
        for existing_alert in active_alerts_buffer:
            if (existing_alert.source == new_alert.source and
                existing_alert.metric == new_alert.metric and
                existing_alert.timestamp >= window_start):
                logger.debug(
                    f"Duplicate alert detected: {new_alert.id} matches {existing_alert.id} "
                    f"(source: {new_alert.source}, metric: {new_alert.metric})"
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

