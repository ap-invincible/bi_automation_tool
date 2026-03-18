import requests
base='http://localhost:5455'
# login
r=requests.post(base+'/api/login', json={'username':'testuser2','password':'testpass123'})
resp=r.json(); token=resp['token']
headers={'Authorization':f'Bearer {token}'}
# use known session id from last upload (should exist)
session_id=27
q=requests.post(base+'/api/query', json={'query':'histogram of monthly_income','session_id':session_id}, headers=headers)
print('status', q.status_code)
js=q.json()
plot=js.get('plot_data', {})
print('plot keys', list(plot.keys()))
print('trace count', len(plot.get('data',[])))
if plot.get('data'):
    x=plot['data'][0].get('x')
    print('x type', type(x))
    if isinstance(x, dict):
        print('x keys', x.keys())
        import pprint; pprint.pp(x)
    else:
        print('x value', x)
