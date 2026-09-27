import streamlit as st
import pandas as pd
import altair as alt
from datetime import datetime, date, timedelta
from sqlalchemy import select, func
from database import makesession  # Repris de tes imports précédents
from datamodel import Job, Mouvement  # Adapte le nom du module si nécessaire
from finance_streamlit.common import PAGE_MAIN
from functions import read_jobs


def rollback_job(job_id: int):
    """Fonction qui gère la suppression/désactivation en cascade des mouvements d'un job."""
    try:
        with makesession() as session:
            # Récupération du Job
            job = session.scalar(select(Job).where(Job.job_id == job_id))

            if job:
                # Si ta relation contient cascade="all, delete-orphan",
                # supprimer le job supprimera automatiquement les mouvements liés en BDD.
                session.delete(job)

                # S'il ne faut PAS supprimer le job mais juste "désactiver" les mouvements :
                # (Décommente si tu as un attribut 'actif' ou similaire sur Mouvement)
                # session.execute(
                #     update(Mouvement).where(Mouvement.job_id == job_id).values(actif=False)
                # )

                session.flush()
                if not st.session_state.get('test_mode', False):
                    session.commit()
                return True
            return False
    except Exception as e:
        st.error(f"Erreur technique lors du rollback : {e}")
        return False


def view_log():
    st.title("📊 Historique et Logs des Jobs")

    # ==========================================
    # SECTION 2 : FILTRES & TABLE DES JOBS
    # ==========================================
    st.subheader("🔍 Exploration et Rollback des Jobs")

    # Initialisation des filtres temporels demandés
    col_d1, col_d2 = st.columns(2)
    with col_d1:
        start_date = st.date_input("Date de début", value=date.today() - timedelta(days=14))
    with col_d2:
        end_date = st.date_input("Date de fin", value=date.today())

    if start_date > end_date:
        st.error("Erreur : La date de début doit être antérieure à la date de fin.")
        return

    # Récupération des jobs dans la plage de dates choisie
    with makesession() as session:
        # Construction du DataFrame pour l'affichage
        df_jobs = read_jobs(session, start_date, end_date)

        col_mvt_valides = "Mouvements valides"
        col_mvt_invalides = "Mouvements invalides"

        # ==========================================
        # SECTION 1 : GRAPHIQUE DES 30 DERNIERS JOURS
        # ==========================================
    st.subheader("Graphe de l'activité")

    if len(df_jobs) > 0:
        df_graph = df_jobs.copy()

        # Graphique Altair pour un rendu propre et interactif
        chart = alt.Chart(df_graph).mark_bar(color="#4682B4").encode(
            x=alt.X(f"{Job.job_timestamp.name}:T", title="Date de l'exécution", axis=alt.Axis(format="%d %b")),
            y=alt.Y(f"{col_mvt_valides}:Q", title="Mouvements créés"),
            tooltip=[Job.job_timestamp.name, col_mvt_valides]
        ).properties(height=250)

        st.altair_chart(chart, width='stretch')
    else:
        st.info("Aucun mouvement généré par des jobs au cours des 30 derniers jours.")

    st.divider()

    # Affichage du DataFrame avec sélection de ligne (Single-choice)
    st.write("Sélectionnez un job pour accéder aux options de gestion :")

    selection = st.dataframe(
        df_jobs,
        width='stretch',
        hide_index=True,
        on_select="rerun",  # Permet de capter la sélection instantanément
        selection_mode="single-row"
    )

    # ==========================================
    # SECTION 3 : LOGIQUE DE SELECTION & ROLLBACK
    # ==========================================
    selected_rows = selection.get("selection", {}).get("rows", [])

    if selected_rows:
        # Récupération de l'index sélectionné
        selected_index = selected_rows[0]
        selected_job_id = int(df_jobs.iloc[selected_index][Job.job_id.name])
        selected_job_timestamp = df_jobs.iloc[selected_index][Job.job_timestamp.name]
        selected_job_type = df_jobs.iloc[selected_index][Job.job_key.name]
        selected_mvt_count = df_jobs.iloc[selected_index][col_mvt_valides]

        st.write("")  # Espacement

        # Zone d'action contextuelle
        with st.container(border=True):
            st.markdown(f"⚠️ **Job Sélectionné : ID {selected_job_id} ({selected_job_type})**")
            st.caption(f"Ce job contient **{selected_mvt_count}** mouvement(s) valides associé(s).")

            if st.button("⏪ Retour Arrière (Désactiver/Supprimer)", type="primary"):
                with st.spinner("Annulation du job en cours..."):
                    success = rollback_job(selected_job_id)

                    if success:
                        st.success(f"Le Job {selected_job_id} et ses {selected_mvt_count} mouvements ont été annulés.")
                        # On force le rafraîchissement pour mettre la table à jour
                        st.rerun()
                    else:
                        st.error("Échec de l'opération de Retour Arrière.")

            if st.button("Voir les Mouvements"):
                selected_job = Job(job_id=selected_job_id, job_timestamp=selected_job_timestamp, job_key=selected_job_type)
                # if not present in the dictionary, add it
                if str(selected_job) not in st.session_state.job_dict:
                    st.session_state.job_dict[str(selected_job)] = selected_job.job_id

                # then set the global filter on it
                st.session_state.global_filters["job"] = str(selected_job)

                # then choose the movement page
                st.session_state.page = PAGE_MAIN

                # rerun
                st.rerun()

    else:
        st.caption("💡 Cliquez sur une ligne du tableau pour activer l'option de Retour Arrière.")
