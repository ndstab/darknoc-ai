# Noise Reduction and Grouping Logic

This document describes all the noise reduction and grouping strategies used in the Dark NOC platform.

## Alert Structure

The platform uses a structured alert format with the following key fields:
- **id**: Unique alert identifier
- **action**: Alert action (trigger, update, resolve)
- **occurred_at**: Timestamp when alert occurred
- **dedup_key**: Deduplication key for grouping similar alerts
- **severity**: Severity level (critical, error, warning, info)
- **summary**: Alert summary/description
- **source**: Source system/service (e.g., cache-redis, database-cluster)
- **group**: Group category (e.g., security, database, infrastructure)
- **class**: Class type (e.g., security, availability, performance, capacity, compliance)
- **entity**: Entity name (e.g., cache-redis-4, database-cluster-10)
- **tenant**: Tenant name (e.g., oscorp, wayne-enterprises)
- **env**: Environment (dev, prod, staging)
- **topology_node**: Topology node identifier (optional)
- **region**: Geographic region (e.g., us-east-1, ap-south-1)
- **tags**: Semicolon-separated tags
- **metric_value**: Metric value (optional)
- **metric_threshold**: Metric threshold (optional)

---

## 1. Noise Reduction (Detection Service)

### Deduplication Logic
**Location**: `src/detection/service.py`

**Purpose**: Filter out duplicate alerts to reduce noise and prevent alert flooding.

**Strategy** (Priority Order):

#### Primary Strategy: Deduplication Key Matching
- An alert is considered a duplicate if:
  1. **Same `dedup_key`** AND
  2. **Within deduplication window** (default: 5 minutes)
  
  The `dedup_key` is a unique identifier provided by the alert source system that groups alerts that represent the same underlying issue. This is the most reliable method for deduplication.

#### Fallback Strategy: Source + Metric Matching
- If `dedup_key` is not available or doesn't match, an alert is considered a duplicate if:
  1. **Same `source`** (source system/service) AND
  2. **Same `metric`** (alert summary/type) AND
  3. **Within deduplication window** (default: 5 minutes)

**Configuration**:
- `deduplication_window_minutes`: Default is 5 minutes (configurable in `src/core/config.py`)

**How It Works**:
1. When a new alert arrives, the system checks against an active alerts buffer
2. The buffer maintains alerts from the last N minutes (deduplication window)
3. If a match is found using either strategy, the alert is marked as duplicate
4. Duplicate alerts are filtered out and not passed to correlation
5. Non-duplicate alerts are added to the buffer and passed to correlation

**Examples**:

**Example 1: Deduplication Key Matching**
```
Alert 1: dedup_key="cache-redis-security-2", source="cache-redis", summary="Potential DDoS attack", occurred_at="10:00:00"
Alert 2: dedup_key="cache-redis-security-2", source="cache-redis", summary="Potential DDoS attack", occurred_at="10:02:30"
→ ❌ Duplicate (same dedup_key within 5 min window)

Alert 3: dedup_key="cache-redis-security-2", source="cache-redis", summary="Potential DDoS attack", occurred_at="10:06:00"
→ ✅ New alert (same dedup_key but outside 5 min window)
```

**Example 2: Source + Metric Matching (Fallback)**
```
Alert 1: dedup_key="", source="database-cluster", metric="Service unavailable", occurred_at="10:00:00"
Alert 2: dedup_key="", source="database-cluster", metric="Service unavailable", occurred_at="10:02:30"
→ ❌ Duplicate (same source + same metric within 5 min window)

Alert 3: dedup_key="", source="database-cluster", metric="High CPU usage", occurred_at="10:03:00"
→ ✅ New alert (different metric)

Alert 4: dedup_key="", source="cache-redis", metric="Service unavailable", occurred_at="10:03:30"
→ ✅ New alert (different source)
```

**Example 3: Different Entities, Same Dedup Key**
```
Alert 1: dedup_key="database-cluster-availability-45", entity="database-cluster-10", occurred_at="10:00:00"
Alert 2: dedup_key="database-cluster-availability-45", entity="database-cluster-10", occurred_at="10:01:00"
→ ❌ Duplicate (same dedup_key, even if other fields differ)
```

