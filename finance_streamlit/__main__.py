import streamlit as st
import sys
import os

# Récupère le chemin du dossier parent (FinanceGUI)
parent_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))

# L'ajoute au chemin de recherche de Python s'il n'y est pas déjà
if parent_dir not in sys.path:
    sys.path.insert(0, parent_dir)

from finance_streamlit.common import PAGE_MAIN, PAGE_DASHBOARD, PAGE_MONTHLY_PROVISIONS, PAGE_YEARLY_PROVISIONS, \
    PAGE_SALARIES, PAGE_PATTERN_CHECK, PAGE_MAPS, PAGE_FACTS, PAGE_COMPTES, PAGE_CATEGORIES, PAGE_JOBS, PAGE_IMPOTS, \
    PAGE_NEW_TRANSACTION, PAGE_EDIT_TRANSACTION, PAGE_NEW_PROVISION, PAGE_LINK, PAGE_REFUND, PAGE_ERROR_LOG, \
    render_error_log, PAGE_IMPORT_JOBS

from database import makesession
from finance_streamlit.form_jobs import view_log
from finance_streamlit.form_comptes import manage_comptes
from finance_streamlit.form_categories import manage_categories
from finance_streamlit.form_facts import show_facts
from finance_streamlit.form_refund_tracker import show_refund_tracker
from finance_streamlit.services.form_maps import manage_maps
from finance_streamlit.remove_commit.form_monthly_provisions import show_monthly_provisions
from finance_streamlit.form_pattern_check import show_pattern_check
from finance_streamlit.form_yearly_provisions import show_yearly_provisions
from finance_streamlit.form_dashboard import show_dashboard
from finance_streamlit.form_link import manage_links
from finance_streamlit.form_salaires import render_salaires_page
from finance_streamlit.form_import import render_import_interface
from form_main import show_main_form
from form_crud_transaction import edit_transaction
from form_crud_provision import create_provision
from finance_streamlit.remove_commit.form_impots import view_gestion_impots

# --- FILTRES
if 'global_filters' not in st.session_state:
    st.session_state.global_filters = {"label_filter": None,
                                       "is_depense": True,
                                       "is_courant": False,
                                       "category": None,
                                       "compte": None,
                                       "reference": None,
                                       "job": None,
                                       "reimbursable": False,
                                       "affectable": False,
                                       "deactivated": False,
                                       "empty_transactions": False,
                                       "current_month": None,
                                       "refund_filter": None}

# --- NAVIGATION PRINCIPALE ---
if 'page' not in st.session_state:
    st.session_state.page = PAGE_MAIN
if 'log' not in st.session_state:
    st.session_state.log = []
if 'error_log' not in st.session_state:
    st.session_state.error_log = []
    # generate_fake_log()
if 'previous_page' not in st.session_state:
    st.session_state.previous_page = ''

# --- CONFIGURATION ET STYLE ---
st.set_page_config(page_title="Finance Interface", layout="wide")

