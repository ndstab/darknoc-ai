import pandas as pd
from datetime import datetime
from typing import Iterator, Optional
import time
from models import Alert


class AlertStreamSimulator:
    """Simulates an alert stream by reading alerts from a data file and yielding them."""
    
    def __init__(self, data_file: str = 'data/matrecomm_synthetic_alerts.xlsx'):
        """
        Initialize the alert stream simulator.
        
        Args:
            data_file: Path to the Excel file containing alert data
        """
        self.data_file = data_file
        self.alerts: list[Alert] = []
        self._load_alerts()
    
    def _load_alerts(self):
        """Load alerts from the Excel file and convert them to Alert objects."""
        df = pd.read_excel(self.data_file)
        
        # Convert timestamp column to datetime if it's not already
        if df['timestamp'].dtype == 'object':
            df['timestamp'] = pd.to_datetime(df['timestamp'])
        
        # Sort by timestamp to process chronologically
        df = df.sort_values('timestamp')
        
        # Convert each row to an Alert object
        self.alerts = []
        for _, row in df.iterrows():
            alert = Alert(
                alert_id=str(row['alert_id']),
                timestamp=row['timestamp'].to_pydatetime() if hasattr(row['timestamp'], 'to_pydatetime') else row['timestamp'],
                alert_name=str(row['alert_name']),
                service=str(row['service']),
                resource=str(row['resource']),
                severity_score=float(row['severity_score']),
                env=str(row['env']),
                region=str(row['region']),
                value=float(row['value']) if pd.notna(row['value']) else None,
                description=str(row['description'])
            )
            self.alerts.append(alert)
        
        print(f"Loaded {len(self.alerts)} alerts from {self.data_file}")
    
    def stream_alerts(self, real_time: bool = False, speed_multiplier: float = 1.0) -> Iterator[Alert]:
        """
        Stream alerts one by one, simulating real-time arrival.
        
        Args:
            real_time: If True, wait between alerts based on actual time differences.
                     If False, yield alerts immediately.
            speed_multiplier: Multiplier for time delays (e.g., 2.0 = 2x faster, 0.5 = 2x slower)
        
        Yields:
            Alert objects in chronological order
        """
        if not self.alerts:
            return
        
        prev_timestamp = None
        
        for alert in self.alerts:
            # If real_time mode, calculate delay based on time difference
            if real_time and prev_timestamp is not None:
                time_diff = (alert.timestamp - prev_timestamp).total_seconds()
                # Apply speed multiplier
                delay = max(0, time_diff / speed_multiplier)
                if delay > 0:
                    time.sleep(delay)
            
            prev_timestamp = alert.timestamp
            yield alert
    
    def get_all_alerts(self) -> list[Alert]:
        """Get all alerts as a list (useful for batch processing)."""
        return self.alerts.copy()
    
    def get_alerts_in_time_window(self, start_time: datetime, end_time: datetime) -> list[Alert]:
        """
        Get alerts within a specific time window.
        
        Args:
            start_time: Start of the time window
            end_time: End of the time window
        
        Returns:
            List of alerts within the time window
        """
        return [
            alert for alert in self.alerts
            if start_time <= alert.timestamp <= end_time
        ]


def simulate_alert_stream(data_file: str = 'data/matrecomm_synthetic_alerts.xlsx', 
                          real_time: bool = False,
                          speed_multiplier: float = 1.0) -> Iterator[Alert]:
    """
    Convenience function to create and stream alerts.
    
    Args:
        data_file: Path to the Excel file containing alert data
        real_time: If True, wait between alerts based on actual time differences
        speed_multiplier: Multiplier for time delays
    
    Yields:
        Alert objects in chronological order
    """
    simulator = AlertStreamSimulator(data_file)
    yield from simulator.stream_alerts(real_time=real_time, speed_multiplier=speed_multiplier)

