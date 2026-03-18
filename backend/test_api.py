#!/usr/bin/env python3
"""
Integration test script for BI Dashboard API
Tests core functionality: Auth, Upload, Clean, Query, PDF Export
"""

import requests
import json
import time
import pandas as pd
from pathlib import Path

BASE_URL = "http://localhost:5455"
TEST_USER = f"testuser_{int(time.time())}"
TEST_PASS = "testpass123secure"

def log(msg, status="INFO"):
    """Pretty print log messages"""
    print(f"\n[{status}] {msg}")

def test_health():
    """Test health endpoint"""
    log("Testing health endpoint...")
    resp = requests.get(f"{BASE_URL}/api/health")
    assert resp.status_code == 200, f"Health check failed: {resp.status_code}"
    assert resp.json()["status"] == "healthy"
    log("✓ Health check passed", "PASS")

def test_registration():
    """Test user registration"""
    log(f"Testing registration with username '{TEST_USER}'...")
    data = {"username": TEST_USER, "password": TEST_PASS}
    resp = requests.post(f"{BASE_URL}/api/register", json=data)
    assert resp.status_code == 201, f"Registration failed: {resp.status_code} - {resp.text}"
    
    response_data = resp.json()
    assert "token" in response_data, "No token in response"
    token = response_data["token"]
    log("✓ Registration successful, token obtained", "PASS")
    return token

def test_login(token):
    """Test user login"""
    log(f"Testing login with username '{TEST_USER}'...")
    data = {"username": TEST_USER, "password": TEST_PASS}
    resp = requests.post(f"{BASE_URL}/api/login", json=data)
    assert resp.status_code == 200, f"Login failed: {resp.status_code} - {resp.text}"
    
    response_data = resp.json()
    assert "token" in response_data, "No token in login response"
    assert "session_id" in response_data, "No session_id in login response"
    log("✓ Login successful", "PASS")
    return response_data["token"], response_data["session_id"]

def test_profile(token):
    """Test profile endpoint"""
    log("Testing profile endpoint...")
    headers = {"Authorization": f"Bearer {token}"}
    resp = requests.get(f"{BASE_URL}/api/profile", headers=headers)
    assert resp.status_code == 200, f"Profile fetch failed: {resp.status_code}"
    
    profile = resp.json()
    assert "username" in profile and profile["username"] == TEST_USER
    log(f"✓ Profile retrieved: {profile['username']} (ID: {profile['user_id']})", "PASS")
    return profile

def test_upload(token):
    """Test CSV file upload"""
    log("Testing CSV upload...")
    
    # Use the customer behavior dataset
    csv_path = Path(r"d:\Study\Projects\automated_bi_dashboard\5. Customer Behaviour (Online vs Offline)\Customer Behaviour (Online vs Offline).csv")
    if not csv_path.exists():
        log(f"CSV file not found at {csv_path}, creating test CSV...", "WARN")
        # Create a simple test CSV
        test_data = pd.DataFrame({
            'date': pd.date_range('2024-01-01', periods=100),
            'sales': [1000 + i*10 for i in range(100)],
            'region': ['North', 'South', 'East', 'West'] * 25,
            'category': ['Electronics', 'Clothing'] * 50,
            'profit': [100 + i*5 for i in range(100)]
        })
        csv_path.parent.mkdir(parents=True, exist_ok=True)
        csv_path = csv_path.parent / 'test_data.csv'
        test_data.to_csv(csv_path, index=False)
        log(f"Created test CSV at {csv_path}", "INFO")
    
    with open(csv_path, 'rb') as f:
        files = {'file': (csv_path.name, f, 'text/csv')}
        headers = {"Authorization": f"Bearer {token}"}
        resp = requests.post(f"{BASE_URL}/api/upload", files=files, headers=headers)
    
    assert resp.status_code == 200, f"Upload failed: {resp.status_code} - {resp.text}"
    response_data = resp.json()
    assert "session_id" in response_data, "No session_id in upload response"
    assert "data_dictionary" in response_data, "No data_dictionary in upload response"
    
    session_id = response_data["session_id"]
    log(f"✓ CSV uploaded successfully. Session ID: {session_id}", "PASS")
    log(f"  Data Dictionary: {len(response_data['data_dictionary'])} columns detected", "INFO")
    return session_id

