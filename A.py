import os
import sqlite3
import pandas as pd
import csv
import io
import datetime
import json
import calendar
import re
from collections import Counter
from flask import Flask, render_template_string, request, redirect, url_for, send_file, jsonify

# ==========================================
# CONFIGURATION & SETUP
# ==========================================

app = Flask(__name__)
DB_NAME = "incidentsA.db"
APP_TITLE = "City Centre Almaza | Analytics Hub"

# Category Standardization Mapping
CATEGORY_MAPPING = {
    "Crime / Disorder": "Crime_Disorder",
    "Crime Disorder": "Crime_Disorder",
    "Security Incident": "Security_Incident",
    "MEP / Maintenance": "MEP_Maintenance",
    "MEP Maintenance": "MEP_Maintenance",
    "Operation Other": "Operation_Other",
    "Operation_Other": "Operation_Other",
    "Other Miscellaneous": "Other_Miscellaneous",
    "Other / Miscellaneous": "Other_Miscellaneous",
    "Fire HAZMAT Related": "Fire_HAZMAT_Related",
    "Fire_HAZMAT_Related": "Fire_HAZMAT_Related"
}

# Zone Color Mapping for Backend & Frontend
COLORS = {
    'Red Zone': '#ef4444', 
    'Blue Zone': '#3b82f6', 
    'Yellow Zone': '#f59e0b', 
    'Grey Zone': '#94a3b8', 
    'Orange Zone FOOD COURT': '#f97316', 
    'Green Zone CARREFOUR': '#10b981', 
    'Purple Zone PLAZA': '#8b5cf6'
}

# ==========================================
# DATABASE MANAGEMENT
# ==========================================

def get_db_connection():
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db_connection()
    
    # Create Incidents Table (if not exists)
    conn.execute('''
        CREATE TABLE IF NOT EXISTS incidents (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            reference_no TEXT,
            mall TEXT,
            category TEXT,
            type TEXT,
            severity TEXT,
            zone TEXT,
            description TEXT,
            created_by TEXT,
            created_on TEXT,
            status TEXT
        )
    ''')

    # Migration: Ensure 'zone' column exists
    try:
        conn.execute('ALTER TABLE incidents ADD COLUMN zone TEXT')
    except sqlite3.OperationalError:
        pass
    
    conn.close()

# Initialize DB on start
init_db()

# ==========================================
# ANALYTICS HELPERS
# ==========================================

def parse_date(date_str):
    if not date_str: return datetime.date.today().isoformat()
    date_str = str(date_str).strip()
    formats = ['%Y-%m-%d', '%d-%b-%Y', '%d/%m/%Y', '%m/%d/%Y', '%Y/%m/%d']
    for fmt in formats:
        try: return datetime.datetime.strptime(date_str, fmt).date().isoformat()
        except ValueError: continue
    return datetime.date.today().isoformat()

