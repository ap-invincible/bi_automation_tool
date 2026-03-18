import requests, json
base='http://localhost:5455'
# upload
csv_path = r"d:\Study\Projects\automated_bi_dashboard\5. Customer Behaviour (Online vs Offline)\Customer Behaviour (Online vs Offline).csv"
with open(csv_path,'rb') as f:
    r = requests.post(f"{base}/api/upload", files={'file':f})
    print('upload', r.status_code)
    if not r.ok:
        print(r.text)
        raise SystemExit
    data=r.json(); sid=data['session_id']
# query
q = requests.post(f"{base}/api/query", json={'query':'Visualise a dashboard for me','session_id':sid})
print('query', q.status_code)
if not q.ok:
    print(q.text); raise SystemExit
plot = q.json()['plot_data']
# storytelling
s = requests.post(f"{base}/api/storytelling", json={'plot_json':plot, 'user_query':'Visualise a dashboard for me', 'session_id':sid})
print('story', s.status_code)
print(s.json())
