# Rules Refactoring Summary

This document summarizes the refactoring to move hardcoded rules into a YAML configuration file.

## Changes Made

### 1. Created Rules Configuration File
- **File**: `config/rules.yaml`
- Contains all deduplication and grouping rules
- Engineers can modify rules without code changes
- Supports enabling/disabling rules
- Priority-based evaluation order

### 2. Created Rule Loader
- **File**: `src/core/rules.py`
- `RuleLoader` class loads and validates YAML rules
- Provides methods to get strategies sorted by priority
- Validates rule structure and field names
- Supports hot-reloading (for development)

### 3. Refactored DetectionService
- **File**: `src/detection/service.py`
- Removed hardcoded deduplication logic
- Now uses dynamic rules from YAML
- `_matches_strategy()` method evaluates rules dynamically
- Automatically adapts to new rules added to YAML

### 4. Refactored CorrelationService
- **File**: `src/correlation/service.py`
- Removed hardcoded grouping logic
- Now uses dynamic rules from YAML
- `_matches_strategy()` method evaluates rules dynamically
- `_get_grouping_strategy()` uses rule names from YAML
- Automatically adapts to new rules added to YAML

### 5. Updated Configuration
- **File**: `src/core/config.py`
- Added `rules_file_path` setting (defaults to `config/rules.yaml`)
- Can be overridden via environment variable

### 6. Updated Dependencies
- **File**: `requirements.txt`
- Added `pyyaml>=6.0.0` for YAML parsing

## Benefits

1. **No Code Changes Required** - Engineers can add/modify/disable rules by editing YAML
2. **Version Control Friendly** - Rules are in a single, readable file
3. **Easy Testing** - Can test different rule configurations without code changes
4. **Maintainable** - Clear separation between rules and code logic
5. **Flexible** - Easy to add new rules or modify existing ones

## How It Works

1. On service initialization, `RuleLoader` loads `config/rules.yaml`
2. Rules are validated (structure, priorities, field names)
3. Services get enabled strategies sorted by priority
4. When processing alerts, strategies are evaluated in priority order
5. First matching strategy wins (no further evaluation)

## Adding New Rules

Simply edit `config/rules.yaml`:

```yaml
grouping:
  strategies:
    - name: "my_new_rule"
      priority: 10
      enabled: true
      description: "My custom grouping rule"
      fields: [tenant, env]
      match_type: "exact"
      require_all_fields: true
```

No code changes needed! The system will automatically use the new rule.

## Backward Compatibility

- Existing functionality is preserved
- Default rules match previous hardcoded behavior
- Services can still accept window parameters (overrides YAML)
- ML-based embeddings still work as before

## Testing

The system can be tested by:
1. Running `live_pipeline.py` - it will automatically load rules
2. Modifying `config/rules.yaml` and restarting
3. Checking logs for which strategies are being used

## File Structure

```
darknoc/
├── config/
│   ├── rules.yaml          # Rules configuration (NEW)
│   └── README.md           # Rules documentation (NEW)
├── src/
│   ├── core/
│   │   ├── rules.py        # Rule loader (NEW)
│   │   └── config.py       # Updated with rules_file_path
│   ├── detection/
│   │   └── service.py      # Refactored to use dynamic rules
│   └── correlation/
│       └── service.py      # Refactored to use dynamic rules
└── requirements.txt        # Added pyyaml
```

## Migration Notes

- Old hardcoded rules have been removed
- All rules are now in `config/rules.yaml`
- If rules file is missing, services will fail with clear error message
- Default rules match previous behavior (can be verified by comparing)

