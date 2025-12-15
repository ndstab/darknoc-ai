"""Generators for fake alert streams and network topology."""
import pandas as pd
from typing import Iterator, Dict, Any
import networkx as nx
from datetime import datetime
import time
from src.core.config import settings
from src.core.logging import logger


def generate_stream(data_file: str = None) -> Iterator[Dict[str, Any]]:
    """
    Generate a stream of alerts from the data file.
    
    Yields:
        Dictionary representing a raw alert
    """
    file_path = data_file or settings.data_file_path
    
    try:
        df = pd.read_excel(file_path)
        
        # Convert timestamp column to datetime if needed
        if df['timestamp'].dtype == 'object':
            df['timestamp'] = pd.to_datetime(df['timestamp'])
        
        # Sort by timestamp
        df = df.sort_values('timestamp')
        
        logger.info(f"Loading {len(df)} alerts from {file_path}")
        
        for _, row in df.iterrows():
            alert_dict = {
                'alert_id': str(row['alert_id']),
                'timestamp': row['timestamp'].to_pydatetime() if hasattr(row['timestamp'], 'to_pydatetime') else row['timestamp'],
                'alert_name': str(row['alert_name']),
                'service': str(row['service']),
                'resource': str(row['resource']),
                'severity_score': int(row['severity_score']),
                'env': str(row['env']),
                'region': str(row['region']),
                'value': float(row['value']) if pd.notna(row['value']) else None,
                'description': str(row['description']) if pd.notna(row['description']) else None
            }
            yield alert_dict
            
    except Exception as e:
        logger.error(f"Error generating alert stream: {e}")
        # Fallback: yield empty stream
        return


def get_mock_topology() -> nx.DiGraph:
    """
    Create a mock network topology graph.
    
    Returns:
        NetworkX directed graph representing a simple Data Center topology:
        Gateway -> Load Balancer -> Web Server -> DB
    """
    G = nx.DiGraph()
    
    # Data Center Topology
    # Gateway layer
    G.add_node("gateway-01", type="gateway", tier=1)
    G.add_node("gateway-02", type="gateway", tier=1)
    
    # Load Balancer layer
    G.add_node("lb-01", type="load_balancer", tier=2)
    G.add_node("lb-02", type="load_balancer", tier=2)
    
    # Web Server layer
    G.add_node("web-01", type="web_server", tier=3)
    G.add_node("web-02", type="web_server", tier=3)
    G.add_node("web-03", type="web_server", tier=3)
    
    # Application layer (matching service names from data)
    G.add_node("gateway-service", type="service", tier=2)
    G.add_node("user-profile", type="service", tier=3)
    G.add_node("recommendation-engine", type="service", tier=3)
    G.add_node("auth-service", type="service", tier=3)
    G.add_node("analytics-engine", type="service", tier=3)
    
    # Database layer
    G.add_node("db-primary", type="database", tier=4)
    G.add_node("db-replica", type="database", tier=4)
    G.add_node("redis-1", type="cache", tier=3)
    G.add_node("redis-2", type="cache", tier=3)
    
    # Infrastructure nodes (matching resource names from data)
    G.add_node("node-01", type="compute", tier=3)
    G.add_node("node-02", type="compute", tier=3)
    G.add_node("node-03", type="compute", tier=3)
    G.add_node("node-04", type="compute", tier=3)
    G.add_node("node-05", type="compute", tier=3)
    G.add_node("kafka-01", type="message_queue", tier=3)
    G.add_node("k8s-pod-12", type="container", tier=3)
    
    # Connections: Gateway -> Load Balancer
    G.add_edge("gateway-01", "lb-01")
    G.add_edge("gateway-02", "lb-02")
    
    # Load Balancer -> Web Servers
    G.add_edge("lb-01", "web-01")
    G.add_edge("lb-01", "web-02")
    G.add_edge("lb-02", "web-02")
    G.add_edge("lb-02", "web-03")
    
    # Web Servers -> Services
    G.add_edge("web-01", "gateway-service")
    G.add_edge("web-02", "user-profile")
    G.add_edge("web-02", "recommendation-engine")
    G.add_edge("web-03", "auth-service")
    G.add_edge("web-03", "analytics-engine")
    
    # Services -> Compute Nodes
    G.add_edge("gateway-service", "node-01")
    G.add_edge("user-profile", "node-01")
    G.add_edge("user-profile", "node-02")
    G.add_edge("user-profile", "node-03")
    G.add_edge("recommendation-engine", "node-01")
    G.add_edge("auth-service", "node-05")
    G.add_edge("analytics-engine", "node-04")
    
    # Services -> Cache
    G.add_edge("user-profile", "redis-1")
    G.add_edge("recommendation-engine", "redis-1")
    G.add_edge("recommendation-engine", "redis-2")
    
    # Services -> Message Queue
    G.add_edge("analytics-engine", "kafka-01")
    
    # Services -> Database
    G.add_edge("user-profile", "db-primary")
    G.add_edge("recommendation-engine", "db-primary")
    G.add_edge("auth-service", "db-primary")
    G.add_edge("db-primary", "db-replica")
    
    # Container connections
    G.add_edge("recommendation-engine", "k8s-pod-12")
    
    logger.info(f"Created mock topology with {G.number_of_nodes()} nodes and {G.number_of_edges()} edges")
    
    return G

