"""Topology loading utilities."""
from src.topology.loader import get_topology, load_topology
from src.topology.neo4j_client import driver, close_driver
from src.topology.neo4j_queries import (
    resolve_primary_ci,
    fetch_triples,
    build_context_pack,
    get_node_by_ci_id,
    get_neighbors,
    get_affected_subgraph
)

__all__ = [
    'get_topology', 
    'load_topology',
    'driver',
    'close_driver',
    'resolve_primary_ci',
    'fetch_triples',
    'build_context_pack',
    'get_node_by_ci_id',
    'get_neighbors',
    'get_affected_subgraph'
]

