import base64
import os
import streamlit as st
import streamlit.components.v1 as components
from db.connection import SessionLocal
from db.models import User


# 1. Page Configuration
st.set_page_config(
    page_title="DentAssure Talent Solutions — AI Recruitment Suite",
    page_icon="💼",
    layout="wide",
    initial_sidebar_state="collapsed",
)


# 2. Separate Credentials for Recruitment Admin & HR Manager
RECRUITMENT_CREDENTIALS = {
    "admin@dentassure.com": "DentAssure@2026",
    "recruitment@dentassure.com": "Recruitment@2026",
}

HR_CREDENTIALS = {
    "hr@dentassure.com": "DentAssureHR@2026",
    "hr": "hr123",
}

if "recruitment_authenticated" not in st.session_state:
    st.session_state["recruitment_authenticated"] = False

if "hr_authenticated" not in st.session_state:
    st.session_state["hr_authenticated"] = False
    if "ui_theme" not in st.session_state:
        st.session_state["ui_theme"] = "light"


# 3. Initialize Recruitment & HR User Profiles in Session State
def init_session_users():
    if "agency_user" in st.session_state and "hr_user" in st.session_state:
        return
    db = SessionLocal()
    try:
        agency = db.query(User).filter(User.role == "consultancy").first()
        hr = db.query(User).filter(User.role == "hr").first()
        if agency:
            st.session_state["agency_user"] = {
                "id": agency.id,
                "full_name": getattr(agency, "full_name", None) or getattr(agency, "name", "Recruitment Admin"),
                "email": getattr(agency, "email", ""),
                "organization_name": "DentAssure Talent Solutions",
            }
        if hr:
            st.session_state["hr_user"] = {
                "id": hr.id,
                "full_name": getattr(hr, "full_name", None) or getattr(hr, "name", "HR Manager"),
                "email": getattr(hr, "email", ""),
                "organization_name": "DentAssure Talent Solutions",
            }
    finally:
        db.close()


init_session_users()


