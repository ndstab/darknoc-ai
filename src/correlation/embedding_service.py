"""Embedding-based similarity grouping service."""
from typing import List, Tuple, Dict, Optional
import numpy as np
from sentence_transformers import SentenceTransformer
from src.models.schemas import NormalizedAlert
from src.core.logging import logger


class EmbeddingService:
    """Service for generating embeddings and finding similar alerts."""
    
    def __init__(self, model_name: str = "all-MiniLM-L6-v2"):
        """
        Initialize embedding service.
        
        Args:
            model_name: HuggingFace model name for sentence embeddings
                       Options: "all-MiniLM-L6-v2" (fast, 384 dim),
                               "all-mpnet-base-v2" (slower, more accurate, 768 dim)
        """
        logger.info(f"Initializing embedding service with model: {model_name}")
        self.model = SentenceTransformer(model_name)
        self.model_name = model_name
        
        # In-memory caches
        self.embedding_cache: Dict[str, np.ndarray] = {}  # alert_id -> embedding
        self.group_centroids: Dict[str, np.ndarray] = {}  # group_signature -> centroid
        self.group_signatures: Dict[str, str] = {}  # group_id -> signature (for cache invalidation)
    
    def generate_embedding(self, alert: NormalizedAlert) -> np.ndarray:
        """
        Generate embedding for an alert.
        
        Combines: summary + source + entity + class + group + tenant + region
        to create a rich text representation.
        
        Args:
            alert: Alert to generate embedding for
            
        Returns:
            Normalized embedding vector (numpy array)
        """
        # Check cache first
        if alert.id in self.embedding_cache:
            return self.embedding_cache[alert.id]
        
        # Create text representation
        text_parts = [
            alert.summary or "",
            f"source: {alert.source}",
            f"entity: {alert.entity}",
            f"class: {alert.class_type}",
            f"group: {alert.group}",
        ]
        
        # Add optional fields if available
        if alert.tenant:
            text_parts.append(f"tenant: {alert.tenant}")
        if alert.region:
            text_parts.append(f"region: {alert.region}")
        if alert.topology_node:
            text_parts.append(f"topology_node: {alert.topology_node}")
        
        text = " | ".join(text_parts)
        
        # Generate embedding
        embedding = self.model.encode(text, normalize_embeddings=True, show_progress_bar=False)
        self.embedding_cache[alert.id] = embedding
        
        logger.debug(f"Generated embedding for alert {alert.id[:20]} (dim: {len(embedding)})")
        return embedding
    
    def _create_group_signature(self, group: List[NormalizedAlert]) -> str:
        """
        Create a unique signature for a group based on alert IDs.
        Used for caching group centroids.
        
        Args:
            group: List of alerts in the group
            
        Returns:
            Group signature string
        """
        alert_ids = sorted([alert.id for alert in group])
        return f"{len(group)}-{'-'.join(alert_ids[:5])}"  # Use first 5 IDs for signature
    
    def compute_group_centroid(self, group: List[NormalizedAlert]) -> np.ndarray:
        """
        Compute centroid (average embedding) of a group.
        Uses cached centroid if group hasn't changed.
        
        Args:
            group: List of alerts in the group
            
        Returns:
            Normalized centroid embedding vector
        """
        if not group:
            raise ValueError("Cannot compute centroid for empty group")
        
        # Create group signature for caching
        group_signature = self._create_group_signature(group)
        
        # Check cache
        if group_signature in self.group_centroids:
            return self.group_centroids[group_signature]
        
        # Compute average of all alert embeddings
        embeddings = []
        for alert in group:
            embedding = self.generate_embedding(alert)
            embeddings.append(embedding)
        
        # Compute centroid (mean)
        centroid = np.mean(embeddings, axis=0)
        
        # Normalize centroid
        norm = np.linalg.norm(centroid)
        if norm > 0:
            centroid = centroid / norm
        
        # Cache centroid
        self.group_centroids[group_signature] = centroid
        
        logger.debug(
            f"Computed centroid for group with {len(group)} alerts "
            f"(signature: {group_signature[:30]}...)"
        )
        return centroid
    
    def compute_similarity(
        self, 
        alert1: NormalizedAlert, 
        alert2: NormalizedAlert
    ) -> float:
        """
        Compute cosine similarity between two alerts.
        
        Args:
            alert1: First alert
            alert2: Second alert
            
        Returns:
            Similarity score between 0 and 1 (1 = identical, 0 = completely different)
        """
        emb1 = self.generate_embedding(alert1)
        emb2 = self.generate_embedding(alert2)
        
        # Cosine similarity (dot product since embeddings are normalized)
        similarity = float(np.dot(emb1, emb2))
        return similarity
    
    def find_best_group(
        self,
        new_alert: NormalizedAlert,
        existing_groups: List[List[NormalizedAlert]],
        threshold: float = 0.75,
        use_centroid: bool = True
    ) -> Optional[Tuple[List[NormalizedAlert], float, str]]:
        """
        Find the best matching group for a new alert using embeddings.
        
        Uses centroid approach for performance: compares new alert with
        the average embedding (centroid) of each group.
        
        Args:
            new_alert: Alert to find group for
            existing_groups: List of existing alert groups
            threshold: Minimum similarity threshold (0-1)
            use_centroid: If True, use centroid approach (faster);
                         If False, use pairwise max approach (more accurate but slower)
            
        Returns:
            (best_group, similarity_score, method) tuple if match found, else None
        """
        if not existing_groups:
            return None
        
        new_embedding = self.generate_embedding(new_alert)
        best_group = None
        best_similarity = 0.0
        method_used = ""
        
        if use_centroid:
            # Fast centroid-based approach: O(G) where G = number of groups
            for group in existing_groups:
                try:
                    centroid = self.compute_group_centroid(group)
                    similarity = float(np.dot(new_embedding, centroid))
                    
                    if similarity > best_similarity:
                        best_similarity = similarity
                        best_group = group
                        method_used = "centroid"
                except Exception as e:
                    logger.warning(f"Error computing centroid for group: {e}")
                    continue
        
        else:
            # Pairwise approach: O(G × N) where N = average group size
            # More accurate but slower - finds max similarity with any alert in group
            for group in existing_groups:
                max_similarity = 0.0
                
                for alert in group:
                    try:
                        alert_embedding = self.generate_embedding(alert)
                        similarity = float(np.dot(new_embedding, alert_embedding))
                        max_similarity = max(max_similarity, similarity)
                    except Exception as e:
                        logger.warning(f"Error computing similarity: {e}")
                        continue
                
                if max_similarity > best_similarity:
                    best_similarity = max_similarity
                    best_group = group
                    method_used = "pairwise_max"
        
        if best_similarity >= threshold:
            logger.info(
                f"Alert {new_alert.id[:20]} matched group with {len(best_group)} alerts "
                f"using {method_used} (similarity: {best_similarity:.3f} >= {threshold})"
            )
            return (best_group, best_similarity, method_used)
        
        logger.debug(
            f"Alert {new_alert.id[:20]} did not match any group "
            f"(best similarity: {best_similarity:.3f} < {threshold})"
        )
        return None
    
    def invalidate_group_cache(self, group: List[NormalizedAlert]):
        """
        Invalidate cached centroid when group changes.
        Should be called when alerts are added/removed from a group.
        
        Args:
            group: Group that has changed
        """
        group_signature = self._create_group_signature(group)
        if group_signature in self.group_centroids:
            del self.group_centroids[group_signature]
            logger.debug(f"Invalidated centroid cache for group signature: {group_signature[:30]}...")
    
    def clear_cache(self):
        """Clear all caches (useful for testing or memory management)."""
        self.embedding_cache.clear()
        self.group_centroids.clear()
        self.group_signatures.clear()
        logger.info("Cleared all embedding caches")
    
    def get_cache_stats(self) -> Dict[str, int]:
        """Get statistics about cache usage."""
        return {
            "alert_embeddings_cached": len(self.embedding_cache),
            "group_centroids_cached": len(self.group_centroids),
            "model_name": self.model_name,
            "embedding_dimension": len(self.model.encode("test", normalize_embeddings=True))
        }

