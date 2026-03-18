import requests

base = 'http://localhost:5455'

print('register...')
r = requests.post(base + '/api/register', json={'username': 'testuser2', 'password': 'testpass123'})
print('register', r.status_code, r.text)

session = r.json().get('session_id')
print('session_id', session)

print('query...')
q = requests.post(base + '/api/query', json={'query': 'histogram of monthly_income', 'session_id': session})
print('query', q.status_code, q.text[:2000])