# 4. Global DentAssure Talent Solutions SaaS Theme
st.markdown(
    """
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');
    
    :root {
        --dts-bg: #F8FAFC;
        --dts-surface: #FFFFFF;
        --dts-sidebar: #FFFFFF;
        --dts-navy: #0F172A;
        --dts-primary: #2563EB;
        --dts-primary-hover: #1D4ED8;
        --dts-primary-soft: #EFF6FF;
        --dts-border: #E2E8F0;
        --dts-text: #0F172A;
        --dts-muted: #64748B;
        --dts-success: #10B981;
    }
    /* Hide Deploy button, MainMenu (3 dots), and Status Widget */
    .stDeployButton,
    [data-testid="stDecoration"],
    #MainMenu,
    footer {
        display: none !important;
        visibility: hidden !important;
    }
    /* Dock Streamlit's native Settings (Light/Dark Theme) menu in the top-left corner */
    [data-testid="stHeader"] {
        background: transparent !important;
        height: 2.6rem !important;
        pointer-events: none;
    }
    [data-testid="stToolbar"] {
        right: auto !important;
        left: 12px !important;
        top: 6px !important;
        pointer-events: auto !important;
        z-index: 999999 !important;
    }
    /* Remove empty white space at the top of the left sidebar */
    [data-testid="stSidebarHeader"] {
        display: none !important;
        height: 0px !important;
        padding: 0 !important;
        margin: 0 !important;
    }

    section[data-testid="stSidebar"] > div:first-child,
    [data-testid="stSidebarUserContent"] {
        padding-top: 0.75rem !important;
        padding-bottom: 1rem !important;
    
    }
    /* Keep sidebar permanently visible on screen */
    [data-testid="collapsedControl"],
    [data-testid="stSidebarCollapseButton"] {
        display: none !important;
    }
    section[data-testid="stSidebar"] {
        min-width: 270px !important;
        max-width: 270px !important;
        margin-left: 0 !important;
        transform: none !important;
        visibility: visible !important;
    }
    [data-testid="stSidebarNav"] {
        display: block !important;
        visibility: visible !important;
    }
        
   }
    section[data-testid="stSidebar"] {
        min-width: 270px !important;
        max-width: 270px !important;
        margin-left: 0 !important;
        transform: none !important;
        visibility: visible !important;
    }
    [data-testid="stSidebarNav"] {
        display: block !important;
        visibility: visible !important;
    }

    html, body, [class*="css"] {
        font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif;
    }

    /* Main Canvas */
    .stApp, [data-testid="stAppViewContainer"] {
        background-color: var(--dts-bg) !important;
        color: var(--dts-text) !important;
    }

    [data-testid="stHeader"] {
        display: none !important;
        height: 0px !important;
    }

    .block-container {
        padding-top: 1.25rem !important;
        padding-bottom: 2rem !important;
        max-width: 1400px;
    }

    /* Sidebar Styling */
    [data-testid="stSidebar"] {
        background-color: var(--dts-sidebar) !important;
        border-right: 1px solid var(--dts-border) !important;
        min-height: 100vh !important;
    }
    [data-testid="stSidebar"] label,
    [data-testid="stSidebar"] p,
    [data-testid="stSidebar"] span {
        color: var(--dts-text) !important;
        font-weight: 500 !important;
    }

    /* Radio Navigation Pills in Sidebar */
    [data-testid="stSidebar"] div[role="radiogroup"] > label {
        background: transparent;
        border-radius: 8px;
        padding: 6px 10px;
        margin-bottom: 2px;
        transition: background 0.15s ease;
    }
    [data-testid="stSidebar"] div[role="radiogroup"] > label:hover {
        background: var(--dts-primary-soft);
    }

    /* Elevated KPI Metric Cards */
    div[data-testid="stMetric"] {
        background: var(--dts-surface) !important;
        border: 1px solid var(--dts-border) !important;
        border-radius: 12px !important;
        padding: 16px 18px !important;
        box-shadow: 0 1px 3px rgba(15, 23, 42, 0.04) !important;
        transition: transform 0.15s ease, box-shadow 0.15s ease;
    }
    div[data-testid="stMetric"]:hover {
        transform: translateY(-2px);
        box-shadow: 0 6px 16px rgba(15, 23, 42, 0.06) !important;
    }
    div[data-testid="stMetric"] label {
        color: var(--dts-muted) !important;
        font-weight: 600 !important;
        font-size: 0.82rem !important;
        text-transform: uppercase;
        letter-spacing: 0.03em;
    }
    div[data-testid="stMetricValue"] {
        color: var(--dts-navy) !important;
        font-size: 1.75rem !important;
        font-weight: 700 !important;
    }

    /* Crisp Cards / Expanders / Bordered Containers */
    [data-testid="stExpander"],
    div[data-testid="stVerticalBlockBorderWrapper"] {
        background: var(--dts-surface) !important;
        border: 1px solid var(--dts-border) !important;
        border-radius: 12px !important;
        box-shadow: 0 1px 3px rgba(15, 23, 42, 0.03) !important;
    }
    [data-testid="stExpander"] summary {
        color: var(--dts-navy) !important;
        font-weight: 600 !important;
        padding: 0.75rem 1rem !important;
    }

    /* Primary & Secondary Buttons */
    .stButton > button[kind="primary"],
    button[kind="primaryFormSubmit"] {
        background: linear-gradient(135deg, #2563EB 0%, #1D4ED8 100%) !important;
        color: #FFFFFF !important;
        border: none !important;
        border-radius: 9px !important;
        font-weight: 600 !important;
        padding: 0.5rem 1.1rem !important;
        box-shadow: 0 2px 6px rgba(37, 99, 235, 0.22) !important;
        transition: all 0.18s ease !important;
    }
    .stButton > button[kind="primary"]:hover,
    button[kind="primaryFormSubmit"]:hover {
        background: linear-gradient(135deg, #1D4ED8 0%, #1E40AF 100%) !important;
        transform: translateY(-1px);
        box-shadow: 0 4px 12px rgba(37, 99, 235, 0.32) !important;
    }

    .stButton > button:not([kind="primary"]):not([kind="primaryFormSubmit"]),
    .stDownloadButton > button {
        background: #FFFFFF !important;
        color: var(--dts-navy) !important;
        border: 1px solid var(--dts-border) !important;
        border-radius: 9px !important;
        font-weight: 500 !important;
        padding: 0.48rem 1rem !important;
        transition: all 0.18s ease !important;
    }
    .stButton > button:not([kind="primary"]):not([kind="primaryFormSubmit"]):hover,
    .stDownloadButton > button:hover {
        background: var(--dts-primary-soft) !important;
        border-color: var(--dts-primary) !important;
        color: var(--dts-primary) !important;
    }

    /* Clean Inputs */
    .stTextInput > div > div > input,
    .stNumberInput > div > div > input,
    .stSelectbox > div > div,
    .stTextArea > div > textarea {
        border-radius: 9px !important;
        border: 1px solid var(--dts-border) !important;
        background: #FFFFFF !important;
        color: var(--dts-text) !important;
    }
    .stTextInput > div > div > input:focus,
    .stNumberInput > div > div > input:focus,
    .stTextArea > div > textarea:focus {
        border-color: var(--dts-primary) !important;
        box-shadow: 0 0 0 3px rgba(37, 99, 235, 0.12) !important;
    }

    /* DataFrames */
    .stDataFrame {
        border: 1px solid var(--dts-border);
        border-radius: 10px;
        overflow: hidden;
    }

    /* Headings */
    h1, h2, h3, h4 {
        color: var(--dts-navy) !important;
        letter-spacing: -0.015em;
    }
    </style>
    """,
    unsafe_allow_html=True,
)


