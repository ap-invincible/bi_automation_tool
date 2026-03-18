import requests

base = 'http://localhost:5455'
# login
r = requests.post(base + '/api/login', json={'username': 'testuser2', 'password': 'testpass123'})
resp = r.json(); token = resp['token']
headers = {'Authorization': f'Bearer {token}'}

# use known session id from last upload (should exist)
session_id = 27
q = requests.post(base + '/api/query', json={'query': 'histogram of monthly_income', 'session_id': session_id}, headers=headers)
print('status', q.status_code)
js = q.json()
plot = js.get('plot_data', {})
print('plot keys', list(plot.keys()))
print('trace count', len(plot.get('data', [])))

if plot.get('data'):
    trace = plot['data'][0]
    x = trace.get('x')
    y = trace.get('y')
    print('x type', type(x))
    if isinstance(x, dict):
        print('x keys', list(x.keys()))
        if '__ndarray__' in x:
            print('__ndarray__ length', len(x['__ndarray__']))
        if 'bdata' in x:
            print('bdata length', len(x['bdata']))
    else:
        try:
            print('x length', len(x))
        except Exception:
            pass
        print('x sample', x[:5] if hasattr(x, '__len__') else x)

    print('y type', type(y))
    if isinstance(y, dict):
        print('y keys', list(y.keys()))
    else:
        try:
            print('y length', len(y))
        except Exception:
            pass
        print('y sample', y[:5] if hasattr(y, '__len__') else y)

# Print any error message field if present
if 'error' in js:
    print('error', js['error'])

print('full response keys', list(js.keys()))
