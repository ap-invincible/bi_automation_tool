#!/usr/bin/env python
import requests
import json

BASE_URL = "http://localhost:5455"

# Register user
print("[1] Registering user...")
reg_response = requests.post(f"{BASE_URL}/api/register", json={
    "username": "testuser3",
    "password": "testpass123"
}, headers={"Content-Type": "application/json"})

reg_data = reg_response.json()
print(f"Status: {reg_response.status_code}")
print(f"Response: {json.dumps(reg_data, indent=2)}")

token = reg_data.get("token")
session_id = reg_data.get("user_id")

# Upload CSV
print("\n[2] Uploading CSV...")
csv_path = r"d:\Study\Projects\automated_bi_dashboard\5. Customer Behaviour (Online vs Offline)\Customer Behaviour (Online vs Offline).csv"

with open(csv_path, 'rb') as f:
    files = {'file': f}
    upload_response = requests.post(
        f"{BASE_URL}/api/upload",
        files=files,
        headers={"Authorization": f"Bearer {token}"}
    )

upload_data = upload_response.json()
print(f"Status: {upload_response.status_code}")
print(f"Response: {json.dumps(upload_data, indent=2)}")

session_id = upload_data.get("session_id")

# Send query
print("\n[3] Sending query...")
query_response = requests.post(
    f"{BASE_URL}/api/query",
    json={"query": "visualize a dashboard for me", "session_id": session_id},
    headers={
        "Content-Type": "application/json",
        "Authorization": f"Bearer {token}"
    }
)

print(f"Status: {query_response.status_code}")
query_data = query_response.json()
print(f"Has plot_data: {'plot_data' in query_data}")
if 'error' in query_data:
    print(f"Error: {query_data['error']}")
if 'plot_data' in query_data:
    plot_keys = list(query_data['plot_data'].keys())
    print(f"Plot keys: {plot_keys}")
    print(f"Number of traces: {len(query_data['plot_data'].get('data', []))}")
    print(f"Has layout: {'layout' in query_data['plot_data']}")
else:
    print(f"Full response: {json.dumps(query_data, indent=2)[:500]}")
