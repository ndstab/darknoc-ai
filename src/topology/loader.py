"""Topology loader that reads from Neo4j."""
import networkx as nx
from src.topology.neo4j_client import driver
from src.core.logging import logger


def load_topology() -> nx.DiGraph:
    """
    Load network topology from Neo4j.
    
    Returns:
        NetworkX directed graph representing the topology
    """
    G = nx.DiGraph()
    
    try:
        with driver().session() as session:
            # Load all nodes (Enterprise, Site, Device, Interface, NF, Service)
            node_query = """
            MATCH (n)
            WHERE n.ci_id IS NOT NULL
            RETURN n.ci_id as ci_id, 
                   labels(n) as labels,
                   properties(n) as properties
            """
            
            result = session.run(node_query)
            node_count = 0
            for record in result:
                ci_id = record["ci_id"]
                labels = record["labels"]
                properties = dict(record["properties"])
                
                # Use ci_id as node identifier
                # Store labels and all properties as node attributes
                attrs = {
                    "labels": labels,
                    **properties
                }
                G.add_node(ci_id, **attrs)
                node_count += 1
            
            logger.info(f"Loaded {node_count} nodes from Neo4j")
            
            # Load all relationships
            edge_query = """
            MATCH (src)-[r]->(dst)
            WHERE src.ci_id IS NOT NULL AND dst.ci_id IS NOT NULL
            RETURN src.ci_id as src, 
                   dst.ci_id as dst,
                   type(r) as rel_type
            """
            
            result = session.run(edge_query)
            edge_count = 0
            for record in result:
                src = record["src"]
                dst = record["dst"]
                rel_type = record["rel_type"]
                
                if src in G and dst in G:
                    G.add_edge(src, dst, rel_type=rel_type, weight=1.0)
                    edge_count += 1
                else:
                    logger.debug(f"Skipping edge {src} -> {dst}: one or both nodes not in graph")
            
            logger.info(f"Loaded {edge_count} edges from Neo4j")
        
        logger.info(
            f"Loaded topology from Neo4j: {G.number_of_nodes()} nodes, {G.number_of_edges()} edges"
        )
        return G
        
    except Exception as e:
        logger.error(f"Error loading topology from Neo4j: {e}")
        logger.warning("Returning empty topology graph")
        return G


def get_topology() -> nx.DiGraph:
    """
    Get the network topology graph.
    
    This is the main entry point for getting topology data.
    It loads from Neo4j database.
    
    Returns:
        NetworkX directed graph representing the topology
    """
    return load_topology()

