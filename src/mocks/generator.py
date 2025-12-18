"""Generators for fake alert streams and network topology."""
import os
from typing import Iterator, Dict, Any

import networkx as nx
import pandas as pd

from src.core.config import settings
from src.core.logging import logger


def generate_stream(data_file: str = None) -> Iterator[Dict[str, Any]]:
    """
    Generate a stream of alerts from the data file.

    Supports both CSV and Excel, but defaults to the synthetic alerts CSV:
    `data/synthetic-alerts-*.csv`.

    Yields:
        Dictionary representing a raw alert row.
    """
    file_path = data_file or settings.data_file_path

    try:
        _, ext = os.path.splitext(file_path.lower())

        if ext == ".csv":
            df = pd.read_csv(file_path)
        else:
            df = pd.read_excel(file_path)

        # Ensure timestamp column exists and is datetime
        # New CSV uses 'occurred_at' instead of 'timestamp'
        timestamp_col = "occurred_at" if "occurred_at" in df.columns else "timestamp"
        if timestamp_col in df.columns and df[timestamp_col].dtype == "object":
            df[timestamp_col] = pd.to_datetime(df[timestamp_col], errors="coerce")

        # Sort by timestamp if present
        if timestamp_col in df.columns:
            df = df.sort_values(timestamp_col)

        logger.info(f"Loading {len(df)} alerts from {file_path}")

        for _, row in df.iterrows():
            # Yield the row as-is (dict)
            yield dict(row)

    except Exception as e:
        logger.error(f"Error generating alert stream: {e}")
        # Fallback: yield empty stream
        return


def _build_static_topology() -> nx.DiGraph:
    """
    Fallback static topology in case data-driven topology construction fails.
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

    logger.info(
        f"Created static mock topology with {G.number_of_nodes()} nodes and {G.number_of_edges()} edges"
    )
    return G


def get_mock_topology() -> nx.DiGraph:
    """
    Create a mock network topology graph driven by the alert data.

    Uses the synthetic-alerts CSV to infer:
      - Entities (entity)
      - Sources (source)
      - Topology nodes (topology_node)
      - Regions
      - Groups (group)
      - Classes (class)
      - Tenants (tenant)
      - Environments (env)

    The topology connects:
      region -> tenant -> env -> entity
      group -> entity
      class -> entity
      source -> entity
      topology_node -> entity
    """
    file_path = settings.data_file_path
    G = nx.DiGraph()

    try:
        _, ext = os.path.splitext(file_path.lower())
        if ext == ".csv":
            df = pd.read_csv(file_path)
        else:
            df = pd.read_excel(file_path)

        if df.empty:
            logger.warning("Topology CSV is empty, using static fallback topology")
            return _build_static_topology()

        # Normalize missing columns (handle both old and new CSV formats)
        for col in [
            "entity",
            "source",
            "topology_node",
            "region",
            "group",
            "class",
            "tenant",
            "env",
            # Legacy support
            "deviceId",
            "siteId",
            "category",
        ]:
            if col not in df.columns:
                df[col] = None

        # Iterate over rows to build hierarchical graph
        for _, row in df.iterrows():
            # New CSV fields
            entity = str(row["entity"]) if pd.notna(row["entity"]) else None
            source = str(row["source"]) if pd.notna(row["source"]) else None
            topology_node = str(row["topology_node"]) if pd.notna(row["topology_node"]) and str(row["topology_node"]).strip() != "" else None
            region = str(row["region"]) if pd.notna(row["region"]) else None
            group = str(row["group"]) if pd.notna(row["group"]) else None
            class_type = str(row["class"]) if pd.notna(row["class"]) else None
            tenant = str(row["tenant"]) if pd.notna(row["tenant"]) else None
            env = str(row["env"]) if pd.notna(row["env"]) else None

            # Skip rows without an entity
            if not entity:
                continue

            # Entity node (primary node used as alert "entity")
            entity_node = entity
            G.add_node(
                entity_node,
                type="entity",
                entity=entity,
                source=source,
                topology_node=topology_node,
                region=region,
                group=group,
                class_type=class_type,
                tenant=tenant,
                env=env,
            )

            # Region -> Tenant -> Env -> Entity hierarchy
            if region:
                region_node = f"region::{region}"
                G.add_node(region_node, type="region", region=region)
                G.add_edge(region_node, entity_node)
                
                if tenant:
                    tenant_node = f"{region}::tenant::{tenant}"
                    G.add_node(tenant_node, type="tenant", tenant=tenant, region=region)
                    G.add_edge(region_node, tenant_node)
                    
                    if env:
                        env_node = f"{tenant}::env::{env}"
                        G.add_node(env_node, type="env", env=env, tenant=tenant, region=region)
                        G.add_edge(tenant_node, env_node)
                        G.add_edge(env_node, entity_node)
                    else:
                        G.add_edge(tenant_node, entity_node)
                else:
                    # If no tenant, connect region directly to entity
                    pass
            elif tenant:
                # If no region but has tenant
                tenant_node = f"tenant::{tenant}"
                G.add_node(tenant_node, type="tenant", tenant=tenant)
                if env:
                    env_node = f"{tenant}::env::{env}"
                    G.add_node(env_node, type="env", env=env, tenant=tenant)
                    G.add_edge(tenant_node, env_node)
                    G.add_edge(env_node, entity_node)
                else:
                    G.add_edge(tenant_node, entity_node)

            # Group -> Entity
            if group:
                group_node = f"group::{group}"
                G.add_node(group_node, type="group", group=group)
                G.add_edge(group_node, entity_node)

            # Class -> Entity
            if class_type:
                class_node = f"class::{class_type}"
                G.add_node(class_node, type="class", class_type=class_type)
                G.add_edge(class_node, entity_node)

            # Source -> Entity
            if source:
                source_node = f"source::{source}"
                G.add_node(source_node, type="source", source=source)
                G.add_edge(source_node, entity_node)

            # Topology Node -> Entity
            if topology_node:
                topo_node = f"topo::{topology_node}"
                G.add_node(topo_node, type="topology_node", topology_node=topology_node)
                G.add_edge(topo_node, entity_node)
                # Also connect entity to topology node for bidirectional relationships
                G.add_edge(entity_node, topo_node)

        logger.info(
            f"Created data-driven mock topology with {G.number_of_nodes()} nodes and {G.number_of_edges()} edges"
        )
        return G

    except Exception as e:
        logger.error(f"Error building data-driven topology: {e}")
        return _build_static_topology()

