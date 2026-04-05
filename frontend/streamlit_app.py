"""
LeadGen Pro - Streamlit Dashboard
Frontend for the Lead Generation SaaS Platform
"""

import os
import time
from datetime import datetime
from typing import Optional

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import requests
import streamlit as st
from streamlit_option_menu import option_menu

# ============== Configuration ==============

API_BASE_URL = os.getenv("API_BASE_URL", "http://localhost:8000")
APP_NAME = "LeadGen Pro"
APP_VERSION = "1.0.0"

# Page configuration
st.set_page_config(
    page_title=APP_NAME,
    page_icon="🎯",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Custom CSS
st.markdown("""
<style>
    .main-header {
        font-size: 2.5rem;
        font-weight: bold;
        color: #1E88E5;
        margin-bottom: 0.5rem;
    }
    .sub-header {
        font-size: 1.2rem;
        color: #666;
        margin-bottom: 2rem;
    }
    .metric-card {
        background-color: #f8f9fa;
        border-radius: 10px;
        padding: 1rem;
        border-left: 4px solid #1E88E5;
    }
    .lead-card {
        background-color: #ffffff;
        border-radius: 8px;
        padding: 1rem;
        margin-bottom: 0.5rem;
        border: 1px solid #e0e0e0;
        box-shadow: 0 2px 4px rgba(0,0,0,0.1);
    }
    .score-high {
        color: #4CAF50;
        font-weight: bold;
    }
    .score-medium {
        color: #FF9800;
        font-weight: bold;
    }
    .score-low {
        color: #F44336;
        font-weight: bold;
    }
    .stProgress > div > div > div > div {
        background-color: #1E88E5;
    }
</style>
""", unsafe_allow_html=True)


# ============== Session State ==============

def init_session_state():
    """Initialize session state variables."""
    if "token" not in st.session_state:
        st.session_state.token = None
    if "user" not in st.session_state:
        st.session_state.user = None
    if "current_page" not in st.session_state:
        st.session_state.current_page = "dashboard"


init_session_state()


# ============== API Client ==============

class APIClient:
    """API client for backend communication."""
    
    def __init__(self, base_url: str, token: Optional[str] = None):
        self.base_url = base_url
        self.token = token
    
    def _headers(self) -> dict:
        headers = {"Content-Type": "application/json"}
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        return headers
    
    def health_check(self) -> bool:
        """Check if API is healthy."""
        try:
            response = requests.get(f"{self.base_url}/health", timeout=5)
            return response.status_code == 200
        except:
            return False
    
    def login(self, email: str, password: str) -> dict:
        """Log in user."""
        response = requests.post(
            f"{self.base_url}/auth/login",
            json={"email": email, "password": password},
            headers=self._headers(),
        )
        return response.json() if response.status_code == 200 else None
    
    def signup(self, email: str, password: str, full_name: str = None, company_name: str = None) -> dict:
        """Sign up new user."""
        data = {"email": email, "password": password}
        if full_name:
            data["full_name"] = full_name
        if company_name:
            data["company_name"] = company_name
            
        response = requests.post(
            f"{self.base_url}/auth/signup",
            json=data,
            headers=self._headers(),
        )
        return response.json() if response.status_code == 200 else None
    
    def get_me(self) -> dict:
        """Get current user info."""
        response = requests.get(
            f"{self.base_url}/auth/me",
            headers=self._headers(),
        )
        return response.json() if response.status_code == 200 else None
    
    def generate_leads(self, niche: str, location: str, max_results: int = 50) -> dict:
        """Start lead generation job."""
        response = requests.post(
            f"{self.base_url}/generate-leads",
            json={
                "niche": niche,
                "location": location,
                "max_results": max_results,
                "include_email_scrape": True,
                "score_leads": True,
                "generate_messages": True,
            },
            headers=self._headers(),
        )
        return response.json() if response.status_code == 200 else None
    
    def get_job_status(self, job_id: str) -> dict:
        """Get job status."""
        response = requests.get(
            f"{self.base_url}/job-status/{job_id}",
            headers=self._headers(),
        )
        return response.json() if response.status_code == 200 else None
    
    def get_jobs(self) -> list:
        """Get all jobs for user."""
        response = requests.get(
            f"{self.base_url}/jobs",
            headers=self._headers(),
        )
        return response.json() if response.status_code == 200 else []
    
    def get_leads(self, job_id: str, page: int = 1, per_page: int = 50) -> dict:
        """Get leads for a job."""
        response = requests.get(
            f"{self.base_url}/leads/{job_id}?page={page}&per_page={per_page}",
            headers=self._headers(),
        )
        return response.json() if response.status_code == 200 else None
    
    def download_leads(self, job_id: str) -> dict:
        """Get download URL for leads."""
        response = requests.get(
            f"{self.base_url}/download/{job_id}",
            headers=self._headers(),
        )
        return response.json() if response.status_code == 200 else None
    
    def get_analytics(self) -> dict:
        """Get user analytics."""
        response = requests.get(
            f"{self.base_url}/analytics/summary",
            headers=self._headers(),
        )
        return response.json() if response.status_code == 200 else None


# ============== Authentication Pages ==============

def login_page():
    """Display login page."""
    st.markdown('<div class="main-header">🎯 LeadGen Pro</div>', unsafe_allow_html=True)
    st.markdown('<div class="sub-header">AI-Powered Lead Generation Platform</div>', unsafe_allow_html=True)
    
    col1, col2, col3 = st.columns([1, 2, 1])
    
    with col2:
        st.markdown("### Sign In")
        
        with st.form("login_form"):
            email = st.text_input("Email", placeholder="your@email.com")
            password = st.text_input("Password", type="password", placeholder="••••••••")
            submit = st.form_submit_button("Sign In", use_container_width=True)
            
            if submit:
                if not email or not password:
                    st.error("Please enter both email and password")
                    return
                
                with st.spinner("Signing in..."):
                    client = APIClient(API_BASE_URL)
                    result = client.login(email, password)
                    
                    if result and result.get("access_token"):
                        st.session_state.token = result["access_token"]
                        st.session_state.user = result.get("user")
                        st.success("Signed in successfully!")
                        time.sleep(0.5)
                        st.rerun()
                    else:
                        st.error("Invalid email or password")
        
        st.markdown("---")
        st.markdown("Don't have an account? **Sign Up** below:")
        
        with st.form("signup_form"):
            new_email = st.text_input("Email", key="signup_email", placeholder="your@email.com")
            new_password = st.text_input("Password", key="signup_password", type="password", placeholder="Min 8 characters")
            full_name = st.text_input("Full Name (optional)", placeholder="John Doe")
            company_name = st.text_input("Company (optional)", placeholder="Acme Inc")
            signup_submit = st.form_submit_button("Create Account", use_container_width=True)
            
            if signup_submit:
                if not new_email or not new_password:
                    st.error("Please enter email and password")
                    return
                
                if len(new_password) < 8:
                    st.error("Password must be at least 8 characters")
                    return
                
                with st.spinner("Creating account..."):
                    client = APIClient(API_BASE_URL)
                    result = client.signup(new_email, new_password, full_name, company_name)
                    
                    if result:
                        st.success("Account created! Please sign in.")
                    else:
                        st.error("Failed to create account. Email may already exist.")


# ============== Dashboard Pages ==============

def dashboard_page():
    """Display main dashboard."""
    client = APIClient(API_BASE_URL, st.session_state.token)
    
    # Get user info
    user = client.get_me()
    if not user:
        st.error("Failed to load user data")
        return
    
    # Header
    col1, col2, col3 = st.columns([2, 1, 1])
    with col1:
        st.markdown(f"### 👋 Welcome, {user.get('full_name') or user.get('email')}!")
    with col3:
        if st.button("🚪 Sign Out", use_container_width=True):
            st.session_state.token = None
            st.session_state.user = None
            st.rerun()
    
    st.markdown("---")
    
    # Metrics
    analytics = client.get_analytics() or {}
    
    col1, col2, col3, col4 = st.columns(4)
    
    with col1:
        st.metric(
            label="💎 Credits",
            value=user.get("credits_remaining", 0),
        )
    with col2:
        st.metric(
            label="📊 Total Jobs",
            value=analytics.get("total_jobs", 0),
        )
    with col3:
        st.metric(
            label="🎯 Total Leads",
            value=analytics.get("total_leads", 0),
        )
    with col4:
        completion_rate = 0
        if analytics.get("total_jobs", 0) > 0:
            completion_rate = round(
                analytics.get("completed_jobs", 0) / analytics.get("total_jobs", 1) * 100
            )
        st.metric(
            label="✅ Completion Rate",
            value=f"{completion_rate}%",
        )
    
    st.markdown("---")
    
    # Lead Generation Form
    st.markdown("### 🚀 Generate New Leads")
    
    with st.form("lead_gen_form"):
        col1, col2, col3 = st.columns([2, 2, 1])
        
        with col1:
            niche = st.text_input(
                "Business Category",
                placeholder="e.g., plumbers, restaurants, dentists",
                help="What type of businesses are you looking for?",
            )
        
        with col2:
            location = st.text_input(
                "Location",
                placeholder="e.g., New York, NY or London, UK",
                help="Where should we search?",
            )
        
        with col3:
            max_results = st.number_input(
                "Max Results",
                min_value=10,
                max_value=500,
                value=50,
                step=10,
            )
        
        submitted = st.form_submit_button("🎯 Generate Leads", use_container_width=True)
        
        if submitted:
            if not niche or not location:
                st.error("Please enter both category and location")
                return
            
            if user.get("credits_remaining", 0) < 1:
                st.error("Insufficient credits. Please upgrade your plan.")
                return
            
            with st.spinner("Starting lead generation..."):
                result = client.generate_leads(niche, location, max_results)
                
                if result and result.get("job_id"):
                    st.success(f"Job started! ID: {result['job_id']}")
                    st.session_state.current_job_id = result["job_id"]
                    st.session_state.poll_job = True
                    time.sleep(1)
                    st.rerun()
                else:
                    st.error("Failed to start lead generation")
    
    # Job Status Polling
    if st.session_state.get("poll_job") and st.session_state.get("current_job_id"):
        job_id = st.session_state.current_job_id
        
        st.markdown("### ⏳ Job Progress")
        
        progress_placeholder = st.empty()
        status_placeholder = st.empty()
        
        # Poll for status
        max_polls = 120  # 10 minutes max
        poll_count = 0
        
        while poll_count < max_polls and st.session_state.get("poll_job"):
            status = client.get_job_status(job_id)
            
            if status:
                progress = status.get("progress", 0)
                stage = status.get("current_stage", "processing")
                total_leads = status.get("total_leads", 0)
                processed = status.get("processed_leads", 0)
                
                with progress_placeholder.container():
                    st.progress(progress / 100)
                    st.markdown(f"**Stage:** {stage.title()} | **Progress:** {progress}%")
                    st.markdown(f"**Leads Found:** {total_leads} | **Processed:** {processed}")
                
                if status.get("status") == "completed":
                    st.session_state.poll_job = False
                    st.success("✅ Lead generation completed!")
                    st.balloons()
                    break
                elif status.get("status") == "failed":
                    st.session_state.poll_job = False
                    st.error(f"❌ Job failed: {status.get('error_message', 'Unknown error')}")
                    break
            
            time.sleep(5)
            poll_count += 1
        
        if poll_count >= max_polls:
            st.warning("Polling timeout. Check Jobs page for status.")
            st.session_state.poll_job = False


def jobs_page():
    """Display jobs list page."""
    client = APIClient(API_BASE_URL, st.session_state.token)
    
    st.markdown("### 📊 Your Jobs")
    
    jobs = client.get_jobs()
    
    if not jobs:
        st.info("No jobs yet. Generate your first leads from the Dashboard!")
        return
    
    # Jobs table
    jobs_data = []
    for job in jobs:
        status_color = {
            "pending": "⚪",
            "queued": "🟡",
            "processing": "🔵",
            "scraping": "🟣",
            "analyzing": "🟠",
            "completed": "🟢",
            "failed": "🔴",
            "cancelled": "⚫",
        }.get(job.get("status"), "⚪")
        
        jobs_data.append({
            "ID": job.get("id", "")[:8] + "...",
            "Category": job.get("niche", ""),
            "Location": job.get("location", ""),
            "Status": f"{status_color} {job.get('status', '').title()}",
            "Progress": f"{job.get('progress', 0)}%",
            "Leads": job.get("total_leads", 0),
            "Created": job.get("created_at", "")[:10],
            "Full ID": job.get("id"),
        })
    
    df = pd.DataFrame(jobs_data)
    st.dataframe(df.drop(columns=["Full ID"]), use_container_width=True)
    
    # Job details and actions
    st.markdown("---")
    st.markdown("### 🔍 Job Details")
    
    job_options = {f"{j['niche']} in {j['location']} ({j['created_at'][:10]}) - {j['status']}": j['id'] for j in jobs}
    selected_job_label = st.selectbox("Select Job", options=list(job_options.keys()))
    selected_job_id = job_options[selected_job_label]
    
    if selected_job_id:
        job = next((j for j in jobs if j["id"] == selected_job_id), None)
        
        if job:
            col1, col2, col3 = st.columns(3)
            
            with col1:
                st.markdown(f"**Status:** {job.get('status', '').title()}")
                st.markdown(f"**Progress:** {job.get('progress', 0)}%")
            
            with col2:
                st.markdown(f"**Leads:** {job.get('total_leads', 0)}")
                st.markdown(f"**Max Results:** {job.get('max_results', 0)}")
            
            with col3:
                if job.get("status") == "completed":
                    if st.button("📥 Download CSV", use_container_width=True):
                        with st.spinner("Generating download link..."):
                            download = client.download_leads(selected_job_id)
                            if download and download.get("download_url"):
                                st.markdown(f"[📥 Download Leads CSV]({download['download_url']})")
                            else:
                                st.error("Failed to generate download link")
                
                if st.button("👁️ View Leads", use_container_width=True):
                    st.session_state.view_job_id = selected_job_id
                    st.session_state.current_page = "leads"
                    st.rerun()


def leads_page():
    """Display leads page."""
    client = APIClient(API_BASE_URL, st.session_state.token)
    
    st.markdown("### 🎯 Your Leads")
    
    # Get jobs for selection
    jobs = client.get_jobs()
    completed_jobs = [j for j in jobs if j.get("status") == "completed"]
    
    if not completed_jobs:
        st.info("No completed jobs yet. Generate leads and wait for completion.")
        return
    
    # Job selector
    job_options = {f"{j['niche']} in {j['location']} ({j['created_at'][:10]})": j['id'] for j in completed_jobs}
    
    # Use session state if viewing from jobs page
    default_index = 0
    if st.session_state.get("view_job_id"):
        for i, (label, jid) in enumerate(job_options.items()):
            if jid == st.session_state.view_job_id:
                default_index = i
                break
    
    selected_job_label = st.selectbox(
        "Select Job",
        options=list(job_options.keys()),
        index=default_index,
    )
    selected_job_id = job_options[selected_job_label]
    
    # Filters
    col1, col2, col3 = st.columns(3)
    with col1:
        min_score = st.slider("Min Score", 0, 100, 0)
    with col2:
        page = st.number_input("Page", min_value=1, value=1)
    with col3:
        per_page = st.selectbox("Per Page", [10, 25, 50, 100], index=2)
    
    # Fetch leads
    with st.spinner("Loading leads..."):
        result = client.get_leads(selected_job_id, page=int(page), per_page=int(per_page))
    
    if not result or not result.get("leads"):
        st.info("No leads found for this job.")
        return
    
    leads = result["leads"]
    total = result.get("total", 0)
    
    st.markdown(f"**Showing {len(leads)} of {total} leads**")
    
    # Display leads
    for lead in leads:
        score = lead.get("score", 50)
        score_class = "score-high" if score >= 80 else "score-medium" if score >= 60 else "score-low"
        
        with st.container():
            col1, col2, col3 = st.columns([3, 1, 1])
            
            with col1:
                st.markdown(f"**{lead.get('business_name', 'Unknown')}**")
                if lead.get("category"):
                    st.caption(f"📂 {lead['category']}")
                if lead.get("address"):
                    st.caption(f"📍 {lead['address']}")
            
            with col2:
                st.markdown(f"<span class='{score_class}'>Score: {score}/100</span>", unsafe_allow_html=True)
                if lead.get("rating"):
                    st.caption(f"⭐ {lead['rating']} ({lead.get('review_count', 0)} reviews)")
            
            with col3:
                if lead.get("email"):
                    st.caption(f"📧 {lead['email']}")
                if lead.get("phone"):
                    st.caption(f"📞 {lead['phone']}")
                if lead.get("website"):
                    st.caption(f"🌐 [Website]({lead['website']})")
            
            # Score reasons
            reasons = lead.get("score_reasons", [])
            if reasons:
                with st.expander("ℹ️ Why this score?"):
                    for reason in reasons:
                        st.markdown(f"- {reason}")
            
            # Personalized message
            if lead.get("personalized_message"):
                with st.expander("💬 Suggested Message"):
                    st.markdown(f"_{lead['personalized_message']}_")
            
            st.markdown("---")
    
    # Pagination
    if result.get("has_more"):
        if st.button("Load More"):
            st.session_state.page = page + 1
            st.rerun()


def analytics_page():
    """Display analytics page."""
    client = APIClient(API_BASE_URL, st.session_state.token)
    
    st.markdown("### 📈 Analytics")
    
    analytics = client.get_analytics()
    if not analytics:
        st.error("Failed to load analytics")
        return
    
    # Charts
    col1, col2 = st.columns(2)
    
    with col1:
        st.markdown("#### Job Status Distribution")
        
        job_data = {
            "Completed": analytics.get("completed_jobs", 0),
            "Failed": analytics.get("failed_jobs", 0),
            "Other": analytics.get("total_jobs", 0) - analytics.get("completed_jobs", 0) - analytics.get("failed_jobs", 0),
        }
        
        fig = px.pie(
            values=list(job_data.values()),
            names=list(job_data.keys()),
            color=list(job_data.keys()),
            color_discrete_map={
                "Completed": "#4CAF50",
                "Failed": "#F44336",
                "Other": "#9E9E9E",
            },
        )
        fig.update_traces(textposition="inside", textinfo="percent+label")
        st.plotly_chart(fig, use_container_width=True)
    
    with col2:
        st.markdown("#### Leads Generated")
        
        fig = go.Figure()
        fig.add_trace(go.Indicator(
            mode="number",
            value=analytics.get("total_leads", 0),
            title={"text": "Total Leads"},
            domain={"x": [0, 1], "y": [0, 1]},
        ))
        fig.update_layout(height=300)
        st.plotly_chart(fig, use_container_width=True)
    
    # Stats table
    st.markdown("#### Summary Statistics")
    
    stats_data = {
        "Metric": [
            "Total Jobs",
            "Completed Jobs",
            "Failed Jobs",
            "Total Leads",
            "Avg Leads per Job",
            "Credits Remaining",
        ],
        "Value": [
            analytics.get("total_jobs", 0),
            analytics.get("completed_jobs", 0),
            analytics.get("failed_jobs", 0),
            analytics.get("total_leads", 0),
            analytics.get("average_leads_per_job", 0),
            analytics.get("credits_remaining", 0),
        ],
    }
    
    st.table(pd.DataFrame(stats_data))


# ============== Main App ==============

def main():
    """Main application entry point."""
    
    # Check if authenticated
    if not st.session_state.token:
        login_page()
        return
    
    # Sidebar navigation
    with st.sidebar:
        st.markdown(f"## 🎯 {APP_NAME}")
        st.markdown(f"v{APP_VERSION}")
        st.markdown("---")
        
        selected = option_menu(
            menu_title="Navigation",
            options=["Dashboard", "Jobs", "Leads", "Analytics"],
            icons=["speedometer", "list-task", "people", "graph-up"],
            menu_icon="cast",
            default_index=0,
        )
        
        st.markdown("---")
        
        # API Status
        client = APIClient(API_BASE_URL, st.session_state.token)
        if client.health_check():
            st.success("🟢 API Online")
        else:
            st.error("🔴 API Offline")
    
    # Display selected page
    if selected == "Dashboard":
        dashboard_page()
    elif selected == "Jobs":
        jobs_page()
    elif selected == "Leads":
        leads_page()
    elif selected == "Analytics":
        analytics_page()


if __name__ == "__main__":
    main()