# ==========================================
# FRONTEND TEMPLATE
# ==========================================
HTML_TEMPLATE = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{{ title }}</title>
    
    <!-- Favicon -->
    <link rel="icon" href="https://t2.gstatic.com/faviconV2?client=SOCIAL&type=FAVICON&fallback_opts=TYPE,SIZE,URL&url=https://www.majidalfuttaim.com&size=16" type="image/jpg">
    
    <script src="https://cdn.tailwindcss.com"></script>
    <link href="https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600&family=Outfit:wght@400;500;600;700&display=swap" rel="stylesheet">
    <link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.4.0/css/all.min.css">
    <script src="https://cdn.jsdelivr.net/npm/chart.js"></script>

    <script>
        tailwind.config = {
            theme: {
                extend: {
                    fontFamily: {
                        sans: ['Inter', 'sans-serif'],
                        display: ['Outfit', 'sans-serif'],
                    },
                    colors: { 
                        maf: { 
                            blue: '#003B6F', 
                            gold: '#C5A96F',
                            dark: '#0f172a',
                            light: '#f8fafc'
                        } 
                    }
                }
            }
        }
    </script>
    
    <style>
        body { font-family: 'Inter', sans-serif; background-color: #f1f5f9; }
        h1, h2, h3, h4, h5, h6 { font-family: 'Outfit', sans-serif; }
        
        /* Custom Scrollbar */
        ::-webkit-scrollbar { width: 6px; height: 6px; }
        ::-webkit-scrollbar-track { background: transparent; }
        ::-webkit-scrollbar-thumb { background: #cbd5e1; border-radius: 3px; }
        ::-webkit-scrollbar-thumb:hover { background: #94a3b8; }
        
        .fade-in { animation: fadeIn 0.4s ease-out forwards; }
        @keyframes fadeIn { from { opacity: 0; transform: translateY(10px); } to { opacity: 1; transform: translateY(0); } }
        
        .sidebar-link { transition: all 0.2s ease; border-right: 3px solid transparent; }
        .sidebar-link:hover { background-color: rgba(255,255,255,0.05); }
        .sidebar-link.active { background-color: rgba(255,255,255,0.1); border-right-color: #C5A96F; color: white; }
        
        /* Glass effect for cards */
        .glass-card { background: white; border: 1px solid #e2e8f0; box-shadow: 0 4px 6px -1px rgba(0, 0, 0, 0.05); }
        
        #toast { visibility: hidden; min-width: 250px; transform: translateX(-50%); background-color: #1e293b; color: #fff; text-align: center; border-radius: 50px; padding: 12px 24px; position: fixed; z-index: 100; left: 50%; bottom: 30px; font-size: 14px; box-shadow: 0 10px 15px -3px rgba(0, 0, 0, 0.1); }
        #toast.show { visibility: visible; animation: slideUp 0.3s, fadeOut 0.5s 2.5s forwards; }
        @keyframes slideUp { from {bottom: 0; opacity: 0;} to {bottom: 30px; opacity: 1;} }
        @keyframes fadeOut { from {opacity: 1;} to {opacity: 0;} }

        /* Filter styling */
        .filter-select {
            @apply w-full text-sm border-slate-200 rounded-lg p-2 bg-slate-50 focus:ring-2 focus:ring-maf-blue focus:border-maf-blue outline-none transition-all;
        }
    </style>
</head>
<body class="text-slate-800 h-screen flex overflow-hidden">

    <!-- Sidebar -->
    <aside id="sidebar" class="w-64 bg-maf-blue text-slate-300 flex flex-col shadow-2xl z-20 hidden md:flex fixed h-full">
        <div class="p-6 border-b border-white/10">
            <div class="flex items-center gap-3">
                <div class="w-10 h-10 rounded bg-white flex items-center justify-center overflow-hidden shrink-0">
                    <i class="fa-solid fa-building text-maf-blue text-xl"></i>
                </div>
                <div>
                    <h1 class="text-white font-bold tracking-tight leading-tight">ALMAZA</h1>
                    <p class="text-[10px] text-maf-gold uppercase tracking-widest font-semibold">Command Center</p>
                </div>
            </div>
        </div>
        
        <nav class="flex-1 py-6 space-y-1 overflow-y-auto px-3">
            <p class="px-4 text-[10px] font-bold text-slate-400 uppercase tracking-wider mb-2">Analytics</p>
            <button onclick="switchTab('overview')" class="sidebar-link w-full flex items-center gap-3 px-4 py-3 rounded-lg text-sm font-medium text-left" id="nav-overview">
                <i class="fa-solid fa-chart-pie w-5 text-center"></i> Overview
            </button>
            <button onclick="switchTab('quarterly')" class="sidebar-link w-full flex items-center gap-3 px-4 py-3 rounded-lg text-sm font-medium text-left" id="nav-quarterly">
                <i class="fa-solid fa-chart-bar w-5 text-center"></i> Quarterly
            </button>
            <button onclick="switchTab('zones')" class="sidebar-link w-full flex items-center gap-3 px-4 py-3 rounded-lg text-sm font-medium text-left" id="nav-zones">
                <i class="fa-solid fa-map-location-dot w-5 text-center"></i> Zone Analysis
            </button>
            <button onclick="switchTab('trends')" class="sidebar-link w-full flex items-center gap-3 px-4 py-3 rounded-lg text-sm font-medium text-left" id="nav-trends">
                <i class="fa-solid fa-arrow-trend-up w-5 text-center"></i> Trends & Insights
            </button>
            
            <p class="px-4 text-[10px] font-bold text-slate-400 uppercase tracking-wider mb-2 mt-6">Management</p>
            <button onclick="switchTab('details')" class="sidebar-link w-full flex items-center gap-3 px-4 py-3 rounded-lg text-sm font-medium text-left" id="nav-details">
                <i class="fa-solid fa-table-list w-5 text-center"></i> Incident Log
            </button>
            <button onclick="document.getElementById('importModal').classList.remove('hidden')" class="sidebar-link w-full flex items-center gap-3 px-4 py-3 rounded-lg text-sm font-medium text-left hover:text-white">
                <i class="fa-solid fa-file-import w-5 text-center"></i> Import Data
            </button>
            <a href="/export" class="sidebar-link w-full flex items-center gap-3 px-4 py-3 rounded-lg text-sm font-medium text-left hover:text-white">
                <i class="fa-solid fa-download w-5 text-center"></i> Export Report
            </a>
        </nav>
        
        <div class="p-4 bg-black/20 text-xs text-center text-slate-500">
            v2.2.0 &bull; Connected
        </div>
    </aside>

    <!-- Main Content -->
    <main class="flex-1 md:ml-64 h-full overflow-y-auto bg-slate-50 relative">
        <!-- Header -->
        <header class="bg-white/80 backdrop-blur-md border-b border-slate-200 sticky top-0 z-10 px-8 py-4 flex justify-between items-center shadow-sm">
            <div>
                <h2 class="text-2xl font-bold text-slate-900 font-display" id="pageTitle">Overview</h2>
                <div class="flex items-center gap-2 text-xs text-slate-500 mt-1">
                    <span class="w-2 h-2 rounded-full bg-emerald-500 animate-pulse"></span>
                    <span id="dateRangeDisplay">{{ filters.display_range }}</span>
                </div>
            </div>
            <div class="flex items-center gap-4">
                <button onclick="openModal()" class="bg-maf-blue hover:bg-slate-800 text-white px-5 py-2.5 rounded-lg shadow-lg shadow-blue-900/10 font-medium transition-all flex items-center gap-2 text-sm">
                    <i class="fa-solid fa-plus"></i> Log Incident
                </button>
            </div>
        </header>

        <div class="p-8 max-w-7xl mx-auto space-y-8">
            
            <!-- TAB 1: OVERVIEW DASHBOARD -->
            <div id="tab-overview" class="tab-content fade-in">
                <!-- Dashboard Filters -->
                <div class="bg-white border border-slate-200 rounded-xl p-6 mb-6 shadow-sm">
                    <div class="flex items-center gap-2 mb-4 text-slate-800">
                        <i class="fa-solid fa-sliders text-maf-blue"></i>
                        <h3 class="font-bold text-sm uppercase tracking-wider">Dashboard Filters</h3>
                    </div>
                    <form action="/" method="GET" class="grid grid-cols-1 md:grid-cols-4 gap-4 items-end">
                        <input type="hidden" name="tab" value="overview">
                        <div>
                            <label class="block text-[10px] font-bold text-slate-400 uppercase mb-1.5 ml-1">Year</label>
                            <select name="ov_year" class="w-full text-sm border-slate-200 rounded-lg p-2.5 bg-slate-50 focus:ring-2 focus:ring-maf-blue outline-none">
                                <option value="">All Years</option>
                                {% for y in all_years %}
                                <option value="{{ y }}" {{ 'selected' if y|string == filters.year|string }}>{{ y }}</option>
                                {% endfor %}
                            </select>
                        </div>
                        <div>
                            <label class="block text-[10px] font-bold text-slate-400 uppercase mb-1.5 ml-1">Month</label>
                            <select name="ov_month" class="w-full text-sm border-slate-200 rounded-lg p-2.5 bg-slate-50 focus:ring-2 focus:ring-maf-blue outline-none">
                                <option value="">All Months</option>
                                {% for m_idx in range(1, 13) %}
                                <option value="{{ '%02d' % m_idx }}" {{ 'selected' if ('%02d' % m_idx) == filters.month }}>{{ calendar.month_name[m_idx] }}</option>
                                {% endfor %}
                            </select>
                        </div>
                        <div>
                            <label class="block text-[10px] font-bold text-slate-400 uppercase mb-1.5 ml-1">Category</label>
                            <select name="ov_cat" class="w-full text-sm border-slate-200 rounded-lg p-2.5 bg-slate-50 focus:ring-2 focus:ring-maf-blue outline-none">
                                <option value="">All Categories</option>
                                <option value="Security_Incident" {{ 'selected' if filters.cat == 'Security_Incident' }}>Security Incident</option>
                                <option value="Crime_Disorder" {{ 'selected' if filters.cat == 'Crime_Disorder' }}>Crime / Disorder</option>
                                <option value="MEP_Maintenance" {{ 'selected' if filters.cat == 'MEP_Maintenance' }}>MEP Maintenance</option>
                                <option value="Fire_HAZMAT_Related" {{ 'selected' if filters.cat == 'Fire_HAZMAT_Related' }}>Fire / HAZMAT</option>
                                <option value="Operation_Other" {{ 'selected' if filters.cat == 'Operation_Other' }}>Operation Other</option>
                                <option value="Other_Miscellaneous" {{ 'selected' if filters.cat == 'Other_Miscellaneous' }}>Other Miscellaneous</option>
                            </select>
                        </div>
                        <div class="flex gap-2">
                            <button type="submit" class="flex-1 bg-maf-blue text-white px-4 py-2.5 rounded-lg text-sm font-semibold hover:bg-slate-800 transition-all shadow-md shadow-blue-900/10">
                                Apply
                            </button>
                            <a href="/?tab=overview" class="px-4 py-2.5 rounded-lg text-sm font-semibold text-slate-500 hover:bg-slate-100 transition-all flex items-center justify-center">
                                Reset
                            </a>
                        </div>
                    </form>
                </div>

                <!-- KPI Cards -->
                <div class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-6 mb-8">
                    <!-- Total Incidents -->
                    <div class="glass-card rounded-xl p-6 relative overflow-hidden group">
                        <div class="absolute right-0 top-0 p-4 opacity-10 group-hover:opacity-20 transition-opacity">
                            <i class="fa-solid fa-folder-open text-6xl text-maf-blue"></i>
                        </div>
                        <p class="text-xs font-bold text-slate-500 uppercase tracking-wider">Total Incidents</p>
                        <h3 class="text-3xl font-bold text-slate-900 mt-2 font-display">{{ kpi.total }}</h3>
                        <div class="text-xs text-emerald-600 mt-2 font-medium flex items-center gap-1">
                            <i class="fa-solid fa-check-circle"></i> {{ kpi.closed }} Resolved
                        </div>
                    </div>
                    
                    <!-- Open Cases -->
                    <div class="glass-card rounded-xl p-6 relative overflow-hidden group">
                        <div class="absolute right-0 top-0 p-4 opacity-10 group-hover:opacity-20 transition-opacity">
                            <i class="fa-solid fa-clock text-6xl text-amber-500"></i>
                        </div>
                        <p class="text-xs font-bold text-slate-500 uppercase tracking-wider">Active Cases</p>
                        <h3 class="text-3xl font-bold text-slate-900 mt-2 font-display">{{ kpi.open }}</h3>
                        <div class="w-full bg-slate-100 rounded-full h-1.5 mt-3">
                            <div class="bg-amber-500 h-1.5 rounded-full" style="width: {{ 100 - kpi.closure_rate }}%"></div>
                        </div>
                        <div class="text-xs text-slate-400 mt-2">{{ 100 - kpi.closure_rate }}% of total volume</div>
                    </div>
                    
                    <!-- Top Hazard -->
                    <div class="glass-card rounded-xl p-6 relative overflow-hidden group">
                        <div class="absolute right-0 top-0 p-4 opacity-10 group-hover:opacity-20 transition-opacity">
                            <i class="fa-solid fa-triangle-exclamation text-6xl text-rose-500"></i>
                        </div>
                        <p class="text-xs font-bold text-slate-500 uppercase tracking-wider">Top Category</p>
                        <h3 class="text-lg font-bold text-slate-900 mt-2 font-display truncate" title="{{ kpi.top_category }}">{{ kpi.top_category }}</h3>
                        <div class="text-xs text-slate-400 mt-2">Highest frequency type</div>
                    </div>

                    <!-- Peak Day -->
                    <div class="glass-card rounded-xl p-6 relative overflow-hidden group">
                        <div class="absolute right-0 top-0 p-4 opacity-10 group-hover:opacity-20 transition-opacity">
                            <i class="fa-solid fa-calendar-day text-6xl text-indigo-500"></i>
                        </div>
                        <p class="text-xs font-bold text-slate-500 uppercase tracking-wider">Peak Activity</p>
                        <h3 class="text-2xl font-bold text-slate-900 mt-2 font-display">{{ kpi.peak_day }}</h3>
                        <div class="text-xs text-slate-400 mt-2">Busiest day of week</div>
                    </div>
                </div>

                <div class="grid grid-cols-1 lg:grid-cols-3 gap-6">
                    <div class="lg:col-span-2 glass-card p-6 rounded-xl">
                        <div class="flex justify-between items-center mb-6">
                            <div>
                                <h3 class="font-display font-bold text-slate-800">Incident Volume Trend</h3>
                                <p class="text-xs text-slate-500">Daily distribution of incidents by category</p>
                            </div>
                        </div>
                        <div class="h-80"><canvas id="trendChart"></canvas></div>
                    </div>
                    
                    <div class="glass-card p-6 rounded-xl">
                        <h3 class="font-display font-bold text-slate-800 mb-6">Severity Distribution</h3>
                        <div class="relative h-64">
                            <canvas id="severityChart"></canvas>
                            <div class="absolute inset-0 flex flex-col items-center justify-center pointer-events-none">
                                <span class="text-3xl font-bold text-slate-800">{{ kpi.total }}</span>
                                <span class="text-[10px] text-slate-400 uppercase font-bold">Total</span>
                            </div>
                        </div>
                        <div class="mt-6 space-y-3">
                            <div class="flex justify-between items-center text-sm">
                                <div class="flex items-center gap-2">
                                    <span class="w-3 h-3 rounded-full bg-rose-500"></span>
                                    <span class="text-slate-600">Level 1.1</span>
                                </div>
                                <span class="font-bold">{{ chart_json.severity['Level 1.1'] }}</span>
                            </div>
                            <div class="flex justify-between items-center text-sm">
                                <div class="flex items-center gap-2">
                                    <span class="w-3 h-3 rounded-full bg-amber-500"></span>
                                    <span class="text-slate-600">Level 1.2</span>
                                </div>
                                <span class="font-bold">{{ chart_json.severity['Level 1.2'] }}</span>
                            </div>
                            <div class="flex justify-between items-center text-sm">
                                <div class="flex items-center gap-2">
                                    <span class="w-3 h-3 rounded-full bg-slate-300"></span>
                                    <span class="text-slate-600">Other</span>
                                </div>
                                <span class="font-bold">{{ chart_json.severity['Other'] }}</span>
                            </div>
                        </div>
                    </div>
                </div>
            </div>

            <!-- TAB 2: QUARTERLY ANALYSIS -->
            <div id="tab-quarterly" class="tab-content hidden fade-in">
                <div class="bg-white border border-slate-200 rounded-xl p-4 mb-6 shadow-sm">
                    <form action="/" method="GET" class="flex flex-wrap gap-4 items-end">
                        <input type="hidden" name="tab" value="quarterly">
                        <div class="flex-1 min-w-[140px]">
                            <label class="block text-xs font-bold text-slate-500 uppercase mb-1">Select Year</label>
                            <select name="quat_year" class="w-full text-sm border-slate-200 rounded-lg p-2 bg-slate-50">
                                <option value="">All Years</option>
                                {% for y in all_years %}
                                <option value="{{ y }}" {{ 'selected' if y|string == filters.quat_year|string }}>{{ y }}</option>
                                {% endfor %}
                            </select>
                        </div>
                        <button type="submit" class="bg-maf-blue text-white px-5 py-2 rounded-lg text-sm font-medium hover:bg-blue-900 transition-colors h-[38px]">
                            Update View
                        </button>
                    </form>
                </div>

                <div class="grid grid-cols-1 lg:grid-cols-3 gap-6 mb-8">
                    <div class="lg:col-span-2 glass-card p-6 rounded-xl">
                        <h3 class="font-display font-bold text-slate-800 mb-6">Quarterly Volume</h3>
                        <div class="h-64"><canvas id="quarterChart"></canvas></div>
                    </div>
                    <div class="glass-card p-6 rounded-xl flex flex-col justify-center">
                        <div class="text-center space-y-2">
                            <p class="text-xs font-bold text-slate-400 uppercase tracking-widest">Annual Total</p>
                            <h2 class="text-5xl font-bold text-maf-blue font-display">{{ quarterly_data.counts_list|sum }}</h2>
                            <p class="text-sm text-slate-500">Incidents recorded in {{ filters.quat_year or 'all time' }}</p>
                        </div>
                    </div>
                </div>

                <div class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-6">
                    {% for q in range(1, 5) %}
                    <div class="glass-card rounded-xl overflow-hidden">
                        <div class="bg-slate-50 p-4 border-b border-slate-100 flex justify-between items-center">
                            <h4 class="font-bold text-slate-800">Quarter {{ q }}</h4>
                            <span class="bg-maf-blue text-white text-xs font-bold px-2 py-1 rounded">{{ quarterly_data.counts_map[q] }}</span>
                        </div>
                        <div class="p-4 space-y-4">
                            <div>
                                <p class="text-[10px] font-bold text-slate-400 uppercase mb-2">Top Categories</p>
                                <div class="space-y-1">
                                    {% for cat, count in quarterly_data.breakdown[q].categories.items() %}
                                    <div class="flex justify-between text-xs">
                                        <span class="text-slate-600 truncate max-w-[120px]">{{ cat.replace('_', ' ') }}</span>
                                        <span class="font-bold text-slate-800">{{ count }}</span>
                                    </div>
                                    {% else %}
                                    <p class="text-xs text-slate-400 italic">No data</p>
                                    {% endfor %}
                                </div>
                            </div>
                            <div>
                                <p class="text-[10px] font-bold text-slate-400 uppercase mb-2">Top Types</p>
                                <div class="space-y-1">
                                    {% for type, count in quarterly_data.breakdown[q].types.items() %}
                                    <div class="flex justify-between text-xs">
                                        <span class="text-slate-600 truncate max-w-[120px]">{{ type }}</span>
                                        <span class="font-bold text-slate-800">{{ count }}</span>
                                    </div>
                                    {% else %}
                                    <p class="text-xs text-slate-400 italic">No data</p>
                                    {% endfor %}
                                </div>
                            </div>
                        </div>
                    </div>
                    {% endfor %}
                </div>
            </div>

            <!-- TAB 3: ZONE ANALYSIS -->
            <div id="tab-zones" class="tab-content hidden fade-in">
                <div class="bg-white border border-slate-200 rounded-xl p-4 mb-6 shadow-sm">
                    <form action="/" method="GET" class="flex flex-wrap gap-4 items-end">
                        <input type="hidden" name="tab" value="zones">
                        <div class="flex-1 min-w-[140px]">
                            <label class="block text-xs font-bold text-slate-500 uppercase mb-1">Year</label>
                            <select name="zone_year" class="w-full text-sm border-slate-200 rounded-lg p-2 bg-slate-50">
                                <option value="">All Years</option>
                                {% for y in all_years %}
                                <option value="{{ y }}" {{ 'selected' if y|string == filters.zone_year|string }}>{{ y }}</option>
                                {% endfor %}
                            </select>
                        </div>
                        <div class="flex-1 min-w-[140px]">
                            <label class="block text-xs font-bold text-slate-500 uppercase mb-1">Month</label>
                            <select name="zone_month" class="w-full text-sm border-slate-200 rounded-lg p-2 bg-slate-50">
                                <option value="">All Months</option>
                                {% for m_idx in range(1, 13) %}
                                <option value="{{ '%02d' % m_idx }}" {{ 'selected' if ('%02d' % m_idx) == filters.zone_month }}>{{ calendar.month_name[m_idx] }}</option>
                                {% endfor %}
                            </select>
                        </div>
                        <button type="submit" class="bg-maf-blue text-white px-5 py-2 rounded-lg text-sm font-medium hover:bg-blue-900 transition-colors h-[38px]">
                            Filter Zones
                        </button>
                    </form>
                </div>

                <div class="grid grid-cols-1 lg:grid-cols-3 gap-6 mb-8">
                    <div class="glass-card p-6 rounded-xl">
                        <h3 class="font-display font-bold text-slate-800 mb-6">Incidents by Zone</h3>
                        <div class="h-72"><canvas id="zoneChart"></canvas></div>
                    </div>
                    <div class="lg:col-span-2 glass-card p-6 rounded-xl">
                        <h3 class="font-display font-bold text-slate-800 mb-2">Zone-Category Matrix</h3>
                        <p class="text-xs text-slate-500 mb-6">Cross-analysis of incident types across different mall zones.</p>
                        <div class="h-72"><canvas id="zoneMatrixChart"></canvas></div>
                    </div>
                </div>

                <div class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
                    {% for zone, stats in zone_stats.items() %}
                    <div class="glass-card rounded-xl p-5 border-l-4" style="border-left-color: {{ COLORS.get(zone, '#cbd5e1') }}">
                        <div class="flex justify-between items-start mb-4">
                            <h4 class="font-bold text-slate-800">{{ zone }}</h4>
                            <span class="text-2xl font-bold text-slate-900">{{ stats.count }}</span>
                        </div>
                        <div class="space-y-3">
                            <div>
                                <p class="text-[10px] font-bold text-slate-400 uppercase">Primary Issue</p>
                                <p class="text-sm font-medium text-slate-700">{{ stats.top_issue }}</p>
                            </div>
                            <div>
                                <p class="text-[10px] font-bold text-slate-400 uppercase mb-1">High Severity Ratio</p>
                                <div class="flex items-center gap-3">
                                    <div class="flex-1 bg-slate-100 rounded-full h-1.5">
                                        <div class="bg-rose-500 h-1.5 rounded-full" style="width: {{ stats.high_severity_ratio }}%"></div>
                                    </div>
                                    <span class="text-xs font-bold text-slate-600">{{ stats.high_severity_ratio }}%</span>
                                </div>
                            </div>
                        </div>
                    </div>
                    {% endfor %}
                </div>
            </div>

            <!-- TAB 4: TRENDS & INSIGHTS -->
            <div id="tab-trends" class="tab-content hidden fade-in">
                <!-- Analytics Filter -->
                <div class="bg-white border border-slate-200 rounded-xl p-4 mb-6 shadow-sm">
                    <form action="/" method="GET" class="flex flex-wrap gap-4 items-end">
                        <input type="hidden" name="tab" value="trends">
                        <div class="flex-1 min-w-[140px]">
                            <label class="block text-xs font-bold text-slate-500 uppercase mb-1">Analysis Year</label>
                            <select name="trends_year" class="w-full text-sm border-slate-200 rounded-lg p-2 bg-slate-50">
                                <option value="">All Years</option>
                                {% for y in all_years %}
                                <option value="{{ y }}" {{ 'selected' if y|string == filters.trends_year|string }}>{{ y }}</option>
                                {% endfor %}
                            </select>
                        </div>
                        <div class="flex-1 min-w-[140px]">
                            <label class="block text-xs font-bold text-slate-500 uppercase mb-1">Analysis Month</label>
                            <select name="trends_month" class="w-full text-sm border-slate-200 rounded-lg p-2 bg-slate-50">
                                <option value="">All Months</option>
                                {% for m_idx in range(1, 13) %}
                                <option value="{{ '%02d' % m_idx }}" {{ 'selected' if ('%02d' % m_idx) == filters.trends_month }}>{{ calendar.month_name[m_idx] }}</option>
                                {% endfor %}
                            </select>
                        </div>
                        <button type="submit" class="bg-maf-blue text-white px-5 py-2 rounded-lg text-sm font-medium hover:bg-blue-900 transition-colors h-[38px]">
                            Update Analytics
                        </button>
                    </form>
                </div>

                <div class="grid grid-cols-1 lg:grid-cols-2 gap-6 mb-8">
                     <!-- Category Trend Chart (Multi-line) -->
                    <div class="glass-card p-6 rounded-xl">
                        <h3 class="font-display font-bold text-slate-800 mb-2">Category Trends</h3>
                        <p class="text-xs text-slate-500 mb-6">Volume by main category over time.</p>
                        <div class="h-80"><canvas id="categoryTrendChart"></canvas></div>
                    </div>
                    
                    <!-- Type Trend Chart (Multi-line) -->
                    <div class="glass-card p-6 rounded-xl">
                        <h3 class="font-display font-bold text-slate-800 mb-2">Subcategory Trends (Top 5)</h3>
                        <p class="text-xs text-slate-500 mb-6">Volume fluctuation by specific incident type.</p>
                        <div class="h-80"><canvas id="typeTrendChart"></canvas></div>
                    </div>
                </div>

                <div class="grid grid-cols-1 lg:grid-cols-3 gap-6 mb-8">
                    <!-- Top Incident Types (Bar) -->
                    <div class="glass-card p-6 rounded-xl">
                        <h3 class="font-display font-bold text-slate-800 mb-2">Top 5 Incident Types</h3>
                        <p class="text-xs text-slate-500 mb-6">Total volume by type.</p>
                        <div class="h-64"><canvas id="topTypesChart"></canvas></div>
                    </div>

                    <!-- Peak Days Chart -->
                    <div class="glass-card p-6 rounded-xl">
                        <h3 class="font-display font-bold text-slate-800 mb-2">Weekly Pattern</h3>
                        <p class="text-xs text-slate-500 mb-6">Incidents by Day of Week.</p>
                        <div class="h-64"><canvas id="peakDayChart"></canvas></div>
                    </div>

                    <!-- Monthly comparison -->
                    <div class="glass-card p-6 rounded-xl">
                        <div class="flex justify-between items-center mb-6">
                            <h3 class="font-display font-bold text-slate-800">MoM Comparison</h3>
                            <div class="flex gap-2">
                                <!-- Month Selector Form -->
                                <form action="/" method="GET" class="flex gap-2">
                                    <input type="hidden" name="tab" value="trends">
                                    <!-- Preserve trend filters if any -->
                                    <input type="hidden" name="trends_year" value="{{ filters.trends_year }}">
                                    <input type="hidden" name="trends_month" value="{{ filters.trends_month }}">
                                    
                                    <select name="month_curr" onchange="this.form.submit()" class="text-xs border border-slate-200 rounded p-1 bg-slate-50 max-w-[80px]">
                                        {% for m in available_months %}
                                        <option value="{{ m }}" {{ 'selected' if m == selected_curr }}>{{ m }}</option>
                                        {% endfor %}
                                    </select>
                                    <span class="text-slate-400 self-center">vs</span>
                                    <select name="month_prev" onchange="this.form.submit()" class="text-xs border border-slate-200 rounded p-1 bg-slate-50 max-w-[80px]">
                                        {% for m in available_months %}
                                        <option value="{{ m }}" {{ 'selected' if m == selected_prev }}>{{ m }}</option>
                                        {% endfor %}
                                    </select>
                                </form>
                            </div>
                        </div>
                        <div class="overflow-auto max-h-52">
                            <table class="w-full text-sm">
                                <thead class="text-xs text-slate-500 uppercase sticky top-0 bg-white">
                                    <tr>
                                        <th class="py-2 text-left">Type</th>
                                        <th class="py-2 text-center">Prev</th>
                                        <th class="py-2 text-center">Curr</th>
                                        <th class="py-2 text-center">Diff</th>
                                    </tr>
                                </thead>
                                <tbody class="divide-y divide-slate-100">
                                    {% for item in mom_data %}
                                    <tr>
                                        <td class="py-2 font-medium text-slate-700 text-xs truncate max-w-[120px]" title="{{ item.name }}">{{ item.name }}</td>
                                        <td class="py-2 text-center text-slate-400 text-xs">{{ item.prev }}</td>
                                        <td class="py-2 text-center font-bold text-slate-800 text-xs">{{ item.curr }}</td>
                                        <td class="py-2 text-center">
                                            <span class="text-[10px] font-bold px-1.5 py-0.5 rounded {{ 'bg-rose-50 text-rose-600' if item.diff > 0 else 'bg-emerald-50 text-emerald-600' if item.diff < 0 else 'text-slate-400' }}">
                                                {{ "+" if item.diff > 0 }}{{ item.diff }}
                                            </span>
                                        </td>
                                    </tr>
                                    {% endfor %}
                                </tbody>
                            </table>
                        </div>
                    </div>
                </div>
            </div>

            <!-- TAB 5: INCIDENT LOG (DETAILS) -->
            <div id="tab-details" class="tab-content hidden fade-in">
                <!-- Data Table Control Bar -->
                <div class="glass-card rounded-xl overflow-hidden">
                    <div class="p-6 border-b border-slate-100 flex flex-col xl:flex-row justify-between items-start xl:items-center gap-4 bg-slate-50/50">
                        <div class="flex items-center gap-4">
                            <h3 class="font-display font-bold text-lg text-slate-800">Master Incident Log</h3>
                            <span class="bg-slate-200 text-slate-600 text-xs px-2 py-1 rounded-full font-mono">{{ incidents|length }} Records</span>
                        </div>
                        
                        <div class="flex flex-col sm:flex-row gap-2 w-full xl:w-auto">
                            <button onclick="toggleFilterBar()" class="bg-white hover:bg-slate-50 text-slate-600 px-4 py-2 rounded-lg text-sm font-medium transition-colors border border-slate-200 shadow-sm">
                                <i class="fa-solid fa-filter mr-2 text-maf-blue"></i> Filter
                            </button>
                            
                            <div class="relative w-full sm:w-64">
                                <input type="text" id="searchInput" onkeyup="filterTable()" placeholder="Search Ref, Type, Desc..." class="w-full pl-10 pr-4 py-2 rounded-lg border border-slate-200 focus:outline-none focus:ring-2 focus:ring-maf-blue text-sm shadow-sm">
                                <i class="fa-solid fa-search absolute left-3 top-2.5 text-slate-400 text-sm"></i>
                            </div>
                        </div>
                    </div>

                    <!-- Advanced Filter Row -->
                    <div id="filterBar" class="hidden bg-slate-100 border-b border-slate-200 p-4 grid grid-cols-1 sm:grid-cols-7 gap-4 transition-all">
                         <!-- Time Filters -->
                        <select id="filterYear" onchange="filterTable()" class="w-full rounded-lg border-slate-200 text-xs p-2 text-slate-600 bg-white">
                            <option value="">All Years</option>
                            {% for y in all_years %}
                            <option value="{{ y }}">{{ y }}</option>
                            {% endfor %}
                        </select>
                        <select id="filterMonth" onchange="filterTable()" class="w-full rounded-lg border-slate-200 text-xs p-2 text-slate-600 bg-white">
                            <option value="">All Months</option>
                            <option value="01">January</option>
                            <option value="02">February</option>
                            <option value="03">March</option>
                            <option value="04">April</option>
                            <option value="05">May</option>
                            <option value="06">June</option>
                            <option value="07">July</option>
                            <option value="08">August</option>
                            <option value="09">September</option>
                            <option value="10">October</option>
                            <option value="11">November</option>
                            <option value="12">December</option>
                        </select>
                        <select id="filterCategory" onchange="filterTable()" class="w-full rounded-lg border-slate-200 text-xs p-2 text-slate-600 bg-white">
                            <option value="">All Categories</option>
                            <option value="Security_Incident">Security Incident</option>
                            <option value="Crime_Disorder">Crime / Disorder</option>
                            <option value="MEP_Maintenance">MEP Maintenance</option>
                            <option value="Fire_HAZMAT_Related">Fire / HAZMAT</option>
                            <option value="Operation_Other">Operation Other</option>
                            <option value="Other_Miscellaneous">Other Miscellaneous</option>
                        </select>
                        <select id="filterType" onchange="filterTable()" class="w-full rounded-lg border-slate-200 text-xs p-2 text-slate-600 bg-white">
                            <option value="">All Types</option>
                            {% for t in all_types %}
                            <option value="{{ t }}">{{ t }}</option>
                            {% endfor %}
                        </select>
                        <select id="filterZone" onchange="filterTable()" class="w-full rounded-lg border-slate-200 text-xs p-2 text-slate-600 bg-white">
                            <option value="">All Zones</option>
                            {% for z in all_zones %}
                            <option value="{{ z }}">{{ z }}</option>
                            {% endfor %}
                        </select>
                        <select id="filterSeverity" onchange="filterTable()" class="w-full rounded-lg border-slate-200 text-xs p-2 text-slate-600 bg-white">
                            <option value="">All Severities</option>
                            <option value="Level 1.1">Level 1.1</option>
                            <option value="Level 1.2">Level 1.2</option>
                            <option value="Level 1.3">Level 1.3</option>
                            <option value="Level 2">Level 2</option>
                            <option value="Level 3">Level 3</option>
                        </select>
                        <select id="filterStatus" onchange="filterTable()" class="w-full rounded-lg border-slate-200 text-xs p-2 text-slate-600 bg-white">
                            <option value="">All Status</option>
                            <option value="Open">Open</option>
                            <option value="Close">Close</option>
                        </select>
                    </div>

                    <div class="overflow-x-auto">
                        <table class="w-full text-left border-collapse">
                            <thead>
                                <tr class="bg-slate-50 text-slate-500 text-[10px] uppercase tracking-wider font-bold border-b border-slate-100">
                                    <th class="px-6 py-4 cursor-pointer hover:text-maf-blue" onclick="sortTable(0)">Ref No <i class="fa-solid fa-sort ml-1 opacity-30"></i></th>
                                    <th class="px-6 py-4 cursor-pointer hover:text-maf-blue" onclick="sortTable(1)">Date <i class="fa-solid fa-sort ml-1 opacity-30"></i></th>
                                    <th class="px-6 py-4">Category & Type</th>
                                    <th class="px-6 py-4">Zone</th>
                                    <th class="px-6 py-4">Severity</th>
                                    <th class="px-6 py-4">Status</th>
                                    <th class="px-6 py-4 text-right">Actions</th>
                                </tr>
                            </thead>
                            <tbody id="incidentTableBody" class="divide-y divide-slate-100">
                                {% for incident in incidents %}
                                <tr class="hover:bg-slate-50/80 transition-colors group">
                                    <td class="px-6 py-4 font-mono text-xs font-bold text-slate-600">{{ incident.reference_no }}</td>
                                    <td class="px-6 py-4 text-xs text-slate-500">{{ incident.created_on }}</td>
                                    <td class="px-6 py-4">
                                        <div class="flex flex-col">
                                            <span class="text-xs font-bold text-slate-800 category-val">{{ incident.category }}</span>
                                            <span class="text-[10px] text-slate-400 type-val">{{ incident.type }}</span>
                                        </div>
                                    </td>
                                    <td class="px-6 py-4 text-xs text-slate-600">{{ incident.zone }}</td>
                                    <td class="px-6 py-4">
                                        <select onchange="inlineUpdate({{ incident.id }}, 'severity', this.value)" class="severity-val text-[10px] font-bold px-2 py-1 rounded-full border-none bg-slate-100 focus:ring-2 focus:ring-maf-blue cursor-pointer {{ 'text-rose-600 bg-rose-50' if 'Level 1.1' in incident.severity else 'text-amber-600 bg-amber-50' if 'Level 1.2' in incident.severity else 'text-slate-600' }}">
                                            <option value="Level 1.1" {{ 'selected' if incident.severity == 'Level 1.1' }}>Level 1.1</option>
                                            <option value="Level 1.2" {{ 'selected' if incident.severity == 'Level 1.2' }}>Level 1.2</option>
                                            <option value="Level 1.3" {{ 'selected' if incident.severity == 'Level 1.3' }}>Level 1.3</option>
                                            <option value="Level 2" {{ 'selected' if incident.severity == 'Level 2' }}>Level 2</option>
                                            <option value="Level 3" {{ 'selected' if incident.severity == 'Level 3' }}>Level 3</option>
                                        </select>
                                    </td>
                                    <td class="px-6 py-4">
                                        <select onchange="inlineUpdate({{ incident.id }}, 'status', this.value)" class="status-val text-[10px] font-bold px-2 py-1 rounded-lg border-none bg-slate-100 focus:ring-2 focus:ring-maf-blue cursor-pointer {{ 'text-emerald-600 bg-emerald-50' if incident.status == 'Close' else 'text-amber-600 bg-amber-50' }}">
                                            <option value="Open" {{ 'selected' if incident.status == 'Open' }}>Open</option>
                                            <option value="Close" {{ 'selected' if incident.status == 'Close' }}>Close</option>
                                        </select>
                                    </td>
                                    <td class="px-6 py-4 text-right">
                                        <div class="flex justify-end gap-2 opacity-0 group-hover:opacity-100 transition-opacity">
                                            <button onclick='editIncident({{ incident|tojson }})' class="p-2 text-slate-400 hover:text-maf-blue transition-colors">
                                                <i class="fa-solid fa-pen-to-square"></i>
                                            </button>
                                            <a href="/delete/{{ incident.id }}" onclick="return confirm('Delete this record?')" class="p-2 text-slate-400 hover:text-rose-500 transition-colors">
                                                <i class="fa-solid fa-trash"></i>
                                            </a>
                                        </div>
                                    </td>
                                </tr>
                                {% endfor %}
                            </tbody>
                        </table>
                    </div>
                </div>
            </div>
        </div>
    </main>

    <!-- MODALS -->
    <!-- Log Incident Modal -->
    <div id="incidentModal" class="fixed inset-0 bg-slate-900/60 backdrop-blur-sm z-50 flex items-center justify-center hidden p-4">
        <div class="bg-white rounded-2xl shadow-2xl w-full max-w-2xl overflow-hidden fade-in">
            <div class="bg-maf-blue p-6 text-white flex justify-between items-center">
                <h3 class="text-xl font-bold font-display" id="modalTitle">Log New Incident</h3>
                <button onclick="closeModal()" class="text-white/60 hover:text-white transition-colors"><i class="fa-solid fa-xmark text-xl"></i></button>
            </div>
            <form action="/save" method="POST" class="p-8">
                <input type="hidden" name="id" id="incidentId">
                <div class="grid grid-cols-1 md:grid-cols-2 gap-6">
                    <div class="space-y-1">
                        <label class="text-xs font-bold text-slate-500 uppercase">Reference No</label>
                        <input type="text" name="reference_no" id="refNo" required class="w-full border-slate-200 rounded-lg p-2.5 bg-slate-50 focus:ring-2 focus:ring-maf-blue outline-none text-sm">
                    </div>
                    <div class="space-y-1">
                        <label class="text-xs font-bold text-slate-500 uppercase">Date</label>
                        <input type="date" name="created_on" id="createdOn" required class="w-full border-slate-200 rounded-lg p-2.5 bg-slate-50 focus:ring-2 focus:ring-maf-blue outline-none text-sm">
                    </div>
                    <div class="space-y-1">
                        <label class="text-xs font-bold text-slate-500 uppercase">Category</label>
                        <select name="category" id="categorySelect" onchange="updateSubcategories()" class="w-full border-slate-200 rounded-lg p-2.5 bg-slate-50 focus:ring-2 focus:ring-maf-blue outline-none text-sm"></select>
                    </div>
                    <div class="space-y-1">
                        <label class="text-xs font-bold text-slate-500 uppercase">Type</label>
                        <select name="type" id="typeSelect" class="w-full border-slate-200 rounded-lg p-2.5 bg-slate-50 focus:ring-2 focus:ring-maf-blue outline-none text-sm"></select>
                    </div>
                    <div class="space-y-1">
                        <label class="text-xs font-bold text-slate-500 uppercase">Zone</label>
                        <select name="zone" id="zoneSelect" class="w-full border-slate-200 rounded-lg p-2.5 bg-slate-50 focus:ring-2 focus:ring-maf-blue outline-none text-sm"></select>
                    </div>
                    <div class="space-y-1">
                        <label class="text-xs font-bold text-slate-500 uppercase">Severity</label>
                        <select name="severity" id="severitySelect" class="w-full border-slate-200 rounded-lg p-2.5 bg-slate-50 focus:ring-2 focus:ring-maf-blue outline-none text-sm"></select>
                    </div>
                    <div class="md:col-span-2 space-y-1">
                        <label class="text-xs font-bold text-slate-500 uppercase">Status</label>
                        <select name="status" id="status" class="w-full border-slate-200 rounded-lg p-2.5 bg-slate-50 focus:ring-2 focus:ring-maf-blue outline-none text-sm">
                            <option value="Open">Open</option>
                            <option value="Close">Close</option>
                        </select>
                    </div>
                    <div class="md:col-span-2 space-y-1">
                        <label class="text-xs font-bold text-slate-500 uppercase">Description</label>
                        <textarea name="description" id="description" rows="3" class="w-full border-slate-200 rounded-lg p-2.5 bg-slate-50 focus:ring-2 focus:ring-maf-blue outline-none text-sm"></textarea>
                    </div>
                </div>
                <div class="mt-8 flex gap-3">
                    <button type="submit" class="flex-1 bg-maf-blue text-white py-3 rounded-xl font-bold hover:bg-slate-800 transition-all shadow-lg shadow-blue-900/20">Save Record</button>
                    <button type="button" onclick="closeModal()" class="px-6 py-3 rounded-xl font-bold text-slate-500 hover:bg-slate-100 transition-all">Cancel</button>
                </div>
            </form>
        </div>
    </div>

    <!-- Import Modal -->
    <div id="importModal" class="fixed inset-0 bg-slate-900/60 backdrop-blur-sm z-50 flex items-center justify-center hidden p-4">
        <div class="bg-white rounded-2xl shadow-2xl w-full max-w-md overflow-hidden fade-in">
            <div class="p-6 border-b border-slate-100 flex justify-between items-center">
                <h3 class="text-lg font-bold text-slate-800">Import CSV Data</h3>
                <button onclick="document.getElementById('importModal').classList.add('hidden')" class="text-slate-400 hover:text-slate-600"><i class="fa-solid fa-xmark"></i></button>
            </div>
            <form action="/import" method="POST" enctype="multipart/form-data" class="p-8">
                <div class="border-2 border-dashed border-slate-200 rounded-xl p-8 text-center hover:border-maf-blue transition-colors group cursor-pointer relative">
                    <input type="file" name="file" required class="absolute inset-0 opacity-0 cursor-pointer">
                    <i class="fa-solid fa-cloud-arrow-up text-4xl text-slate-300 group-hover:text-maf-blue mb-4 transition-colors"></i>
                    <p class="text-sm font-medium text-slate-600">Click to upload or drag and drop</p>
                    <p class="text-xs text-slate-400 mt-1">CSV files only (Max 10MB)</p>
                </div>
                <div class="mt-6">
                    <button type="submit" class="w-full bg-maf-blue text-white py-3 rounded-xl font-bold hover:bg-slate-800 transition-all">Start Import</button>
                </div>
            </form>
        </div>
    </div>

    <div id="toast"></div>

    <script>
        // --- DATA MAPS ---
        const DATA_MAP = {
            "Crime_Disorder": ["Assault / Physical Altercation", "Disorderly or Threatening Behaviour", "Theft from Shop (Shoplifting)", "Theft - Other", "Sexual Offence / Harassment", "Drugs related", "Vandalism"],
            "Fire_HAZMAT_Related": ["Fire in Tenant Space", "Fire in Common Area", "Vehicle Fire", "Smoke / Burning Smell", "Gas Leak / Smell", "Chemical / Oil Leak"],
            "MEP_Maintenance": ["Power Supply Failure", "Water Leakage", "Water Supply Failure", "Drainage Block / Overflow", "HVAC Failure", "Fire System Failure - Tenant", "Fire System Failure - Common", "CCTV / IT Failure", "Vertical Transport Failure", "Maintenance - Other"],
            "Security_Incident": ["Illness / Injury / Ambulance", "Fatality", "Asset Damage - Customer", "Asset Damage - Supplier", "Bomb Threat", "Suspicious Item", "Lost/Found Child"],
            "Other_Miscellaneous": ["Weather Incident", "Vehicle Collision", "Crowd Congestion", "Near Miss", "Other Incident"],
            "Operation_Other": ["Mall Violation (Tenants)", "Mall Violation (Customers)", "Customer Complaint"]
        };

        const LEVELS = ["Level 1.1", "Level 1.2", "Level 1.3", "Level 2", "Level 3"];
        const ZONES = ["Red Zone", "Blue Zone", "Yellow Zone", "Grey Zone", "Orange Zone FOOD COURT", "Green Zone CARREFOUR", "Purple Zone PLAZA"];
        const COLORS = {
            'Red Zone': '#ef4444', 'Blue Zone': '#3b82f6', 'Yellow Zone': '#f59e0b', 'Grey Zone': '#94a3b8', 
            'Orange Zone FOOD COURT': '#f97316', 'Green Zone CARREFOUR': '#10b981', 'Purple Zone PLAZA': '#8b5cf6'
        };

        document.addEventListener('DOMContentLoaded', function() {
            populateDropdowns();
            initCharts();
            
            // Check for URL params to switch tabs or show toast
            const urlParams = new URLSearchParams(window.location.search);
            if(urlParams.has('msg')) showToast(urlParams.get('msg'));
            if(urlParams.has('tab')) switchTab(urlParams.get('tab'));
        });

        function showToast(msg) {
            const x = document.getElementById("toast");
            x.innerText = msg; x.className = "show";
            setTimeout(function(){ x.className = x.className.replace("show", ""); }, 3000);
        }

        function switchTab(tabId) {
            document.querySelectorAll('.tab-content').forEach(el => el.classList.add('hidden'));
            document.getElementById('tab-' + tabId).classList.remove('hidden');
            
            document.querySelectorAll('.sidebar-link').forEach(el => el.classList.remove('active'));
            const activeLink = document.getElementById('nav-' + tabId);
            if(activeLink) activeLink.classList.add('active');
            
            document.getElementById('pageTitle').innerText = {
                'overview': 'Overview Dashboard',
                'quarterly': 'Quarterly Analysis',
                'zones': 'Zone Analysis',
                'trends': 'Trends & Insights',
                'details': 'Incident Log'
            }[tabId];
        }

        function initCharts() {
            const chartData = {{ chart_json|tojson }};
            const zoneData = {{ zone_chart_json|tojson }};
            const analysisData = {{ analysis_json|tojson }};
            const quarterlyData = {{ quarterly_data|tojson }};

            // 1. Line/Bar: Daily Trend
            const trendCtx = document.getElementById('trendChart');
            if (trendCtx) {
                new Chart(trendCtx, {
                    type: 'bar',
                    data: {
                        labels: chartData.dates,
                        datasets: chartData.datasets
                    },
                    options: { 
                        responsive: true, 
                        maintainAspectRatio: false, 
                        scales: { 
                            x: { stacked: true, grid: {display:false} }, 
                            y: { stacked: true, beginAtZero: true } 
                        },
                        plugins: { 
                            legend: { position: 'top', labels: { usePointStyle: true, boxWidth: 6 } },
                            tooltip: {
                                callbacks: {
                                    footer: (tooltipItems) => {
                                        let sum = 0;
                                        tooltipItems.forEach(function(tooltipItem) {
                                            sum += tooltipItem.parsed.y;
                                        });
                                        return 'Total: ' + sum;
                                    }
                                }
                            },
                            // Add count to every day (datalabels-like behavior using a custom plugin or built-in options)
                        },
                        // Custom plugin to draw totals on top of bars
                        animation: {
                            onComplete: function() {
                                const chart = this;
                                const ctx = chart.ctx;
                                ctx.font = Chart.defaults.font.string;
                                ctx.textAlign = 'center';
                                ctx.textBaseline = 'bottom';
                                ctx.fillStyle = '#64748b';

                                chart.data.labels.forEach((label, i) => {
                                    let total = 0;
                                    chart.data.datasets.forEach((dataset) => {
                                        total += dataset.data[i];
                                    });
                                    
                                    // Find the top-most bar's position
                                    const meta = chart.getDatasetMeta(chart.data.datasets.length - 1);
                                    const element = meta.data[i];
                                    if (element && total > 0) {
                                        ctx.fillText(total, element.x, element.y - 5);
                                    }
                                });
                            }
                        }
                    }
                });
            }

            // 2. Doughnut: Severity
            const severityCtx = document.getElementById('severityChart');
            if (severityCtx) {
                new Chart(severityCtx, {
                    type: 'doughnut',
                    data: {
                        labels: Object.keys(chartData.severity),
                        datasets: [{
                            data: Object.values(chartData.severity),
                            backgroundColor: ['#e11d48', '#f59e0b', '#cbd5e1'],
                            borderWidth: 0, cutout: '75%'
                        }]
                    },
                    options: { 
                        responsive: true, 
                        maintainAspectRatio: false, 
                        plugins: { legend: { display: false } } 
                    }
                });
            }

            // 3. Bar: Zone Distribution
            const zoneCtx = document.getElementById('zoneChart');
            if (zoneCtx) {
                new Chart(zoneCtx, {
                    type: 'bar',
                    data: {
                        labels: zoneData.labels,
                        datasets: [{
                            label: 'Incidents',
                            data: zoneData.counts,
                            backgroundColor: zoneData.labels.map(l => COLORS[l] || '#cbd5e1'),
                            borderRadius: 4
                        }]
                    },
                    options: { 
                        indexAxis: 'y',
                        responsive: true, 
                        maintainAspectRatio: false,
                        plugins: { legend: { display: false } },
                        scales: { x: { beginAtZero: true } }
                    }
                });
            }

            // 4. Stacked Bar: Zone Matrix
            const matrixCtx = document.getElementById('zoneMatrixChart');
            if (matrixCtx) {
                new Chart(matrixCtx, {
                    type: 'bar',
                    data: {
                        labels: zoneData.matrix_labels,
                        datasets: zoneData.matrix_datasets
                    },
                    options: {
                        responsive: true,
                        maintainAspectRatio: false,
                        scales: { x: { stacked: true }, y: { stacked: true, beginAtZero: true } },
                        plugins: { legend: { position: 'bottom', labels: { boxWidth: 10, padding: 15 } } }
                    }
                });
            }

            // 5. Line: Peak Days
            const peakCtx = document.getElementById('peakDayChart');
            if (peakCtx) {
                new Chart(peakCtx, {
                    type: 'line',
                    data: {
                        labels: analysisData.peak_days_labels,
                        datasets: [{
                            label: 'Volume',
                            data: analysisData.peak_days_values,
                            borderColor: '#6366f1',
                            backgroundColor: 'rgba(99, 102, 241, 0.1)',
                            fill: true,
                            tension: 0.4,
                            pointRadius: 4
                        }]
                    },
                    options: {
                        responsive: true,
                        maintainAspectRatio: false,
                        plugins: { legend: { display: false } },
                        scales: { y: { beginAtZero: true } }
                    }
                });
            }

            // 6. Bar: Quarterly
            const quarterCtx = document.getElementById('quarterChart');
            if (quarterCtx) {
                new Chart(quarterCtx, {
                    type: 'bar',
                    data: {
                        labels: ['Q1', 'Q2', 'Q3', 'Q4'],
                        datasets: [{ 
                            label: 'Incidents', 
                            data: quarterlyData.counts_list, 
                            backgroundColor: '#3b82f6', 
                            borderRadius: 6 
                        }]
                    },
                    options: { 
                        responsive: true, 
                        maintainAspectRatio: false, 
                        scales: { y: { beginAtZero: true } } 
                    }
                });
            }

            // 7. Horizontal Bar: Top Incident Types
            const topTypesCtx = document.getElementById('topTypesChart');
            if (topTypesCtx) {
                new Chart(topTypesCtx, {
                    type: 'bar',
                    data: {
                        labels: analysisData.top_types_labels,
                        datasets: [{ 
                            label: 'Count', 
                            data: analysisData.top_types_values, 
                            backgroundColor: '#C5A96F', 
                            borderRadius: 4 
                        }]
                    },
                    options: { 
                        indexAxis: 'y',
                        responsive: true, 
                        maintainAspectRatio: false,
                        plugins: { legend: { display: false } },
                        scales: { x: { beginAtZero: true } }
                    }
                });
            }

            // 8. Line: Category Trends
            const catTrendCtx = document.getElementById('categoryTrendChart');
            if (catTrendCtx) {
                new Chart(catTrendCtx, {
                    type: 'line',
                    data: {
                        labels: analysisData.trend_dates,
                        datasets: analysisData.trend_datasets
                    },
                    options: {
                        responsive: true,
                        maintainAspectRatio: false,
                        interaction: { mode: 'index', intersect: false },
                        plugins: { legend: { position: 'top' } },
                        scales: { y: { beginAtZero: true } }
                    }
                });
            }

            // 9. Line: Type Trends (New)
            const typeTrendCtx = document.getElementById('typeTrendChart');
            if (typeTrendCtx) {
                new Chart(typeTrendCtx, {
                    type: 'line',
                    data: {
                        labels: analysisData.trend_dates,
                        datasets: analysisData.type_trend_datasets
                    },
                    options: {
                        responsive: true,
                        maintainAspectRatio: false,
                        interaction: { mode: 'index', intersect: false },
                        plugins: { legend: { position: 'top' } },
                        scales: { y: { beginAtZero: true } }
                    }
                });
            }
        }

        function toggleFilterBar() {
            document.getElementById('filterBar').classList.toggle('hidden');
        }

        function filterTable() {
            const search = document.getElementById("searchInput").value.toUpperCase();
            
            // Get all filter values
            const catFilter = document.getElementById("filterCategory").value;
            const typeFilter = document.getElementById("filterType").value;
            const zoneFilter = document.getElementById("filterZone").value;
            const sevFilter = document.getElementById("filterSeverity").value;
            const statFilter = document.getElementById("filterStatus").value;
            const yearFilter = document.getElementById("filterYear").value;
            const monthFilter = document.getElementById("filterMonth").value;

            const table = document.getElementById("incidentTableBody");
            const tr = table.getElementsByTagName("tr");

            for (let i = 0; i < tr.length; i++) {
                // Table Columns: 0=Ref, 1=Date, 2=Cat/Type, 3=Zone, 4=Sev, 5=Status
                const tdRef = tr[i].getElementsByTagName("td")[0];
                const tdDate = tr[i].getElementsByTagName("td")[1];
                const tdDetails = tr[i].getElementsByTagName("td")[2];
                const tdZone = tr[i].getElementsByTagName("td")[3];
                const tdSev = tr[i].querySelector(".severity-val");
                const tdStat = tr[i].querySelector(".status-val");
                
                const dateStr = tdDate.innerText; // YYYY-MM-DD
                const catVal = tdDetails.querySelector(".category-val").innerText;
                const typeVal = tdDetails.querySelector(".type-val").innerText;
                const zoneVal = tdZone.innerText;
                const sevVal = tdSev.value;
                const statVal = tdStat.value;

                const txtSearch = (tdRef.innerText + " " + typeVal + " " + tdDetails.innerText).toUpperCase();

                let show = true;
                
                if (search && txtSearch.indexOf(search) === -1) show = false;
                if (catFilter && catVal !== catFilter) show = false;
                if (typeFilter && typeVal !== typeFilter) show = false;
                if (zoneFilter && zoneVal !== zoneFilter) show = false;
                if (sevFilter && sevVal !== sevFilter) show = false;
                if (statFilter && statVal !== statFilter) show = false;
                
                // Date Filtering (YYYY-MM-DD)
                if (yearFilter && !dateStr.startsWith(yearFilter)) show = false;
                if (monthFilter) {
                    const monthPart = dateStr.substring(5, 7); // "2026-01-05" -> "01"
                    if (monthPart !== monthFilter) show = false;
                }

                tr[i].style.display = show ? "" : "none";
            }
        }

        function sortTable(n) {
            const table = document.getElementById("incidentTableBody");
            let rows = Array.from(table.rows);
            let dir = "asc";
            
            // Simple sort toggle
            if (table.getAttribute("data-sort-dir") === "asc") dir = "desc";
            table.setAttribute("data-sort-dir", dir);

            rows.sort((a, b) => {
                let x = a.getElementsByTagName("TD")[n].innerText.toLowerCase();
                let y = b.getElementsByTagName("TD")[n].innerText.toLowerCase();
                if (dir === "asc") return x > y ? 1 : -1;
                else return x < y ? 1 : -1;
            });
            rows.forEach(row => table.appendChild(row));
        }

        function inlineUpdate(id, field, value) {
            const formData = new FormData();
            formData.append('id', id); formData.append('field', field); formData.append('value', value);
            fetch('/update_inline', { method: 'POST', body: formData }).then(r => r.json()).then(d => { if(d.success) showToast("Record Updated"); });
        }

        function openModal() {
            document.getElementById('incidentModal').classList.remove('hidden');
            document.getElementById('modalTitle').innerText = 'Log New Incident';
            document.getElementById('incidentId').value = '';
            document.getElementById('refNo').value = '';
            document.getElementById('description').value = '';
            document.getElementById('createdOn').value = new Date().toISOString().split('T')[0];
            document.getElementById('categorySelect').selectedIndex = 0;
            updateSubcategories();
        }

        function editIncident(data) {
            document.getElementById('incidentModal').classList.remove('hidden');
            document.getElementById('modalTitle').innerText = 'Edit Record: ' + data.reference_no;
            document.getElementById('incidentId').value = data.id;
            document.getElementById('refNo').value = data.reference_no;
            document.getElementById('createdOn').value = data.created_on;
            document.getElementById('status').value = data.status;
            document.getElementById('description').value = data.description;
            const catSelect = document.getElementById('categorySelect');
            catSelect.value = data.category;
            updateSubcategories(data.type);
            document.getElementById('severitySelect').value = data.severity;
            if(data.zone) document.getElementById('zoneSelect').value = data.zone;
        }

        function closeModal() { document.getElementById('incidentModal').classList.add('hidden'); }
        
        function populateDropdowns() {
            const catSelect = document.getElementById('categorySelect'); catSelect.innerHTML = "";
            for (let cat in DATA_MAP) { let opt = document.createElement('option'); opt.value = cat; opt.innerText = cat.replace('_', ' '); catSelect.appendChild(opt); }
            
            const sevSelect = document.getElementById('severitySelect'); sevSelect.innerHTML = "";
            LEVELS.forEach(lvl => { let opt = document.createElement('option'); opt.value = lvl; opt.innerText = lvl; sevSelect.appendChild(opt); });
            
            const zoneSelect = document.getElementById('zoneSelect'); zoneSelect.innerHTML = "";
            ZONES.forEach(zone => { let opt = document.createElement('option'); opt.value = zone; opt.innerText = zone; zoneSelect.appendChild(opt); });
            
            updateSubcategories();
        }
        
        function updateSubcategories(selectedType = null) {
            const catSelect = document.getElementById('categorySelect');
            const typeSelect = document.getElementById('typeSelect');
            const selectedCat = catSelect.value;
            typeSelect.innerHTML = "";
            if (DATA_MAP[selectedCat]) { DATA_MAP[selectedCat].forEach(sub => { let opt = document.createElement('option'); opt.value = sub; opt.innerText = sub; typeSelect.appendChild(opt); }); }
            if (selectedType) typeSelect.value = selectedType;
        }
    </script>
</body>
</html>
"""

# ==========================================
# BACKEND LOGIC & ROUTES
# ==========================================

@app.route('/')
def index():
    conn = get_db_connection()
    incidents = conn.execute('SELECT * FROM incidents ORDER BY created_on DESC, id DESC').fetchall()
    conn.close()
    
    # Process Data
    df = pd.DataFrame([dict(i) for i in incidents])
    
    # Defaults
    kpi = {'total': 0, 'closed': 0, 'open': 0, 'closure_rate': 0, 'peak_day': 'N/A', 'top_category': 'N/A'}
    chart_json = {'dates': [], 'datasets': [], 'severity': {'Level 1.1': 0, 'Level 1.2': 0, 'Other': 0}}
    zone_chart_json = {'labels': [], 'counts': [], 'matrix_labels': [], 'matrix_datasets': []}
    analysis_json = {
        'peak_days_labels': [], 'peak_days_values': [],
        'top_types_labels': [], 'top_types_values': [],
        'trend_dates': [], 'trend_datasets': [],
        'type_trend_datasets': []
    }
    quarterly_data = {'counts_list': [0,0,0,0], 'counts_map': {1:0, 2:0, 3:0, 4:0}, 'breakdown': {1:{}, 2:{}, 3:{}, 4:{}}}
    zone_stats = {}
    mom_data = []
    available_months = []
    all_zones = []
    all_years = []
    all_types = []
    
    selected_curr = ""
    selected_prev = ""
    
    # Overview Filters
    ov_year = request.args.get('ov_year', '')
    ov_month = request.args.get('ov_month', '')
    ov_cat = request.args.get('ov_cat', '')
    
    # Trends Filters
    trends_year = request.args.get('trends_year', '')
    trends_month = request.args.get('trends_month', '')
    
    # Zone Filters
    zone_year = request.args.get('zone_year', '')
    zone_month = request.args.get('zone_month', '')
    
    # Quarterly Filters
    quat_year = request.args.get('quat_year', '')
    
    filters = {
        'year': ov_year, 'month': ov_month, 'cat': ov_cat, 'display_range': 'Last 30 Days',
        'trends_year': trends_year, 'trends_month': trends_month,
        'zone_year': zone_year, 'zone_month': zone_month,
        'quat_year': quat_year
    }

    if not df.empty:
        # Category Cleanup
        df['category'] = df['category'].replace(CATEGORY_MAPPING)
        
        df['created_on'] = pd.to_datetime(df['created_on'])
        df['date_str'] = df['created_on'].dt.strftime('%Y-%m-%d')
        df['month_year'] = df['created_on'].dt.strftime('%Y-%m')
        df['day_name'] = df['created_on'].dt.day_name()
        
        # Years for filter
        all_years = sorted(df['created_on'].dt.year.unique().tolist(), reverse=True)
        all_types = sorted(df['type'].unique().tolist())
        
        # --- 0. PREPARE OVERVIEW DATA (FILTERED) ---
        ov_df = df.copy()
        if ov_year:
            ov_df = ov_df[ov_df['created_on'].dt.year == int(ov_year)]
            filters['display_range'] = f"Year: {ov_year}"
        if ov_month:
            ov_df = ov_df[ov_df['created_on'].dt.month == int(ov_month)]
            m_name = calendar.month_name[int(ov_month)]
            filters['display_range'] = f"{m_name} {ov_year}" if ov_year else f"{m_name} (All Years)"
        if ov_cat:
            ov_df = ov_df[ov_df['category'] == ov_cat]

        # 1. KPIs (Based on Filtered Data)
        total = len(ov_df)
        closed = len(ov_df[ov_df['status'] == 'Close'])
        closure_rate = int((closed / total * 100)) if total > 0 else 0
        kpi = {'total': total, 'closed': closed, 'open': total - closed, 'closure_rate': closure_rate, 
               'peak_day': ov_df['day_name'].value_counts().idxmax() if not ov_df.empty else 'N/A', 
               'top_category': ov_df['category'].value_counts().idxmax().replace('_', ' ') if not ov_df.empty else 'N/A'}

        # 2. Main Charts (Based on Filtered Data)
        # If filters active, show all dates in range. If no filters, default to last 30 days.
        if ov_year or ov_month:
            dates = sorted(ov_df['date_str'].unique())
        else:
             dates = sorted(ov_df['date_str'].unique())[-30:]

        chart_json['dates'] = dates
        cats = ov_df['category'].unique() if not ov_df.empty else []
        colors = ['#3b82f6', '#ef4444', '#f59e0b', '#10b981', '#8b5cf6', '#64748b']
        
        for idx, cat in enumerate(cats):
            data_points = []
            for d in dates:
                count = len(ov_df[(ov_df['date_str'] == d) & (ov_df['category'] == cat)])
                data_points.append(count)
            chart_json['datasets'].append({
                'label': cat.replace('_', ' '),
                'data': data_points,
                'backgroundColor': colors[idx % len(colors)],
                'borderRadius': 2
            })
            
        sev_counts = ov_df['severity'].value_counts()
        for sev, count in sev_counts.items():
            if '1.1' in str(sev): chart_json['severity']['Level 1.1'] += int(count)
            elif '1.2' in str(sev): chart_json['severity']['Level 1.2'] += int(count)
            else: chart_json['severity']['Other'] += int(count)

        # --- 3. ZONE ANALYSIS DATA (FILTERED) ---
        z_df = df.copy()
        if zone_year:
            z_df = z_df[z_df['created_on'].dt.year == int(zone_year)]
        if zone_month:
            z_df = z_df[z_df['created_on'].dt.month == int(zone_month)]
            
        if 'zone' in z_df.columns:
            z_df['zone'] = z_df['zone'].fillna('Unknown')
            z_df['zone'] = z_df['zone'].replace('', 'Unknown')
            all_zones = sorted(df[df['zone'].fillna('') != '']['zone'].unique().tolist()) # All zones from full dataset for dropdown
            
            z_counts = z_df['zone'].value_counts()
            zone_chart_json['labels'] = z_counts.index.tolist()
            zone_chart_json['counts'] = z_counts.values.tolist()
            zone_chart_json['matrix_labels'] = [c.replace('_', ' ') for c in z_df['category'].unique()] if not z_df.empty else []
            
            zone_colors_map = {
                'Red Zone': '#ef4444', 'Blue Zone': '#3b82f6', 'Yellow Zone': '#f59e0b', 
                'Grey Zone': '#94a3b8', 'Orange Zone FOOD COURT': '#f97316', 
                'Green Zone CARREFOUR': '#10b981', 'Purple Zone PLAZA': '#8b5cf6', 'Unknown': '#e2e8f0'
            }
            
            if not z_df.empty:
                cats_z = z_df['category'].unique()
                for zone in z_counts.index:
                    z_data = []
                    for cat in cats_z:
                        c = len(z_df[(z_df['category'] == cat) & (z_df['zone'] == zone)])
                        z_data.append(c)
                    zone_chart_json['matrix_datasets'].append({'label': zone, 'data': z_data, 'backgroundColor': zone_colors_map.get(zone, '#cbd5e1'), 'stack': 'Stack 0'})
                
                for zone in z_counts.index:
                    z_zone_df = z_df[z_df['zone'] == zone]
                    total_z = len(z_zone_df)
                    top_iss = z_zone_df['type'].mode()[0] if not z_zone_df.empty else "N/A"
                    high_sev = len(z_zone_df[z_zone_df['severity'].isin(['Level 2', 'Level 3'])])
                    ratio = int((high_sev/total_z)*100) if total_z > 0 else 0
                    zone_stats[zone] = {'count': total_z, 'top_issue': top_iss, 'high_severity_ratio': ratio}
        
        # --- 4. QUARTERLY LOGIC (FILTERED) ---
        q_df = df.copy()
        if quat_year:
            q_df = q_df[q_df['created_on'].dt.year == int(quat_year)]
            
        q_df['quarter'] = q_df['created_on'].dt.quarter
        q_counts = q_df['quarter'].value_counts().sort_index()
        
        for q in range(1, 5):
            val = int(q_counts.get(q, 0))
            quarterly_data['counts_list'][q-1] = val
            quarterly_data['counts_map'][q] = val
            
            q_q_df = q_df[q_df['quarter'] == q]
            if not q_q_df.empty:
                top_cats = q_q_df['category'].value_counts().head(3).to_dict()
                top_types = q_q_df['type'].value_counts().head(3).to_dict()
                quarterly_data['breakdown'][q] = {'categories': top_cats, 'types': top_types}
            else:
                quarterly_data['breakdown'][q] = {'categories': {}, 'types': {}}
        
        # --- 5. TRENDS & INSIGHTS (FILTERED) ---
        t_df = df.copy()
        if trends_year:
            t_df = t_df[t_df['created_on'].dt.year == int(trends_year)]
        if trends_month:
            t_df = t_df[t_df['created_on'].dt.month == int(trends_month)]

        if not t_df.empty:
            # 5.1 Peak Days
            days_order = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']
            peak_days = t_df['day_name'].value_counts()
            analysis_json['peak_days_labels'] = days_order
            analysis_json['peak_days_values'] = [int(peak_days.get(d, 0)) for d in days_order]

            # 5.2 Top Incident Types
            top_types = t_df['type'].value_counts().head(5)
            analysis_json['top_types_labels'] = top_types.index.tolist()
            analysis_json['top_types_values'] = top_types.values.tolist()

            # 5.3 Trends (Categories & Subcategories)
            if trends_month:
                trend_dates = sorted(t_df['date_str'].unique())
                freq_code = 'D'
            else:
                t_df['ym'] = t_df['created_on'].dt.strftime('%Y-%m')
                trend_dates = sorted(t_df['ym'].unique())
                freq_code = 'M' 

            analysis_json['trend_dates'] = trend_dates
            
            # Category Lines
            for idx, cat in enumerate(t_df['category'].unique()):
                cat_data = []
                for d in trend_dates:
                    if freq_code == 'D':
                        c = len(t_df[(t_df['date_str'] == d) & (t_df['category'] == cat)])
                    else:
                         c = len(t_df[(t_df['ym'] == d) & (t_df['category'] == cat)])
                    cat_data.append(c)
                
                analysis_json['trend_datasets'].append({
                    'label': cat.replace('_', ' '),
                    'data': cat_data,
                    'borderColor': colors[idx % len(colors)],
                    'backgroundColor': colors[idx % len(colors)],
                    'tension': 0.3,
                    'fill': False
                })
            
            # Subcategory Lines (Top 5)
            top_5_subs = t_df['type'].value_counts().head(5).index.tolist()
            sub_colors = ['#ec4899', '#8b5cf6', '#14b8a6', '#f97316', '#6366f1']
            
            for idx, sub in enumerate(top_5_subs):
                sub_data = []
                for d in trend_dates:
                    if freq_code == 'D':
                        c = len(t_df[(t_df['date_str'] == d) & (t_df['type'] == sub)])
                    else:
                         c = len(t_df[(t_df['ym'] == d) & (t_df['type'] == sub)])
                    sub_data.append(c)
                
                analysis_json['type_trend_datasets'].append({
                    'label': sub,
                    'data': sub_data,
                    'borderColor': sub_colors[idx % len(sub_colors)],
                    'backgroundColor': sub_colors[idx % len(sub_colors)],
                    'tension': 0.3,
                    'fill': False
                })

        # MoM Logic (Independent of filters)
        available_months = sorted(df['month_year'].unique().tolist(), reverse=True)
        default_curr = available_months[0] if available_months else None
        default_prev = available_months[1] if len(available_months) > 1 else None
        
        selected_curr = request.args.get('month_curr', default_curr)
        selected_prev = request.args.get('month_prev', default_prev)
        
        if selected_curr and selected_prev:
            curr_df = df[df['month_year'] == selected_curr]
            prev_df = df[df['month_year'] == selected_prev]
            all_types_mom = set(curr_df['type'].unique()) | set(prev_df['type'].unique())
            for t in all_types_mom:
                curr_c = len(curr_df[curr_df['type'] == t])
                prev_c = len(prev_df[prev_df['type'] == t])
                diff = curr_c - prev_c
                mom_data.append({'name': t, 'curr': curr_c, 'prev': prev_c, 'diff': diff})
            mom_data.sort(key=lambda x: abs(x['diff']), reverse=True)

    return render_template_string(HTML_TEMPLATE, 
                                  title=APP_TITLE,
                                  incidents=[dict(i) for i in incidents], 
                                  kpi=kpi, 
                                  chart_json=chart_json, 
                                  zone_chart_json=zone_chart_json,
                                  analysis_json=analysis_json,
                                  quarterly_data=quarterly_data,
                                  zone_stats=zone_stats,
                                  mom_data=mom_data,
                                  available_months=available_months,
                                  selected_curr=selected_curr,
                                  selected_prev=selected_prev,
                                  all_zones=all_zones,
                                  all_years=all_years,
                                  all_types=all_types,
                                  filters=filters,
                                  calendar=calendar,
                                  COLORS=COLORS)

@app.route('/update_inline', methods=['POST'])
def update_inline():
    conn = get_db_connection()
    try:
        conn.execute(f"UPDATE incidents SET {request.form['field']} = ? WHERE id = ?", (request.form['value'], request.form['id']))
        conn.commit()
        success = True
    except:
        success = False
    conn.close()
    return jsonify({'success': success})

@app.route('/save', methods=['POST'])
def save_incident():
    conn = get_db_connection()
    d = request.form
    if d.get('id'):
        conn.execute('''UPDATE incidents SET reference_no=?, category=?, type=?, severity=?, zone=?, description=?, status=?, created_on=? WHERE id=?''', (d['reference_no'], d['category'], d['type'], d['severity'], d['zone'], d['description'], d['status'], d['created_on'], d['id']))
    else:
        conn.execute('''INSERT INTO incidents (reference_no, category, type, severity, zone, description, status, created_on, created_by) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'Admin')''', (d['reference_no'], d['category'], d['type'], d['severity'], d['zone'], d['description'], d['status'], d['created_on']))
    conn.commit()
    conn.close()
    return redirect(url_for('index', msg="Record Saved Successfully"))

@app.route('/delete/<int:id>')
def delete_incident(id):
    conn = get_db_connection()
    conn.execute('DELETE FROM incidents WHERE id = ?', (id,))
    conn.commit()
    conn.close()
    return redirect(url_for('index', msg="Record Deleted"))

@app.route('/import', methods=['POST'])
def import_csv():
    file = request.files['file']
    if not file: return redirect(url_for('index'))
    try:
        stream = io.StringIO(file.stream.read().decode("UTF8"), newline=None)
        csv_input = csv.DictReader(stream)
        conn = get_db_connection()
        for row in csv_input:
            ref_no = row.get('Reference No', row.get('ReferenceNo', row.get('Incident No.', 'UNKNOWN')))
            cat = row.get('Category', row.get('Incident Categories', 'General'))
            typ = row.get('Type', row.get('Incident Subcategories', 'Other'))
            sev = row.get('Severity', row.get('Incident Level', 'Level 3'))
            zone = row.get('Zone', row.get('Incident Zone', '')) 
            desc = row.get('Description', row.get('Incident Description', ''))
            status = row.get('Status', 'Open')
            created_on = parse_date(row.get('Created On', row.get('Incident Date', '')))
            conn.execute('''INSERT INTO incidents (reference_no, category, type, severity, zone, description, status, created_on, created_by) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'System')''', (ref_no, cat, typ, sev, zone, desc, status, created_on))
        conn.commit()
        conn.close()
        msg = "Data Imported Successfully"
    except Exception as e:
        msg = f"Import Failed: {str(e)}"
    return redirect(url_for('index', msg=msg))

@app.route('/export')
def export_csv():
    conn = get_db_connection()
    df = pd.read_sql_query("SELECT * FROM incidents", conn)
    conn.close()
    output = io.BytesIO()
    df.to_csv(output, index=False)
    output.seek(0)
    return send_file(output, mimetype="text/csv", as_attachment=True, download_name=f"incidents_export_{datetime.date.today()}.csv")

if __name__ == '__main__':
    # host='0.0.0.0' allows external access, essential for public deployment
    app.run(debug=True, host='0.0.0.0', port=4000)
