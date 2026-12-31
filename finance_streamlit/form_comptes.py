import streamlit as st
import pandas as pd
from sqlalchemy import select
from datamodel import Compte
from finance_streamlit.common import log_success, log_failure, log_detailed_error
from functions import read_type_comptes, insert_comptes, update_categories, update_comptes


def manage_comptes(session):
    st.title("🏦 Configuration des Comptes")

    #1. Récupération du référentiel
    type_comptes = read_type_comptes(session)

    # 1. Chargement des données
    df_current = pd.read_sql(select(Compte).order_by(Compte.compte), session.connection())

    # 2. L'éditeur de données
    # On bloque la modification de 'compte' et 'compte_minuscule' pour les lignes existantes
    edited_result = st.data_editor(
        df_current,
        key="editor_comptes",
        num_rows="dynamic",
        width='stretch',
        hide_index=True,
        column_config={
            Compte.compte.name : st.column_config.TextColumn(
                "Nom du Compte (Clé)",
                required=True,
            ),
            Compte.compte_minuscule.name: st.column_config.TextColumn(
                "Nom Minuscule",
                required=True,
            ),
            Compte.compte_type.name : st.column_config.SelectboxColumn(
                "Type",
                options=type_comptes,
                required=True
            ),
            Compte.compte_actif.name: st.column_config.CheckboxColumn("Actif", default=True)
        }
    )

    # 3. Logique de sauvegarde
    if st.button("Enregistrer les modifications", type="primary"):
        state = st.session_state.editor_comptes
        # ------ AJOUTS
        new_comptes = [row[Compte.compte.name] for row in state.get("added_rows", [])]

        # ------ MODIFICATIONS
        updated_dict = {}
        for index_pos, updates in state.get("edited_rows", {}).items():
            nom_pk = df_current.iloc[index_pos][Compte.compte.name]
            updated_dict[nom_pk] = updates

        # --- OPERATIONS EN BASE
        try:
            impacted_records = insert_comptes(session, state.get("added_rows", []),
                                                 not st.session_state.test_mode)
            log_success(f"Comptes {'.'.join(new_comptes)} créées, {impacted_records} au total")
        except Exception as e:
            log_detailed_error("Erreur au moment de l'insertion de nouveaux comptes", e, True)
            log_failure(f"Erreur en tentant de mettre à jour les comptes {'.'.join(new_comptes)}")

        # Application des modifications
        try:
            impacted_records = update_comptes(session, updated_dict, not st.session_state.test_mode)
            log_success(f"Comptes {'.'.join(updated_dict.keys())} mises à jour, {impacted_records} au total")
        except Exception as e:
            log_detailed_error('Erreur au moment des mises à jour de compte', e, True)
            log_failure(f"Erreur en tentant de mettre à jour les comptes {'.'.join(updated_dict.keys())}")

        # Actualisation
        st.rerun()