---

## 2. Alert Grouping (Correlation Service)

### Grouping Strategies
**Location**: `src/correlation/service.py`

**Purpose**: Group related alerts into incidents for better analysis, root cause analysis (RCA), and incident management.

**Time Window**: Default 10 minutes (configurable via `correlation_window_minutes`)

**How It Works**:
1. Alerts are sorted by timestamp
2. For each alert, the system checks if it's related to any existing group
3. Related alerts are grouped together if they occur within the correlation window
4. Multiple grouping strategies are evaluated in priority order
5. Once a match is found, the alert is added to that group and no further strategies are checked
6. If no match is found, a new group is created

### Strategy Priority (Highest to Lowest)

#### 1. **Deduplication Key Grouping** (Highest Priority)
- **Criteria**: Same `dedup_key`
- **Use Case**: Alerts that share the same deduplication key are considered part of the same incident, even if they occur at different times or have different actions (trigger, update, resolve)
- **Rationale**: The dedup_key is explicitly designed to group related alerts representing the same underlying issue
- **Example**: 
  ```
  Alert 1: dedup_key="cache-redis-security-2", action="trigger", occurred_at="10:00:00"
  Alert 2: dedup_key="cache-redis-security-2", action="update", occurred_at="10:05:00"
  Alert 3: dedup_key="cache-redis-security-2", action="resolve", occurred_at="10:15:00"
  → Grouped together (same dedup_key)
  ```

#### 2. **Entity + Class Grouping**
- **Criteria**: Same `entity` AND same `class` (class_type)
- **Use Case**: All alerts of the same class type (security, availability, performance, etc.) affecting the same entity
- **Rationale**: Entities represent specific resources (e.g., cache-redis-4), and alerts of the same class type on the same entity are likely related
- **Example**:
  ```
  Alert 1: entity="cache-redis-4", class="security", summary="Unauthorized access attempt"
  Alert 2: entity="cache-redis-4", class="security", summary="Failed authentication attempts"
  → Grouped together (same entity + same class)
  ```

#### 3. **Entity + Group Grouping**
- **Criteria**: Same `entity` AND same `group`
- **Use Case**: All alerts from the same group category affecting the same entity
- **Rationale**: Groups represent categories (security, database, infrastructure), and alerts from the same group on the same entity are likely part of a broader incident
- **Example**:
  ```
  Alert 1: entity="database-cluster-10", group="database", summary="Service unavailable"
  Alert 2: entity="database-cluster-10", group="database", summary="Connection limit approaching"
  → Grouped together (same entity + same group)
  ```

#### 4. **Tenant + Environment + Region Grouping**
- **Criteria**: Same `tenant` AND same `env` AND same `region`
- **Use Case**: Multi-entity incidents affecting a specific tenant's environment in a specific region
- **Rationale**: Alerts affecting the same tenant's environment in the same region are likely part of a regional outage or incident
- **Example**:
  ```
  Alert 1: tenant="oscorp", env="prod", region="us-east-1", entity="cache-redis-4"
  Alert 2: tenant="oscorp", env="prod", region="us-east-1", entity="database-cluster-10"
  Alert 3: tenant="oscorp", env="prod", region="us-east-1", entity="load-balancer-8"
  → Grouped together (same tenant + env + region)
  ```

#### 5. **Topology Node + Class Grouping**
- **Criteria**: Same `topology_node` AND same `class` (class_type)
- **Use Case**: Alerts of the same class type affecting the same topology node
- **Rationale**: Topology nodes represent infrastructure components, and alerts of the same class type on the same node indicate a node-level issue
- **Note**: Empty topology_node values are excluded from this strategy
- **Example**:
  ```
  Alert 1: topology_node="node-5", class="performance", entity="cache-redis-4"
  Alert 2: topology_node="node-5", class="performance", entity="monitoring-agent-6"
  → Grouped together (same topology_node + same class)
  ```

