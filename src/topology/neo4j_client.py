"""Neo4j client for topology operations."""
from neo4j import GraphDatabase
from typing import Optional
from src.core.config import settings
from src.core.logging import logger

_driver: Optional[GraphDatabase.driver] = None


def driver():
    """
    Get or create Neo4j driver instance.
    
    Returns:
        Neo4j driver instance
    """
    global _driver
    if _driver is None:
        try:
            _driver = GraphDatabase.driver(
                settings.neo4j_uri,
                auth=(settings.neo4j_user, settings.neo4j_pass)
            )
            # Test connection
            with _driver.session() as session:
                session.run("RETURN 1")
            logger.info(f"Connected to Neo4j at {settings.neo4j_uri}")
        except Exception as e:
            logger.error(f"Failed to connect to Neo4j: {e}")
            raise
    return _driver


def close_driver():
    """Close Neo4j driver connection."""
    global _driver
    if _driver:
        _driver.close()
        _driver = None
        logger.info("Neo4j driver closed")