# --- BARRE DE MENUS DE GAUCHE - ACTIONS GENERALES ---
with st.sidebar:
    st.title('💰 Finance App')
    st.markdown('---')
    nb_errors = len(st.session_state.error_log)
    if nb_errors > 0:
        st.markdown(
            f"""
                <div style="display: flex; justify-content: space-between; align-items: center; padding: 4px 8px; background-color: #ff4b4b22; border-radius: 6px; border: 1px solid #ff4b4b; margin-bottom: 12px;">
                    <span style="font-size: 13px; font-weight: 500; color: #ff4b4b;">Système</span>
                    <span style="background-color: #ff4b4b; color: white; border-radius: 10px; padding: 2px 8px; font-size: 11px; font-weight: bold;">
                        ⚠️ {nb_errors} erreur{'s' if nb_errors > 1 else ''}
                    </span>
                </div>
                """,
            unsafe_allow_html=True
        )
    else:
        st.markdown(
            """
            <div style="display: flex; justify-content: space-between; align-items: center; padding: 4px 8px; background-color: #21c35422; border-radius: 6px; border: 1px solid #21c354; margin-bottom: 12px;">
                <span style="font-size: 13px; font-weight: 500; color: #21c354;">Système</span>
                <span style="color: #21c354; font-size: 12px;">OK 🟢</span>
            </div>
            """,
            unsafe_allow_html=True
        )

    st.divider()

    st.markdown(
        """
        <style>
        /* Style clair & chic des boutons de la sidebar */
        section[data-testid="stSidebar"] div.stButton > button {
            justify-content: flex-start !important;
            text-align: left !important;
            /* Dégradé doux ivoire / albâtre */
            background: linear-gradient(145deg, #ffffff 0%, #f4f3ef 100%) !important;
            /* Texte et icônes anthracite noble */
            color: #2b2d42 !important;
            border: 1px solid #e2dfd7 !important;
            border-radius: 10px !important;
            padding: 0.65rem 1rem !important;
            font-weight: 500 !important;
            /* Effet de relief feutré (ombre portée + rehaut clair) */
            box-shadow: 0px 3px 8px rgba(0, 0, 0, 0.05), inset 0px 1px 0px rgba(255, 255, 255, 0.8) !important;
            transition: all 0.25s ease-in-out !important;
        }

        /* Alignement parfait du contenu interne */
        section[data-testid="stSidebar"] div.stButton > button > div {
            justify-content: flex-start !important;
            width: 100% !important;
        }

        section[data-testid="stSidebar"] div.stButton > button p {
            text-align: left !important;
            color: #2b2d42 !important;
            font-size: 0.95rem !important;
        }

        /* Effet au survol (Hover) : Effet 'soie & or' et élévation délicate */
        section[data-testid="stSidebar"] div.stButton > button:hover {
            background: linear-gradient(145deg, #ffffff 0%, #fdfbf7 100%) !important;
            border-color: #c5a059 !important; /* Liseré or chaud */
            color: #1a1a1a !important;
            box-shadow: 0px 6px 15px rgba(197, 160, 89, 0.2), inset 0px 1px 0px rgba(255, 255, 255, 1) !important;
            transform: translateY(-2px) !important;
        }

        /* Effet lors du clic (Active) : Sensation de pression réelle */
        section[data-testid="stSidebar"] div.stButton > button:active {
            transform: translateY(0px) !important;
            box-shadow: inset 0px 2px 5px rgba(0, 0, 0, 0.1) !important;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )
    # Menu de navigation principal
    if st.button(PAGE_DASHBOARD, icon="📊", width='stretch'):
        st.session_state.page = PAGE_DASHBOARD

    if st.button(PAGE_IMPORT_JOBS, icon="📥", width='stretch'):
        st.session_state.page = PAGE_IMPORT_JOBS

    if st.button(PAGE_MAIN, icon="🏠", width='stretch'):
        st.session_state.page = PAGE_MAIN

    if st.button(PAGE_MONTHLY_PROVISIONS,icon="📈", width='stretch'):
        st.session_state.page = PAGE_MONTHLY_PROVISIONS

    if st.button(PAGE_YEARLY_PROVISIONS, icon="🎯", width='stretch'):
        st.session_state.page = PAGE_YEARLY_PROVISIONS

    if st.button(PAGE_REFUND, icon="🔄", width='stretch'):
        st.session_state.page = PAGE_REFUND

    if st.button(PAGE_SALARIES, icon="💰", width='stretch'):
        st.session_state.page = PAGE_SALARIES

    if st.button(PAGE_IMPOTS, icon="🏛️", width='stretch'):
        st.session_state.page = PAGE_IMPOTS

    if st.button(PAGE_MAPS, icon="🗺️", width='stretch'):
        st.session_state.page = PAGE_MAPS

    if st.button(PAGE_FACTS, icon="📌", width='stretch'):
        st.session_state.page = PAGE_FACTS

    if st.button(PAGE_COMPTES, icon="💳",  width='stretch'):
        st.session_state.page = PAGE_COMPTES

    if st.button(PAGE_CATEGORIES, icon="🏷️", width='stretch'):
        st.session_state.page = PAGE_CATEGORIES

    if st.button(PAGE_JOBS, icon="⚙️", width='stretch'):
        st.session_state.page = PAGE_JOBS

    # Dynamic error labeling
    error_label = f"Error Log ({nb_errors})" if nb_errors > 0 else "Error Log"

    if st.button(error_label,icon = "⚠️", width='stretch'):
        st.session_state.page = PAGE_ERROR_LOG

    st.divider()

    # Test mode
    testmode = st.toggle("Test Mode", value=False)
    st.session_state.test_mode = testmode

    st.divider()

    if st.session_state.test_mode:
        st.write(st.session_state.global_filters)

# --- ROUTAGE ---
if st.session_state.page == PAGE_MAIN:
    show_main_form()
if st.session_state.page == PAGE_DASHBOARD:
    show_dashboard()
if st.session_state.page == PAGE_MONTHLY_PROVISIONS:
    show_monthly_provisions()
if st.session_state.page == PAGE_YEARLY_PROVISIONS:
    show_yearly_provisions()
if st.session_state.page == PAGE_SALARIES:
    with makesession() as session:
        render_salaires_page(session)
if st.session_state.page == PAGE_PATTERN_CHECK:
    show_pattern_check()
if st.session_state.page == PAGE_MAPS:
    with makesession() as s:
        manage_maps(s)
if st.session_state.page == PAGE_FACTS:
    show_facts()
if st.session_state.page == PAGE_COMPTES:
    with makesession() as session:
        manage_comptes(session)
if st.session_state.page == PAGE_CATEGORIES:
    with makesession() as session:
        manage_categories(session)
if st.session_state.page == PAGE_NEW_TRANSACTION:
    edit_transaction(is_new=True)
if st.session_state.page == PAGE_EDIT_TRANSACTION:
    edit_transaction(is_new=False)
if st.session_state.page == PAGE_NEW_PROVISION:
    create_provision(True)
if st.session_state.page == PAGE_LINK:
    manage_links()
if st.session_state.page == PAGE_JOBS:
    view_log()
if st.session_state.page == PAGE_IMPOTS:
    view_gestion_impots()
if st.session_state.page == PAGE_REFUND:
    with makesession() as session:
        show_refund_tracker(session)
if st.session_state.page == PAGE_ERROR_LOG:
    render_error_log()
if st.session_state.page == PAGE_IMPORT_JOBS:
    with makesession() as s:
        render_import_interface(s)

#--------------------------------------
# SECTION STANDARD : AFFICHAGE DES LOGS
#--------------------------------------
# Affichage du log
st.divider()
if len(st.session_state.log) > 0:
    with st.status("Opérations réalisées en base    : ", expanded=True):
        for l in st.session_state.log:
            st.write(l)


