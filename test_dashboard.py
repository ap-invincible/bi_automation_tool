import requests
import json

base = 'http://localhost:5455'

# Upload file
csv_path = r"d:\Study\Projects\automated_bi_dashboard\5. Customer Behaviour (Online vs Offline)\Customer Behaviour (Online vs Offline).csv"
with open(csv_path, 'rb') as f:
    files = {'file': f}
    up_resp = requests.post(f"{base}/api/upload", files=files)
    
print(f"Upload status: {up_resp.status_code}")
if up_resp.ok:
    up_data = up_resp.json()
    session_id = up_data['session_id']
    print(f"Session ID: {session_id}")
    print(f"Columns in dataset: {[col['column'] for col in up_data['data_dictionary']]}")
else:
    print(f"Error: {up_resp.text}")
    exit(1)

# Query dashboard
query_resp = requests.post(
    f"{base}/api/query",
    json={'query': 'Visualise a dashboard for me', 'session_id': session_id}
)

print(f"\nQuery status: {query_resp.status_code}")
if query_resp.ok:
    plot_data = query_resp.json()['plot_data']
    print(f"Dashboard generated with {len(plot_data['data'])} traces")
    print(f"Trace titles: {[trace.get('name', 'untitled') for trace in plot_data['data']]}")
    print(f"Layout title: {plot_data['layout'].get('title', {}).get('text', 'N/A')}")
else:
    print(f"Error: {query_resp.text}")