#### 6. **Source + Class Grouping**
- **Criteria**: Same `source` AND same `class` (class_type)
- **Use Case**: All alerts of the same class type from the same source system/service
- **Rationale**: Source represents the service/system generating alerts, and alerts of the same class type from the same source indicate a service-level issue
- **Example**:
  ```
  Alert 1: source="cache-redis", class="availability", entity="cache-redis-4"
  Alert 2: source="cache-redis", class="availability", entity="cache-redis-5"
  → Grouped together (same source + same class)
  ```

#### 7. **Region + Group Grouping**
- **Criteria**: Same `region` AND same `group`
- **Use Case**: Regional incidents affecting multiple entities of the same group category
- **Rationale**: Alerts from the same group category in the same region may indicate a regional infrastructure issue
- **Example**:
  ```
  Alert 1: region="us-east-1", group="database", entity="database-cluster-7"
  Alert 2: region="us-east-1", group="database", entity="database-cluster-10"
  → Grouped together (same region + same group)
  ```

#### 8. **Tenant + Group Grouping**
- **Criteria**: Same `tenant` AND same `group`
- **Use Case**: Tenant-level incidents affecting multiple entities of the same group category
- **Rationale**: Alerts from the same group category affecting the same tenant indicate a tenant-level issue
- **Example**:
  ```
  Alert 1: tenant="oscorp", group="security", entity="cache-redis-4"
  Alert 2: tenant="oscorp", group="security", entity="auth-service-8"
  → Grouped together (same tenant + same group)
  ```

#### 9. **Topology-Based Correlation** (Lowest Priority)
- **Criteria**: Entities connected in the network topology graph
- **Use Case**: Infrastructure correlation - alerts from connected entities in the topology
- **Rationale**: Alerts from entities that are connected in the infrastructure topology may indicate cascading failures or related infrastructure issues
- **How It Works**: The system checks if there's a path between two entities in the topology graph (bidirectional)
- **Example**:
  ```
  Alert 1: entity="load-balancer-8", source="load-balancer"
  Alert 2: entity="web-server-2", source="web-server"
  → Grouped together if load-balancer-8 → web-server-2 exists in topology
  ```

---

## 3. Grouping Examples

### Example 1: Deduplication Key Grouping
```
Alert 1: dedup_key="cache-redis-security-2", action="trigger", entity="cache-redis-4", occurred_at="10:00:00"
Alert 2: dedup_key="cache-redis-security-2", action="update", entity="cache-redis-4", occurred_at="10:05:00"
Alert 3: dedup_key="cache-redis-security-2", action="resolve", entity="cache-redis-4", occurred_at="10:15:00"
→ Grouped together (Strategy: dedup_key)
→ Group Name: "Dedup-cache-redis-security-2"
```

### Example 2: Entity + Class Grouping
```
Alert 1: entity="cache-redis-4", class="security", summary="Unauthorized access attempt", occurred_at="10:00:00"
Alert 2: entity="cache-redis-4", class="security", summary="Failed authentication attempts", occurred_at="10:02:00"
→ Grouped together (Strategy: entity_class)
→ Group Name: "cache-redis-4-security"
```

### Example 3: Tenant + Environment + Region Grouping
```
Alert 1: tenant="oscorp", env="prod", region="us-east-1", entity="cache-redis-4", summary="High CPU", occurred_at="10:00:00"
Alert 2: tenant="oscorp", env="prod", region="us-east-1", entity="database-cluster-10", summary="Slow queries", occurred_at="10:01:00"
Alert 3: tenant="oscorp", env="prod", region="us-east-1", entity="load-balancer-8", summary="Connection limit", occurred_at="10:02:00"
→ Grouped together (Strategy: tenant_env_region)
→ Group Name: "oscorp-prod-us-east-1"
```

### Example 4: Topology Node + Class Grouping
```
Alert 1: topology_node="node-5", class="performance", entity="cache-redis-4", summary="High CPU", occurred_at="10:00:00"
Alert 2: topology_node="node-5", class="performance", entity="monitoring-agent-6", summary="Memory usage above 80%", occurred_at="10:01:00"
→ Grouped together (Strategy: topology_node_class)
→ Group Name: "node-5-performance"
```

