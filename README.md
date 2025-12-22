# Dark NOC - AI Layer (Intelligence Pipeline)

A FastAPI-based Intelligence Pipeline for Network Operations Center platform, implementing Detection, Correlation, and Root Cause Analysis (RCA) capabilities.

## Overview

This system implements Phases 0, 1, and 2 of the Intelligence Pipeline:
- **Phase 0 (Planning):** Pydantic models for Alerts and Incidents
- **Phase 1 (Detection/Correlation):** Alert ingestion, deduplication (5-min window), and time/topology-based grouping
- **Phase 2 (RCA):** Context aggregation and LLM-ready prompt preparation

## Project Structure

```
darknoc/
├── src/
│   ├── core/           # Configuration and logging
│   ├── models/         # Pydantic schemas (NormalizedAlert, Incident)
│   ├── ingestion/      # Mock Kafka consumer + normalization
│   ├── detection/      # Deduplication logic (5-min sliding window)
│   ├── correlation/    # Time and topology-based grouping
│   ├── context/        # Incident context builder
│   ├── rca/            # RCA service with mock LLM caller
│   ├── api/            # FastAPI routers and main app
│   └── mocks/          # Alert stream and topology generators
├── data/               # Alert data files
├── main.py            # Application entry point
└── requirements.txt   # Python dependencies
```

## Features

### Detection Engine
- Deduplicates alerts based on `source` and `metric` within a 5-minute window
- Maintains an active alerts buffer with automatic cleanup

### Correlation Engine
- Groups alerts that share a `source` OR are connected in topology
- Time-based correlation within a 10-minute window
- Uses NetworkX to model network topology

### RCA Service
- Builds readable context from grouped alerts
- Multiple LLM provider support:
  - **Ollama** (local models like llama3, mistral, etc.) - Recommended for local development
  - **OpenAI** (GPT-4, GPT-3.5-turbo)
  - **HuggingFace** (local or API-based models)
  - **Mock** (for testing without LLM)
- Generates incident narratives

## Installation

1. Create and activate a virtual environment:
```bash
python3 -m venv env
source env/bin/activate  # On Windows: env\Scripts\activate
```

2. Install dependencies:
```bash
pip install -r requirements.txt
```

## Running the Application

Start the FastAPI server:
```bash
python main.py
```

The API will be available at `http://localhost:8000`

API Documentation:
- Swagger UI: `http://localhost:8000/docs`
- ReDoc: `http://localhost:8000/redoc`

## API Endpoints

### POST `/api/v1/ingest`
Ingest a single normalized alert. Returns processing status and incident information.

### GET `/api/v1/incidents`
Get all incidents with their alerts, topology, and narratives.

### GET `/api/v1/incidents/{incident_id}`
Get a specific incident by ID.

### GET `/api/v1/alerts`
Get all active alerts in the buffer.

### POST `/api/v1/ingest/batch`
Ingest multiple alerts in a batch.

## Data Schema

The system uses alert data from `data/matrecomm_synthetic_alerts.xlsx` with the following schema:
- `alert_id`: Unique alert identifier
- `timestamp`: Alert timestamp
- `alert_name`: Metric name (e.g., "CPUHigh", "DiskFull")
- `service`: Service name (e.g., "gateway-service")
- `resource`: Resource identifier (e.g., "node-01")
- `severity_score`: Severity (1-10)
- `env`: Environment (prod, dev, staging)
- `region`: Region identifier
- `value`: Metric value
- `description`: Alert description

## Configuration

Configuration is managed through environment variables (see `src/core/config.py`):

### General Settings
- `DEDUPLICATION_WINDOW_MINUTES`: Default 5
- `CORRELATION_WINDOW_MINUTES`: Default 10
- `LOG_LEVEL`: Default "INFO"
- `API_HOST`: Default "0.0.0.0"
- `API_PORT`: Default 8000

### RCA/LLM Provider Settings
- `RCA_PROVIDER`: Options: `"ollama"` (default), `"openai"`, `"huggingface"`, `"mock"`

#### Using Ollama (Local LLM)
1. Install Ollama: https://ollama.ai
2. Pull a model (e.g., llama3):
   ```bash
   ollama pull llama3
   ```
3. Start Ollama (usually runs automatically):
   ```bash
   ollama serve
   ```
4. Configure in `.env` or environment:
   ```bash
   RCA_PROVIDER=ollama
   OLLAMA_BASE_URL=http://localhost:11434  # Default
   OLLAMA_MODEL=llama3  # or llama3:8b, mistral, etc.
   ```

#### Using OpenAI
```bash
RCA_PROVIDER=openai
OPENAI_API_KEY=your-api-key
OPENAI_MODEL=gpt-4o-mini  # or gpt-4, gpt-3.5-turbo
```

#### Using HuggingFace
```bash
RCA_PROVIDER=huggingface
HUGGINGFACE_API_TOKEN=your-token  # Optional but recommended
HUGGINGFACE_MODEL=google/flan-t5-large
USE_LOCAL_MODEL=false  # Set to true for local models
```

## Tech Stack

- Python 3.11+
- FastAPI
- Pydantic v2
- NetworkX (for topology modeling)
- Pandas (for data processing)
- Uvicorn (ASGI server)

## Testing

### Test Ollama RCA Generation

To test RCA generation with Ollama:

1. Make sure Ollama is running and the model is available:
   ```bash
   ollama serve
   ollama list  # Check available models
   ollama pull llama3  # If not already pulled
   ```

2. Set the provider to Ollama (in `.env` or environment):
   ```bash
   export RCA_PROVIDER=ollama
   export OLLAMA_MODEL=llama3
   ```

3. Run the test script:
   ```bash
   python test_ollama_rca.py
   ```

This will:
- Process alerts until finding a finalized group
- Generate RCA using your local Ollama model
- Display the generated narrative
- Save the incident to a CSV file

### Test the Pipeline Components

Run the pipeline test script to verify detection, correlation, and RCA functionality:

```bash
python test_pipeline.py
```

This will:
- Test detection/deduplication engine
- Test correlation/grouping engine
- Test context building
- Test RCA narrative generation
- Test topology graph
- Run a full end-to-end pipeline test

### Test the API Endpoints

1. Start the FastAPI server:
```bash
python main.py
```

2. In another terminal, run the API test script:
```bash
python test_api.py
```

This will test:
- Health check endpoint
- Single alert ingestion
- Batch alert ingestion
- Getting incidents
- Getting active alerts

### Manual API Testing

You can also test the API manually using the Swagger UI:
1. Start the server: `python main.py`
2. Open `http://localhost:8000/docs` in your browser
3. Use the interactive API documentation to test endpoints

## Development

The system is designed as a standalone Python skeleton with mocks, ready for integration with:
- Real Kafka consumers
- Neo4j topology database
- LLM APIs (GPT-4, Claude, etc.)
