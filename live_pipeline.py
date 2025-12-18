"""
Live pipeline runner to stream alerts from the CSV and see grouping in real time.
This uses:
- src.mocks.generator.generate_stream  -> reads CSV rows
- src.ingestion.normalizer.normalize_alert -> maps rows to NormalizedAlert
- src.detection.DetectionService      -> deduplication
- src.correlation.CorrelationService  -> grouping using data-driven topology

Run with:
    source env/bin/activate
    python live_pipeline.py
"""
import time
import csv
import os
from datetime import datetime
from typing import List, Dict, Set, Optional
from collections import defaultdict
from src.ingestion.stream import generate_stream
from src.ingestion.normalizer import normalize_alert
from src.detection.service import DetectionService
from src.correlation.service import CorrelationService
from src.models.schemas import NormalizedAlert
from src.core.logging import logger


class GroupTracker:
    """Track group statistics and evolution over time."""
    
    def __init__(self):
        self.group_id_counter = 0
        self.group_mapping: Dict[int, str] = {}  # group_index -> group_id
        self.group_names: Dict[str, str] = {}  # group_id -> group_name
        self.group_sizes: Dict[str, int] = {}  # group_id -> size
        self.group_severities: Dict[str, Set[int]] = defaultdict(set)  # group_id -> severity levels
        self.group_categories: Dict[str, Set[str]] = defaultdict(set)  # group_id -> categories
        self.group_technologies: Dict[str, Set[str]] = defaultdict(set)  # group_id -> technologies
        self.group_sites: Dict[str, Set[str]] = defaultdict(set)  # group_id -> sites
        self.group_first_seen: Dict[str, datetime] = {}  # group_id -> first alert timestamp
        self.group_last_seen: Dict[str, datetime] = {}  # group_id -> last alert timestamp
        self.alert_to_group: Dict[str, str] = {}  # alert_id -> group_id
        self.group_strategies: Dict[str, str] = {}  # group_id -> grouping strategy
        
    def _generate_group_id(self, group_index: int) -> str:
        """Generate a unique group ID."""
        if group_index not in self.group_mapping:
            self.group_id_counter += 1
            self.group_mapping[group_index] = f"GRP-{self.group_id_counter:04d}"
        return self.group_mapping[group_index]
    
    def update_groups(self, groups: List[List[NormalizedAlert]], correlation_service) -> None:
        """Update tracking based on current group state."""
        # Reset mappings
        new_alert_to_group = {}
        new_group_mapping = {}
        
        for idx, group in enumerate(groups):
            if not group:
                continue
                
            # Check if this is an existing group by looking at alert IDs
            group_id = None
            for alert in group:
                if alert.id in self.alert_to_group:
                    group_id = self.alert_to_group[alert.id]
                    break
            
            # New group
            if group_id is None:
                group_id = self._generate_group_id(idx)
                self.group_first_seen[group_id] = group[0].timestamp
            
            new_group_mapping[idx] = group_id
            
            # Update group tracking
            for alert in group:
                new_alert_to_group[alert.id] = group_id
            
            # Update group statistics
            self.group_sizes[group_id] = len(group)
            self.group_last_seen[group_id] = group[-1].timestamp if group else datetime.now()
            
            # Track characteristics
            for alert in group:
                self.group_severities[group_id].add(alert.severity_level)
                if alert.group:
                    self.group_categories[group_id].add(alert.group)
                if hasattr(alert, 'class_type') and alert.class_type:
                    self.group_technologies[group_id].add(alert.class_type)
                if alert.entity:
                    self.group_sites[group_id].add(alert.entity)
            
            # Generate/update group name
            self.group_names[group_id] = _get_group_name(group, group[0])
            
            # Store grouping strategy
            if len(group) > 1:
                self.group_strategies[group_id] = correlation_service._get_grouping_strategy(group)
            else:
                self.group_strategies[group_id] = "single"
        
        self.alert_to_group = new_alert_to_group
        self.group_mapping = new_group_mapping
    
    def get_group_strategy(self, group_id: str) -> str:
        """Get the grouping strategy used for a group."""
        return self.group_strategies.get(group_id, "unknown")
    
    def get_group_info(self, alert_id: str) -> Dict:
        """Get information about the group containing this alert."""
        group_id = self.alert_to_group.get(alert_id)
        if not group_id:
            return None
            
        return {
            'id': group_id,
            'name': self.group_names.get(group_id, 'Unknown'),
            'size': self.group_sizes.get(group_id, 0),
            'severities': sorted(self.group_severities.get(group_id, set())),
            'categories': sorted(self.group_categories.get(group_id, set())),
            'technologies': sorted(self.group_technologies.get(group_id, set())),
            'sites': sorted(self.group_sites.get(group_id, set())),
            'first_seen': self.group_first_seen.get(group_id),
            'last_seen': self.group_last_seen.get(group_id),
        }
    
    def get_summary_stats(self) -> Dict:
        """Get overall summary statistics."""
        active_groups = [gid for gid in self.group_sizes if self.group_sizes[gid] > 0]
        
        sizes = [self.group_sizes[gid] for gid in active_groups]
        
        return {
            'total_groups': len(active_groups),
            'total_alerts_in_groups': sum(sizes),
            'avg_group_size': sum(sizes) / len(sizes) if sizes else 0,
            'max_group_size': max(sizes) if sizes else 0,
            'min_group_size': min(sizes) if sizes else 0,
            'singleton_groups': sum(1 for s in sizes if s == 1),
            'multi_alert_groups': sum(1 for s in sizes if s > 1),
        }
    
    def print_summary(self) -> None:
        """Print comprehensive summary of all groups."""
        print("\n" + "=" * 100)
        print("GROUP SUMMARY")
        print("=" * 100)
        
        stats = self.get_summary_stats()
        
        print(f"\nOverall Statistics:")
        print(f"  Total Groups Formed: {stats['total_groups']}")
        print(f"  Total Alerts in Groups: {stats['total_alerts_in_groups']}")
        print(f"  Average Group Size: {stats['avg_group_size']:.2f}")
        print(f"  Largest Group Size: {stats['max_group_size']}")
        print(f"  Smallest Group Size: {stats['min_group_size']}")
        print(f"  Standalone Alerts (size=1): {stats['singleton_groups']}")
        print(f"  Multi-Alert Groups (size>1): {stats['multi_alert_groups']}")
        
        # Print top 10 largest groups
        print(f"\nTop 10 Largest Groups:")
        print(f"{'Group ID':<12} {'Group Name':<35} {'Size':<6} {'Severities':<15} {'Sites':<20}")
        print("-" * 100)
        
        sorted_groups = sorted(
            [(gid, self.group_sizes[gid]) for gid in self.group_sizes],
            key=lambda x: x[1],
            reverse=True
        )[:10]
        
        for gid, size in sorted_groups:
            name = self.group_names.get(gid, 'Unknown')[:34]
            severities = ','.join(map(str, sorted(self.group_severities.get(gid, set()))))
            sites = ','.join(sorted(self.group_sites.get(gid, set())))[:19]
            print(f"{gid:<12} {name:<35} {size:<6} {severities:<15} {sites:<20}")
        
        # Distribution by size
        print(f"\nGroup Size Distribution:")
        size_dist = defaultdict(int)
        for size in self.group_sizes.values():
            if size == 1:
                size_dist['1'] += 1
            elif size <= 5:
                size_dist['2-5'] += 1
            elif size <= 10:
                size_dist['6-10'] += 1
            elif size <= 20:
                size_dist['11-20'] += 1
            elif size <= 50:
                size_dist['21-50'] += 1
            else:
                size_dist['51+'] += 1
        
        for range_str in ['1', '2-5', '6-10', '11-20', '21-50', '51+']:
            if range_str in size_dist:
                print(f"  Size {range_str:>6}: {size_dist[range_str]} groups")
        
        # Severity distribution across groups
        print(f"\nSeverity Distribution Across Groups:")
        severity_counts = defaultdict(int)
        for severities in self.group_severities.values():
            for sev in severities:
                severity_counts[sev] += 1
        
        for sev in sorted(severity_counts.keys()):
            sev_name = {1: 'Critical', 2: 'Major', 3: 'Minor', 4: 'Warning', 5: 'Info'}.get(sev, 'Unknown')
            print(f"  {sev_name:>8}: {severity_counts[sev]} groups contain this severity")
        
        print("=" * 100)


