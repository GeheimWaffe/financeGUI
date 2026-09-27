import streamlit as st
import datetime
from dateutil.relativedelta import relativedelta
# Importez vos fonctions backend ici
from database import makesession
from functions import read_mouvements_df
from common import custom_label_month


def show_facts():
    """Formulaire dédié à l'affichage des faits marquants (Portage Streamlit)"""
    st.title("📊 Faits Marquants")
    st.divider()

    # 1. Initialisation des variables d'état (Session State)
    if 'current_month_facts' not in st.session_state:
        st.session_state.current_month_facts = datetime.date.today().replace(day=1)

    # 2. Définition des Callbacks pour la navigation
    def cb_previous_month():
        st.session_state.current_month_facts -= relativedelta(months=1)

    def cb_next_month():
        st.session_state.current_month_facts += relativedelta(months=1)

    # Zone de navigation (équivalent du header PySimpleGUI)
    st.markdown(custom_label_month(st.session_state.current_month_facts), unsafe_allow_html=True)

    col_prev, col_next, _ = st.columns([1, 1, 5])

    with col_prev:
        st.button("M-1️", icon="⏮️", on_click=cb_previous_month, width='stretch')

    with col_next:
        st.button("M+1", icon="⏭️", on_click=cb_next_month, width='stretch')

    st.divider()

    # 4. Récupération des données (Logique métier)
    # On récupère les données basées sur l'état actuel de session_state
    try:
        with makesession() as s:
            df = read_mouvements_df(
                s,
                ['Date', 'Label utilisateur', 'Fait marquant'],
                offset_size=100,
                month_filter=st.session_state.current_month_facts,
                faits_marquants=True
            )

        # 5. Affichage du tableau (équivalent sg.Table)
        if not df.empty:
            st.dataframe(
                df,
                width='stretch',
                hide_index=True,
                column_config={
                    "Date": st.column_config.DateColumn("Date", format="DD/MM/YYYY"),
                    "Fait marquant": st.column_config.TextColumn("Description du Fait Marquant")
                }
            )
        else:
            st.info(f"Aucun fait marquant enregistré pour le mois de {st.session_state.current_month_facts}.")

    except Exception as e:
        st.error(f"Erreur lors de la récupération des données : {e}")
