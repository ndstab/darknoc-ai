"""RCA service with LLM integration for generating root cause analysis."""
import json
import os
from typing import Dict, Any, Optional, List
from datetime import datetime
import csv
from src.models.schemas import Incident, NormalizedAlert
from src.topology.neo4j_queries import build_context_pack
from src.core.config import settings
from src.core.logging import logger

# Try to import requests for Ollama API calls
try:
    import requests
    HAS_REQUESTS = True
except ImportError:
    HAS_REQUESTS = False


class RCAService:
    """Service for generating Root Cause Analysis narratives using LLM."""
    
    def __init__(self):
        """Initialize RCA service with Ollama provider."""
        self.provider = settings.rca_provider.lower()
        
        if self.provider == "ollama":
            self._init_ollama()
        elif self.provider == "mock":
            logger.info("Using mock LLM provider for RCA")
        else:
            logger.warning(f"Unknown RCA provider: {self.provider}, falling back to mock")
            self.provider = "mock"
    
    def _init_ollama(self):
        """Initialize Ollama client."""
        try:
            if not HAS_REQUESTS:
                logger.error("requests library not installed. Install with: pip install requests")
                self.provider = "mock"
                return
            
            # Test connection to Ollama
            base_url = settings.ollama_base_url
            model = settings.ollama_model
            
            # Store base URL and model for later use
            self._ollama_base_url = base_url
            self._ollama_model = model
            
            # Test if Ollama is running by checking if the model is available
            try:
                response = requests.get(
                    f"{base_url}/api/tags",
                    timeout=5
                )
                response.raise_for_status()
                models = response.json().get("models", [])
                model_names = [m.get("name", "") for m in models]
                
                # Check if the requested model is available
                if model not in model_names:
                    logger.warning(f"Model '{model}' not found in Ollama. Available models: {', '.join(model_names)}")
                    logger.info(f"Attempting to use '{model}' anyway (Ollama will pull it if needed)")
                
                logger.info(f"Ollama client initialized (base_url: {base_url}, model: {model})")
            except requests.exceptions.ConnectionError:
                logger.error(f"Cannot connect to Ollama at {base_url}. Make sure Ollama is running.")
                logger.info("Start Ollama with: ollama serve (or it may already be running in the background)")
                self.provider = "mock"
            except requests.exceptions.Timeout:
                logger.error(f"Timeout connecting to Ollama at {base_url}")
                self.provider = "mock"
            except Exception as e:
                logger.warning(f"Could not verify Ollama connection: {e}. Will attempt to use it anyway.")
                logger.info(f"Ollama client initialized (base_url: {base_url}, model: {model})")
                
        except Exception as e:
            logger.error(f"Error initializing Ollama client: {e}. Falling back to mock.")
            self.provider = "mock"
    
    def _build_rca_prompt(self, alarm_json: Dict[str, Any], topology_ctx: Dict[str, Any], similar_cases: List[Dict[str, Any]]) -> str:
        """
        Build a comprehensive prompt for RCA analysis matching darknoc-demo pattern.
        
        Args:
            alarm_json: Alarm/incident data as dictionary
            topology_ctx: Topology context from Neo4j (build_context_pack output)
            similar_cases: List of similar cases from Milvus (can be empty)
            
        Returns:
            Formatted prompt string
        """
        prompt = f"""You are a Private 5G NOC RCA assistant.
Return JSON with:
- rca_hypothesis: {{summary, confidence_0_to_1, evidence[]}}
- alternate_hypotheses: [{{summary, confidence_0_to_1, evidence[]}}, ...]
- diagnostics: [{{step, command_or_check, expected_observation, next_if_failed}}, ...]
- remediation: [{{action, risk, rollback, verification}}, ...]
- impact: {{scope, affected_services, affected_sites, customer_visible}}

Inputs:
A) alarm_json:
{json.dumps(alarm_json, indent=2, default=str)}

B) topology_context (Neo4j subgraph triples):
{json.dumps(topology_ctx, indent=2, default=str)}

C) similar_cases (Milvus top matches):
{json.dumps(similar_cases, indent=2, default=str)}

Rules:
- Use only evidence from inputs.
- If something is missing, request specific telemetry.
- Mention CI IDs, nf/vrf/dnn/snssai, interface/peer_ip when relevant.
"""
        return prompt
    
    def _call_ollama(self, prompt: str) -> str:
        """Call Ollama API for RCA generation."""
        if not HAS_REQUESTS:
            raise RuntimeError("requests library not available")
        
        try:
            base_url = self._ollama_base_url
            model = self._ollama_model
            
            # Use Ollama's chat API endpoint (similar to OpenAI's chat format)
            api_url = f"{base_url}/api/chat"
            
            payload = {
                "model": model,
                "messages": [
                    {
                        "role": "system",
                        "content": "You are an expert SRE performing Root Cause Analysis. Provide detailed, technical, and actionable RCA reports in JSON format."
                    },
                    {
                        "role": "user",
                        "content": prompt
                    }
                ],
                "stream": False,  # Get complete response at once
                "options": {
                    "temperature": 0.3,  # Lower temperature for more focused analysis
                    "num_predict": 2000  # Max tokens to generate
                }
            }
            
            logger.info(f"Calling Ollama API: {api_url} with model: {model}")
            response = requests.post(api_url, json=payload, timeout=120)  # Longer timeout for local generation
            response.raise_for_status()
            
            result = response.json()
            
            # Extract the message content from the response
            if "message" in result and "content" in result["message"]:
                narrative = result["message"]["content"].strip()
            elif "response" in result:
                narrative = result["response"].strip()
            else:
                # Fallback: try to extract any text content
                narrative = str(result).strip()
                logger.warning(f"Unexpected Ollama response format: {result}")
            
            if not narrative or len(narrative) < 10:
                raise ValueError("Response too short or empty")
            
            logger.info(f"Successfully generated {len(narrative)} characters from Ollama")
            return narrative
            
        except requests.exceptions.ConnectionError as e:
            logger.error(f"Cannot connect to Ollama at {self._ollama_base_url}. Make sure Ollama is running.")
            logger.info("Start Ollama with: ollama serve")
            raise
        except requests.exceptions.Timeout as e:
            logger.error(f"Timeout waiting for Ollama response. The model may be slow or the request is too large.")
            raise
        except requests.exceptions.HTTPError as e:
            logger.error(f"HTTP error from Ollama API: {e}")
            if response.status_code == 404:
                logger.error(f"Model '{model}' not found. Pull it with: ollama pull {model}")
            raise
        except Exception as e:
            logger.error(f"Error calling Ollama API: {e}")
            raise
    
    def _call_mock(self, alarm_json: Dict[str, Any], topology_ctx: Dict[str, Any], similar_cases: List[Dict[str, Any]]) -> str:
        """Generate mock RCA for testing."""
        start_ci = topology_ctx.get("start_ci", "Unknown")
        enterprise_id = topology_ctx.get("enterprise_id", "Unknown")
        site_id = topology_ctx.get("site_id", "Unknown")
        
        return json.dumps({
            "rca_hypothesis": {
                "summary": f"Mock RCA: Potential issue with CI {start_ci}",
                "confidence_0_to_1": 0.7,
                "evidence": [
                    f"Primary CI: {start_ci}",
                    f"Enterprise: {enterprise_id}, Site: {site_id}",
                    f"Found {len(similar_cases)} similar cases"
                ]
            },
            "alternate_hypotheses": [
                {
                    "summary": "Alternative: Network connectivity issue",
                    "confidence_0_to_1": 0.5,
                    "evidence": ["Topology shows network dependencies"]
                }
            ],
            "diagnostics": [
                {
                    "step": 1,
                    "command_or_check": "Check CI status",
                    "expected_observation": "CI should be operational",
                    "next_if_failed": "Check network connectivity"
                }
            ],
            "remediation": [
                {
                    "action": "Restart affected service",
                    "risk": "Low",
                    "rollback": "Revert to previous configuration",
                    "verification": "Monitor metrics for 5 minutes"
                }
            ],
            "impact": {
                "scope": "Site-level",
                "affected_services": ["Unknown"],
                "affected_sites": [site_id],
                "customer_visible": False
            }
        }, indent=2)
    
    def generate_rca(self, alarm_json: Dict[str, Any], topology_ctx: Dict[str, Any], similar_cases: List[Dict[str, Any]] = None) -> str:
        """
        Generate an RCA narrative from alarm, topology context, and similar cases.
        
        Args:
            alarm_json: Alarm/incident data as dictionary
            topology_ctx: Topology context from Neo4j (build_context_pack output)
            similar_cases: List of similar cases from Milvus (optional, defaults to empty list)
            
        Returns:
            RCA narrative string (JSON format)
        """
        if similar_cases is None:
            similar_cases = []
        
        logger.info(f"Generating RCA narrative using {self.provider} provider")
        
        if self.provider == "mock":
            return self._call_mock(alarm_json, topology_ctx, similar_cases)
        
        prompt = self._build_rca_prompt(alarm_json, topology_ctx, similar_cases)
        
        try:
            if self.provider == "ollama":
                narrative = self._call_ollama(prompt)
            else:
                narrative = self._call_mock(alarm_json, topology_ctx, similar_cases)
            
            logger.info(f"RCA narrative generated successfully ({len(narrative)} characters)")
            return narrative
        except Exception as e:
            logger.error(f"Error generating RCA narrative: {e}. Falling back to mock.")
            return self._call_mock(alarm_json, topology_ctx, similar_cases)
    
    def _extract_alarm_data(self, incident: Incident) -> Dict[str, Any]:
        """
        Extract alarm data from incident for RCA processing.
        
        Args:
            incident: Incident object
            
        Returns:
            Dictionary with alarm data in darknoc format
        """
        if not incident.alerts:
            return {}
        
        # Use the first alert as primary, but include all alerts
        primary_alert = incident.alerts[0]
        
        # Extract tenant info from alerts
        tenant_info = {
            "enterprise_id": primary_alert.tenant_enterprise_id or primary_alert.tenant,
            "enterprise_name": primary_alert.tenant_enterprise_name,
            "site_id": primary_alert.site_id,
            "site_name": primary_alert.site_name
        }
        
        # Extract CI references from alerts
        ci_refs = []
        for alert in incident.alerts:
            if alert.ci_refs:
                ci_refs.extend(alert.ci_refs)
            elif alert.primary_ci_id:
                ci_refs.append({
                    "ci_id": alert.primary_ci_id,
                    "ci_type": alert.primary_ci_type or "Unknown",
                    "role": "PRIMARY" if alert == primary_alert else "SECONDARY"
                })
        
        # Build alarm JSON in darknoc format
        alarm_json = {
            "event_id": primary_alert.event_id or primary_alert.id,
            "event_time": primary_alert.timestamp.isoformat(),
            "ingest_time": (primary_alert.ingest_time or primary_alert.timestamp).isoformat(),
            "source": {
                "system": primary_alert.source_system or primary_alert.source,
                "vendor": primary_alert.source_vendor,
                "collector_id": primary_alert.source_collector_id
            },
            "tenant": tenant_info,
            "severity": {
                "level": primary_alert.severity_level,
                "score": primary_alert.severity_score or (primary_alert.severity / 10.0),
                "confidence": primary_alert.severity_confidence
            },
            "state": {
                "status": primary_alert.state_status or primary_alert.status,
                "first_seen": (primary_alert.first_seen or primary_alert.timestamp).isoformat(),
                "last_seen": (primary_alert.last_seen or primary_alert.timestamp).isoformat(),
                "occurrence_count": primary_alert.occurrence_count or len(incident.alerts)
            },
            "alarm": {
                "alarm_code": primary_alert.alarm_code or primary_alert.metric,
                "alarm_family": primary_alert.alarm_family,
                "title": primary_alert.summary,
                "description": primary_alert.description or primary_alert.summary,
                "probable_symptom": primary_alert.probable_symptom
            },
            "ci_refs": ci_refs,
            "topology_hints": primary_alert.topology_hints or {},
            "normalized_evidence": primary_alert.normalized_evidence or {},
            "raw": primary_alert.raw or {},
            "dedupe": {
                "fingerprint": primary_alert.dedupe_fingerprint,
                "grouping_keys": primary_alert.dedupe_grouping_keys or []
            },
            # Include all alerts in the incident
            "all_alerts": [
                {
                    "id": alert.id,
                    "timestamp": alert.timestamp.isoformat(),
                    "source": alert.source,
                    "entity": alert.entity,
                    "metric": alert.metric,
                    "severity": alert.severity,
                    "severity_level": alert.severity_level,
                    "summary": alert.summary
                }
                for alert in incident.alerts
            ]
        }
        
        return alarm_json
    
    def process_incident(self, incident: Incident, similar_cases: List[Dict[str, Any]] = None) -> Incident:
        """
        Process an incident to generate RCA narrative.
        
        Args:
            incident: Incident object
            similar_cases: Optional list of similar cases from Milvus
            
        Returns:
            Incident with narrative populated
        """
        if similar_cases is None:
            similar_cases = []
        
        # Extract alarm data
        alarm_json = self._extract_alarm_data(incident)
        
        # Build topology context from Neo4j
        tenant_info = alarm_json.get("tenant", {})
        ci_refs = alarm_json.get("ci_refs", [])
        topology_ctx = build_context_pack(tenant_info, ci_refs)
        
        # Generate RCA narrative
        narrative = self.generate_rca(alarm_json, topology_ctx, similar_cases)
        
        incident.narrative = narrative
        logger.info(f"Generated narrative for incident {incident.id}")
        
        return incident

    def save_incident_to_csv(
        self, 
        incident: Incident, 
        output_dir: str = "rca_output",
        filename: Optional[str] = None
    ) -> str:
        """
        Save incident and RCA to CSV file.
        
        Args:
            incident: Incident object with narrative
            output_dir: Directory to save CSV files
            filename: Optional filename (defaults to incident ID with timestamp)
            
        Returns:
            Path to saved CSV file
        """
        # Create output directory if it doesn't exist
        os.makedirs(output_dir, exist_ok=True)
        
        if filename is None:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"incident_{incident.id[:8]}_{timestamp}.csv"
        
        filepath = os.path.join(output_dir, filename)
        
        # Write incident and alerts to CSV
        with open(filepath, 'w', newline='', encoding='utf-8') as f:
            writer = csv.writer(f)
            
            # Incident header
            writer.writerow(["INCIDENT INFORMATION"])
            writer.writerow(["Incident ID", incident.id])
            writer.writerow(["Created At", incident.created_at.isoformat()])
            writer.writerow(["Total Alerts", len(incident.alerts)])
            writer.writerow(["Max Severity", incident.max_severity or "N/A"])
            writer.writerow(["Customers", ", ".join(incident.customers) if incident.customers else "N/A"])
            writer.writerow([])
            
            # RCA Narrative
            writer.writerow(["ROOT CAUSE ANALYSIS"])
            if incident.narrative:
                # Try to parse as JSON for better formatting
                try:
                    narrative_json = json.loads(incident.narrative)
                    narrative_formatted = json.dumps(narrative_json, indent=2)
                    narrative_lines = narrative_formatted.split('\n')
                except (json.JSONDecodeError, TypeError):
                    # If not JSON, split by lines
                    narrative_lines = incident.narrative.split('\n')
                
                for line in narrative_lines:
                    writer.writerow([line])
            else:
                writer.writerow(["No RCA narrative available"])
            writer.writerow([])
            
            # Alerts header
            writer.writerow(["ALERTS"])
            writer.writerow([
                "Alert ID",
                "Timestamp",
                "Source",
                "Entity",
                "Metric",
                "Severity Level",
                "Severity",
                "Summary",
                "Metric Value",
                "Metric Threshold",
                "Tenant",
                "Environment",
                "Region",
                "Group",
                "Class Type",
                "Topology Node"
            ])
            
            # Alert rows
            for alert in sorted(incident.alerts, key=lambda a: a.timestamp):
                writer.writerow([
                    alert.id,
                    alert.timestamp.isoformat(),
                    alert.source,
                    alert.entity,
                    alert.metric,
                    alert.severity_level,
                    alert.severity,
                    alert.summary,
                    alert.metric_value or "",
                    alert.metric_threshold or "",
                    alert.tenant,
                    alert.env,
                    alert.region or "",
                    alert.group,
                    alert.class_type,
                    alert.topology_node or ""
                ])
        
        logger.info(f"Incident saved to: {filepath}")
        return filepath
