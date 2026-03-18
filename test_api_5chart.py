#!/usr/bin/env python
"""
Test the full API flow: upload CSV, clean data, and generate the 5-chart dashboard
"""
import requests
import json
import time

BASE_URL = "http://localhost:5455"

print("Testing Automated BI Dashboard API with 5-Chart Dashboard...")
print("=" * 70)

# Step 1: Health check
print("\n1. Health Check...")
try:
    response = requests.get(f"{BASE_URL}/api/health")
    print(f"   ✓ Backend is healthy: {response.json()}")
except Exception as e:
    print(f"   ✗ Backend not accessible: {e}")
    exit(1)

# Step 2: Register a test user
print("\n2. Registering test user...")
user_data = {
    "username": f"testuser_{int(time.time())}",
    "password": "test123"
}
try:
    response = requests.post(f"{BASE_URL}/api/register", json=user_data)
    if response.status_code == 201:
        user_info = response.json()
        session_id = None
        print(f"   ✓ User registered successfully")
    else:
        print(f"   ✗ Registration failed: {response.json()}")
        exit(1)
except Exception as e:
    print(f"   ✗ Error during registration: {e}")
    exit(1)

# Step 3: Upload CSV file
print("\n3. Uploading customer behavior dataset...")
try:
    with open('5. Customer Behaviour (Online vs Offline)/Customer Behaviour (Online vs Offline).csv', 'rb') as f:
        files = {'file': f}
        response = requests.post(f"{BASE_URL}/api/upload", files=files, cookies={})
        if response.status_code == 200:
            upload_data = response.json()
            session_id = upload_data.get('session_id')
            columns = len(upload_data.get('data_dictionary', []))
            print(f"   ✓ Dataset uploaded successfully")
            print(f"   ✓ Session ID: {session_id}")
            print(f"   ✓ Detected columns: {columns}")
        else:
            print(f"   ✗ Upload failed: {response.json()}")
            exit(1)
except FileNotFoundError:
    print(f"   ✗ CSV file not found")
    exit(1)
except Exception as e:
    print(f"   ✗ Error during upload: {e}")
    exit(1)

# Step 4: Query for dashboard
print("\n4. Generating 5-chart dashboard...")
try:
    query_data = {
        "query": "Show me a comprehensive comparison of all customer metrics",
        "session_id": session_id
    }
    headers = {
        "X-Session-ID": str(session_id),
        "Content-Type": "application/json"
    }
    response = requests.post(
        f"{BASE_URL}/api/query",
        json=query_data,
        headers=headers
    )
    if response.status_code == 200:
        plot_data = response.json()
        if 'plot_data' in plot_data:
            plot = plot_data['plot_data']
            num_traces = len(plot.get('data', []))
            num_subplots = len([a for a in plot.get('layout', {}).get('_label', '')]) if plot.get('layout') else 'unknown'
            print(f"   ✓ Dashboard generated successfully")
            print(f"   ✓ Number of traces: {num_traces}")
            print(f"   ✓ Figure height: {plot.get('layout', {}).get('height', 'unknown')}")
            
            # Check for the 5th chart
            if num_traces >= 5:
                print(f"   ✅ SUCCESS: 5-chart dashboard confirmed (found {num_traces} traces)!")
            else:
                print(f"   ⚠ Number of traces: {num_traces} (expected 5)")
        else:
            print(f"   ✗ No plot data in response")
    else:
        print(f"   ✗ Query failed: {response.json()}")
except Exception as e:
    print(f"   ✗ Error during query: {e}")
    import traceback
    traceback.print_exc()

print("\n" + "=" * 70)
print("API Test Complete!")
print("=" * 70)
