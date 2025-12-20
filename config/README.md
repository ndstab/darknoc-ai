# Rules Configuration

This directory contains the rules configuration file (`rules.yaml`) that defines all deduplication and grouping rules for the Dark NOC platform.

## File Structure

- `rules.yaml` - Main rules configuration file

## Rules File Format

The `rules.yaml` file contains two main sections:

### 1. Deduplication Rules

Defines how alerts are identified as duplicates to reduce noise.

**Configuration:**
- `window_minutes`: Time window in minutes for deduplication (default: 5)

**Strategies:**
Each strategy has:
- `name`: Unique identifier for the strategy
- `priority`: Evaluation order (lower numbers = higher priority)
- `enabled`: Whether this strategy is active (true/false)
- `fields`: List of alert fields that must match
- `match_type`: Currently only "exact" is supported
- `description`: Human-readable description

**Example:**
```yaml
deduplication:
  window_minutes: 5
  strategies:
    - name: "dedup_key_match"
      priority: 1
      enabled: true
      fields: [dedup_key]
      match_type: "exact"
```

### 2. Grouping Rules

Defines how alerts are grouped together into incidents.

**Configuration:**
- `window_minutes`: Time window in minutes for correlation (default: 10)

**Strategies:**
Same structure as deduplication strategies, but with an additional option:
- `require_all_fields`: If true, all fields must be non-empty and match (default: true)

**Example:**
```yaml
grouping:
  window_minutes: 10
  strategies:
    - name: "entity_class_grouping"
      priority: 2
      enabled: true
      fields: [entity, class_type]
      match_type: "exact"
      require_all_fields: true
```

## Available Alert Fields

You can use any of these fields in your rules:
- `dedup_key` - Deduplication key
- `source` - Source system/service
- `metric` - Metric or alert type
- `entity` - Entity name
- `tenant` - Tenant name
- `env` - Environment (dev, prod, staging)
- `region` - Geographic region
- `group` - Group category
- `class_type` - Class type (security, availability, performance, etc.)
- `topology_node` - Topology node identifier
- `severity_level` - Severity level
- `severity` - Severity score

## Adding New Rules

1. Open `config/rules.yaml`
2. Add a new strategy to either `deduplication.strategies` or `grouping.strategies`
3. Set a unique `priority` (lower = higher priority)
4. Set `enabled: true` to activate it
5. Specify the `fields` that should match
6. Save the file

**No code changes required!** The system will automatically pick up the new rules.

## Disabling Rules

To temporarily disable a rule without deleting it:
1. Set `enabled: false` for that strategy
2. Save the file

## Priority Order

Rules are evaluated in priority order (lowest priority number first). Once a match is found, no further rules are checked.

For grouping, if no rule-based strategy matches, the system falls back to ML-based embeddings (if enabled in config).

## Best Practices

1. **Start with specific rules** - More specific rules (more fields) should have higher priority
2. **Use `require_all_fields: true`** - Ensures all fields are present and match
3. **Test incrementally** - Add one rule at a time and test
4. **Document your rules** - Use the `description` field to explain why a rule exists
5. **Monitor performance** - Too many rules can slow down processing

## Examples

### Example 1: Group by Tenant and Environment
```yaml
- name: "tenant_env_grouping"
  priority: 5
  enabled: true
  description: "Group alerts by tenant and environment"
  fields: [tenant, env]
  match_type: "exact"
  require_all_fields: true
```

### Example 2: Deduplicate by Source Only
```yaml
- name: "source_only_match"
  priority: 3
  enabled: false  # Disabled by default
  description: "Deduplicate alerts from same source"
  fields: [source]
  match_type: "exact"
```

## Validation

The system automatically validates:
- All required fields are present
- Priorities are unique
- Fields exist in the alert schema
- YAML syntax is correct

If validation fails, the system will log an error and use default behavior.

## Reloading Rules

Currently, rules are loaded at service initialization. To apply new rules:
- Restart the service/application
- Or use the `reload_rules()` method in development (if available)

