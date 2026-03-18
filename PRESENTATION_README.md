# Automated BI Dashboard 🚀

An intelligent, AI-driven Business Intelligence system that empowers non-technical users to generate interactive data dashboards and extract insights using simple natural language prompts.

## 🎯 Key Objectives
- **Democratize Data:** Allow anyone to analyze complex datasets without writing SQL or Python.
- **Instant Insights:** Transform uploaded CSV data directly into comprehensive visualizations.
- **Narrative Storytelling:** Utilize advanced LLMs to explain the "why" behind the data trends.

## ✨ Core Features
1. **Natural Language Querying:** Simply ask questions like *"Visualise a dashboard for me"* or *"Show me sales by region in a bar chart"* and the system intelligently builds the exact interactive charts you need.
2. **Automated 5-chart Comprehensive Dashboard:** Automatically bins, processes, and displays a multi-panel overview (Distribution, Breakdown, Correlation, and Comprehensive Comparative segments) dynamically adjusted for any dataset.
3. **AI-Powered Storytelling:** Integrates **Google Gemini 2.0 Flash** to read generated plot metrics and provide a human-readable, data-driven narrative explaining the visualized result.
4. **Iterative Refinement:** Users can click "Refine this chart" and prompt the AI to change colors, axes, group data, or switch plot types.
5. **Secure & Session-Based:** Full stateless JWT authentication and isolated data sessions per uploaded dataset.

## 🛠️ Technology Stack
- **Frontend:** React (Vite / CRA), Tailwind CSS (Custom Dark Glassmorphism UI), HeroIcons, Plotly.js 
- **Backend:** Python, Flask, Pandas, SQLite (Database)
- **AI / LLM:** Google Gemini 2.0 Flash
- **Visualization:** Plotly & Plotly Express

## 🚀 How It Works
1. **Upload:** User logs in and uploads their raw `.csv` dataset.
2. **Clean & Parse:** System parses the data, infers schemas, and builds dynamic SQL tables in seconds.
3. **Query:** User inputs a natural language query.
4. **Generate & Render:** 
   - Backend pandas processes the query, builds interactive Plotly JSON schemas.
   - Frontend renders beautiful dynamic charts.
   - AI simultaneously generates a textual insight narrative ("Story") alongside the chart.

## 💡 Impact
This tool fundamentally drastically minimizes the time-to-insight for businesses. Wait times for data analysts are replaced with instantaneous, presentation-ready visual metrics and automated storytelling.
