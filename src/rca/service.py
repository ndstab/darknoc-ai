"""RCA service with LLM integration for generating root cause analysis."""
import json
import os
from typing import Dict, Any, Optional
from datetime import datetime
import csv
from src.models.schemas import Incident
from src.context.builder import ContextBuilder
from src.core.config import settings
from src.core.logging import logger

# Try to import requests for fallback API calls
try:
    import requests
    HAS_REQUESTS = True
except ImportError:
    HAS_REQUESTS = False


class RCAService:
    """Service for generating Root Cause Analysis narratives using LLM."""
    
    def __init__(self):
        """Initialize RCA service with LLM provider."""
        self.context_builder = ContextBuilder()
        self.provider = settings.rca_provider.lower()
        self._llm_client = None
        
        if self.provider == "openai":
            self._init_openai()
        elif self.provider == "huggingface":
            self._init_huggingface()
        elif self.provider == "ollama":
            self._init_ollama()
        elif self.provider == "mock":
            logger.info("Using mock LLM provider for RCA")
        else:
            logger.warning(f"Unknown RCA provider: {self.provider}, falling back to mock")
            self.provider = "mock"
    
    def _init_openai(self):
        """Initialize OpenAI client."""
        try:
            from openai import OpenAI
            
            api_key = settings.openai_api_key or os.getenv("OPENAI_API_KEY")
            if not api_key:
                logger.warning("OpenAI API key not found. Set OPENAI_API_KEY env var or in .env file. Falling back to mock.")
                self.provider = "mock"
                return
            
            self._llm_client = OpenAI(api_key=api_key)
            logger.info(f"OpenAI client initialized (model: {settings.openai_model})")
        except ImportError:
            logger.error("openai package not installed. Install with: pip install openai")
            self.provider = "mock"
    
    def _init_huggingface(self):
        """Initialize HuggingFace client."""
        try:
            if settings.use_local_model:
                from transformers import pipeline
                model_name = settings.huggingface_model
                logger.info(f"Loading local HuggingFace model: {model_name}")
                self._llm_client = pipeline(
                    "text-generation",
                    model=model_name,
                    device_map="auto"
                )
            else:
                from huggingface_hub import InferenceClient
                # Token is optional - you can use free models without token, but token gives better rate limits
                api_token = settings.huggingface_api_token or os.getenv("HUGGINGFACE_API_TOKEN")
                
                if api_token:
                    self._llm_client = InferenceClient(token=api_token)
                    logger.info(f"HuggingFace client initialized with token (model: {settings.huggingface_model})")
                else:
                    # Try without token (works for some free models, but may have rate limits)
                    logger.warning("HuggingFace API token not found. Using without token (may have rate limits).")
                    logger.info("Get a free token at https://huggingface.co/settings/tokens for better performance")
                    self._llm_client = InferenceClient()  # No token - works for free models
                    logger.info(f"HuggingFace client initialized without token (model: {settings.huggingface_model})")
        except ImportError:
            logger.error("huggingface-hub or transformers not installed. Install with: pip install huggingface-hub transformers")
            self.provider = "mock"
        except Exception as e:
            logger.error(f"Error initializing HuggingFace client: {e}. Falling back to mock.")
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
    
    def _build_rca_prompt(self, context: Dict[str, Any]) -> str:
        """
        Build a comprehensive prompt for RCA analysis.
        
        Args:
            context: Context dictionary from ContextBuilder
            
        Returns:
            Formatted prompt string
        """
        prompt = f"""You are an expert Site Reliability Engineer (SRE) performing Root Cause Analysis (RCA) for a production incident.

INCIDENT SUMMARY:
- Total Alerts: {context['alert_count']}
- Time Span: {context['time_range']['span_minutes']:.2f} minutes
- Max Severity: {context['severity']['max_severity']}
- Critical Alerts: {context['severity']['critical_count']}

FIRST CRITICAL ALERT (Likely Root Cause):
"""
        
        if context['severity']['first_critical_alert']:
            fc = context['severity']['first_critical_alert']
            prompt += f"""
- Timestamp: {fc['timestamp']}
- Source: {fc['source']}
- Entity: {fc['entity']}
- Metric: {fc['metric']}
- Summary: {fc['summary']}
"""
        else:
            prompt += "- No critical alerts found\n"
        
        prompt += f"""
AFFECTED COMPONENTS:
"""
        
        # Sources
        if context['affected_components']['sources']:
            prompt += "\nSources:\n"
            for source, info in context['affected_components']['sources'].items():
                prompt += f"  - {source}: {info['alert_count']} alerts, severities: {', '.join(info['severities'])}, first at {info['first_alert']}\n"
        
        # Entities
        if context['affected_components']['entities']:
            prompt += "\nEntities:\n"
            for entity, info in context['affected_components']['entities'].items():
                prompt += f"  - {entity}: {info['alert_count']} alerts, severities: {', '.join(info['severities'])}, first at {info['first_alert']}\n"
        
        prompt += f"""
TIMELINE (First 10 Events):
"""
        for i, event in enumerate(context['timeline'][:10], 1):
            prompt += f"{i}. [{event['timestamp']}] {event['source']}/{event['entity']}: {event['metric']} (severity: {event['severity_level']})\n"
        
        if context['metrics_with_values']:
            prompt += f"""
METRIC THRESHOLD VIOLATIONS:
"""
            for metric in context['metrics_with_values'][:10]:
                prompt += f"  - {metric['metric']}: value={metric['value']}, threshold={metric['threshold']}, source={metric['source']}, entity={metric['entity']}\n"
        
        if context['topology']['node_count'] > 0:
            prompt += f"""
TOPOLOGY (Affected Nodes):
- Nodes: {', '.join(context['topology']['nodes'][:10])}
- Total connections: {context['topology']['edge_count']}
"""
        
        prompt += """
SCOPE:
"""
        if context['scope']['tenants']:
            prompt += f"- Tenants: {', '.join(context['scope']['tenants'])}\n"
        if context['scope']['environments']:
            prompt += f"- Environments: {', '.join(context['scope']['environments'])}\n"
        if context['scope']['regions']:
            prompt += f"- Regions: {', '.join(context['scope']['regions'])}\n"
        
        prompt += """
TASK:
Provide a comprehensive Root Cause Analysis (RCA) for this incident. Your analysis should include:

1. ROOT CAUSE: Identify the most likely root cause based on the first critical alert and timeline
2. IMPACT: Describe what was affected and the severity
3. TIMELINE ANALYSIS: Explain how the incident escalated
4. CONTRIBUTING FACTORS: List any contributing factors or cascading failures
5. RECOMMENDATIONS: Provide actionable recommendations to prevent recurrence

Format your response clearly with sections. Be specific and technical.

RCA ANALYSIS:
"""
        
        return prompt
    
    def _call_openai(self, prompt: str) -> str:
        """Call OpenAI API for RCA generation."""
        try:
            response = self._llm_client.chat.completions.create(
                model=settings.openai_model,
                messages=[
                    {
                        "role": "system",
                        "content": "You are an expert SRE performing Root Cause Analysis. Provide detailed, technical, and actionable RCA reports."
                    },
                    {
                        "role": "user",
                        "content": prompt
                    }
                ],
                temperature=0.3,  # Lower temperature for more focused analysis
                max_tokens=2000
            )
            return response.choices[0].message.content.strip()
        except Exception as e:
            logger.error(f"Error calling OpenAI API: {e}")
            raise
    
    def _call_huggingface(self, prompt: str) -> str:
        """Call HuggingFace API or local model for RCA generation."""
        try:
            if settings.use_local_model:
                # Local model
                result = self._llm_client(
                    prompt,
                    max_new_tokens=1000,
                    temperature=0.3,
                    do_sample=True,
                    return_full_text=False
                )
                return result[0]['generated_text'].strip()
            else:
                # HuggingFace Inference API
                # Use text-generation with proper error handling
                try:
                    logger.info(f"Calling HuggingFace text-generation API with model: {settings.huggingface_model}")
                    
                    # Use the prompt directly (most models handle plain text well)
                    response = self._llm_client.text_generation(
                        prompt,
                        model=settings.huggingface_model,
                        max_new_tokens=1000,  # Reduced for reliability
                        temperature=0.7,
                        top_p=0.95,
                        do_sample=True
                    )
                    
                    logger.debug(f"Received response type: {type(response)}")
                    
                    # Handle different response formats
                    if isinstance(response, str):
                        result = response.strip()
                    elif isinstance(response, dict):
                        result = response.get('generated_text', response.get('text', str(response))).strip()
                    elif hasattr(response, 'generated_text'):
                        result = response.generated_text.strip()
                    else:
                        result = str(response).strip()
                    
                    if not result or len(result) < 10:
                        raise ValueError("Response too short or empty")
                    
                    logger.info(f"Successfully generated {len(result)} characters")
                    return result
                    
                except Exception as e:
                    error_type = type(e).__name__
                    error_msg = str(e) if str(e) else repr(e)
                    logger.error(f"HuggingFace API error ({error_type}): {error_msg}")
                    logger.error(f"Model: {settings.huggingface_model}, Provider: {self.provider}")
                    
                    # Try alternative: use HTTP requests directly if available
                    if HAS_REQUESTS:
                        try:
                            logger.info("Trying alternative API call method (direct HTTP)...")
                        
                            api_token = settings.huggingface_api_token or os.getenv("HUGGINGFACE_API_TOKEN")
                            headers = {}
                            if api_token:
                                headers["Authorization"] = f"Bearer {api_token}"
                            
                            api_url = f"https://api-inference.huggingface.co/models/{settings.huggingface_model}"
                            payload = {
                                "inputs": prompt,
                                "parameters": {
                                    "max_new_tokens": 1000,
                                    "temperature": 0.7,
                                    "return_full_text": False
                                }
                            }
                            
                            response = requests.post(api_url, headers=headers, json=payload, timeout=30)
                            response.raise_for_status()
                            result = response.json()
                            
                            if isinstance(result, list) and len(result) > 0:
                                generated_text = result[0].get('generated_text', '')
                            elif isinstance(result, dict):
                                generated_text = result.get('generated_text', result.get('text', ''))
                            else:
                                generated_text = str(result)
                            
                            if generated_text:
                                logger.info("Alternative API method succeeded")
                                return generated_text.strip()
                            else:
                                raise ValueError("Empty response from alternative API")
                            
                        except Exception as alt_error:
                            logger.error(f"Alternative API method also failed: {alt_error}")
                            raise e  # Raise original error
                    else:
                        logger.warning("requests library not available for fallback API call")
                        raise e  # Raise original error
        except Exception as e:
            logger.error(f"Error calling HuggingFace API: {e}")
            # If rate limited or other error, provide helpful message
            if "rate limit" in str(e).lower() or "429" in str(e):
                logger.warning("HuggingFace rate limit hit. Consider adding HUGGINGFACE_API_TOKEN for better limits.")
            raise
    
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
                        "content": "You are an expert SRE performing Root Cause Analysis. Provide detailed, technical, and actionable RCA reports."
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
    
    def _call_mock(self, context: Dict[str, Any]) -> str:
        """Generate mock RCA for testing."""
        first_critical = context['severity']['first_critical_alert']
        if first_critical:
            root_cause = f"{first_critical['source']} - {first_critical['metric']}"
        else:
            root_cause = "Unknown"
        
        return f"""ROOT CAUSE ANALYSIS (Mock)

1. ROOT CAUSE:
The incident appears to have originated from: {root_cause}
Based on the timeline analysis, this was the first critical alert detected.

2. IMPACT:
- Total alerts: {context['alert_count']}
- Affected sources: {len(context['affected_components']['sources'])}
- Affected entities: {len(context['affected_components']['entities'])}
- Time span: {context['time_range']['span_minutes']:.2f} minutes

3. TIMELINE ANALYSIS:
The incident escalated over {context['time_range']['span_minutes']:.2f} minutes, starting with critical alerts and potentially cascading to other components.

4. CONTRIBUTING FACTORS:
- Multiple components affected simultaneously
- Potential resource constraints or dependency failures

5. RECOMMENDATIONS:
- Review resource allocation for affected components
- Implement better monitoring and alerting thresholds
- Consider implementing circuit breakers for dependent services
- Review topology dependencies to identify single points of failure
"""
    
    def generate_narrative(self, context: Dict[str, Any]) -> str:
        """
        Generate an RCA narrative from context using LLM.
        
        Args:
            context: Context dictionary from ContextBuilder
            
        Returns:
            RCA narrative string
        """
        logger.info(f"Generating RCA narrative using {self.provider} provider")
        
        if self.provider == "mock":
            return self._call_mock(context)
        
        prompt = self._build_rca_prompt(context)
        
        try:
            if self.provider == "openai":
                narrative = self._call_openai(prompt)
            elif self.provider == "huggingface":
                narrative = self._call_huggingface(prompt)
            elif self.provider == "ollama":
                narrative = self._call_ollama(prompt)
            else:
                narrative = self._call_mock(context)
            
            logger.info(f"RCA narrative generated successfully ({len(narrative)} characters)")
            return narrative
        except Exception as e:
            logger.error(f"Error generating RCA narrative: {e}. Falling back to mock.")
            return self._call_mock(context)
    
    def process_incident(self, incident: Incident) -> Incident:
        """
        Process an incident to generate RCA narrative.
        
        Args:
            incident: Incident object
            
        Returns:
            Incident with narrative populated
        """
        # Build context using ContextBuilder
        context = self.context_builder.build_context(incident.alerts)
        
        # Generate RCA narrative
        narrative = self.generate_narrative(context)
        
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
                # Split narrative into lines for better readability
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
