# Migration Guide: Mock Components → Real C++ Pipeline Integration

This document lists all mock/stub components that need to be replaced when integrating with the real C++ pipeline and external services.

---

## 1. **Alert Ingestion (src/ingestion/)**

### 🔴 Mock Component: `MockKafkaConsumer` (`src/ingestion/consumer.py`)
**Current Implementation:**
- Reads from Excel file (`data/matrecomm_synthetic_alerts.xlsx`)
- Uses `generate_stream()` from mocks
- Simulates async Kafka consumption with `asyncio.sleep(0.1)`

**What Needs to Change:**
- Replace with **real Kafka consumer** (e.g., `aiokafka`, `confluent-kafka`)
- Connect to actual Kafka topics/brokers from C++ pipeline
- Handle Kafka consumer groups, offsets, and error handling
- Remove Excel file dependency
- Real async message consumption from Kafka streams

**Integration Points:**
- Kafka broker endpoints (from C++ pipeline config)
- Topic names (e.g., `alerts-topic`, `events-topic`)
- Consumer group configuration
- Message format/schema validation

---

## 2. **Data Source (src/mocks/generator.py)**

### 🔴 Mock Component: `generate_stream()`
**Current Implementation:**
- Reads alerts from Excel file using `pandas.read_excel()`
- Converts Excel rows to alert dictionaries
- Yields alerts sequentially

**What Needs to Change:**
- **Remove entirely** - alerts will come from Kafka
- Or repurpose as a test data generator for development/testing

**Files Affected:**
- `src/ingestion/consumer.py` (imports `generate_stream`)
- `src/mocks/generator.py` (can keep for testing, but mark as test-only)

---

## 3. **Network Topology (src/mocks/generator.py, src/correlation/service.py, src/context/builder.py)**

### 🔴 Mock Component: `get_mock_topology()`
**Current Implementation:**
- Creates hardcoded NetworkX graph with static nodes/edges
- Manually defines topology: Gateway → LB → Web → DB
- Matches some resource names from Excel data

**What Needs to Change:**
- Replace with **Neo4j database queries** (or C++ API for topology)
- Query real-time network topology from Neo4j
- Handle dynamic topology changes
- Map C++ topology data structure to NetworkX graph (if needed)
- Cache topology with TTL for performance

**Integration Points:**
- Neo4j connection string/credentials
- Cypher queries to fetch topology:
  ```cypher
  MATCH (n)-[r]->(m) RETURN n, r, m
  ```
- Topology update events/subscriptions
- C++ API endpoint for topology queries (if exposed)

**Files Affected:**
- `src/correlation/service.py` (line 24: `self.topology = get_mock_topology()`)
- `src/context/builder.py` (line 14: `self.topology = get_mock_topology()`)
- `src/mocks/generator.py` (entire function)

**New Module Needed:**
- `src/topology/neo4j_client.py` - Neo4j connection and queries
- `src/topology/mapper.py` - Convert Neo4j results to NetworkX graph

---

## 4. **Root Cause Analysis (src/rca/service.py)**

### 🔴 Mock Component: `generate_narrative()` method
**Current Implementation:**
- Returns hardcoded placeholder string
- No actual LLM API call
- Comment says "In production, this would call an actual LLM API"

**What Needs to Change:**
- Integrate with **real LLM API** (OpenAI GPT-4, Anthropic Claude, etc.)
- Build proper prompt templates
- Handle API rate limiting, retries, and errors
- Stream responses if needed
- Cache narratives for similar incidents

**Integration Points:**
- LLM API credentials (API keys)
- Prompt engineering for RCA
- Model selection (GPT-4, Claude 3, etc.)
- Temperature and other parameters
- Cost management and usage tracking

**Files Affected:**
- `src/rca/service.py` (lines 49-73: `generate_narrative()` method)

**New Components Needed:**
- `src/rca/llm_client.py` - LLM API client wrapper
- `src/rca/prompts.py` - Prompt templates
- `src/rca/cache.py` - Narrative caching (optional)

---

## 5. **Data Storage (src/api/routers.py)**

### 🔴 Mock Component: In-memory lists
**Current Implementation:**
- `active_alerts_buffer: List[NormalizedAlert] = []` (line 22)
- `incidents: List[Incident] = []` (line 23)
- Stored in Python memory, lost on restart

**What Needs to Change:**
- Replace with **persistent database** (PostgreSQL, MongoDB, etc.)
- Or use C++ pipeline's storage if it exposes APIs
- Implement proper data models and migrations
- Add indexing for queries (by timestamp, source, incident_id, etc.)
- Handle concurrent access and transactions

**Integration Points:**
- Database connection string
- ORM (SQLAlchemy, Tortoise ORM) or raw queries
- Database schema/migrations
- C++ pipeline storage API (if available)

