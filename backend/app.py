import os
import json
import uuid
import traceback
import base64
import math
import pandas as pd
import numpy as np
from datetime import datetime, timezone
from functools import wraps
from flask import Flask, jsonify, request, send_file
from flask_cors import CORS
from dotenv import load_dotenv
import google.generativeai as genai
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer

from models import db, User, Session, ChatHistory
from schema_mapper import generate_schema, schema_to_prompt

import plotly.express as px
import plotly.graph_objects as go
from plotly.subplots import make_subplots

# ── App Setup ───────────────────────────────────────────────────────
app = Flask(__name__)
app.config['SECRET_KEY'] = os.getenv('SECRET_KEY', 'default_secret_for_dev')
CORS(app, resources={r"/api/*": {"origins": "http://localhost:5173"}}, supports_credentials=True)

basedir = os.path.abspath(os.path.dirname(__file__))

# Load environment files explicitly (backend/.env then repo root .env) so GEMINI_API_KEY
# or other secrets present in the repo .env files are available to the running process.
try:
    backend_env = os.path.join(basedir, '.env')
    root_env = os.path.abspath(os.path.join(basedir, '..', '.env'))
    if os.path.exists(backend_env):
        load_dotenv(backend_env)
    if os.path.exists(root_env):
        load_dotenv(root_env)
    # final fallback to default search locations
    load_dotenv()
except Exception as e:
    print(f"Warning: failed to load .env files: {e}")
# As an extra measure, if GEMINI_API_KEY is still not in os.environ, try parsing backend .env explicitly
if not os.environ.get('GEMINI_API_KEY'):
    try:
        backend_env = os.path.join(basedir, '.env')
        if os.path.exists(backend_env):
            with open(backend_env, 'r', encoding='utf-8') as fh:
                for line in fh:
                    if '=' in line and not line.strip().startswith('#'):
                        k, v = line.strip().split('=', 1)
                        k = k.strip(); v = v.strip().strip('"').strip("'")
                        if k == 'GEMINI_API_KEY' and v:
                            os.environ['GEMINI_API_KEY'] = v
                            print('GEMINI_API_KEY loaded from backend/.env into environment')
                            break
    except Exception as e:
        print(f"Warning: failed explicit .env parse: {e}")

# Database
app.config['SQLALCHEMY_DATABASE_URI'] = os.getenv('DATABASE_URI', f"sqlite:///{os.path.join(basedir, 'bi_dashboard.db')}")
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

# JWT Configuration
JWT_SECRET = app.config['SECRET_KEY']
token_serializer = URLSafeTimedSerializer(JWT_SECRET, salt="auth-token")
TOKEN_MAX_AGE_SECONDS = 7 * 24 * 60 * 60

# Gemini (optional)
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY")
if GEMINI_API_KEY:
    try:
        key_preview = f"{GEMINI_API_KEY[:10]}...{GEMINI_API_KEY[-6:]}" if len(GEMINI_API_KEY) > 16 else "***"
        print(f"[INIT] GEMINI_API_KEY found: {key_preview}")
        genai.configure(api_key=GEMINI_API_KEY)
        gemini_model = genai.GenerativeModel("gemini-2.0-flash")
        print(f"[INIT] Gemini model configured successfully")
    except Exception as e:
        print(f"[INIT] Failed to configure Gemini model: {e}")
        gemini_model = None
else:
    gemini_model = None
    print("[INIT] No GEMINI_API_KEY found in environment; using local fallbacks for storytelling.")

def safe_generate(prompt, fallback_text=None):
    """
    Wrapper for LLM calls. If `gemini_model` is configured, call it.
    Otherwise return a simple object with a `.text` attribute set to `fallback_text`.
    """
    class Resp:
        def __init__(self, text):
            self.text = text

    if gemini_model:
        try:
            return gemini_model.generate_content(prompt)
        except Exception as e:
            # If the model call fails (quota exceeded, network error, etc), fall back to the provided text
            print(f"Gemini API error (using fallback): {str(e)[:100]}")
            return Resp(fallback_text or "")
    else:
        return Resp(fallback_text or "")

db.init_app(app)

with app.app_context():
    db.create_all()

# ── JWT Helper ──────────────────────────────────────────────────────
def token_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        token = None
        if 'Authorization' in request.headers:
            auth_header = request.headers['Authorization']
            if auth_header.startswith('Bearer '):
                token = auth_header.split(" ")[1]
        # If no token provided, allow session-based access using X-Session-ID header
        current_user = None
        if not token:
            session_id = request.headers.get('X-Session-ID') or (request.get_json(silent=True) or {}).get('session_id')
            if not session_id:
                return jsonify({'error': 'Token is missing!'}), 401
            active_session = db.session.get(Session, session_id)
            if not active_session or not active_session.user:
                return jsonify({'error': 'Invalid session'}), 401
            current_user = active_session.user
            return f(current_user, *args, **kwargs)
        
        try:
            payload = token_serializer.loads(token, max_age=TOKEN_MAX_AGE_SECONDS)
            current_user = db.session.get(User, payload.get('user_id'))
            if not current_user:
                return jsonify({'error': 'User not found!'}), 401
        except SignatureExpired:
            return jsonify({'error': 'Token has expired!'}), 401
        except BadSignature:
            return jsonify({'error': 'Token is invalid!'}), 401

        return f(current_user, *args, **kwargs)
    return decorated

def generate_token(user_id):
    return token_serializer.dumps({'user_id': user_id})

# ── Health ──────────────────────────────────────────────────────────
@app.route('/api/health', methods=['GET'])
def health_check():
    return jsonify({"status": "healthy"})

def extract_python_code(response_text):
    if "```python" in response_text:
        return response_text.split("```python")[1].split("```")[0].strip()
    elif "```" in response_text:
        return response_text.split("```")[1].split("```")[0].strip()
    return response_text.strip()

