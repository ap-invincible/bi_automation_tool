import requests

BASE='http://localhost:5455'
import uuid
user = {'username': f'debug_{uuid.uuid4().hex[:8]}', 'password':'debugpass'}

r = requests.post(f'{BASE}/api/register', json=user)
print('register', r.status_code)
js=r.json(); token=js['token']

path=r'd:\Study\Projects\automated_bi_dashboard\5. Customer Behaviour (Online vs Offline)\Customer Behaviour (Online vs Offline).csv'
with open(path,'rb') as f:
    resp = requests.post(f'{BASE}/api/upload', files={'file':f}, headers={'Authorization':f'Bearer {token}'})
print('upload', resp.status_code)
js=resp.json(); sid=js['session_id']

resp = requests.post(f'{BASE}/api/query', json={'query':'visualise a dashboard that contains all the data and show it to me','session_id':sid}, headers={'Authorization':f'Bearer {token}'})
print('query', resp.status_code)
d=resp.json()
print('keys', list(d.keys()))

if 'plot_data' in d:
    pd=d['plot_data']
    print('trace count', len(pd.get('data',[])))
    if pd.get('data'):
        t=pd['data'][0]
        print('trace keys', list(t.keys()))
        x = t.get('x')
        y = t.get('y')
        print('x type', type(x), 'len', len(x) if hasattr(x,'__len__') else None)
        print('y type', type(y), 'len', len(y) if hasattr(y,'__len__') else None)
        if hasattr(x,'__len__'):
            try:
                print('x sample full', x)
            except Exception as e:
                print('x sample error', e)
        if hasattr(y,'__len__'):
            try:
                print('y sample', y[:10])
            except Exception as e:
                print('y sample error', e)
    print('layout keys', list(pd.get('layout',{}).keys()))
