"""Builder for incident context objects optimized for RCA analysis."""
from typing import List, Dict, Any
from datetime import datetime
from collections import defaultdict
import networkx as nx
from src.models.schemas import NormalizedAlert, Incident
from src.topology.loader import get_topology
from src.core.logging import logger


class ContextBuilder:
    """Builds incident context from grouped alerts optimized for LLM-based RCA."""
    
    def __init__(self):
        """Initialize the context builder."""
        self.topology = get_topology()
    
    def build_context(self, incident_group: List[NormalizedAlert]) -> Dict[str, Any]:
        """
        Build a context object optimized for RCA analysis.
        
        Focuses on information most impactful for root cause analysis:
        - Alert timeline and sequence
        - Severity distribution and escalation pattern
        - Topology relationships and paths
        - Key metrics and thresholds
        - First alerts (potential root causes)
        
        Args:
            incident_group: List of correlated alerts
            
        Returns:
            Dictionary containing formatted context information for RCA
        """
        if not incident_group:
            logger.warning("Attempted to build context for empty incident group")
            return {}
        
        logger.info(f"=" * 80)
        logger.info(f"BUILDING CONTEXT for group with {len(incident_group)} alerts")
        logger.info(f"=" * 80)
        
        # Sort alerts by timestamp for timeline analysis
        sorted_alerts = sorted(incident_group, key=lambda a: a.timestamp)
        first_alert = sorted_alerts[0]
        last_alert = sorted_alerts[-1]
        time_span = (last_alert.timestamp - first_alert.timestamp).total_seconds()
        
        # Extract topology nodes and build subgraph
        entities = [alert.entity or alert.source for alert in sorted_alerts if alert.entity or alert.source]
        sources = [alert.source for alert in sorted_alerts if alert.source]
        relevant_nodes = set(entities + sources)
        
        subgraph = self.topology.subgraph(relevant_nodes).copy() if relevant_nodes else nx.Graph()
        
        logger.info(f"  Extracted {len(relevant_nodes)} unique topology nodes")
        logger.info(f"  Topology subgraph: {subgraph.number_of_nodes()} nodes, {subgraph.number_of_edges()} edges")
        
        # Calculate severity distribution
        severity_dist = defaultdict(int)
        severity_level_dist = defaultdict(int)
        for alert in sorted_alerts:
            severity_dist[alert.severity] += 1
            severity_level_dist[alert.severity_level] += 1
        
        max_severity = max([alert.severity for alert in sorted_alerts])
        critical_alerts = [a for a in sorted_alerts if a.severity <= 2]
        
        # Identify first alerts by severity (potential root causes)
        first_critical = critical_alerts[0] if critical_alerts else None
        first_high_severity = [a for a in sorted_alerts if a.severity <= 3][:3]  # First 3 high severity
        
        # Group alerts by source/entity to identify affected components
        alerts_by_source = defaultdict(list)
        alerts_by_entity = defaultdict(list)
        for alert in sorted_alerts:
            if alert.source:
                alerts_by_source[alert.source].append(alert)
            if alert.entity:
                alerts_by_entity[alert.entity].append(alert)
        
        # Sort alerts within each group by timestamp
        for source in alerts_by_source:
            alerts_by_source[source].sort(key=lambda a: a.timestamp)
        for entity in alerts_by_entity:
            alerts_by_entity[entity].sort(key=lambda a: a.timestamp)
        
        # Extract unique values for context
        unique_tenants = list(set([alert.tenant for alert in sorted_alerts if alert.tenant]))
        unique_envs = list(set([alert.env for alert in sorted_alerts if alert.env]))
        unique_regions = list(set([alert.region for alert in sorted_alerts if alert.region]))
        unique_metrics = list(set([alert.metric for alert in sorted_alerts if alert.metric]))
        
        # Build timeline of key events
        timeline = []
        for alert in sorted_alerts[:10]:  # First 10 alerts for timeline
            timeline.append({
                "timestamp": alert.timestamp.isoformat(),
                "source": alert.source,
                "entity": alert.entity,
                "metric": alert.metric,
                "severity": alert.severity,
                "severity_level": alert.severity_level,
                "summary": alert.summary
            })
        
        # Build context dictionary optimized for RCA
        context = {
            # Core incident info
            "alert_count": len(sorted_alerts),
            "time_range": {
                "start": first_alert.timestamp.isoformat(),
                "end": last_alert.timestamp.isoformat(),
                "span_seconds": time_span,
                "span_minutes": round(time_span / 60, 2)
            },
            
            # Severity analysis (critical for RCA)
            "severity": {
                "max_severity": max_severity,
                "distribution": dict(severity_dist),
                "level_distribution": dict(severity_level_dist),
                "critical_count": len(critical_alerts),
                "first_critical_alert": {
                    "timestamp": first_critical.timestamp.isoformat(),
                    "source": first_critical.source,
                    "entity": first_critical.entity,
                    "metric": first_critical.metric,
                    "summary": first_critical.summary
                } if first_critical else None
            },
            
            # First alerts (potential root causes)
            "first_alerts": [
                {
                    "timestamp": a.timestamp.isoformat(),
                    "source": a.source,
                    "entity": a.entity,
                    "metric": a.metric,
                    "severity": a.severity,
                    "severity_level": a.severity_level,
                    "summary": a.summary
                }
                for a in first_high_severity
            ],
            
            # Timeline of key events
            "timeline": timeline,
            
            # Affected components
            "affected_components": {
                "sources": {
                    source: {
                        "alert_count": len(alerts),
                        "severities": list(set([a.severity_level for a in alerts])),
                        "first_alert": alerts[0].timestamp.isoformat()
                    }
                    for source, alerts in alerts_by_source.items()
                },
                "entities": {
                    entity: {
                        "alert_count": len(alerts),
                        "severities": list(set([a.severity_level for a in alerts])),
                        "first_alert": alerts[0].timestamp.isoformat()
                    }
                    for entity, alerts in alerts_by_entity.items()
                }
            },
            
            # Scope
            "scope": {
                "tenants": unique_tenants,
                "environments": unique_envs,
                "regions": unique_regions,
                "metrics": unique_metrics
            },
            
            # Topology (for dependency analysis)
            "topology": {
                "nodes": list(subgraph.nodes()),
                "edges": list(subgraph.edges()),
                "node_count": subgraph.number_of_nodes(),
                "edge_count": subgraph.number_of_edges(),
                "adjacency": {str(node): list(subgraph.neighbors(node)) for node in subgraph.nodes()}
            },
            
            # Key metrics with values (for threshold analysis)
            "metrics_with_values": [
                {
                    "metric": alert.metric,
                    "value": alert.metric_value,
                    "threshold": alert.metric_threshold,
                    "source": alert.source,
                    "entity": alert.entity,
                    "timestamp": alert.timestamp.isoformat(),
                    "severity": alert.severity
                }
                for alert in sorted_alerts
                if alert.metric_value is not None and alert.metric_threshold is not None
            ][:20]  # Limit to first 20 to avoid overwhelming context
        }
        
        logger.info(f"  Context Summary:")
        logger.info(f"    Total alerts: {context['alert_count']}")
        logger.info(f"    Time span: {context['time_range']['span_minutes']:.2f} minutes")
        logger.info(f"    Max severity: {context['severity']['max_severity']}")
        logger.info(f"    Critical alerts: {context['severity']['critical_count']}")
        logger.info(f"    Affected sources: {len(context['affected_components']['sources'])}")
        logger.info(f"    Affected entities: {len(context['affected_components']['entities'])}")
        logger.info(f"    Topology nodes: {context['topology']['node_count']}")
        logger.info(f"    Metrics with values: {len(context['metrics_with_values'])}")
        logger.info(f"=" * 80)
        
        return context
    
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
