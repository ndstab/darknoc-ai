"""Mock Kafka consumer for alert ingestion."""
import asyncio
from typing import AsyncIterator, Dict, Any
from src.ingestion.normalizer import normalize_alert
from src.mocks.generator import generate_stream
from src.core.logging import logger


class MockKafkaConsumer:
    """Mock Kafka consumer that simulates alert ingestion."""
    
    def __init__(self, data_file: str = "data/matrecomm_synthetic_alerts.xlsx"):
        """
        Initialize the mock consumer.
        
        Args:
            data_file: Path to the Excel file containing alert data
        """
        self.data_file = data_file
    
    async def consume(self) -> AsyncIterator[Dict[str, Any]]:
        """
        Consume alerts from the mock stream.
        
        Yields:
            Raw alert dictionaries
        """
        logger.info("Starting mock Kafka consumer")
        
        for alert_dict in generate_stream(self.data_file):
            yield alert_dict
            # Simulate async delay
            await asyncio.sleep(0.1)
    
    async def consume_normalized(self) -> AsyncIterator:
        """
        Consume and normalize alerts.
        
        Yields:
            NormalizedAlert objects
        """
        async for raw_alert in self.consume():
            normalized = normalize_alert(raw_alert)
            if normalized:
                yield normalized