### Example 5: Source + Class Grouping
```
Alert 1: source="database-cluster", class="availability", entity="database-cluster-7", summary="Service unavailable", occurred_at="10:00:00"
Alert 2: source="database-cluster", class="availability", entity="database-cluster-10", summary="Replica count below minimum", occurred_at="10:01:00"
→ Grouped together (Strategy: source_class)
→ Group Name: "database-cluster-availability"
```

### Example 6: Region + Group Grouping
```
Alert 1: region="us-east-1", group="database", entity="database-cluster-7", occurred_at="10:00:00"
Alert 2: region="us-east-1", group="database", entity="database-cluster-10", occurred_at="10:01:00"
→ Grouped together (Strategy: region_group)
→ Group Name: "us-east-1-database"
```

### Example 7: Topology-Based Correlation
```
Topology: cache-redis-4 → load-balancer-8 → web-server-2

Alert 1: entity="cache-redis-4", source="cache-redis", occurred_at="10:00:00"
Alert 2: entity="load-balancer-8", source="load-balancer", occurred_at="10:01:00"
Alert 3: entity="web-server-2", source="web-server", occurred_at="10:02:00"
→ Grouped together (Strategy: topology)
→ Group Name: "Group-infrastructure-performance-3alerts"
```

---

## 4. Configuration

### Detection Settings
```python
# src/core/config.py
deduplication_window_minutes: int = 5  # Time window for deduplication (default: 5 minutes)
```

### Correlation Settings
```python
# src/core/config.py
correlation_window_minutes: int = 10  # Time window for correlation (default: 10 minutes)
```

### Data Source
```python
# src/core/config.py
data_file_path: str = "data/synthetic-alerts-1765991868096.csv"  # Path to alert data CSV
```

---

## 5. Output

### Detection Output
- **New Alert**: Passed through to correlation service
- **Duplicate Alert**: Filtered out (not passed to correlation, logged at debug level)

### Correlation Output
- **Alert Groups**: List of alert groups, where each group contains related alerts
- **Group Metadata**: 
  - Group ID (auto-generated)
  - Group name (descriptive name based on grouping strategy)
  - Group size (number of alerts in group)
  - Severities (set of severity levels in group)
  - Time range (first and last alert timestamps)
  - Grouping strategy used

---

## 6. Key Differences from Previous Version

### Deduplication Changes
- **Previous**: Used `source` + `metric` matching only
- **Current**: Primary strategy uses `dedup_key`, with `source` + `metric` as fallback
- **Benefit**: More accurate deduplication when dedup_key is available

### Grouping Changes
- **Previous**: Strategies based on `trace_id`, `signature_text`, `site_id`, `domain_hint`, `alarm_code`
- **Current**: Strategies based on `dedup_key`, `entity`, `group`, `class`, `tenant`, `env`, `region`, `topology_node`
- **Benefit**: Better alignment with modern alert structures and multi-tenant environments

### New Fields Utilized
- `dedup_key`: Primary deduplication and grouping mechanism
- `entity`: Entity-level grouping (replaces device-level)
- `group`: Category-based grouping
- `class`: Class type-based grouping (security, availability, performance, etc.)
- `tenant`: Multi-tenant support
- `env`: Environment-aware grouping
- `topology_node`: Infrastructure-aware grouping

---

## 7. Future Enhancements

Potential improvements:
1. **Machine Learning**: Learn correlation patterns from historical data
2. **Severity-Based Grouping**: Prioritize grouping by severity levels
3. **Temporal Patterns**: Detect recurring patterns over time
4. **Geographic Clustering**: Enhanced geographic grouping using lat/lon if available
5. **Tag-Based Grouping**: Utilize tags field for additional correlation strategies
6. **Metric Threshold Analysis**: Use metric_value and metric_threshold for intelligent grouping
7. **Action-Based Grouping**: Group trigger/update/resolve actions for the same incident
8. **Dynamic Window Sizing**: Adjust correlation windows based on alert volume and patterns