def _get_group_name(group: List[NormalizedAlert], alert: NormalizedAlert) -> str:
    """
    Generate a descriptive name for a group based on its characteristics.
    
    Args:
        group: List of alerts in the group
        alert: The alert that was just added
        
    Returns:
        Group name string
    """
    if len(group) == 1:
        return "Standalone"
    
    # Try to identify grouping strategy and create name
    first = group[0]
    
    # Dedup key group
    if first.dedup_key and alert.dedup_key and first.dedup_key == alert.dedup_key:
        return f"Dedup-{first.dedup_key[:20]}"
    
    # Entity + Class group
    if (first.entity and alert.entity and first.entity == alert.entity and
            first.class_type == alert.class_type):
        return f"{first.entity}-{first.class_type}"
    
    # Entity + Group group
    if (first.entity and alert.entity and first.entity == alert.entity and
            first.group == alert.group):
        return f"{first.entity}-{first.group}"
    
    # Tenant + Env + Region group
    if (first.tenant and alert.tenant and first.tenant == alert.tenant and
            first.env == alert.env and first.region and alert.region and
            first.region == alert.region):
        return f"{first.tenant}-{first.env}-{first.region}"
    
    # Topology Node + Class group
    if (first.topology_node and alert.topology_node and
            first.topology_node == alert.topology_node and first.topology_node != "" and
            first.class_type == alert.class_type):
        return f"{first.topology_node}-{first.class_type}"
    
    # Source + Class group
    if (first.source == alert.source and first.class_type == alert.class_type):
        return f"{first.source}-{first.class_type}"
    
    # Region + Group group
    if (first.region and alert.region and first.region == alert.region and
            first.group == alert.group):
        return f"{first.region}-{first.group}"
    
    # Tenant + Group group
    if (first.tenant == alert.tenant and first.group == alert.group):
        return f"{first.tenant}-{first.group}"
    
    # Default: use first alert's characteristics
    return f"{first.group}-{first.class_type}-{len(group)}alerts"