**Files Affected:**
- `src/api/routers.py` (lines 22-23: in-memory storage)
- All endpoints that read/write alerts and incidents

**New Components Needed:**
- `src/storage/database.py` - Database connection and models
- `src/storage/repositories.py` - Alert and Incident repositories
- `src/storage/models.py` - SQLAlchemy/Tortoise models

---

## 6. **Alert Normalization (src/ingestion/normalizer.py)**

### ⚠️ Potential Changes: Field Mapping
**Current Implementation:**
- Maps Excel schema to `NormalizedAlert`:
  - `resource` → `source`
  - `alert_name` → `metric`
  - `severity_score` → `severity`

**What Needs to Change:**
- Verify field mapping matches **C++ pipeline alert format**
- May need to adjust field names/types based on actual C++ schema
- Handle different alert formats from different sources
- Add validation for required fields

**Integration Points:**
- C++ pipeline alert schema/documentation
- Alert format specification
- Field type conversions if needed

**Files Affected:**
- `src/ingestion/normalizer.py` (entire file)
- `src/models/schemas.py` (may need schema adjustments)

---

## 7. **Configuration (src/core/config.py)**

### ⚠️ Potential Changes: New Environment Variables
**Current Implementation:**
- Basic config for API, logging, windows
- Data file path

**What Needs to Change:**
- Add Kafka configuration:
  - `KAFKA_BROKERS`
  - `KAFKA_TOPIC_ALERTS`
  - `KAFKA_CONSUMER_GROUP`
- Add Neo4j configuration:
  - `NEO4J_URI`
  - `NEO4J_USER`
  - `NEO4J_PASSWORD`
- Add LLM configuration:
  - `LLM_API_KEY`
  - `LLM_MODEL`
  - `LLM_API_URL`
- Add Database configuration:
  - `DATABASE_URL`
  - `DATABASE_POOL_SIZE`
- Add C++ Pipeline API endpoints (if exposed):
  - `CPP_PIPELINE_API_URL`
  - `CPP_PIPELINE_API_KEY`

**Files Affected:**
- `src/core/config.py` (add new settings)

---

## 8. **API Endpoints (src/api/routers.py)**

### ⚠️ Potential Changes: Endpoint Modifications
**Current Implementation:**
- `/ingest` - Accepts normalized alerts via POST
- `/incidents` - Returns in-memory incidents
- `/alerts` - Returns in-memory alerts

**What Needs to Change:**
- May need to add endpoints for C++ pipeline communication
- Add webhook endpoints if C++ pipeline pushes alerts
- Add health check endpoints for C++ pipeline
- Modify response formats if C++ pipeline expects specific structure
- Add authentication/authorization if required

**Integration Points:**
- C++ pipeline API contract
- Authentication mechanism (API keys, OAuth, etc.)
- Webhook URLs and callbacks

---

## 9. **Dependencies (requirements.txt)**

### New Dependencies Needed:
```txt
# Kafka
aiokafka>=0.10.0  # or confluent-kafka>=2.3.0

# Neo4j
neo4j>=5.0.0

# LLM APIs
openai>=1.0.0  # or anthropic>=0.7.0

# Database
sqlalchemy>=2.0.0  # or tortoise-orm>=0.20.0
psycopg2-binary>=2.9.0  # for PostgreSQL
# or pymongo>=4.0.0  # for MongoDB

# HTTP client for C++ API (if REST)
httpx>=0.25.0
```

---

## Summary: Priority Order for Migration

### Phase 1: Critical Path (Must Replace First)
1. ✅ **Alert Ingestion** - Replace `MockKafkaConsumer` with real Kafka consumer
2. ✅ **Data Storage** - Replace in-memory lists with database
3. ✅ **Alert Normalization** - Verify/update field mapping for C++ schema

### Phase 2: Core Functionality
4. ✅ **Network Topology** - Replace `get_mock_topology()` with Neo4j queries
5. ✅ **Configuration** - Add all new environment variables

### Phase 3: Enhanced Features
6. ✅ **RCA Service** - Replace mock LLM with real API
7. ✅ **API Endpoints** - Add/modify endpoints for C++ pipeline integration

### Phase 4: Cleanup
8. ✅ **Remove Mock Generators** - Remove or mark as test-only
9. ✅ **Update Documentation** - Update README with real integration details

---

## Testing Strategy

After migration:
- Keep mock generators in `src/mocks/` for unit testing
- Create integration tests with test Kafka/Neo4j instances
- Use test fixtures for LLM API mocking
- Add end-to-end tests with C++ pipeline test environment

---

## Notes

- All mock components are clearly marked with comments
- Mock functions can be kept for testing/development
- Consider feature flags to switch between mock and real implementations
- Add monitoring/logging for all external service calls
- Implement retry logic and circuit breakers for external APIs

