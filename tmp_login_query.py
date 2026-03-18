import requests

base = 'http://localhost:5455'

# login
print('login...')
r = requests.post(base + '/api/login', json={'username': 'testuser2', 'password': 'testpass123'})
print('login', r.status_code, r.text)
if not r.ok:
    raise SystemExit('login failed')

resp = r.json()
token = resp.get('token')
session_id = resp.get('session_id')
print('token', token)
print('session', session_id)

headers = {'Authorization': f'Bearer {token}'}

# check profile
p = requests.get(base + '/api/profile', headers=headers)
print('profile', p.status_code, p.text)

# attempt query
q = requests.post(base + '/api/query', json={'query': 'histogram of monthly_income', 'session_id': session_id}, headers=headers)
print('query', q.status_code, q.text)
