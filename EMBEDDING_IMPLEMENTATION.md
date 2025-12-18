# Embedding-Based Grouping Implementation

## Overview

This document describes the implementation of ML-based alert grouping using sentence embeddings. The system now uses a **hybrid approach**: rule-based grouping first, with embeddings as a fallback when all rules fail.

## Architecture

### Flow
```
New Alert A arrives
    ↓
1. Deduplication Check
    ↓
2. Rule-Based Grouping (9 strategies)
    ├─ If match found → Add to existing group
    └─ If no match → Continue to step 3
    ↓
3. Embedding-Based Grouping (if enabled)
    ├─ Compare A with centroids of existing groups
    ├─ If similarity >= threshold → Add to best matching group (still need to check other factors)
    └─ If no match → Create new standalone group
```

### Embedding Strategy: Centroid Approach

**Why Centroid?**
- **Performance**: O(G) comparisons where G = number of groups (vs O(G×N) for pairwise)
- **Scalability**: Works efficiently even with large groups
- **Representation**: Centroid represents the "average" semantic meaning of a group

**How it works:**
1. When a group is created, compute centroid = average of all alert embeddings
2. Cache the centroid for fast lookups
3. When new alert arrives, compare its embedding with group centroids
4. If similarity >= threshold, add alert to best matching group
5. Invalidate and recompute centroid when group changes

## Implementation Details

### Files Created/Modified

1. **`src/correlation/embedding_service.py`** (NEW)
   - `EmbeddingService` class
   - Generates embeddings using sentence-transformers
   - Computes group centroids
   - Finds best matching groups

2. **`src/correlation/service.py`** (MODIFIED)
   - Integrated embedding service
   - Hybrid grouping logic (rules + ML)
   - Tracks embedding-matched groups

3. **`src/core/config.py`** (MODIFIED)
   - Added embedding configuration:
     - `use_embeddings: bool = True`
     - `embedding_threshold: float = 0.75`
     - `embedding_model: str = "all-MiniLM-L6-v2"`

4. **`requirements.txt`** (MODIFIED)
   - Added: `sentence-transformers>=2.2.0`
   - Added: `numpy>=1.24.0`
   - Added: `torch>=2.0.0`

### Embedding Text Representation

Alerts are converted to text for embedding:
```
"{summary} | source: {source} | entity: {entity} | class: {class} | group: {group} | tenant: {tenant} | region: {region} | topology_node: {topology_node}"
```

This rich representation captures:
- **Semantic meaning** (summary)
- **Infrastructure context** (source, entity, topology_node)
- **Classification** (class, group)
- **Organizational context** (tenant, region)

### Configuration

```python
# In src/core/config.py or .env file
use_embeddings = True              # Enable/disable ML grouping
embedding_threshold = 0.75         # Similarity threshold (0-1)
embedding_model = "all-MiniLM-L6-v2"  # Model name
```

**Model Options:**
- `all-MiniLM-L6-v2` (default): Fast, 384 dimensions, good accuracy
- `all-mpnet-base-v2`: Slower, 768 dimensions, better accuracy
- `paraphrase-MiniLM-L6-v2`: Optimized for similarity tasks

## Usage

### Basic Usage

```python
from src.correlation.service import CorrelationService

# Initialize with embeddings enabled (default)
correlation = CorrelationService(
    use_embeddings=True,
    embedding_threshold=0.75
)

# Group alerts (automatically uses embeddings if rules fail)
groups = correlation.group_alerts(alerts)
```

### Disable Embeddings

```python
# Use only rule-based grouping
correlation = CorrelationService(use_embeddings=False)
```

### Adjust Threshold

```python
# Lower threshold = more matches (may have false positives)
correlation = CorrelationService(embedding_threshold=0.65)

# Higher threshold = fewer matches (more precise)
correlation = CorrelationService(embedding_threshold=0.85)
```

## Performance Considerations

### In-Memory vs Database

**Current Implementation: In-Memory**
- ✅ Fast (no network latency)
- ✅ Simple (no database setup)
- ✅ Good for development/testing
- ❌ Not persistent (lost on restart)
- ❌ Limited by RAM
- ❌ Not shared across instances

**Future: Milvus (Vector Database)**
- ✅ Persistent storage
- ✅ Scalable (millions of vectors)
- ✅ Shared across instances
- ✅ Advanced features (indexing, filtering)
- ❌ Additional infrastructure
- ❌ Network latency

### When to Migrate to Milvus

Migrate when:
- Processing >100K alerts
- Need persistence across restarts
- Multiple API instances
- Need historical similarity search
- Memory usage >2GB

### Memory Usage

**Per Alert:**
- Embedding: ~1.5KB (384 dim float32)
- Cached: ~2KB total

**Per Group:**
- Centroid: ~1.5KB
- Cached: ~2KB total

**Example:**
- 10,000 alerts = ~20MB
- 1,000 groups = ~2MB
- **Total: ~22MB** (very manageable)

## Testing

Run the test script:
```bash
python test_embeddings.py
```

This will:
1. Load sample alerts
2. Run correlation with embeddings
3. Show grouping results
4. Display embedding service statistics

## Troubleshooting

### Embeddings Not Being Used

**Check:**
1. `use_embeddings=True` in config
2. `sentence-transformers` installed
3. Model downloads successfully (check logs)
4. Threshold not too high

**Debug:**
```python
correlation = CorrelationService(use_embeddings=True)
stats = correlation._embedding_service.get_cache_stats()
print(stats)
```

### Low Similarity Scores

**Possible causes:**
1. Alerts genuinely different
2. Threshold too high
3. Embedding text representation needs improvement

**Solutions:**
- Lower threshold (try 0.65-0.70)
- Improve text representation (add more fields)
- Use better model (`all-mpnet-base-v2`)

### Performance Issues

**If slow:**
1. Reduce number of groups checked
2. Use centroid (already default)
3. Increase threshold to reduce comparisons
4. Consider Milvus for large scale

## Future Enhancements

1. **Milvus Integration**
   - Store embeddings in vector database
   - Enable historical similarity search
   - Support for millions of alerts

2. **Hybrid Search**
   - Combine rule-based + embedding scores
   - Weighted similarity calculation

3. **Model Fine-tuning**
   - Fine-tune on domain-specific data
   - Better understanding of alert semantics

4. **Dynamic Thresholds**
   - Adjust threshold based on alert volume
   - Per-group thresholds

5. **Embedding Caching**
   - Redis cache for embeddings
   - TTL-based expiration

## Migration Path to Milvus

When ready to migrate:

1. **Install Milvus**
   ```bash
   pip install pymilvus
   ```

2. **Create Collection**
   ```python
   from pymilvus import connections, Collection
   
   connections.connect("default", host="localhost", port="19530")
   collection = Collection("alerts")
   ```

3. **Update EmbeddingService**
   - Store embeddings in Milvus instead of memory
   - Query Milvus for similarity search
   - Keep centroid computation logic

4. **Benefits**
   - Persistent storage
   - Scalable to millions
   - Advanced filtering
   - Historical search

## References

- [Sentence Transformers Documentation](https://www.sbert.net/)
- [Milvus Documentation](https://milvus.io/docs)
- [Cosine Similarity](https://en.wikipedia.org/wiki/Cosine_similarity)

