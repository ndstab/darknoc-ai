"""
Test script to demonstrate the AlertStreamSimulator functionality.
"""
from simulator import AlertStreamSimulator, simulate_alert_stream
from datetime import datetime, timedelta
import time

print("=" * 80)
print("Testing AlertStreamSimulator")
print("=" * 80)

# Initialize the simulator
simulator = AlertStreamSimulator()

print(f"\n1. Total alerts loaded: {len(simulator.alerts)}")
print(f"   First alert timestamp: {simulator.alerts[0].timestamp}")
print(f"   Last alert timestamp: {simulator.alerts[-1].timestamp}")

print("\n" + "=" * 80)
print("2. Testing fast streaming (no delays)")
print("=" * 80)
count = 0
start_time = time.time()
for alert in simulator.stream_alerts(real_time=False):
    count += 1
    if count <= 5:  # Show first 5 alerts
        print(f"   Alert {count}: {alert.alert_id} - {alert.alert_name} @ {alert.timestamp}")
    if count >= 10:  # Stop after 10 for demo
        break
elapsed = time.time() - start_time
print(f"   Processed {count} alerts in {elapsed:.3f} seconds")

print("\n" + "=" * 80)
print("3. Testing real-time streaming (with time delays)")
print("=" * 80)
print("   (This will simulate actual time differences between alerts)")
print("   Processing first 3 alerts with real-time delays...")
count = 0
start_time = time.time()
for alert in simulator.stream_alerts(real_time=True, speed_multiplier=100.0):  # 100x faster for demo
    count += 1
    print(f"   Alert {count}: {alert.alert_id} - {alert.alert_name} @ {alert.timestamp}")
    if count >= 3:
        break
elapsed = time.time() - start_time
print(f"   Processed {count} alerts in {elapsed:.3f} seconds (100x speed multiplier)")

print("\n" + "=" * 80)
print("4. Testing get_all_alerts() method")
print("=" * 80)
all_alerts = simulator.get_all_alerts()
print(f"   Retrieved {len(all_alerts)} alerts as a list")
print(f"   First alert: {all_alerts[0].alert_id} - {all_alerts[0].alert_name}")

print("\n" + "=" * 80)
print("5. Testing time window filtering")
print("=" * 80)
# Get a sample time window (first 30 days)
if len(all_alerts) > 0:
    start_window = all_alerts[0].timestamp
    end_window = start_window + timedelta(days=30)
    window_alerts = simulator.get_alerts_in_time_window(start_window, end_window)
    print(f"   Alerts in 30-day window from {start_window.date()}: {len(window_alerts)} alerts")

print("\n" + "=" * 80)
print("6. Testing convenience function")
print("=" * 80)
print("   Using simulate_alert_stream() convenience function...")
count = 0
for alert in simulate_alert_stream(real_time=False):
    count += 1
    if count <= 3:
        print(f"   Alert {count}: {alert.alert_id} - {alert.service} - {alert.alert_name}")
    if count >= 5:
        break
print(f"   Processed {count} alerts")

print("\n" + "=" * 80)
print("7. Sample alert details")
print("=" * 80)
if len(simulator.alerts) > 0:
    sample = simulator.alerts[0]
    print(f"   Alert ID: {sample.alert_id}")
    print(f"   Timestamp: {sample.timestamp}")
    print(f"   Alert Name: {sample.alert_name}")
    print(f"   Service: {sample.service}")
    print(f"   Resource: {sample.resource}")
    print(f"   Severity Score: {sample.severity_score}")
    print(f"   Environment: {sample.env}")
    print(f"   Region: {sample.region}")
    print(f"   Value: {sample.value}")
    print(f"   Description: {sample.description}")

print("\n" + "=" * 80)
print("Test completed!")
print("=" * 80)