def run_live_pipeline(
    max_alerts: int = 2000,
    sleep_seconds: float = 0,
    show_duplicates: bool = True,
    print_interval: int = 100,
    log_file: Optional[str] = None,
) -> None:
    """
    Stream alerts from the data file, run detection + correlation,
    and print grouping info as it evolves.
    
    Args:
        max_alerts: Maximum number of alerts to process
        sleep_seconds: Sleep time between alerts (0 for no delay)
        show_duplicates: Whether to print duplicate alerts
        print_interval: Print statistics every N alerts
        log_file: Path to CSV log file (if None, auto-generates with timestamp)
    """
    detection = DetectionService()
    correlation = CorrelationService()
    tracker = GroupTracker()
    
    processed: List[NormalizedAlert] = []
    alert_count = 0
    duplicate_count = 0
    
    # Setup log file
    if log_file is None:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        log_file = f"logs/pipeline_log_{timestamp}.csv"
    
    # Create logs directory if it doesn't exist
    log_dir = os.path.dirname(log_file)
    if log_dir and not os.path.exists(log_dir):
        os.makedirs(log_dir)
    
    # Initialize CSV log file
    csv_file = open(log_file, 'w', newline='', encoding='utf-8')
    csv_writer = csv.writer(csv_file)
    csv_writer.writerow([
        'Timestamp',
        'Alert_ID',
        'Status',
        'Source',
        'Entity',
        'Metric',
        'Severity',
        'Dedup_Key',
        'Group_ID',
        'Group_Name',
        'Group_Size',
        'Grouping_Strategy',
        'Total_Groups_At_Time',
        'Tenant',
        'Environment',
        'Region',
        'Group',
        'Class'
    ])
    
    logger.info(
        f"Starting live pipeline run (max_alerts={max_alerts}, sleep={sleep_seconds}s)"
    )
    logger.info(f"Logging to: {log_file}")
    
    print(f"\n{'Timestamp':<20} {'Status':<10} {'Alert ID':<22} {'Source':<17} {'Metric':<32} {'Severity':<10} {'Group Info'}")
    print("-" * 150)
    
    for raw in generate_stream():
        if alert_count >= max_alerts:
            break
        
        normalized = normalize_alert(raw)
        if not normalized:
            continue
        
        alert_count += 1
        is_dup, alert = detection.process_alert(normalized)
        
        if is_dup:
            duplicate_count += 1
            
            # Log duplicate to CSV
            csv_writer.writerow([
                alert.timestamp.isoformat(),
                alert.id,
                'DUPLICATE',
                alert.source,
                alert.entity,
                alert.metric,
                alert.severity_level,
                alert.dedup_key,
                '',  # Group_ID
                '',  # Group_Name
                '',  # Group_Size
                '',  # Grouping_Strategy
                len(tracker.group_sizes),  # Total_Groups_At_Time
                alert.tenant,
                alert.env,
                alert.region or '',
                alert.group,
                alert.class_type
            ])
            
            if show_duplicates:
                print(
                    f"{alert.timestamp.strftime('%Y-%m-%d %H:%M:%S'):<20} "
                    f"{'DUPLICATE':<10} "
                    f"{alert.alert_id[:21]:<22} "
                    f"{alert.source[:16]:<17} "
                    f"{alert.metric[:31]:<32} "
                    f"{alert.severity_level:<10} "
                    f"(duplicate ignored)"
                )
        else:
            processed.append(alert)
            
            # Re-run correlation on all non-duplicate alerts seen so far
            groups = correlation.group_alerts(processed)
            tracker.update_groups(groups, correlation)
            
            # Get group info for this alert
            group_info = tracker.get_group_info(alert.id)
            total_groups = len(tracker.group_sizes)
            
            if group_info and group_info['size'] > 1:
                group_display = (
                    f"→ {group_info['id']} | {group_info['name'][:25]} | "
                    f"Size:{group_info['size']} | "
                    f"Sev:{','.join(map(str, group_info['severities']))}"
                )
                group_strategy = tracker.get_group_strategy(group_info['id'])
            else:
                group_display = "→ Standalone"
                group_info = None
                group_strategy = 'standalone'
            
            # Log to CSV
            csv_writer.writerow([
                alert.timestamp.isoformat(),
                alert.id,
                'NEW',
                alert.source,
                alert.entity,
                alert.metric,
                alert.severity_level,
                alert.dedup_key,
                group_info['id'] if group_info else '',
                group_info['name'] if group_info else 'Standalone',
                group_info['size'] if group_info else 1,
                group_strategy,
                total_groups,
                alert.tenant,
                alert.env,
                alert.region or '',
                alert.group,
                alert.class_type
            ])
            
            print(
                f"{alert.timestamp.strftime('%Y-%m-%d %H:%M:%S'):<20} "
                f"{'NEW':<10} "
                f"{alert.alert_id[:21]:<22} "
                f"{alert.source[:16]:<17} "
                f"{alert.metric[:31]:<32} "
                f"{alert.severity_level:<10} "
                f"{group_display}"
            )
        
        # Print interval statistics
        if alert_count % print_interval == 0:
            stats = tracker.get_summary_stats()
            print(f"\n--- Progress: {alert_count} alerts processed | "
                  f"{len(processed)} unique | "
                  f"{duplicate_count} duplicates | "
                  f"{stats['total_groups']} groups | "
                  f"Avg size: {stats['avg_group_size']:.1f} ---\n")
        
        # Simulate real-time streaming
        if sleep_seconds > 0:
            time.sleep(sleep_seconds)
    
    # Close CSV file
    csv_file.close()
    
    # Final summary
    print("\n" + "=" * 150)
    logger.info(
        f"Live pipeline finished: processed={len(processed)} unique alerts "
        f"(total seen={alert_count}, duplicates={duplicate_count})"
    )
    logger.info(f"Log file saved to: {log_file}")
    
    # Print detailed group summary
    tracker.print_summary()


if __name__ == "__main__":
    print("=" * 150)
    print("Dark NOC - Live Pipeline Runner with Enhanced Group Tracking")
    print("=" * 150)
    print(f"Start time: {datetime.now().isoformat()}")
    
    run_live_pipeline(
        max_alerts=2000,
        sleep_seconds=0,
        show_duplicates=False,  # Set to True to see duplicate alerts
        print_interval=200
    )
    
    print("=" * 150)
    print("Done.")
    print("=" * 150)