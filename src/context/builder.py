"""Builder for incident context objects."""
from typing import List, Dict, Any
import networkx as nx
from src.models.schemas import NormalizedAlert, Incident
from src.topology.loader import get_topology
from src.core.logging import logger


class ContextBuilder:
    """Builds incident context from grouped alerts and topology."""
    
    def __init__(self):
        """Initialize the context builder."""
        self.topology = get_topology()
    
    def build_context(self, incident_group: List[NormalizedAlert]) -> Dict[str, Any]:
        """
        Build a context object from a group of alerts.
        
        Args:
            incident_group: List of correlated alerts
            
        Returns:
            Dictionary containing formatted context information
        """
        if not incident_group:
            logger.warning("Attempted to build context for empty incident group")
            return {}
        
        logger.info(f"=" * 80)
        logger.info(f"BUILDING CONTEXT for group with {len(incident_group)} alerts")
        logger.info(f"=" * 80)
        
        # Sort alerts by timestamp
        sorted_alerts = sorted(incident_group, key=lambda a: a.timestamp)
        
        # Extract relevant topology nodes (use entity or source)
        entities = [alert.entity or alert.source for alert in sorted_alerts]
        sources = [alert.source for alert in sorted_alerts]
        relevant_nodes = set(entities + sources)
        
        logger.info(f"  Extracted {len(relevant_nodes)} unique topology nodes from alerts")
        logger.info(f"    Entities: {list(set(entities))[:5]}{'...' if len(set(entities)) > 5 else ''}")
        logger.info(f"    Sources: {list(set(sources))[:5]}{'...' if len(set(sources)) > 5 else ''}")
        
        # Get subgraph of relevant topology
        subgraph = self.topology.subgraph(relevant_nodes).copy()
        logger.info(f"  Topology subgraph: {subgraph.number_of_nodes()} nodes, {subgraph.number_of_edges()} edges")
        
        # Extract summary statistics
        unique_tenants = list(set([alert.tenant for alert in sorted_alerts if alert.tenant]))
        unique_envs = list(set([alert.env for alert in sorted_alerts if alert.env]))
        unique_regions = list(set([alert.region for alert in sorted_alerts if alert.region]))
        unique_groups = list(set([alert.group for alert in sorted_alerts if alert.group]))
        unique_classes = list(set([alert.class_type for alert in sorted_alerts if alert.class_type]))
        max_sev = max([alert.severity for alert in sorted_alerts])
        time_span = (sorted_alerts[-1].timestamp - sorted_alerts[0].timestamp).total_seconds()
        
        logger.info(f"  Group Summary:")
        logger.info(f"    Time Range: {sorted_alerts[0].timestamp} to {sorted_alerts[-1].timestamp} ({time_span:.1f} seconds)")
        logger.info(f"    Tenants: {unique_tenants}")
        logger.info(f"    Environments: {unique_envs}")
        logger.info(f"    Regions: {unique_regions}")
        logger.info(f"    Groups: {unique_groups}")
        logger.info(f"    Classes: {unique_classes}")
        logger.info(f"    Max Severity: {max_sev}")
        
        # Build context dictionary
        context = {
            "alert_count": len(sorted_alerts),
            "time_range": {
                "start": sorted_alerts[0].timestamp.isoformat(),
                "end": sorted_alerts[-1].timestamp.isoformat()
            },
            "sources": list(set(sources)),
            "entities": list(set(entities)),
            "metrics": list(set([alert.metric for alert in sorted_alerts])),
            "groups": list(set([alert.group for alert in sorted_alerts])),
            "classes": list(set([alert.class_type for alert in sorted_alerts])),
            "tenants": list(set([alert.tenant for alert in sorted_alerts])),
            "envs": list(set([alert.env for alert in sorted_alerts])),
            "regions": list(set([alert.region for alert in sorted_alerts if alert.region])),
            "max_severity": max_sev,
            "alerts": [
                {
                    "id": alert.id,
                    "source": alert.source,
                    "entity": alert.entity,
                    "metric": alert.metric,
                    "summary": alert.summary,
                    "metric_value": alert.metric_value,
                    "metric_threshold": alert.metric_threshold,
                    "severity": alert.severity,
                    "severity_level": alert.severity_level,
                    "timestamp": alert.timestamp.isoformat(),
                    "action": alert.action,
                    "group": alert.group,
                    "class": alert.class_type,
                    "tenant": alert.tenant,
                    "env": alert.env,
                    "region": alert.region,
                    "topology_node": alert.topology_node,
                    "description": alert.description
                }
                for alert in sorted_alerts
            ],
            "topology": self._graph_to_dict(subgraph)
        }
        
        logger.info(f"  Context built successfully:")
        logger.info(f"    Total alerts in context: {context['alert_count']}")
        logger.info(f"    Unique metrics: {len(context['metrics'])}")
        logger.info(f"    Topology nodes in context: {len(context['topology']['nodes'])}")
        logger.info(f"    Topology edges in context: {len(context['topology']['edges'])}")
        logger.info(f"=" * 80)
        
        return context
    
    def _graph_to_dict(self, graph: nx.Graph) -> Dict[str, Any]:
        """
        Convert a NetworkX graph to a JSON-serializable dictionary.
        
        Args:
            graph: NetworkX graph
            
        Returns:
            Dictionary representation of the graph
        """
        return {
            "nodes": list(graph.nodes()),
            "edges": list(graph.edges()),
            "adjacency": {str(node): list(graph.neighbors(node)) for node in graph.nodes()}
        }
    
    def build_incident(self, incident_group: List[NormalizedAlert]) -> Incident:
        """
        Build an Incident object from a group of alerts.
        
        Args:
            incident_group: List of correlated alerts
            
        Returns:
            Incident object
        """
        logger.info(f"Building Incident object from {len(incident_group)} alerts")
        context = self.build_context(incident_group)
        
        incident = Incident(
            alerts=incident_group,
            topology_graph=context.get("topology", {})
        )
        
        logger.info(f"Incident object created with ID: {incident.id}")
        return incident

