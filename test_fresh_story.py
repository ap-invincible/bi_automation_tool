import requests
import json

base = 'http://localhost:5455'

# Register a completely fresh user each time
import uuid
user_id = str(uuid.uuid4())[:8]
username = f"testuser_{user_id}"
password = "testpass123"

# Register
reg_resp = requests.post(
    f"{base}/api/register",
    json={'username': username, 'password': password}
)
print(f"Register: {reg_resp.status_code}")
if not reg_resp.ok:
    print(reg_resp.text)
    raise SystemExit

token = reg_resp.json()['token']
headers = {'Authorization': f'Bearer {token}', 'Content-Type': 'application/json'}

# Upload file
csv_path = r"d:\Study\Projects\automated_bi_dashboard\5. Customer Behaviour (Online vs Offline)\Customer Behaviour (Online vs Offline).csv"
with open(csv_path, 'rb') as f:
    files = {'file': f}
    up_resp = requests.post(f"{base}/api/upload", files=files, headers={'Authorization': f'Bearer {token}'})

print(f"Upload: {up_resp.status_code}")
if not up_resp.ok:
    print(up_resp.text)
    raise SystemExit

session_id = up_resp.json()['session_id']
print(f"Session ID: {session_id}")

# Query for dashboard
q = requests.post(
    f"{base}/api/query",
    json={'query': 'Visualise a dashboard for me', 'session_id': session_id},
    headers=headers
)
print(f"Query: {q.status_code}")
if not q.ok:
    print(q.text)
    raise SystemExit

plot_data = q.json()['plot_data']
print(f"Plot data traces: {len(plot_data.get('data', []))}")

# Storytelling
s = requests.post(
    f"{base}/api/storytelling",
    json={'plot_json': plot_data, 'user_query': 'Visualise a dashboard for me', 'session_id': session_id},
    headers=headers
)
print(f"Storytelling: {s.status_code}")
result = s.json()
print(f"Narrative: {result.get('narrative', 'ERROR')}")