# 5. Auto-Expand Left Sidebar on Hover & Auto-Collapse on Mouse Leave
if "ui_theme" not in st.session_state:
    st.session_state["ui_theme"] = "light"

is_dark = (
    st.session_state.get("ui_theme") == "dark"
    and st.session_state.get("active_portal") in ("Recruitment Workspace", "HR Manager Portal")
)

if is_dark:
    st.markdown(
        """
        <style>
        :root {
            --dts-bg: #0B1120 !important;
            --dts-surface: #111827 !important;
            --dts-sidebar: #0F172A !important;
            --dts-navy: #F8FAFC !important;
            --dts-primary-soft: rgba(37, 99, 235, 0.16) !important;
            --dts-border: #1E293B !important;
            --dts-text: #F1F5F9 !important;
            --dts-muted: #94A3B8 !important;
        }
        p, label, span { color: #F1F5F9; }
        .stButton > button:not([kind="primary"]):not([kind="primaryFormSubmit"]),
        .stDownloadButton > button,
        .stTextInput > div > div > input,
        .stNumberInput > div > div > input,
        .stSelectbox > div > div,
        .stTextArea > div > textarea {
            background: #1E293B !important;
            color: #F1F5F9 !important;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


# 6. Login UI (Recruitment Admin / HR Manager)
def _render_login_ui(portal_type: str):
    """Render a centered SaaS sign-in card for the selected portal."""
    st.markdown(
        """
        <style>
        [data-testid="stSidebar"],
        [data-testid="stExpandSidebarButton"],
        [data-testid="collapsedControl"] {
            display: none !important;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )

    is_hr = portal_type == "hr"
    badge_label = "CLIENT HR ACCESS" if is_hr else "CONSULTANCY WORKSPACE"
    title_text = "HR Manager Portal" if is_hr else "Recruitment Admin Workspace"
    subtitle_text = (
        "Review shortlisted talent, schedule interviews & approve final offers."
        if is_hr
        else "Manage job mandates, AI RAG screening, client pipelines & GST commissions."
    )
    placeholder_email = "hr@dentassure.com" if is_hr else "admin@dentassure.com"
    creds_dict = HR_CREDENTIALS if is_hr else RECRUITMENT_CREDENTIALS
    auth_key = "hr_authenticated" if is_hr else "recruitment_authenticated"
    user_key = "hr_email" if is_hr else "recruitment_email"

    _, center_col, _ = st.columns((1.05, 1.3, 1.05))
    with center_col:
        st.markdown("<div style='height: 24px;'></div>", unsafe_allow_html=True)
        st.markdown(
            f"""
            <div style="background: linear-gradient(135deg, #0F172A 0%, #1E3A8A 65%, #2563EB 100%);
                        padding: 1.5rem 1.75rem; border-radius: 14px 14px 0 0; color: #FFFFFF;">
                <span style="background: rgba(255,255,255,0.16); color: #DBEAFE; font-size: 0.7rem;
                             font-weight: 700; letter-spacing: 0.08em; padding: 3px 10px; border-radius: 999px;">
                    {badge_label}
                </span>
                <h2 style="margin: 10px 0 2px 0; font-size: 1.55rem; font-weight: 700; color: #FFFFFF !important;">
                    DentAssure Talent Solutions
                </h2>
                <p style="margin: 0; font-size: 0.9rem; color: #CBD5E1;">
                    {title_text} &mdash; {subtitle_text}
                </p>
            </div>
            """,
            unsafe_allow_html=True,
        )

        with st.form(f"login_form_{portal_type}"):
            username = st.text_input(
                "HR Email / Username" if is_hr else "Admin Email / Username",
                placeholder=placeholder_email,
            )
            password = st.text_input(
                "Password",
                type="password",
                placeholder="••••••••",
            )
            login_btn = st.form_submit_button(
                "🔐 Sign In to HR Portal"
                if is_hr
                else "🔐 Sign In to Recruitment Workspace",
                type="primary",
                use_container_width=True,
            )

            if login_btn:
                clean_user = username.strip().lower()
                if clean_user in creds_dict and creds_dict[clean_user] == password:
                    st.session_state[auth_key] = True
                    st.session_state[user_key] = clean_user
                    st.rerun()
                else:
                    st.error("Invalid credentials. Please check your username and password.")

        st.markdown("<div style='height: 6px;'></div>", unsafe_allow_html=True)
        nav_c1, nav_c2 = st.columns(2)
        if nav_c1.button(
            "🔄 Switch to Recruitment Login" if is_hr else "🔄 Switch to HR Login",
            use_container_width=True,
        ):
            st.session_state["active_portal"] = (
                "Recruitment Workspace" if is_hr else "HR Manager Portal"
            )
            st.rerun()
        if nav_c2.button("🌐 Open Careers Portal", use_container_width=True):
            st.session_state["active_portal"] = "Careers Portal"
            st.rerun()


def recruitment_login_page():
    _render_login_ui("recruitment")


def hr_login_page():
    _render_login_ui("hr")


# Direct Candidate Assessment Link (Isolated — No Sidebar / No Tab Switching)
if st.query_params.get("portal", "").lower() == "assessment":
    pg = st.navigation(
        [st.Page("pages/candidate_assessment.py", title="Candidate Assessment")],
        position="hidden",
    )
    pg.run()
    st.stop()


# 7. Portal State and Branded Sidebar Navigation
query_portal = st.query_params.get("portal", "").lower()
if "active_portal" not in st.session_state:
    st.session_state["active_portal"] = (
        "Careers Portal" if query_portal == "careers" else "Recruitment Workspace"
    )

portal_choice = st.session_state["active_portal"]

is_login_screen = (
    (
        portal_choice == "Recruitment Workspace"
        and not st.session_state["recruitment_authenticated"]
    )
    or (
        portal_choice == "HR Manager Portal"
        and not st.session_state["hr_authenticated"]
    )
)

PORTALS = ["Recruitment Workspace", "HR Manager Portal", "Careers Portal"]

if not is_login_screen:
    with st.sidebar:
        st.markdown(
            """
            <div style="background: linear-gradient(135deg, #0F172A 0%, #1E3A8A 100%);
                        padding: 0.95rem 1rem; border-radius: 10px; margin-bottom: 12px; color: #FFFFFF;">
                <div style="font-size: 0.68rem; font-weight: 700; letter-spacing: 0.08em;
                            color: #93C5FD; text-transform: uppercase;">
                    AI Recruitment Suite
                </div>
                <div style="font-size: 1.05rem; font-weight: 700; color: #FFFFFF; margin-top: 2px;">
                    DentAssure Talent Solutions
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        selected = st.radio(
            "Portal Switcher",
            PORTALS,
            index=PORTALS.index(portal_choice),
        )
        if selected != portal_choice:
            st.session_state["active_portal"] = selected
            st.rerun()

        if (
            portal_choice == "Recruitment Workspace"
            and st.session_state["recruitment_authenticated"]
        ):
            st.divider()
            st.radio(
                "Workspace Modules",
                [
                    "Job Applications",
                    "Post New Job",
                    "AI Resume Screening",
                    "Shortlist & Forward to HR",
                    "Application History",
                    "Commission Tracker",
                ],
                key="agency_nav",
            )
            st.divider()
            st.markdown(
                f"""
                <div style="background: #F1F5F9; padding: 8px 10px; border-radius: 8px;
                            font-size: 0.8rem; color: #334155; margin-bottom: 8px;">
                    👤 <strong>Admin</strong><br>
                    <span style="color: #64748B;">{st.session_state.get('recruitment_email', '')}</span>
                </div>
                """,
                unsafe_allow_html=True,
            )
            if st.button("🚪 Sign Out", key="recruitment_sign_out_btn", use_container_width=True):
                st.session_state["recruitment_authenticated"] = False
                st.rerun()

        elif (
            portal_choice == "HR Manager Portal"
            and st.session_state["hr_authenticated"]
        ):
            st.divider()
            st.radio(
                "HR Modules",
                [
                    "Candidate Pipeline",
                    "Assessments",
                ],
                key="hr_nav",
            )
            st.divider()
            st.markdown(
                f"""
                <div style="background: #F1F5F9; padding: 8px 10px; border-radius: 8px;
                            font-size: 0.8rem; color: #334155; margin-bottom: 8px;">
                    👔 <strong>HR Manager</strong><br>
                    <span style="color: #64748B;">{st.session_state.get('hr_email', '')}</span>
                </div>
                """,
                unsafe_allow_html=True,
            )
            if st.button("🚪 Sign Out", key="hr_sign_out_btn", use_container_width=True):
                st.session_state["hr_authenticated"] = False
                st.rerun()

if portal_choice == "Careers Portal":
    pg = st.navigation(
        [st.Page("pages/candidate_apply.py", title="Careers Portal")],
        position="hidden",
    )
    pg.run()
    st.stop()

elif portal_choice == "Recruitment Workspace":
    if not st.session_state["recruitment_authenticated"]:
        pg = st.navigation(
            [
                st.Page(
                    recruitment_login_page,
                    title="Recruitment Admin Login",
                )
            ],
            position="hidden",
        )
    else:
        pg = st.navigation(
            [
                st.Page(
                    "pages/academy_workspace.py",
                    title="Recruitment Workspace",
                )
            ],
            position="hidden",
        )
    pg.run()
    st.stop()

else:
    if not st.session_state["hr_authenticated"]:
        pg = st.navigation(
            [st.Page(hr_login_page, title="HR Manager Login")],
            position="hidden",
        )
    else:
        pg = st.navigation(
            [st.Page("pages/hr_portal.py", title="HR Manager Portal")],
            position="hidden",
        )
    pg.run()
    st.stop()