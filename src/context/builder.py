"""Builder for incident context objects."""
from typing import List, Dict, Any
import networkx as nx
from src.models.schemas import NormalizedAlert, Incident
from src.mocks.generator import get_mock_topology
from src.core.logging import logger


class ContextBuilder:
    """Builds incident context from grouped alerts and topology."""
    
    def __init__(self):
        """Initialize the context builder."""
        self.topology = get_mock_topology()
    
    def build_context(self, incident_group: List[NormalizedAlert]) -> Dict[str, Any]:
        """
        Build a context object from a group of alerts.
        
        Args:
            incident_group: List of correlated alerts
            
        Returns:
            Dictionary containing formatted context information
        """
        if not incident_group:
            return {}
        
        # Sort alerts by timestamp
        sorted_alerts = sorted(incident_group, key=lambda a: a.timestamp)
        
        # Extract relevant topology nodes
        sources = [alert.source for alert in sorted_alerts]
        relevant_nodes = set(sources)
        
        # Get subgraph of relevant topology
        subgraph = self.topology.subgraph(relevant_nodes).copy()
        
        # Build context dictionary
        context = {
            "alert_count": len(sorted_alerts),
            "time_range": {
                "start": sorted_alerts[0].timestamp.isoformat(),
                "end": sorted_alerts[-1].timestamp.isoformat()
            },
            "sources": list(set(sources)),
            "metrics": list(set([alert.metric for alert in sorted_alerts])),
            "services": list(set([alert.service for alert in sorted_alerts])),
            "max_severity": max([alert.severity for alert in sorted_alerts]),
            "alerts": [
                {
                    "id": alert.id,
                    "source": alert.source,
                    "metric": alert.metric,
                    "value": alert.value,
                    "severity": alert.severity,
                    "timestamp": alert.timestamp.isoformat(),
                    "service": alert.service,
                    "description": alert.description
                }
                for alert in sorted_alerts
            ],
            "topology": self._graph_to_dict(subgraph)
        }
        
        logger.info(f"Built context for {len(sorted_alerts)} alerts")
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
        context = self.build_context(incident_group)
        
        incident = Incident(
            alerts=incident_group,
            topology_graph=context.get("topology", {})
        )
        
        return incident

