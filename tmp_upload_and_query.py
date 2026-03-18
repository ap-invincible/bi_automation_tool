import requests

base = 'http://localhost:5455'

# login
r = requests.post(base + '/api/login', json={'username': 'testuser2', 'password': 'testpass123'})
print('login', r.status_code)
resp = r.json()
token = resp.get('token')
session_id = resp.get('session_id')
print('session', session_id)

# upload file
files = {'file': open(r'd:\Study\Projects\automated_bi_dashboard\5. Customer Behaviour (Online vs Offline)\Customer Behaviour (Online vs Offline).csv','rb')}
headers = {'Authorization': f'Bearer {token}'}
u = requests.post(base + '/api/upload', files=files, headers=headers)
print('upload', u.status_code, u.text[:1000])

# query
q = requests.post(base + '/api/query', json={'query': 'histogram of monthly_income', 'session_id': session_id}, headers=headers)
print('query', q.status_code, q.text[:2000])
