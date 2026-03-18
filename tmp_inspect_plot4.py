import requests

base = 'http://localhost:5455'
resp = requests.post(base + '/api/login', json={'username': 'testuser2', 'password': 'testpass123'})
if not resp.ok:
    print('login failed', resp.text);
    raise SystemExit

token = resp.json()['token']
headers = {'Authorization': f'Bearer {token}'}
q = requests.post(base + '/api/query', json={'query': 'histogram of monthly_income', 'session_id': 27}, headers=headers)
print('status', q.status_code)
js = q.json()
plot = js.get('plot_data', {})
print('data keys', list(plot.keys()))
trace = plot.get('data', [{}])[0]
print('first trace keys', list(trace.keys()))
print('layout keys', list(plot.get('layout', {}).keys()))
print('trace x length', len(trace.get('x', [])))
print('trace y type', type(trace.get('y')))
print('trace marker keys', list(trace.get('marker', {}).keys()))
print('layout title', plot.get('layout', {}).get('title'))
print('layout xaxis sample', plot.get('layout', {}).get('xaxis'))
print('layout yaxis sample', plot.get('layout', {}).get('yaxis'))

raw = q.text
print('has __ndarray__', '__ndarray__' in raw)
print('has bdata', '"bdata"' in raw)
print('has NaN', 'NaN' in raw)
print('has Infinity', 'Infinity' in raw)
