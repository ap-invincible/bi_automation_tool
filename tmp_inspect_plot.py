import requests, json
base='http://localhost:5455'
# login
r=requests.post(base+'/api/login', json={'username':'testuser2','password':'testpass123'})
resp=r.json(); token=resp['token']
# upload
files={'file': open(r'd:\Study\Projects\automated_bi_dashboard\5. Customer Behaviour (Online vs Offline)\Customer Behaviour (Online vs Offline).csv','rb')}
headers={'Authorization':f'Bearer {token}'}
u=requests.post(base+'/api/upload', files=files, headers=headers)
resp=u.json(); session_id=resp['session_id']
# query
q=requests.post(base+'/api/query', json={'query':'histogram of monthly_income','session_id':session_id}, headers=headers)
print('status', q.status_code)
js=q.json()
print('keys', js.keys())
plot=js.get('plot_data', {})
print('data len', len(plot.get('data', [])))
if plot.get('data'):
    x=plot['data'][0].get('x')
    print('x type', type(x))
    print('x keys', x.keys() if isinstance(x, dict) else None)
    import pprint
    pprint.pp(x)