def test_clean_data(token, session_id):
    """Test data cleaning"""
    log("Testing data cleaning...")
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
        "X-Session-ID": str(session_id)
    }
    data = {"session_id": session_id}
    
    resp = requests.post(f"{BASE_URL}/api/clean", json=data, headers=headers)
    assert resp.status_code == 200, f"Clean failed: {resp.status_code} - {resp.text}"
    
    response_data = resp.json()
    assert "message" in response_data
    log(f"✓ Data cleaned successfully", "PASS")
    return True

def test_query(token, session_id):
    """Test data query and visualization"""
    log("Testing query endpoint (Gemini-powered visualization)...")
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
        "X-Session-ID": str(session_id)
    }
    data = {
        "query": "Create a bar chart showing total sales by region",
        "session_id": session_id
    }
    
    resp = requests.post(f"{BASE_URL}/api/query", json=data, headers=headers)
    assert resp.status_code == 200, f"Query failed: {resp.status_code} - {resp.text}"
    
    response_data = resp.json()
    assert "plot_data" in response_data, "No plot_data in response"
    assert "data" in response_data["plot_data"], "Invalid plot_data structure"
    log(f"✓ Query executed successfully, plot generated", "PASS")
    return response_data["plot_data"]

def test_storytelling(token, session_id, plot_data):
    """Test automated storytelling"""
    log("Testing storytelling endpoint...")
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
        "X-Session-ID": str(session_id)
    }
    data = {
        "plot_json": plot_data,
        "user_query": "Create a bar chart showing total sales by region",
        "session_id": session_id
    }
    
    resp = requests.post(f"{BASE_URL}/api/storytelling", json=data, headers=headers)
    assert resp.status_code == 200, f"Storytelling failed: {resp.status_code} - {resp.text}"
    
    response_data = resp.json()
    assert "narrative" in response_data, "No narrative in response"
    log(f"✓ Storytelling generated: '{response_data['narrative'][:100]}...'", "PASS")
    return True

def test_history(token, session_id):
    """Test chat history retrieval"""
    log("Testing history endpoint...")
    headers = {
        "Authorization": f"Bearer {token}",
        "X-Session-ID": str(session_id)
    }
    
    resp = requests.get(f"{BASE_URL}/api/history", headers=headers, params={"session_id": session_id})
    assert resp.status_code == 200, f"History failed: {resp.status_code}"
    
    response_data = resp.json()
    assert "messages" in response_data, "No messages in response"
    log(f"✓ History retrieved: {len(response_data['messages'])} messages", "PASS")
    return True

def test_export_pdf(token, plot_data):
    """Test PDF export"""
    log("Testing PDF export...")
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json"
    }
    data = {
        "plots": [{"data": plot_data.get("data", []), "layout": plot_data.get("layout", {})}]
    }
    
    resp = requests.post(f"{BASE_URL}/api/export-pdf", json=data, headers=headers)
    assert resp.status_code == 200, f"PDF export failed: {resp.status_code} - {resp.text}"
    assert resp.headers.get("content-type") == "application/pdf", "Response is not PDF"
    log(f"✓ PDF exported successfully ({len(resp.content)} bytes)", "PASS")
    return True

def main():
    """Run all tests"""
    log("=" * 60)
    log("BI DASHBOARD API INTEGRATION TEST", "TEST")
    log("=" * 60)
    
    try:
        # Authentication tests
        test_health()
        token = test_registration()
        login_token, session_id = test_login(token)
        profile = test_profile(login_token)
        
        # Data tests
        upload_session = test_upload(login_token)
        test_clean_data(login_token, upload_session)
        plot_data = test_query(login_token, upload_session)
        test_storytelling(login_token, upload_session, plot_data)
        test_history(login_token, upload_session)
        
        # Export test
        test_export_pdf(login_token, plot_data)
        
        log("=" * 60)
        log("ALL TESTS PASSED! ✓", "SUCCESS")
        log("=" * 60)
        return True
        
    except AssertionError as e:
        log(f"TEST FAILED: {e}", "ERROR")
        return False
    except Exception as e:
        log(f"UNEXPECTED ERROR: {e}", "ERROR")
        import traceback
        traceback.print_exc()
        return False

if __name__ == "__main__":
    success = main()
    exit(0 if success else 1)
