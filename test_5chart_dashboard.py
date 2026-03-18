#!/usr/bin/env python
"""
Test script to verify the 5-chart dashboard creation and rendering.
Tests the updated create_smart_fallback_plot function.
"""
import pandas as pd
import sys
import os

# Add backend to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'backend'))

from app import create_smart_fallback_plot

# Load the customer behavior dataset
csv_path = '5. Customer Behaviour (Online vs Offline)/Customer Behaviour (Online vs Offline).csv'
df = pd.read_csv(csv_path)

print(f"✓ Loaded dataset with shape: {df.shape}")
print(f"✓ Columns: {df.columns.tolist()}")
print(f"✓ Data types:\n{df.dtypes}\n")

# Test the 5-chart dashboard creation
try:
    print("Creating 5-chart dashboard...")
    fig = create_smart_fallback_plot(df, "Customer behavior analysis")
    
    # Check the number of subplots
    print(f"✓ Figure created successfully")
    print(f"✓ Number of traces: {len(fig.data)}")
    print(f"✓ Layout title: {fig.layout.title.text if fig.layout.title else 'No title'}")
    print(f"✓ Figure height: {fig.layout.height}")
    
    # Verify we have the 5th chart
    subplot_titles = [ann.text for ann in fig.layout.annotations if hasattr(ann, 'text')]
    print(f"✓ Subplot titles: {subplot_titles}")
    
    # Check if the 5th chart title is present
    if "Comprehensive Metric Comparison" in subplot_titles or any("metric" in title.lower() for title in subplot_titles if title):
        print("\n✅ SUCCESS: 5th comprehensive chart is present!")
    else:
        print("\n⚠ WARNING: 5th chart may not be rendering correctly")
    
    # Try to export as HTML for visual inspection
    output_file = "test_5chart_output.html"
    fig.write_html(output_file)
    print(f"\n✓ Dashboard exported to: {output_file}")
    print("  Open this file in your browser to see the 5-chart dashboard")
    
except Exception as e:
    print(f"\n✗ ERROR creating dashboard: {e}")
    import traceback
    traceback.print_exc()
    sys.exit(1)

print("\n" + "="*60)
print("5-Chart Dashboard Test Complete!")
print("="*60)