def decode_plotly_ndarrays(obj):
    """Recursively convert Plotly JSON numpy ndarray encodings into plain lists."""
    if isinstance(obj, dict):
        # Plotly can encode numpy arrays using either __ndarray__ or bdata/b binary encodings.
        if "__ndarray__" in obj or "bdata" in obj or "b" in obj:
            try:
                raw = obj.get("__ndarray__") or obj.get("bdata") or obj.get("b")
                decoded = base64.b64decode(raw)
                dtype = obj.get("dtype", "float")
                arr = np.frombuffer(decoded, dtype=np.dtype(dtype))
                if "shape" in obj and obj.get("shape"):
                    arr = arr.reshape(tuple(obj["shape"]))
                print(f"Decoded ndarray (len={arr.size})")
                return arr.tolist()
            except Exception as e:
                print(f"Failed to decode ndarray: {e}")
                return obj
        return {k: decode_plotly_ndarrays(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [decode_plotly_ndarrays(v) for v in obj]
    return obj


def sanitize_for_json(obj):
    """Recursively convert non-JSON-safe numeric values into safe Python values."""
    if isinstance(obj, dict):
        return {k: sanitize_for_json(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [sanitize_for_json(v) for v in obj]
    if isinstance(obj, np.ndarray):
        return sanitize_for_json(obj.tolist())
    if isinstance(obj, np.generic):
        return sanitize_for_json(obj.item())
    if isinstance(obj, float):
        if math.isnan(obj) or math.isinf(obj):
            return None
        return obj
    return obj


def bin_numeric_column(series, n_bins=10, col_name=""):
    """
    Intelligently bin a numeric column into categories.
    For age/year/age_group columns, creates meaningful labels.
    Returns a Series with binned categories, or None if unable to bin.
    """
    try:
        # Skip if not numeric type
        if not pd.api.types.is_numeric_dtype(series):
            return None
        
        # Handle missing values
        series = series.dropna()
        if len(series) == 0:
            return None
        
        min_val = series.min()
        max_val = series.max()
        
        # Must have reasonable numeric range (not datetime-like timestamps)
        if min_val > 1e6 or max_val > 1e6:  # Likely timestamp or non-semantic large number
            return None
        
        col_lower = col_name.lower()
        
        # Special handling for age-like columns
        if any(word in col_lower for word in ['age', 'year', 'yrs', 'years']):
            # Only bin if values are in reasonable age range
            if min_val >= 0 and max_val <= 150:  # Likely age in years
                labels = [f"{int(min_val + (max_val-min_val)*i//n_bins)}-{int(min_val + (max_val-min_val)*(i+1)//n_bins)}" 
                         for i in range(n_bins)]
                return pd.cut(series, bins=n_bins, labels=labels, include_lowest=True)
        
        # Generic binning for other numeric columns with many unique values
        if len(series.unique()) > n_bins and min_val >= 0 and max_val <= 1000000:
            labels = [f"{int(min_val + (max_val-min_val)*i//n_bins):.0f}-{int(min_val + (max_val-min_val)*(i+1)//n_bins):.0f}" 
                     for i in range(n_bins)]
            return pd.cut(series, bins=n_bins, labels=labels, include_lowest=True)
        
        return None
    except Exception as e:
        print(f"[BIN] Error binning {col_name}: {e}")
        return series


def build_data_context(df):
    """
    Build a rich context string about the dataset for the LLM.
    Includes samples, column types, unique counts, and guidance for binning.
    """
    try:
        context = f"Dataset shape: {df.shape[0]} rows, {df.shape[1]} columns\n\n"
        
        # Sample data
        context += "Sample data (first 3 rows):\n"
        context += df.head(3).to_string() + "\n\n"
        
        # Column statistics
        context += "Column Statistics:\n"
        for col in df.columns:
            dtype = str(df[col].dtype)
            unique_count = df[col].nunique()
            context += f"  {col}: type={dtype}, unique_values={unique_count}"
            
            # Add range for numeric columns
            if pd.api.types.is_numeric_dtype(df[col]):
                try:
                    min_val = df[col].min()
                    max_val = df[col].max()
                    context += f", range=[{min_val:.1f}, {max_val:.1f}]"
                except:
                    pass
            
            # Guide for binning
            if pd.api.types.is_numeric_dtype(df[col]) and unique_count > 15:
                context += " [SHOULD BIN: Many unique numeric values - group into 10 categories]"
            elif unique_count > 20:
                context += " [CONSIDER BINNING: Many unique values - group if numeric-like]"
            
            context += "\n"
        
        context += "\nBinning Instructions:\n"
        context += "- For numeric columns with >15 unique values (like age, income, years), use pd.cut() or pd.qcut() to create 10 bins with meaningful labels\n"
        context += "- Example: age 18-89 → create bins like '18-27', '28-37', '38-47', etc.\n"
        context += "- ALWAYS apply binning when a column has many unique numeric values - don't plot every single value\n"
        
        return context
    except Exception as e:
        print(f"[CONTEXT] Error building data context: {e}")
        return "Dataset loaded (context failed to build)"


def detect_columns_from_query(df, user_query):
    """
    Detect which columns the user is likely referring to based on query keywords.
    Returns (x_col, y_col, chart_type) or (None, None, None) if no match.
    Uses fuzzy matching on column names.
    """
    query_lower = user_query.lower()
    all_cols = list(df.columns)
    
    # Split query into words
    query_words = [w for w in query_lower.replace(',', ' ').replace('-', ' ').split() if len(w) > 2]
    
    matched_cols = []
    for word in query_words:
        for col in all_cols:
            col_lower = col.lower()
            # Exact substring match or fuzzy match
            if word in col_lower or col_lower in word or (len(word) > 3 and word in col_lower.replace('_', ' ').replace(' ', '')):
                if col not in matched_cols:
                    matched_cols.append(col)
                break
    
    print(f"[DETECT] Query words: {query_words}, Matched columns: {matched_cols}")
    
    # Try to use detected columns
    if len(matched_cols) >= 2:
        x_col, y_col = matched_cols[0], matched_cols[1]
        numeric_cols = df.select_dtypes(include=[np.number]).columns.tolist()
        if x_col in numeric_cols and y_col in numeric_cols:
            return x_col, y_col, 'scatter'
        elif x_col in numeric_cols:
            return x_col, None, 'histogram'
        else:
            return x_col, y_col, 'bar'
    elif len(matched_cols) == 1:
        numeric_cols = df.select_dtypes(include=[np.number]).columns.tolist()
        if matched_cols[0] in numeric_cols:
            return matched_cols[0], None, 'histogram'
        else:
            return matched_cols[0], None, 'bar'
    
    return None, None, None


def create_smart_fallback_plot(df, user_query):
    """
    Create a comprehensive 5-chart dashboard: 2x2 grid on top + full-width comprehensive chart below.
    The bottom chart compares all meaningful numeric entries with proper binning and grouping.
    """
    try:
        numeric_cols = df.select_dtypes(include=[np.number]).columns.tolist()
        categorical_cols = df.select_dtypes(include=['object']).columns.tolist()
        
        # Create subplots: 2 rows x 2 columns + 1 row x 2 columns (with colspan for 5th chart)
        fig = make_subplots(
            rows=3, cols=2,
            specs=[
                [{}, {}],  # Row 1: Charts 1-2
                [{}, {}],  # Row 2: Charts 3-4
                [{"colspan": 2}, None]  # Row 3: Chart 5 (spans both columns)
            ],
            subplot_titles=("Overview", "Distribution", "Breakdown", "Correlation", "Comprehensive Metric Comparison"),
            vertical_spacing=0.20,
            horizontal_spacing=0.16,
            row_heights=[0.32, 0.32, 0.50]  # 5th chart gets 50% of total height (as big as other 4 combined)
        )
        
        # Chart 1 (top-left): Scatter or line - Top 2 numeric columns
        if len(numeric_cols) >= 2:
            # Create a scatter plot with the first two numeric columns
            col1, col2 = numeric_cols[0], numeric_cols[1]
            # Sample if too many points
            sample_size = min(500, len(df))
            df_sample = df.sample(n=sample_size, random_state=42) if len(df) > sample_size else df
            fig.add_trace(
                go.Scatter(
                    x=df_sample[col1],
                    y=df_sample[col2],
                    mode='markers',
                    name=f'{col1} vs {col2}',
                    marker=dict(size=6, color=df_sample[col2], colorscale='Viridis', showscale=False),
                    hovertemplate=f'<b>{col1}</b>: %{{x:.2f}}<br><b>{col2}</b>: %{{y:.2f}}<extra></extra>'
                ),
                row=1, col=1
            )
            fig.update_xaxes(title_text=col1, row=1, col=1)
            fig.update_yaxes(title_text=col2, row=1, col=1)
        elif numeric_cols:
            # Single numeric: show distribution
            fig.add_trace(
                go.Histogram(x=df[numeric_cols[0]], nbinsx=20, name=numeric_cols[0], marker_color='#6366f1'),
                row=1, col=1
            )
            fig.update_xaxes(title_text=numeric_cols[0], row=1, col=1)
            fig.update_yaxes(title_text='Count', row=1, col=1)
        
        # Chart 2 (top-right): Distribution/Histogram
        if numeric_cols:
            col = numeric_cols[0]
            if len(df[col].unique()) > 20:
                # Bin it for cleaner display
                binned = bin_numeric_column(df[col], n_bins=10, col_name=col)
                if binned is not None:
                    counts = binned.value_counts().sort_index()
                    fig.add_trace(
                        go.Bar(x=counts.index.astype(str), y=counts.values, name=col, marker_color='#a855f7'),
                        row=1, col=2
                    )
                else:
                    fig.add_trace(
                        go.Histogram(x=df[col], nbinsx=15, name=col, marker_color='#a855f7'),
                        row=1, col=2
                    )
            else:
                fig.add_trace(
                    go.Histogram(x=df[col], nbinsx=15, name=col, marker_color='#a855f7'),
                    row=1, col=2
                )
            fig.update_xaxes(title_text=col, row=1, col=2)
            fig.update_yaxes(title_text='Frequency', row=1, col=2)
        
        # Chart 3 (bottom-left): Category breakdown
        breakdown_added = False
        
        # Strategy 1: Try to bin legitimate numeric columns (age-like, proper range)
        if numeric_cols and not breakdown_added:
            for num_col in numeric_cols:
                binned = bin_numeric_column(df[num_col], n_bins=8, col_name=num_col)
                if binned is not None:
                    # Successfully binned - find best aggregation column
                    agg_col = None
                    for other_col in numeric_cols:
                        if other_col != num_col and pd.api.types.is_numeric_dtype(df[other_col]):
                            agg_col = other_col
                            break
                    
                    if agg_col:
                        breakdown = df.assign(binned=binned).groupby('binned', observed=True)[agg_col].mean().sort_index()
                    else:
                        breakdown = binned.value_counts().sort_index()
                    
                    fig.add_trace(
                        go.Bar(x=breakdown.index.astype(str), y=breakdown.values, name=f'{num_col} Groups', marker_color='#10b981'),
                        row=2, col=1
                    )
                    fig.update_xaxes(title_text=f'{num_col}', row=2, col=1, tickangle=-45)
                    fig.update_yaxes(title_text='Average Value', row=2, col=1)
                    breakdown_added = True
                    break
        
        # Strategy 2: Use categorical breakdown if available
        if not breakdown_added and categorical_cols and len(numeric_cols) > 0:
            cat_col = categorical_cols[0]
            num_col = numeric_cols[0]
            
            # Limit categories to top 8 for clarity
            top_cats = df[cat_col].value_counts().head(8).index
            df_filtered = df[df[cat_col].isin(top_cats)]
            
            breakdown = df_filtered.groupby(cat_col)[num_col].sum().sort_values(ascending=False)
            fig.add_trace(
                go.Bar(x=breakdown.index.astype(str), y=breakdown.values, name=f'{num_col} by {cat_col}', marker_color='#10b981'),
                row=2, col=1
            )
            fig.update_xaxes(title_text=cat_col, row=2, col=1, tickangle=-45)
            fig.update_yaxes(title_text=num_col, row=2, col=1)
            breakdown_added = True
        
        # Strategy 3: Show categorical value counts
        if not breakdown_added and categorical_cols:
            cat_col = categorical_cols[0]
            counts = df[cat_col].value_counts().head(8)
            fig.add_trace(
                go.Bar(x=counts.index.astype(str), y=counts.values, name=cat_col, marker_color='#10b981'),
                row=2, col=1
            )
            fig.update_xaxes(title_text=cat_col, row=2, col=1, tickangle=-45)
            fig.update_yaxes(title_text='Count', row=2, col=1)
            breakdown_added = True
        
        # Chart 4 (bottom-right): Comparison or secondary metric
        if len(numeric_cols) >= 3:
            # Show correlation scatter
            col1, col2 = numeric_cols[1], numeric_cols[2]
            sample_size = min(500, len(df))
            df_sample = df.sample(n=sample_size, random_state=42) if len(df) > sample_size else df
            fig.add_trace(
                go.Scatter(
                    x=df_sample[col1],
                    y=df_sample[col2],
                    mode='markers',
                    name=f'{col1} vs {col2}',
                    marker=dict(size=6, color='#ec4899', opacity=0.6),
                    hovertemplate=f'<b>{col1}</b>: %{{x:.2f}}<br><b>{col2}</b>: %{{y:.2f}}<extra></extra>'
                ),
                row=2, col=2
            )
            fig.update_xaxes(title_text=col1, row=2, col=2)
            fig.update_yaxes(title_text=col2, row=2, col=2)
        elif numeric_cols and categorical_cols:
            # Box plot comparing numeric by category
            cat_col = categorical_cols[0]
            num_col = numeric_cols[0]
            top_cats = df[cat_col].value_counts().head(6).index
            df_filtered = df[df[cat_col].isin(top_cats)]
            
            fig.add_trace(
                go.Box(x=df_filtered[cat_col], y=df_filtered[num_col], name='Distribution', marker_color='#ec4899'),
                row=2, col=2
            )
            fig.update_xaxes(title_text=cat_col, row=2, col=2)
            fig.update_yaxes(title_text=num_col, row=2, col=2)
        else:
            # Fallback: show empty message
            fig.add_annotation(
                text="No data available for 4th chart",
                xref="x4 domain", yref="y4 domain",
                x=0.5, y=0.5,
                showarrow=False,
                font=dict(size=14, color="gray"),
                row=2, col=2
            )
        
        # ═══════════════════════════════════════════════════════════════
        # Chart 5 (bottom, full-width): Comprehensive metric comparison
        # Shows all important metrics across key data segments
        # ═══════════════════════════════════════════════════════════════
        if numeric_cols:
            top_numeric_cols = df[numeric_cols].var(numeric_only=True).nlargest(6).index.tolist()
            
            # Try to create organized comparison
            if categorical_cols:
                # Find a categorical column with a reasonable number of unique values
                best_cat_col = None
                best_cat_n_unique = 999
                for cat_col_candidate in categorical_cols:
                    n_unique = len(df[cat_col_candidate].dropna().unique())
                    if 2 <= n_unique <= 10:
                        best_cat_col = cat_col_candidate
                        best_cat_n_unique = n_unique
                        break
                    elif n_unique < best_cat_n_unique:
                        best_cat_col = cat_col_candidate
                        best_cat_n_unique = n_unique
                
                # If manageable number of categories, create grouped bar chart
                if best_cat_col and 2 <= best_cat_n_unique <= 10:
                    top_categories = df[best_cat_col].dropna().value_counts().head(6).index.tolist()
                    
                    # Build comparison data
                    bars_added = 0
                    for i, metric in enumerate(top_numeric_cols[:4]):  # Top 4 metrics
                        # Normalize metric to 0-1
                        min_val = df[metric].min()
                        max_val = df[metric].max()
                        range_val = max_val - min_val if max_val > min_val else 1
                        
                        # Get values for each category
                        category_means = []
                        for cat in top_categories:
                            mask = (df[best_cat_col] == cat) & df[metric].notna()
                            if mask.sum() > 0:
                                val = (df[metric][mask].mean() - min_val) / range_val
                                category_means.append(val)
                            else:
                                category_means.append(0)
                        
                        # Add bar trace for this metric
                        color = px.colors.qualitative.Plotly[i % len(px.colors.qualitative.Plotly)]
                        fig.add_trace(
                            go.Bar(
                                x=[str(cat)[:20] for cat in top_categories],
                                y=category_means,
                                name=metric,
                                marker_color=color,
                                hovertemplate='<b>%{x}</b><br>' + metric + ': %{y:.3f}<extra></extra>'
                            ),
                            row=3, col=1
                        )
                        bars_added += 1
                    
                    if bars_added > 0:
                        fig.update_xaxes(
                            title_text=f"Customer Segments ({best_cat_col})",
                            row=3, col=1,
                            tickangle=-45,
                            tickfont=dict(size=10)
                        )
                        fig.update_yaxes(
                            title_text="Normalized Average Value (0-1)",
                            row=3, col=1,
                            tickfont=dict(size=10)
                        )
                    else:
                        # No bars added, fallback to heatmap
                        corr_matrix = df[top_numeric_cols].corr().fillna(0)
                        fig.add_trace(
                            go.Heatmap(
                                z=corr_matrix.values,
                                x=corr_matrix.columns.tolist(),
                                y=corr_matrix.index.tolist(),
                                colorscale='RdBu',
                                zmid=0,
                                zmin=-1,
                                zmax=1,
                                text=np.round(corr_matrix.values, 2),
                                texttemplate='%{text:.2f}',
                                textfont=dict(size=10),
                                hovertemplate='%{y} vs %{x}: %{z:.2f}<extra></extra>'
                            ),
                            row=3, col=1
                        )
                        fig.update_xaxes(title_text="Metrics", row=3, col=1, tickangle=-45)
                        fig.update_yaxes(title_text="Metrics", row=3, col=1)
                else:
                    # Too many categories, show correlation instead
                    corr_matrix = df[top_numeric_cols].corr().fillna(0)
                    fig.add_trace(
                        go.Heatmap(
                            z=corr_matrix.values,
                            x=corr_matrix.columns.tolist(),
                            y=corr_matrix.index.tolist(),
                            colorscale='RdBu',
                            zmid=0,
                            zmin=-1,
                            zmax=1,
                            text=np.round(corr_matrix.values, 2),
                            texttemplate='%{text:.2f}',
                            textfont=dict(size=10),
                            hovertemplate='%{y} vs %{x}: %{z:.2f}<extra></extra>'
                        ),
                        row=3, col=1
                    )
                    fig.update_xaxes(title_text="Metrics", row=3, col=1, tickangle=-45)
                    fig.update_yaxes(title_text="Metrics", row=3, col=1)
            else:
                # No categories available - show correlation matrix
                print(f"[DEBUG] No categorical columns, using correlation heatmap")
                corr_matrix = df[top_numeric_cols].corr().fillna(0)
                fig.add_trace(
                    go.Heatmap(
                        z=corr_matrix.values,
                        x=corr_matrix.columns.tolist(),
                        y=corr_matrix.index.tolist(),
                        colorscale='RdBu',
                        zmid=0,
                        zmin=-1,
                        zmax=1,
                        text=np.round(corr_matrix.values, 2),
                        texttemplate='%{text:.2f}',
                        textfont=dict(size=10),
                        hovertemplate='%{y} vs %{x}: %{z:.2f}<extra></extra>'
                    ),
                    row=3, col=1
                )
                fig.update_xaxes(title_text="Metrics", row=3, col=1, tickangle=-45)
                fig.update_yaxes(title_text="Metrics", row=3, col=1)
        
        # Update overall layout
        title_text = f"Dashboard: {user_query[:50]}" if user_query else "Data Dashboard"
        fig.update_layout(
            title_text=title_text,
            title_font_size=20,
            height=1900,
            showlegend=True,
            barmode='group',
            template='plotly_dark',
            hovermode='closest',
            legend=dict(
                orientation="v", 
                yanchor="bottom", 
                y=0.02, 
                xanchor="right", 
                x=0.98,
                bgcolor="rgba(15, 23, 42, 0.85)",
                bordercolor="rgba(79, 70, 229, 0.5)",
                borderwidth=2
            ),
            margin=dict(l=100, r=120, t=180, b=100)  # Even larger margins to keep legend outside plots
        )
        
        # Hide legend for all traces except the ones in the 5th chart
        for trace in fig.data:
            if getattr(trace, 'yaxis', None) != 'y5':
                trace.showlegend = False
        
        print(f"[FALLBACK] Created clean 2x2 dashboard with {len(numeric_cols)} numeric, {len(categorical_cols)} categorical cols")
        return fig
        
    except Exception as e:
        print(f"[FALLBACK] Error in smart fallback: {e}")
        traceback.print_exc()
        # Ultimate fallback: simple histogram
        try:
            numeric_cols = df.select_dtypes(include=[np.number]).columns.tolist()
            if numeric_cols:
                return px.histogram(df, x=numeric_cols[0], nbins=20, title="Data Distribution")
            return px.bar(df, title="Dataset Overview")
        except:
            return go.Figure().add_annotation(text="Unable to generate visualization")
            
            # If many unique values, try numeric conversion and binning
            if unique_count > 10:
                try:
                    numeric_series = pd.to_numeric(df[col], errors='coerce')
                    valid_ratio = numeric_series.notna().sum() / len(numeric_series)
                    if valid_ratio > 0.8:  # >80% convertible
                        binned = bin_numeric_column(numeric_series, n_bins=10, col_name=col)
                        if binned is not None:
                            df_binned = df.copy()
                            df_binned[col] = binned
                            print(f"[FALLBACK] Converted and binned {col}")
                            return px.bar(df_binned, x=col, title=f"Distribution of {col}")
                except Exception as convert_err:
                    print(f"[FALLBACK] Could not convert {col} to numeric: {convert_err}")
            
            return px.bar(df, x=col, title=f"Count of {col}")
        
        # Ultimate fallback
        return go.Figure().add_annotation(text="No data to visualize", showarrow=False)
    
    except Exception as e:
        print(f"[FALLBACK] Plot generation error: {e}")
        traceback.print_exc()
        return go.Figure().add_annotation(text="Could not generate visualization", showarrow=False)


def should_generate_auto_dashboard(user_query):
    """Determine whether the user is asking for a high-level dashboard overview."""
    if not user_query:
        return False
    lowered = user_query.lower()
    keywords = [
        'dashboard', 'overview', 'summary', 'full view', 'full dataset',
        'compare all', 'show me everything', 'complete picture', 'mainstream data',
        'dataset summary', 'insights on all', 'entire dataset', 'intelligent compare'
    ]
    return any(keyword in lowered for keyword in keywords)


def select_top_numeric_columns(df, limit=4):
    numeric_df = df.select_dtypes(include=[np.number])
    if numeric_df.empty:
        return []
    variances = numeric_df.var(numeric_only=True).dropna()
    if variances.empty:
        return []
    return [col for col in variances.sort_values(ascending=False).index][:limit]


def generate_auto_dashboard(df, user_query):
    """Build a multi-panel overview figure summarizing the dataset."""
    top_numeric = select_top_numeric_columns(df, limit=4)
    cat_cols = df.select_dtypes(include=['object', 'category']).columns.tolist()
    if not top_numeric:
        fig = go.Figure()
        fig.add_annotation(text="No numeric columns available for dashboard", showarrow=False)
        return fig

    primary_numeric = top_numeric[0]
    secondary_numeric = top_numeric[1] if len(top_numeric) > 1 else None

    cat_column = None
    for candidate in cat_cols:
        unique_vals = df[candidate].nunique(dropna=True)
        if 1 < unique_vals <= 12:
            cat_column = candidate
            break
    if not cat_column and cat_cols:
        cat_column = cat_cols[0]

    subplot_titles = [
        f"{primary_numeric} vs {secondary_numeric or 'distribution'}",
        f"{primary_numeric} distribution",
        f"Breakdown by {cat_column or 'category'}",
        "Correlation / comparison",
    ]

    fig = make_subplots(
        rows=2,
        cols=2,
        subplot_titles=subplot_titles,
        specs=[[{"type": "xy"}, {"type": "xy"}], [{"type": "xy"}, {"type": "heatmap"}]]
    )

    if secondary_numeric:
        # Sample data if too many points for better visibility
        sample_size = min(500, len(df))
        sample_df = df.sample(n=sample_size, random_state=42) if len(df) > 500 else df
        fig.add_trace(
            go.Scatter(
                x=sample_df[primary_numeric],
                y=sample_df[secondary_numeric],
                mode='markers',
                marker=dict(size=5, opacity=0.5, color='#818CF8', line=dict(width=0.5, color='#6366F1')),
                name=f"{primary_numeric} vs {secondary_numeric}"
            ),
            row=1,
            col=1
        )
    else:
        fig.add_trace(
            go.Histogram(
                x=df[primary_numeric].dropna(),
                nbinsx=15,
                marker_color='#6366F1'
            ),
            row=1,
            col=1
        )

    fig.add_trace(
        go.Histogram(
            x=df[primary_numeric].dropna(),
            nbinsx=18,
            marker_color='#A855F7',
            opacity=0.85,
            name=primary_numeric
        ),
        row=1,
        col=2
    )

    if cat_column:
        counts = df[cat_column].fillna('Unknown').astype(str).value_counts().nlargest(8)
        fig.add_trace(
            go.Bar(
                x=counts.index.tolist(),
                y=counts.values.tolist(),
                marker_color='#34D399'
            ),
            row=2,
            col=1
        )
    else:
        fig.add_trace(
            go.Bar(x=['No categorical data'], y=[0], marker_color='#94A3B8'),
            row=2,
            col=1
        )

    if len(top_numeric) >= 2:
        corr = df[top_numeric].corr().fillna(0)
        fig.add_trace(
            go.Heatmap(
                z=corr.values,
                x=corr.columns.tolist(),
                y=corr.index.tolist(),
                colorscale='Teal',
                zmin=-1,
                zmax=1,
                text=corr.values,
                texttemplate="%0.2f",
                textfont={"size": 10},
                colorbar=dict(title='corr', thickness=15, len=0.7)
            ),
            row=2,
            col=2
        )
    elif secondary_numeric:
        # If not enough numeric columns for correlation, show relationship instead
        sample_size = min(300, len(df))
        sample_df = df.sample(n=sample_size, random_state=42) if len(df) > 300 else df
        fig.add_trace(
            go.Scatter(
                x=sample_df[primary_numeric],
                y=sample_df[secondary_numeric],
                mode='markers',
                marker=dict(size=4, opacity=0.4, color='#EC4899'),
                name=f"{primary_numeric} vs {secondary_numeric}"
            ),
            row=2,
            col=2
        )
    elif cat_column:
        counts = df[cat_column].fillna('Unknown').astype(str).value_counts().nlargest(8)
        fig.add_trace(
            go.Bar(
                x=counts.index.tolist(),
                y=counts.values.tolist(),
                marker_color='#F472B6',
                name=cat_column
            ),
            row=2,
            col=2
        )
        fig.add_trace(
            go.Scatter(
                x=[0],
                y=[0],
                mode='markers+text',
                text=['More data needed for comparison'],
                textposition='top center',
                marker=dict(size=1, color='#94A3B8')
            ),
            row=2,
            col=2
        )

    title_text = f"Automatic dashboard overview{': ' + user_query[:60] if user_query else ''}"
    fig.update_layout(
        title_text=title_text,
        height=1000,
        template='plotly_dark',
        showlegend=False,
        margin=dict(t=70, b=40, l=40, r=40),
        paper_bgcolor='#020617',
        plot_bgcolor='#020617'
    )
    fig.update_annotations(font=dict(size=14))
    fig.update_xaxes(showgrid=True, gridcolor='#1f2937')
    fig.update_yaxes(showgrid=True, gridcolor='#1f2937')
    return fig

# ═══════════════════════════════════════════════════════════════════
#  AUTHENTICATION (simple username + password)
# ═══════════════════════════════════════════════════════════════════

@app.route('/api/register', methods=['POST'])
def register():
    data = request.get_json()
    username = data.get('username', '').strip()
    password = data.get('password', '')

    if not username or not password:
        return jsonify({"error": "Username and password are required"}), 400

    if User.query.filter_by(username=username).first():
        return jsonify({"error": "Username already exists"}), 400

    new_user = User(username=username)
    new_user.set_password(password)
    db.session.add(new_user)
    db.session.commit()

    token = generate_token(new_user.id)
    return jsonify({
        "message": "Registration successful!",
        "token": token,
        "user_id": new_user.id
    }), 201

@app.route('/api/login', methods=['POST'])
def login():
    data = request.get_json()
    username = data.get('username', '').strip()
    password = data.get('password', '')

    user = User.query.filter_by(username=username).first()
    if not user or not user.check_password(password):
        return jsonify({"error": "Invalid username or password"}), 401

    token = generate_token(user.id)
    new_session = Session(user_id=user.id)
    db.session.add(new_session)
    db.session.commit()

    return jsonify({
        "message": "Logged in successfully",
        "token": token,
        "user_id": user.id,
        "session_id": new_session.id
    }), 200

@app.route('/api/me', methods=['GET'])
@token_required
def get_me(current_user):
    return jsonify({
        "authenticated": True,
        "username": current_user.username,
        "user_id": current_user.id
    })

@app.route('/api/logout', methods=['POST'])
def logout():
    return jsonify({"message": "Logged out successfully"}), 200

@app.route('/api/profile', methods=['GET'])
@token_required
def get_profile(current_user):
    user_sessions = Session.query.filter_by(user_id=current_user.id).all()
    session_ids = [s.id for s in user_sessions]

    total_messages = ChatHistory.query.filter(
        ChatHistory.session_id.in_(session_ids),
        ChatHistory.role == 'user'
    ).count() if session_ids else 0

    total_datasets = Session.query.filter(
        Session.user_id == current_user.id,
        Session.dynamic_table_name.isnot(None)
    ).count()

    total_dashboards = ChatHistory.query.filter(
        ChatHistory.session_id.in_(session_ids),
        ChatHistory.message_type == 'plot'
    ).count() if session_ids else 0

    return jsonify({
        "user_id": current_user.user_id,
        "username": current_user.username,
        "created_at": current_user.created_at.isoformat() if current_user.created_at else None,
        "total_messages": total_messages,
        "total_datasets": total_datasets,
        "total_dashboards": total_dashboards
    })

# ═══════════════════════════════════════════════════════════════════
#  DATA UPLOAD & SCHEMA MAPPING
# ═══════════════════════════════════════════════════════════════════

@app.route('/api/upload', methods=['POST'])
def upload_dataset():
    # Allow anonymous uploads. If an Authorization token is present, associate with that user,
    # otherwise create a temporary guest user and session and return `session_id` to the client.
    if 'file' not in request.files:
        return jsonify({"error": "No file part"}), 400
    file = request.files['file']
    if file.filename == '':
        return jsonify({"error": "No selected file"}), 400

    # Try to resolve current_user from token if provided
    token = None
    current_user = None
    if 'Authorization' in request.headers:
        auth_header = request.headers['Authorization']
        if auth_header.startswith('Bearer '):
            token = auth_header.split(' ')[1]
    if token:
        try:
            payload = token_serializer.loads(token, max_age=TOKEN_MAX_AGE_SECONDS)
            current_user = db.session.get(User, payload.get('user_id'))
        except Exception:
            current_user = None

    try:
        df = pd.read_csv(file)

        # If no authenticated user, create a guest user record
        if not current_user:
            guest_username = f"guest_{uuid.uuid4().hex[:8]}"
            guest = User(username=guest_username)
            # set a random password hash to satisfy non-null constraint
            guest.set_password(uuid.uuid4().hex)
            db.session.add(guest)
            db.session.commit()
            current_user = guest

        table_name = f"user_data_{current_user.id}_{uuid.uuid4().hex[:8]}"
        engine = db.engine
        df.to_sql(table_name, engine, if_exists='replace', index=False)
        schema = generate_schema(df)

        # Create a session for this user
        active_session = Session(user_id=current_user.id)
        db.session.add(active_session)
        db.session.commit()
        active_session.dynamic_table_name = table_name
        active_session.schema_json = json.dumps(schema)
        db.session.commit()

        session_id = active_session.id

        data_dict = []
        for col_info in schema:
            data_dict.append({
                "column": col_info["name"], "type": col_info["semantic_type"], "samples": col_info["sample_values"][:3]
            })

        return jsonify({
            "message": "Dataset uploaded successfully.",
            "data_dictionary": data_dict,
            "session_id": session_id
        }), 200
    except Exception as e:
        traceback.print_exc()
        return jsonify({"error": str(e)}), 500

# ═══════════════════════════════════════════════════════════════════
#  DATA CLEANING
# ═══════════════════════════════════════════════════════════════════

@app.route('/api/clean', methods=['POST'])
@token_required
def clean_data(current_user):
    data = request.get_json()
    session_id = data.get('session_id') or request.headers.get('X-Session-ID')
    
    if not session_id:
        return jsonify({"error": "Session ID required"}), 400

    active_session = db.session.get(Session, session_id)
    if not active_session or active_session.user_id != current_user.id:
        return jsonify({"error": "Unauthorized"}), 403
        
    table_name = active_session.dynamic_table_name
    if not table_name:
        return jsonify({"error": "No dataset mapped"}), 400

    try:
        engine = db.engine
        df_sample = pd.read_sql(f'SELECT * FROM "{table_name}" LIMIT 5', engine)
        schema_prompt = schema_to_prompt(json.loads(active_session.schema_json)) if active_session.schema_json else ""

        prompt = f"Write a python function `clean_data(df)` for: {schema_prompt}\nSample: {df_sample.to_string()}\nReturn ONLY code."
        fallback_clean = "```python\ndef clean_data(df):\n    # No LLM available - return dataframe unchanged\n    return df\n```"
        response = safe_generate(prompt, fallback_text=fallback_clean)
        cleaning_script = extract_python_code(response.text)

        df_full = pd.read_sql(f'SELECT * FROM "{table_name}"', engine)
        exec_locals = {}
        exec(cleaning_script, globals(), exec_locals)
        df_cleaned = exec_locals['clean_data'](df_full)
        df_cleaned.to_sql(table_name, engine, if_exists='replace', index=False)

        new_schema = generate_schema(df_cleaned)
        active_session.schema_json = json.dumps(new_schema)
        db.session.commit()

        return jsonify({"message": "Data cleaned successfully.", "script": cleaning_script}), 200
    except Exception as e:
        traceback.print_exc()
        return jsonify({"error": str(e)}), 500

# ═══════════════════════════════════════════════════════════════════
#  QUERY & VISUALIZATION
# ═══════════════════════════════════════════════════════════════════

@app.route('/api/query', methods=['POST'])
@token_required
def query_data(current_user):
    data = request.get_json()
    user_query = data.get('query')
    session_id = data.get('session_id') or request.headers.get('X-Session-ID')
    
    print(f"[QUERY] Received: {user_query} for session {session_id}")
    
    if not user_query or not session_id:
        return jsonify({"error": "Query and Session ID required"}), 400

    active_session = db.session.get(Session, session_id)
    if not active_session or active_session.user_id != current_user.id:
        return jsonify({"error": "Unauthorized"}), 403

    table_name = active_session.dynamic_table_name
    try:
        print(f"[QUERY] Loading data from table: {table_name}")
        engine = db.engine
        df = pd.read_sql(f'SELECT * FROM "{table_name}"', engine)
        
        print(f"[QUERY] DataFrame shape: {df.shape}, Columns: {list(df.columns)}")
        
        if df.empty:
            print(f"[QUERY] Empty DataFrame returned")
            return jsonify({"error": "No data found in the dataset"}), 400
        
        schema_prompt = schema_to_prompt(json.loads(active_session.schema_json)) if active_session.schema_json else ""
        
        # Build rich data context for LLM or dashboard logic
        data_context = build_data_context(df)
        
        # Always use the smart fallback plot for clean, professional dashboards
        print(f"[QUERY] Generating clean 2x2 dashboard...")
        try:
            fig = create_smart_fallback_plot(df, user_query)
            plot_script = "# Professional dashboard generated with auto-binning and optimization"
        except Exception as dash_err:
            print(f"[QUERY] Dashboard generation failed: {dash_err}, using basic plot")
            traceback.print_exc()
            numeric_cols = df.select_dtypes(include=[np.number]).columns.tolist()
            if numeric_cols:
                fig = px.histogram(df, x=numeric_cols[0], nbins=20, title="Data Distribution")
                plot_script = f"import plotly.express as px\nfig = px.histogram(df, x='{numeric_cols[0]}', nbins=20)"
            else:
                fig = go.Figure().add_annotation(text="No numeric data available", showarrow=False)
                plot_script = "# Unable to generate visualization"
        
        print(f"[QUERY] Figure has {len(fig.data)} traces")
        plot_json = json.loads(fig.to_json())
        plot_json = decode_plotly_ndarrays(plot_json)
        plot_json = sanitize_for_json(plot_json)

        history_user = ChatHistory(session_id=active_session.id, role='user', content=user_query)
        history_agent = ChatHistory(session_id=active_session.id, role='agent', message_type='plot', content='Plot generated.', plot_json=json.dumps(plot_json))
        db.session.add_all([history_user, history_agent])
        db.session.commit()
        
        print(f"[QUERY] Response sent successfully")
        return jsonify({"message": "Plot generated.", "plot_data": plot_json, "script": plot_script}), 200
    except Exception as e:
        print(f"[QUERY] ERROR: {str(e)}")
        traceback.print_exc()
        return jsonify({"error": str(e)}), 500

# ═══════════════════════════════════════════════════════════════════
#  CHAT HISTORY
# ═══════════════════════════════════════════════════════════════════

@app.route('/api/history', methods=['GET'])
@token_required
def get_history(current_user):
    session_id = request.args.get('session_id') or request.headers.get('X-Session-ID')
    if not session_id:
        return jsonify({"error": "Session ID required"}), 400

    active_session = db.session.get(Session, session_id)
    if not active_session or active_session.user_id != current_user.id:
        return jsonify({"error": "Unauthorized"}), 403

    entries = ChatHistory.query.filter_by(session_id=session_id).order_by(ChatHistory.created_at.asc()).all()
    messages = []
    for entry in entries:
        msg = {"id": entry.id, "role": entry.role, "type": entry.message_type, "content": entry.content, "created_at": entry.created_at.isoformat()}
        if entry.plot_json:
            msg["plot_data"] = sanitize_for_json(json.loads(entry.plot_json))
        messages.append(msg)
    return jsonify({"messages": messages})


@app.route('/api/refine', methods=['POST'])
@token_required
def refine_plot(current_user):
    data = request.get_json()
    plot_json = data.get('plot_json')
    refinement_query = data.get('refinement_query')
    session_id = data.get('session_id') or request.headers.get('X-Session-ID')

    if not plot_json or not refinement_query or not session_id:
        return jsonify({"error": "plot_json, refinement_query and session_id are required"}), 400

    active_session = db.session.get(Session, session_id)
    if not active_session or active_session.user_id != current_user.id:
        return jsonify({"error": "Unauthorized"}), 403
        
    table_name = active_session.dynamic_table_name
    try:
        engine = db.engine
        df = pd.read_sql(f'SELECT * FROM "{table_name}"', engine)
        schema_prompt = schema_to_prompt(json.loads(active_session.schema_json)) if active_session.schema_json else ""
        
        # Build rich data context for LLM
        data_context = build_data_context(df)
        
        # Detect columns from refinement query
        x_col, y_col, _ = detect_columns_from_query(df, refinement_query)
        col_hint = ""
        if x_col and y_col:
            col_hint = f"\nTarget columns: x='{x_col}', y='{y_col}'"
        elif x_col:
            col_hint = f"\nTarget column: '{x_col}'"

        prompt = f"""You are a data visualization expert. Refine the chart based on the user's request.

REFINEMENT REQUEST: {refinement_query}

DATA CONTEXT:
{data_context}

{col_hint}

CRITICAL INSTRUCTIONS:
1. Create a variable named `fig` with a NEW Plotly figure (don't try to modify existing)
2. For columns with many unique numeric values, ALWAYS use pd.cut() to bin into 10 categories BEFORE plotting
3. Binned labels should be human-readable ranges like '18-27', '28-37', etc.
4. Use px (plotly.express) or go (plotly.graph_objects) - whichever is clearer
5. Never plot 70+ individual bars - bin/group datasets with many categories
6. Available: df (DataFrame), pd (pandas), px (plotly.express), go (plotly.graph_objects), np (numpy)
7. Return ONLY complete, executable Python code"""
        fallback_plot = "```python\nimport plotly.graph_objects as go\nfig = go.Figure().add_annotation(text='Unable to refine plot', showarrow=False)\n```"
        response = safe_generate(prompt, fallback_text=fallback_plot)
        plot_script = extract_python_code(response.text)

        exec_locals = {'df': df, 'px': px, 'go': go, 'pd': pd, 'np': np}
        try:
            print(f"[REFINE] Executing refinement script...")
            print(f"[REFINE] Script preview: {plot_script[:300]}")
            exec(plot_script, exec_locals)
            print(f"[REFINE] Refinement successful")
        except Exception as exec_err:
            # If execution fails, use fallback
            print(f"[REFINE] Refinement script failed: {exec_err}")
            print(f"[REFINE] Falling back to smart plot generator")
            exec_locals = {'df': df, 'px': px, 'go': go, 'pd': pd, 'np': np}
            exec(extract_python_code(fallback_plot), exec_locals)
        
        if 'fig' not in exec_locals:
            print(f"[REFINE] No 'fig' found, using smart fallback")
            fig = create_smart_fallback_plot(df, refinement_query)
        else:
            fig = exec_locals['fig']
            if not hasattr(fig, 'data') or len(fig.data) == 0:
                print(f"[REFINE] Refined figure has no traces, using smart fallback")
                fig = create_smart_fallback_plot(df, refinement_query)
        
        new_plot_json = json.loads(fig.to_json())
        new_plot_json = decode_plotly_ndarrays(new_plot_json)
        new_plot_json = sanitize_for_json(new_plot_json)

        history_user = ChatHistory(session_id=active_session.id, role='user', content=f"Refine: {refinement_query}")
        history_agent = ChatHistory(session_id=active_session.id, role='agent', message_type='plot', content='Refined.', plot_json=json.dumps(new_plot_json))
        db.session.add_all([history_user, history_agent])
        db.session.commit()

        return jsonify({"message": "Plot refined.", "plot_data": new_plot_json, "script": plot_script}), 200
    except Exception as e:
        traceback.print_exc()
        return jsonify({"error": str(e)}), 500

# ═══════════════════════════════════════════════════════════════════
#  AUTOMATED STORYTELLING
# ═══════════════════════════════════════════════════════════════════

def generate_meaningful_narrative(plot_json):
    """
    Generate a meaningful 2-sentence narrative from Plotly JSON without external LLM.
    Analyzes charts to find key insights and patterns. Optimized for quick execution.
    """
    try:
        traces = plot_json.get('data', []) if isinstance(plot_json, dict) else []
        layout = plot_json.get('layout', {})
        
        if not traces:
            return "Dashboard visualization generated from dataset."
        
        insights = []
        
        # Analyze scatter/relationship charts
        for trace in traces:
            t_type = (trace.get('type') or 'scatter').lower()
            name = trace.get('name', '')
            
            if 'scatter' in t_type and trace.get('x') and trace.get('y'):
                try:
                    x_vals = [v for v in trace.get('x', []) if isinstance(v, (int, float))]
                    y_vals = [v for v in trace.get('y', []) if isinstance(v, (int, float))]
                    if len(x_vals) > 3 and len(y_vals) > 3:
                        # Quick correlation check
                        import numpy as np
                        sample_x = x_vals[:min(200, len(x_vals))]
                        sample_y = y_vals[:min(200, len(y_vals))]
                        if len(sample_x) == len(sample_y):
                            corr = float(np.corrcoef(sample_x, sample_y)[0,1])
                            if abs(corr) > 0.6:
                                rel_type = "positive" if corr > 0 else "negative"
                                insights.append(f"Strong {rel_type} correlation observed: the variables move together (r={corr:.2f}).")
                            elif abs(corr) > 0.3:
                                insights.append(f"Moderate relationship detected between the variables ({name or 'metrics'}).")
                            if len(insights) >= 2:
                                break
                except Exception:
                    pass
            
            # Distribution analysis
            elif ('histogram' in t_type or 'bar' in t_type) and trace.get('y'):
                y_vals = [v for v in trace.get('y', []) if isinstance(v, (int, float))]
                if y_vals and sum(y_vals) > 0:
                    max_y = max(y_vals)
                    max_idx = y_vals.index(max_y)
                    x_labels = trace.get('x', [])
                    if x_labels and len(x_labels) > max_idx:
                        peak = str(x_labels[max_idx])
                        pct = int((max_y / sum(y_vals)) * 100)
                        insights.append(f"Distribution is concentrated: '{peak}' represents {pct}% of observations.")
                    if len(insights) >= 2:
                        break
        
        # Fallback insights
        if len(insights) < 2:
            title = layout.get('title', {})
            title_text = title.get('text') if isinstance(title, dict) else str(title)
            charts_count = len(traces)
            insights = [
                f"Dashboard shows {charts_count} interconnected views of the dataset.",
                f"Patterns visible across metrics indicate meaningful relationships in the underlying data."
            ]
        
        # Combine into 2-sentence narrative
        narrative = ' '.join(insights[:2])
        return narrative.strip() if len(narrative) > 15 else "Data visualization complete."
        
    except Exception as e:
        print(f"[NARR] Error: {e}")
        return "Dashboard analysis generated."


def extract_plot_summary(plot_json):
    """
    Extract key statistics and chart info from plot_json to create a concise summary.
    This reduces token usage by avoiding sending the full plot data to the LLM.
    """
    try:
        summary = []
        traces = plot_json.get('data', [])
        layout = plot_json.get('layout', {})
        
        # Title
        title = layout.get('title', {})
        if isinstance(title, dict):
            title_text = title.get('text', 'Dashboard')
        else:
            title_text = str(title)
        summary.append(f"Dashboard: {title_text}")
        
        # Chart count and types
        chart_types = []
        for t in traces:
            t_type = (t.get('type') or 'scatter').lower()
            if t_type not in chart_types:
                chart_types.append(t_type)
        summary.append(f"Charts: {', '.join(chart_types)}")
        
        # Trace names (variable names shown)
        names = []
        for t in traces[:3]:  # Limit to first 3
            name = t.get('name')
            if name:
                names.append(name)
        if names:
            summary.append(f"Key metrics: {', '.join(names)}")
        
        return ' | '.join(summary)
    except Exception as e:
        print(f"[STORY] Error extracting plot summary: {e}")
        return "Multi-chart dashboard"


@app.route('/api/storytelling', methods=['POST'])
@token_required
def storytelling(current_user):
    data = request.get_json()
    plot_json = data.get('plot_json')
    user_query = data.get('user_query', '')
    session_id = data.get('session_id') or request.headers.get('X-Session-ID')

    if not plot_json or not session_id:
        return jsonify({"error": "plot_json and session_id are required"}), 400

    active_session = db.session.get(Session, session_id)
    if not active_session or active_session.user_id != current_user.id:
        return jsonify({"error": "Unauthorized"}), 403

    try:
        # Primary: Try Gemini API for richer narratives (expensive but high-quality)
        narrative = None
        if gemini_model:
            try:
                plot_summary = extract_plot_summary(plot_json)
                prompt = f"""Analyze this dashboard and provide a 2-sentence insight story. Be concise and actionable.

Dashboard: {plot_summary}
User intent: {user_query or 'General data overview'}

Write exactly 2 sentences: Key finding + business implication. Format: no labels, just the sentences."""
                
                print(f"[STORY] Attempting Gemini API...")
                response = safe_generate(prompt, fallback_text=None)
                if response and response.text:
                    narrative = response.text.strip()
                    narrative = narrative.replace('\n\n', ' ').replace('\n', ' ').strip()
                    if len(narrative) > 300:
                        narrative = narrative[:297] + '...'
                    print(f"[STORY] Gemini success ({len(narrative)} chars)")
            except Exception as gemini_err:
                print(f"[STORY] Gemini failed: {str(gemini_err)[:80]}")
        
        # Fallback: Use enhanced local analyzer (always works, no API credits)
        if not narrative:
            print(f"[STORY] Using local analyzer (reliable, no credits)")
            narrative = generate_meaningful_narrative(plot_json)
            print(f"[STORY] Local narrative ({len(narrative)} chars): {narrative[:80]}...")
        
        history_story = ChatHistory(session_id=active_session.id, role='agent', message_type='story', content=narrative)
        db.session.add(history_story)
        db.session.commit()

        return jsonify({"narrative": narrative}), 200
    except Exception as e:
        print(f"[STORY] Exception: {e}")
        traceback.print_exc()
        return jsonify({"error": str(e)}), 500


# ═══════════════════════════════════════════════════════════════════
#  PDF EXPORT
# ═══════════════════════════════════════════════════════════════════

@app.route('/api/export-pdf', methods=['POST'])
@token_required
def export_pdf(current_user):
    data = request.get_json()
    plots = data.get('plots', [])
    if not plots: return jsonify({"error": "No plots"}), 400
    
    from fpdf import FPDF
    import tempfile
    import time
    from io import BytesIO
    
    temp_files = []
    tmp_pdf_name = None
    
    try:
        # Check if kaleido is available for image export
        try:
            import plotly.io as pio
            kaleido_available = True
        except Exception as e:
            print(f"[WARNING] Kaleido not available for image export: {e}")
            kaleido_available = False

        # Create PDF with better margins
        pdf = FPDF(orientation='P', unit='mm', format='A4')
        pdf.add_page()
        pdf.set_font('Helvetica', 'B', 16)
        pdf.cell(0, 10, 'BI Dashboard Report', ln=True, align='C')
        pdf.set_font('Helvetica', '', 9)
        pdf.cell(0, 8, f'User: {current_user.username} | Date: {datetime.now(timezone.utc).isoformat()}', ln=True, align='C')
        pdf.ln(8)

        # Process each plot
        for i, plot in enumerate(plots):
            pdf.add_page()
            
            # Chart title
            query = plot.get('query', f'Chart {i+1}')
            pdf.set_font('Helvetica', 'B', 13)
            pdf.multi_cell(0, 6, f"Chart {i+1}: {query[:70]}", align='L')
            pdf.ln(3)
            
            image_added = False
            if kaleido_available and plot.get('plot_data'):
                try:
                    import plotly.graph_objects as go
                    plot_data = plot.get('plot_data', {})
                    fig = go.Figure(data=plot_data.get('data', []), layout=plot_data.get('layout', {}))
                    
                    tmp_png = tempfile.NamedTemporaryFile(suffix='.png', delete=False)
                    tmp_png_name = tmp_png.name
                    tmp_png.close()
                    temp_files.append(tmp_png_name)
                    
                    # Export with optimized dimensions for PDF (A4: 210x297mm)
                    # Use smaller size to avoid overlap: 550x350 pixels
                    pio.write_image(fig, tmp_png_name, format='png', width=550, height=350)
                    
                    if os.path.exists(tmp_png_name) and os.path.getsize(tmp_png_name) > 1000:
                        # Add image with proper scaling to fit page width (max 190mm)
                        pdf.image(tmp_png_name, x=10, w=190, h=120)
                        image_added = True
                        pdf.ln(125)  # Move down after image
                    else:
                        print(f"[WARNING] Generated PNG for chart {i+1} is empty or too small")
                except Exception as e:
                    print(f"[WARNING] Failed to render chart {i+1} as image: {e}")
            
            # Fallback: add text info if image failed
            if not image_added:
                pdf.set_font('Helvetica', '', 10)
                pdf.set_text_color(100, 100, 100)
                
                # Add insights if available
                if plot.get('story'):
                    pdf.set_font('Helvetica', 'B', 10)
                    pdf.cell(0, 5, 'Key Insights:', ln=True)
                    pdf.set_font('Helvetica', '', 9)
                    pdf.multi_cell(0, 4, plot['story'][:500])
                else:
                    pdf.multi_cell(0, 5, "[Chart visualization rendered on dashboard - see web interface for interactive view]")
                
                pdf.set_text_color(0, 0, 0)
            
            # Add footer with chart info
            pdf.set_font('Helvetica', 'I', 7)
            pdf.set_text_color(150, 150, 150)
            plot_data = plot.get('plot_data', {})
            chart_info = f"Data points: {len(plot_data.get('data', []))} traces"
            pdf.cell(0, 4, chart_info, align='R', ln=True)
            pdf.set_text_color(0, 0, 0)

        # Create and output PDF
        tmp_pdf_file = tempfile.NamedTemporaryFile(suffix='.pdf', delete=False)
        tmp_pdf_name = tmp_pdf_file.name
        tmp_pdf_file.close()
        pdf.output(tmp_pdf_name)
        
        # Read PDF content
        with open(tmp_pdf_name, 'rb') as pdf_file:
            pdf_content = pdf_file.read()
        
        # Send PDF to client
        pdf_io = BytesIO(pdf_content)
        return send_file(pdf_io, mimetype='application/pdf', as_attachment=True, download_name='bi_dashboard_report.pdf')
        
    except Exception as e:
        print(f"[ERROR] PDF export failed: {e}")
        traceback.print_exc()
        return jsonify({"error": f"PDF export failed: {str(e)}"}), 500
    finally:
        # Cleanup temp files
        time.sleep(0.1)
        for tmp_file in temp_files:
            try:
                if os.path.exists(tmp_file):
                    os.unlink(tmp_file)
            except:
                pass
        if tmp_pdf_name:
            try:
                if os.path.exists(tmp_pdf_name):
                    os.unlink(tmp_pdf_name)
            except:
                pass

# ═══════════════════════════════════════════════════════════════════
if __name__ == '__main__':
    app.run(debug=True, port=5455)
