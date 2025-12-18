"""Topology loader that reads from CSV files."""
import os
import pandas as pd
import networkx as nx
from src.core.logging import logger


def load_topology(
    nodes_file: str = "topo/mock_topology_nodes.csv",
    edges_file: str = "topo/mock_topology_edges.csv"
) -> nx.DiGraph:
    """
    Load network topology from CSV files.
    
    Args:
        nodes_file: Path to nodes CSV file
        edges_file: Path to edges CSV file
        
    Returns:
        NetworkX directed graph representing the topology
    """
    G = nx.DiGraph()
    
    try:
        # Load nodes
        if not os.path.exists(nodes_file):
            logger.warning(f"Nodes file not found: {nodes_file}, creating empty topology")
            return G
        
        nodes_df = pd.read_csv(nodes_file)
        logger.info(f"Loading {len(nodes_df)} nodes from {nodes_file}")
        
        # Add nodes with attributes
        for _, row in nodes_df.iterrows():
            node_id = str(row['topology_node_id'])
            attributes = {
                'tenant': str(row['tenant']) if pd.notna(row['tenant']) else None,
                'env': str(row['env']) if pd.notna(row['env']) else None,
                'entity': str(row['entity']) if pd.notna(row['entity']) else None,
                'component_type': str(row['component_type']) if pd.notna(row['component_type']) else None,
                'instance_num': float(row['instance_num']) if pd.notna(row['instance_num']) else None,
                'region_mode': str(row['region_mode']) if pd.notna(row['region_mode']) else None,
                'host_node': str(row['host_node']) if pd.notna(row['host_node']) else None,
                'node_kind': str(row['node_kind']) if pd.notna(row['node_kind']) else None,
            }
            G.add_node(node_id, **attributes)
        
        # Load edges
        if not os.path.exists(edges_file):
            logger.warning(f"Edges file not found: {edges_file}, topology will have no edges")
            return G
        
        edges_df = pd.read_csv(edges_file)
        logger.info(f"Loading {len(edges_df)} edges from {edges_file}")
        
        # Add edges with attributes
        for _, row in edges_df.iterrows():
            src = str(row['src'])
            dst = str(row['dst'])
            rel_type = str(row['rel_type']) if pd.notna(row['rel_type']) else None
            rel_weight = float(row['rel_weight']) if pd.notna(row['rel_weight']) else 1.0
            
            # Only add edge if both nodes exist
            if src in G and dst in G:
                G.add_edge(src, dst, rel_type=rel_type, weight=rel_weight)
            else:
                logger.debug(f"Skipping edge {src} -> {dst}: one or both nodes not found")
        
        logger.info(
            f"Loaded topology with {G.number_of_nodes()} nodes and {G.number_of_edges()} edges"
        )
        return G
        
    except Exception as e:
        logger.error(f"Error loading topology from CSV files: {e}")
        return G


def get_topology() -> nx.DiGraph:
    """
    Get the network topology graph.
    
    This is the main entry point for getting topology data.
    It loads from the CSV files in the topo/ directory.
    
    Returns:
        NetworkX directed graph representing the topology
    """
    return load_topology()

