import sqlite3
import pandas as pd
import numpy as np
import json
import sys
sys.path.insert(0, 'backend')

conn = sqlite3.connect('backend/bi_dashboard.db')
df = pd.read_sql('SELECT * FROM "user_data_3_d2d51035"', conn)
conn.close()

from app import create_smart_fallback_plot, decode_plotly_ndarrays, sanitize_for_json

fig = create_smart_fallback_plot(df, "Visualise a dashboard for me")

# Get raw JSON
raw_json = fig.to_json()
plot_json = json.loads(raw_json)

with open('tmp_raw_check.txt', 'w') as f:
    for i, trace in enumerate(plot_json['data']):
        f.write(f"Trace {i} (type={trace.get('type')}):\n")
        x = trace.get('x')
        y = trace.get('y')
        f.write(f"  x type: {type(x).__name__}\n")
        f.write(f"  y type: {type(y).__name__}\n")
        if isinstance(x, dict):
            f.write(f"  x dict keys: {list(x.keys())}\n")
            f.write(f"  x: {json.dumps(x)[:200]}\n")
        if isinstance(y, dict):
            f.write(f"  y dict keys: {list(y.keys())}\n")
            f.write(f"  y: {json.dumps(y)[:200]}\n")
        f.write("\n")
    
    # Now apply decode_plotly_ndarrays and sanitize_for_json
    decoded = decode_plotly_ndarrays(plot_json)
    sanitized = sanitize_for_json(decoded)
    
    f.write("=== AFTER DECODE + SANITIZE ===\n")
    for i, trace in enumerate(sanitized['data']):
        f.write(f"Trace {i} (type={trace.get('type')}):\n")
        x = trace.get('x')
        y = trace.get('y')
        f.write(f"  x type: {type(x).__name__}\n")
        f.write(f"  y type: {type(y).__name__}\n")
        if isinstance(x, list):
            f.write(f"  x len: {len(x)}, sample: {x[:5]}\n")
        if isinstance(y, list):
            f.write(f"  y len: {len(y)}, sample: {y[:5]}\n")
        if isinstance(x, dict):
            f.write(f"  x STILL dict: {json.dumps(x)[:200]}\n")
        if isinstance(y, dict):
            f.write(f"  y STILL dict: {json.dumps(y)[:200]}\n")
        f.write("\n")

print("Done - see tmp_raw_check.txt")
