#!/usr/bin/env python
import requests
import random
import string

base = 'http://localhost:5455'

# Create unique user
user = 'user_' + ''.join(random.choices(string.ascii_lowercase, k=6))
pwd = 'testpass123'

# Register
reg = requests.post(base + '/api/register', json={'username': user, 'password': pwd})
if reg.status_code != 201:
    print(f'Register failed: {reg.status_code}')
    exit(1)

token = reg.json()['token']
print(f'Registered: {user}')
headers = {'Authorization': f'Bearer {token}'}

# Create large CSV with many age values
import io
lines = ['age,screen_time,monthly_income']
for i in range(100):
    age = 18 + (i % 72)  # Ages 18-89
    screen_time = 60 + random.randint(0, 300)
    income = 25000 + random.randint(0, 75000)
    lines.append(f'{age},{screen_time},{income}')

csv_data = '\n'.join(lines)
files = {'file': ('test_large.csv', csv_data)}
upload = requests.post(base + '/api/upload', files=files, headers=headers)
if upload.status_code != 200:
    print(f'Upload failed: {upload.status_code}')
    exit(1)

session_id = upload.json()['session_id']
print(f'Uploaded 100 rows, session: {session_id}')

# Query
q = requests.post(base + '/api/query', json={'query': 'age and screen time', 'session_id': session_id}, headers=headers)
print(f'Query status: {q.status_code}')

if q.status_code == 200:
    data = q.json()
    plot_data = data.get('plot_data', {})
    first_trace = plot_data.get('data', [{}])[0]
    x_data = first_trace.get('x', [])
    print(f'\nX-axis type: {type(x_data[0]) if x_data else "empty"}')
    print(f'X-axis sample: {x_data[:5] if len(x_data) >= 5 else x_data}')
    print(f'X-axis unique values: {len(set(x_data) if isinstance(x_data, list) else [])}')
    
    # Check if it looks like binned labels (e.g., "18-27", "28-37")
    is_binned = isinstance(x_data[0], str) and '-' in str(x_data[0])
    print(f'Looks binned (has labels like "18-27"): {is_binned}')
else:
    print(f'Error: {q.text[:300]}')
