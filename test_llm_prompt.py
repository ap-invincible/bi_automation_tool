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
    print(reg.text)
    exit(1)

token = reg.json()['token']
print(f'Registered user: {user}')

headers = {'Authorization': f'Bearer {token}'}

# Need to upload dataset first
import io
csv_data = """age,screen_time,monthly_income
25,180,45000
32,240,52000
45,120,68000
18,300,28000
67,90,75000
"""
files = {'file': ('test.csv', csv_data)}
upload = requests.post(base + '/api/upload', files=files, headers=headers)
if upload.status_code != 200:
    print(f'Upload failed: {upload.status_code}')
    print(upload.text[:300])
    exit(1)

session_id = upload.json()['session_id']
print(f'Uploaded data, session: {session_id}')

# Query
q = requests.post(base + '/api/query', json={'query': 'age groups and screen time', 'session_id': session_id}, headers=headers)
print(f'Query status: {q.status_code}')

if q.status_code == 200:
    data = q.json()
    script = data.get('script', '')
    print(f'Script contains pd.cut(): {"pd.cut" in script}')
    print(f'\nScript (first 700 chars):\n{script[:700]}...\n')
    plot_data = data.get('plot_data', {})
    first_trace = plot_data.get('data', [{}])[0]
    x_len = len(first_trace.get('x', []))
    print(f'Plot x-axis length: {x_len} (should be ~10 if binned, or ~5 if raw dataset)')
else:
    print(f'Error: {q.text[:500]}')

