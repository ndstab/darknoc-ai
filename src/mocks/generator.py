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

    Supports both CSV and Excel, but defaults to the new normalized CSV:
    `data/synthetic_alarms_normalized_*.csv`.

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
        if "timestamp" in df.columns and df["timestamp"].dtype == "object":
            df["timestamp"] = pd.to_datetime(df["timestamp"], errors="coerce")

        # Sort by timestamp if present
        if "timestamp" in df.columns:
            df = df.sort_values("timestamp")

        logger.info(f"Loading {len(df)} alerts from {file_path}")

        for _, row in df.iterrows():
            # For the new CSV data we can just yield the row as-is (dict)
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

    Uses the normalized CSV to infer:
      - Devices (deviceId/deviceIpAddress)
      - Customers
      - Locations (city/building/floor/rack)
      - Categories (Router, Server, Gateway, ...)
      - Technologies (MPLS, 5G, GPON, ...)
      - Source systems (Syslog, CloudWatch, ...)

    The topology connects:
      customer -> city -> building -> floor -> rack -> device
      category -> device
      technology -> device
      source_system -> device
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

        # Normalize missing columns
        for col in [
            "deviceId",
            "deviceIpAddress",
            "customerName",
            "locationCity",
            "locationBuilding",
            "locationFloor",
            "locationRack",
            "category",
            "technology",
            "source",
        ]:
            if col not in df.columns:
                df[col] = None

        # Iterate over rows to build hierarchical graph
        for _, row in df.iterrows():
            device_id = str(row["deviceId"]) if pd.notna(row["deviceId"]) else None
            device_ip = (
                str(row["deviceIpAddress"]) if pd.notna(row["deviceIpAddress"]) else None
            )
            customer = (
                str(row["customerName"]) if pd.notna(row["customerName"]) else None
            )
            city = str(row["locationCity"]) if pd.notna(row["locationCity"]) else None
            building = (
                str(row["locationBuilding"])
                if pd.notna(row["locationBuilding"])
                else None
            )
            floor = (
                str(row["locationFloor"]) if pd.notna(row["locationFloor"]) else None
            )
            rack = (
                str(row["locationRack"]) if pd.notna(row["locationRack"]) else None
            )
            category = (
                str(row["category"]) if pd.notna(row["category"]) else None
            )
            technology = (
                str(row["technology"]) if pd.notna(row["technology"]) else None
            )
            source_system = (
                str(row["source"]) if pd.notna(row["source"]) else None
            )

            # Skip rows without a device identifier
            if not device_id and not device_ip:
                continue

            # Device node (primary node used as alert "source")
            device_node = device_id or device_ip
            G.add_node(
                device_node,
                type="device",
                device_id=device_id,
                device_ip=device_ip,
                category=category,
                technology=technology,
            )

            # Customer -> City -> Building -> Floor -> Rack -> Device
            if customer:
                G.add_node(customer, type="customer")
                G.add_edge(customer, device_node)
            if city:
                city_node = f"{customer or 'GLOBAL'}::{city}"
                G.add_node(city_node, type="city")
                if customer:
                    G.add_edge(customer, city_node)
                G.add_edge(city_node, device_node)
            if building:
                bld_node = f"{city or 'UNKNOWN_CITY'}::{building}"
                G.add_node(bld_node, type="building")
                if city:
                    G.add_edge(city_node, bld_node)
                G.add_edge(bld_node, device_node)
            if floor:
                floor_node = f"{building or 'UNKNOWN_BUILDING'}::{floor}"
                G.add_node(floor_node, type="floor")
                if building:
                    G.add_edge(bld_node, floor_node)
                G.add_edge(floor_node, device_node)
            if rack:
                rack_node = f"{floor or 'UNKNOWN_FLOOR'}::{rack}"
                G.add_node(rack_node, type="rack")
                if floor:
                    G.add_edge(floor_node, rack_node)
                G.add_edge(rack_node, device_node)

            # Category -> Device
            if category:
                G.add_node(category, type="category")
                G.add_edge(category, device_node)

            # Technology -> Device
            if technology:
                G.add_node(technology, type="technology")
                G.add_edge(technology, device_node)

            # Source System -> Device
            if source_system:
                src_node = f"src::{source_system}"
                G.add_node(src_node, type="source_system")
                G.add_edge(src_node, device_node)

        logger.info(
            f"Created data-driven mock topology with {G.number_of_nodes()} nodes and {G.number_of_edges()} edges"
        )
        return G

    except Exception as e:
        logger.error(f"Error building data-driven topology: {e}")
        return _build_static_topology()

