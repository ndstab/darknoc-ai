"""Neo4j-specific topology queries for context building."""
from typing import List, Dict, Any, Optional
from src.topology.neo4j_client import driver
from src.core.logging import logger


def resolve_primary_ci(ci_refs: List[Dict[str, Any]]) -> str:
    """
    Resolve primary CI ID from ci_refs list.
    
    Args:
        ci_refs: List of CI references with 'role' and 'ci_id' fields
        
    Returns:
        Primary CI ID or empty string if not found
    """
    if not ci_refs:
        return ""
    primary = next((c for c in ci_refs if c.get("role") == "PRIMARY"), ci_refs[0] if ci_refs else None)
    if not primary:
        return ""
    return primary.get("ci_id", "")


def fetch_triples(start_ci_id: str, max_hops: int = 2, limit: int = 60) -> List[dict]:
    """
    Fetch topology triples (from, to, relationships) starting from a CI ID.
    
    Args:
        start_ci_id: Starting CI ID
        max_hops: Maximum number of hops to traverse
        limit: Maximum number of triples to return
        
    Returns:
        List of triples with 'from', 'to', and 'rels' fields
    """
    if not start_ci_id:
        return []
    
    # Try matching by ci_id across labels used in topology: Device, Interface, NF, Service
    q = f"""
    MATCH (start {{ci_id:$ci_id}})
    OPTIONAL MATCH p=(start)-[:HAS_INTERFACE|CONNECTED_TO|HOSTS|DEPENDS_ON|HAS_NF|HAS_DEVICE|HAS_SITE*1..{max_hops}]-(n)
    WITH p
    WHERE p IS NOT NULL
    RETURN collect(DISTINCT {{
      from: head(nodes(p)).ci_id,
      to: last(nodes(p)).ci_id,
      rels: [r IN relationships(p) | type(r)]
    }})[0..$limit] AS triples
    """
    
    try:
        with driver().session() as sess:
            rec = sess.run(q, ci_id=start_ci_id, limit=limit).single()
            return rec["triples"] if rec else []
    except Exception as e:
        logger.error(f"Error fetching triples for {start_ci_id}: {e}")
        return []


def build_context_pack(tenant: Dict[str, Any], ci_refs: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Build topology context pack from tenant and CI references.
    
    Args:
        tenant: Tenant information with enterprise_id and site_id
        ci_refs: List of CI references
        
    Returns:
        Dictionary with enterprise_id, site_id, start_ci, and triples
    """
    start_ci = resolve_primary_ci(ci_refs)
    triples = fetch_triples(start_ci_id=start_ci, max_hops=2, limit=60) if start_ci else []
    
    return {
        "enterprise_id": tenant.get("enterprise_id") if tenant else None,
        "site_id": tenant.get("site_id") if tenant else None,
        "start_ci": start_ci,
        "triples": triples
    }


def get_node_by_ci_id(ci_id: str) -> Optional[Dict[str, Any]]:
    """
    Get node information by CI ID.
    
    Args:
        ci_id: CI ID to look up
        
    Returns:
        Node properties as dictionary or None if not found
    """
    if not ci_id:
        return None
    
    q = """
    MATCH (n {ci_id:$ci_id})
    RETURN n
    LIMIT 1
    """
    
    try:
        with driver().session() as sess:
            rec = sess.run(q, ci_id=ci_id).single()
            if rec:
                node = rec["n"]
                return dict(node)
            return None
    except Exception as e:
        logger.error(f"Error getting node {ci_id}: {e}")
        return None


def get_neighbors(ci_id: str, max_hops: int = 1, limit: int = 50) -> List[Dict[str, Any]]:
    """
    Get neighboring nodes within N hops.
    
    Args:
        ci_id: Starting CI ID
        max_hops: Maximum number of hops
        limit: Maximum number of neighbors to return
        
    Returns:
        List of neighbor node information
    """
    if not ci_id:
        return []
    
    q = f"""
    MATCH (start {{ci_id:$ci_id}})
    OPTIONAL MATCH p=(start)-[*1..{max_hops}]-(n)
    WHERE p IS NOT NULL
    RETURN DISTINCT n.ci_id as ci_id,
           labels(n) as labels,
           properties(n) as properties,
           length(p) as hops
    LIMIT $limit
    """
    
    try:
        with driver().session() as sess:
            result = sess.run(q, ci_id=ci_id, limit=limit)
            neighbors = []
            for record in result:
                neighbors.append({
                    "ci_id": record["ci_id"],
                    "labels": record["labels"],
                    "properties": dict(record["properties"]),
                    "hops": record["hops"]
                })
            return neighbors
    except Exception as e:
        logger.error(f"Error getting neighbors for {ci_id}: {e}")
        return []


def get_affected_subgraph(ci_ids: List[str], max_hops: int = 1) -> Dict[str, Any]:
    """
    Get subgraph containing affected nodes and their neighbors.
    
    Args:
        ci_ids: List of CI IDs to include
        max_hops: Maximum hops to include neighbors
        
    Returns:
        Dictionary with nodes and metadata
    """
    if not ci_ids:
        return {"nodes": [], "node_count": 0}
    
    q = f"""
    MATCH (n)
    WHERE n.ci_id IN $ci_ids
    OPTIONAL MATCH p=(n)-[*0..{max_hops}]-(neighbor)
    WITH n, collect(DISTINCT neighbor) as neighbors
    RETURN n.ci_id as ci_id,
           labels(n) as labels,
           properties(n) as properties,
           [neighbor IN neighbors WHERE neighbor IS NOT NULL | neighbor.ci_id] as neighbor_ids
    """
    
    try:
        with driver().session() as sess:
            result = sess.run(q, ci_ids=ci_ids)
            nodes = []
            for record in result:
                nodes.append({
                    "ci_id": record["ci_id"],
                    "labels": record["labels"],
                    "properties": dict(record["properties"]),
                    "neighbor_ids": record["neighbor_ids"]
                })
            return {
                "nodes": nodes,
                "node_count": len(nodes)
            }
    except Exception as e:
        logger.error(f"Error getting affected subgraph: {e}")
        return {"nodes": [], "node_count": 0}

