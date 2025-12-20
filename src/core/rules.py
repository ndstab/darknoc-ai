"""Rule loader for dynamic deduplication and grouping rules."""
import yaml
import os
from typing import List, Dict, Any, Optional
from pathlib import Path
from src.core.logging import logger
from src.core.config import settings


class RuleLoader:
    """Loads and validates rules from YAML configuration file."""
    
    def __init__(self, rules_file_path: Optional[str] = None):
        """
        Initialize rule loader.
        
        Args:
            rules_file_path: Path to rules YAML file. If None, uses default from config.
        """
        if rules_file_path is None:
            # Default to config/rules.yaml relative to project root
            project_root = Path(__file__).parent.parent.parent
            rules_file_path = project_root / "config" / "rules.yaml"
        
        self.rules_file_path = Path(rules_file_path)
        self._rules: Optional[Dict[str, Any]] = None
        self._load_rules()
    
    def _load_rules(self) -> None:
        """Load rules from YAML file."""
        if not self.rules_file_path.exists():
            raise FileNotFoundError(
                f"Rules file not found: {self.rules_file_path}. "
                f"Please create the rules configuration file."
            )
        
        try:
            with open(self.rules_file_path, 'r', encoding='utf-8') as f:
                self._rules = yaml.safe_load(f)
            
            if not self._rules:
                raise ValueError("Rules file is empty or invalid")
            
            self._validate_rules()
            logger.info(f"Successfully loaded rules from {self.rules_file_path}")
        except yaml.YAMLError as e:
            raise ValueError(f"Invalid YAML in rules file: {e}")
        except Exception as e:
            raise RuntimeError(f"Failed to load rules file: {e}")
    
    def _validate_rules(self) -> None:
        """Validate rules structure and content."""
        if 'deduplication' not in self._rules:
            raise ValueError("Rules file must contain 'deduplication' section")
        if 'grouping' not in self._rules:
            raise ValueError("Rules file must contain 'grouping' section")
        
        # Validate deduplication section
        dedup = self._rules['deduplication']
        if 'window_minutes' not in dedup:
            raise ValueError("Deduplication section must have 'window_minutes'")
        if 'strategies' not in dedup:
            raise ValueError("Deduplication section must have 'strategies'")
        
        # Validate grouping section
        grouping = self._rules['grouping']
        if 'window_minutes' not in grouping:
            raise ValueError("Grouping section must have 'window_minutes'")
        if 'strategies' not in grouping:
            raise ValueError("Grouping section must have 'strategies'")
        
        # Validate strategies
        self._validate_strategies(dedup['strategies'], 'deduplication')
        self._validate_strategies(grouping['strategies'], 'grouping')
        
        # Validate finalization section (optional - will use defaults if missing)
        if 'finalization' in self._rules:
            self._validate_finalization_rules(self._rules['finalization'])
    
    def _validate_strategies(self, strategies: List[Dict], section: str) -> None:
        """Validate strategy definitions."""
        if not isinstance(strategies, list):
            raise ValueError(f"{section}.strategies must be a list")
        
        priorities = set()
        for idx, strategy in enumerate(strategies):
            if not isinstance(strategy, dict):
                raise ValueError(f"{section}.strategies[{idx}] must be a dictionary")
            
            required_fields = ['name', 'priority', 'enabled', 'fields']
            for field in required_fields:
                if field not in strategy:
                    raise ValueError(
                        f"{section}.strategies[{idx}] missing required field: {field}"
                    )
            
            # Check for duplicate priorities
            priority = strategy['priority']
            if priority in priorities:
                raise ValueError(
                    f"{section}.strategies[{idx}] has duplicate priority: {priority}"
                )
            priorities.add(priority)
            
            # Validate fields
            if not isinstance(strategy['fields'], list) or len(strategy['fields']) == 0:
                raise ValueError(
                    f"{section}.strategies[{idx}].fields must be a non-empty list"
                )
            
            # Validate enabled is boolean
            if not isinstance(strategy['enabled'], bool):
                raise ValueError(
                    f"{section}.strategies[{idx}].enabled must be a boolean"
                )
    
    def _validate_finalization_rules(self, finalization: Dict) -> None:
        """Validate finalization rules section."""
        if 'rules' not in finalization:
            raise ValueError("Finalization section must have 'rules'")
        
        rules = finalization['rules']
        if not isinstance(rules, list):
            raise ValueError("finalization.rules must be a list")
        
        valid_rule_names = {'max_size', 'severe_alerts_count', 'time_since_first_alert', 'inactivity_timeout'}
        
        for idx, rule in enumerate(rules):
            if not isinstance(rule, dict):
                raise ValueError(f"finalization.rules[{idx}] must be a dictionary")
            
            required_fields = ['name', 'enabled']
            for field in required_fields:
                if field not in rule:
                    raise ValueError(
                        f"finalization.rules[{idx}] missing required field: {field}"
                    )
            
            name = rule['name']
            if name not in valid_rule_names:
                raise ValueError(
                    f"finalization.rules[{idx}] has invalid name: {name}. "
                    f"Valid names: {valid_rule_names}"
                )
            
            # Validate rule-specific fields
            if name == 'max_size' and 'threshold' not in rule:
                raise ValueError(f"finalization.rules[{idx}] (max_size) requires 'threshold'")
            
            if name == 'severe_alerts_count':
                if 'threshold' not in rule:
                    raise ValueError(f"finalization.rules[{idx}] (severe_alerts_count) requires 'threshold'")
                if 'severity_levels' not in rule:
                    raise ValueError(f"finalization.rules[{idx}] (severe_alerts_count) requires 'severity_levels'")
            
            if name == 'time_since_first_alert' and 'threshold_minutes' not in rule:
                raise ValueError(f"finalization.rules[{idx}] (time_since_first_alert) requires 'threshold_minutes'")
            
            if name == 'inactivity_timeout' and 'threshold_minutes' not in rule:
                raise ValueError(f"finalization.rules[{idx}] (inactivity_timeout) requires 'threshold_minutes'")
    
    def get_deduplication_window(self) -> int:
        """Get deduplication window in minutes."""
        return self._rules['deduplication']['window_minutes']
    
    def get_grouping_window(self) -> int:
        """Get grouping window in minutes."""
        return self._rules['grouping']['window_minutes']
    
    def get_deduplication_strategies(self) -> List[Dict[str, Any]]:
        """
        Get enabled deduplication strategies sorted by priority.
        
        Returns:
            List of strategy dictionaries, sorted by priority (lowest first)
        """
        strategies = self._rules['deduplication']['strategies']
        enabled = [s for s in strategies if s.get('enabled', False)]
        return sorted(enabled, key=lambda x: x['priority'])
    
    def get_grouping_strategies(self) -> List[Dict[str, Any]]:
        """
        Get enabled grouping strategies sorted by priority.
        
        Returns:
            List of strategy dictionaries, sorted by priority (lowest first)
        """
        strategies = self._rules['grouping']['strategies']
        enabled = [s for s in strategies if s.get('enabled', False)]
        return sorted(enabled, key=lambda x: x['priority'])
    
    def get_finalization_rules(self) -> List[Dict[str, Any]]:
        """
        Get enabled finalization rules.
        
        Returns:
            List of enabled finalization rule dictionaries
        """
        if 'finalization' not in self._rules:
            # Return default rules if not configured
            return [
                {'name': 'max_size', 'enabled': True, 'threshold': 100},
                {'name': 'inactivity_timeout', 'enabled': True, 'threshold_minutes': 15}
            ]
        
        rules = self._rules['finalization'].get('rules', [])
        return [r for r in rules if r.get('enabled', False)]
    
    def get_finalization_rule(self, rule_name: str) -> Optional[Dict[str, Any]]:
        """
        Get a specific finalization rule by name.
        
        Args:
            rule_name: Name of the rule to get
            
        Returns:
            Rule dictionary if found and enabled, None otherwise
        """
        rules = self.get_finalization_rules()
        for rule in rules:
            if rule.get('name') == rule_name:
                return rule
        return None
    
    def reload_rules(self) -> None:
        """Reload rules from file (useful for hot-reloading in development)."""
        logger.info("Reloading rules from file...")
        self._load_rules()
    
    def get_strategy_name(self, strategy: Dict[str, Any]) -> str:
        """Get the name of a strategy."""
        return strategy.get('name', 'unknown')


# Global rule loader instance (lazy initialization)
_rule_loader: Optional[RuleLoader] = None


def get_rule_loader(rules_file_path: Optional[str] = None) -> RuleLoader:
    """
    Get or create the global rule loader instance.
    
    Args:
        rules_file_path: Optional path to rules file (only used on first call)
        
    Returns:
        RuleLoader instance
    """
    global _rule_loader
    if _rule_loader is None:
        _rule_loader = RuleLoader(rules_file_path)
    return _rule_loader

