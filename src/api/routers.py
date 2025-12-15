"""FastAPI routers for /ingest and /incidents endpoints."""
from fastapi import APIRouter, HTTPException
from typing import List
from datetime import datetime
from src.models.schemas import NormalizedAlert, Incident
from src.ingestion.consumer import MockKafkaConsumer
from src.detection.service import DetectionService
from src.correlation.service import CorrelationService
from src.context.builder import ContextBuilder
from src.rca.service import RCAService
from src.core.logging import logger

router = APIRouter()

# Initialize services
detection_service = DetectionService()
correlation_service = CorrelationService()
context_builder = ContextBuilder()
rca_service = RCAService()

# In-memory storage (in production, use a database)
active_alerts_buffer: List[NormalizedAlert] = []
incidents: List[Incident] = []


@router.post("/ingest", response_model=dict)
async def ingest_alert(alert: NormalizedAlert):
    """
    Ingest a single alert.
    
    This endpoint receives a normalized alert, processes it through:
    1. Detection (deduplication)
    2. Correlation (grouping)
    3. Context building
    4. RCA generation
    """
    try:
        # Step 1: Detection (deduplication)
        is_duplicate, processed_alert = detection_service.process_alert(alert)
        
        if is_duplicate:
            return {
                "status": "duplicate",
                "alert_id": processed_alert.id,
                "message": "Alert was identified as a duplicate and filtered"
            }
        
        # Add to active buffer
        active_alerts_buffer.append(processed_alert)
        
        # Step 2: Correlation (grouping)
        alert_groups = correlation_service.group_alerts(active_alerts_buffer)
        
        # Step 3 & 4: Build incidents and generate RCA for new groups
        new_incidents = []
        for group in alert_groups:
            # Check if we already have an incident for this group
            group_ids = {a.id for a in group}
            existing_incident = None
            for incident in incidents:
                incident_ids = {a.id for a in incident.alerts}
                if group_ids.intersection(incident_ids):
                    existing_incident = incident
                    break
            
            if not existing_incident:
                # Build incident
                incident = context_builder.build_incident(group)
                # Generate RCA
                incident = rca_service.process_incident(incident)
                incidents.append(incident)
                new_incidents.append(incident)
        
        return {
            "status": "processed",
            "alert_id": processed_alert.id,
            "is_duplicate": False,
            "active_alerts_count": len(active_alerts_buffer),
            "incident_groups": len(alert_groups),
            "new_incidents": len(new_incidents)
        }
        
    except Exception as e:
        logger.error(f"Error ingesting alert: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/incidents", response_model=List[Incident])
async def get_incidents():
    """
    Get all incidents.
    
    Returns:
        List of all incidents with their alerts, topology, and narratives
    """
    return incidents


@router.get("/incidents/{incident_id}", response_model=Incident)
async def get_incident(incident_id: str):
    """
    Get a specific incident by ID.
    
    Args:
        incident_id: Incident identifier
        
    Returns:
        Incident object
    """
    for incident in incidents:
        if incident.id == incident_id:
            return incident
    
    raise HTTPException(status_code=404, detail=f"Incident {incident_id} not found")


@router.get("/alerts", response_model=List[NormalizedAlert])
async def get_active_alerts():
    """
    Get all active alerts in the buffer.
    
    Returns:
        List of active alerts
    """
    return active_alerts_buffer


@router.post("/ingest/batch", response_model=dict)
async def ingest_alerts_batch(alerts: List[NormalizedAlert]):
    """
    Ingest multiple alerts in a batch.
    
    Args:
        alerts: List of normalized alerts
        
    Returns:
        Summary of processing results
    """
    processed_count = 0
    duplicate_count = 0
    new_incidents_count = 0
    
    for alert in alerts:
        is_duplicate, _ = detection_service.process_alert(alert)
        if not is_duplicate:
            active_alerts_buffer.append(alert)
            processed_count += 1
        else:
            duplicate_count += 1
    
    # Re-correlate all alerts after batch
    alert_groups = correlation_service.group_alerts(active_alerts_buffer)
    
    # Build incidents for new groups
    for group in alert_groups:
        incident = context_builder.build_incident(group)
        incident = rca_service.process_incident(incident)
        incidents.append(incident)
        new_incidents_count += 1
    
    return {
        "status": "batch_processed",
        "total_alerts": len(alerts),
        "processed": processed_count,
        "duplicates": duplicate_count,
        "incident_groups": len(alert_groups),
        "new_incidents": new_incidents_count
    }

