import streamlit as st
import pandas as pd
from sqlalchemy import select
from datamodel import Categorie
from finance_streamlit.common import log_success, log_detailed_error, log_failure
from functions import read_mouvements_df, update_categories, insert_categories


def manage_categories(session):
    st.title("🗂️ Configuration des Catégories")

    sort_order = st.selectbox("Ordre de tri", options=['Nom', 'Groupe'])

    # 1. Chargement des données
    if sort_order == 'Nom':
        df_current = pd.read_sql(select(Categorie).order_by(Categorie.categorie), session.connection())
    else:
        df_current = pd.read_sql(select(Categorie).order_by(Categorie.categorie_groupe), session.connection())

    # 2. L'éditeur de données
    # On bloque la modification de 'compte' et 'compte_minuscule' pour les lignes existantes
    st.data_editor(
        df_current,
        key="editor_categories",
        num_rows="dynamic",
        width='stretch',
        hide_index=True,
        column_config={
            Categorie.categorie.name: st.column_config.TextColumn(
                "Nom de la catégorie (Clé)",
                required=True,
            ),
            Categorie.categorie_groupe.name: st.column_config.TextColumn(
                "Groupe",
                required=True,
            ),
            Categorie.categorie_order.name: st.column_config.NumberColumn(
                "Ordre",
                min_value=1,
                max_value=5,
                required=True
            ),
            Categorie.provision_type.name: st.column_config.TextColumn(
                "Type de Provision"
            )
        }
    )
    # 3. Logique de sauvegarde
    if st.button("Enregistrer les modifications", type="primary"):
        state = st.session_state.editor_categories
        #--- RECUPÉRATION des ajouts ou modifications
        #------ AJOUTS
        new_categories = [row[Categorie.categorie.name] for row in state.get("added_rows", [])]

        # ------ MODIFICATIONS
        updated_dict = {}
        for index_pos, updates in state.get("edited_rows", {}).items():
            nom_pk = df_current.iloc[index_pos][Categorie.categorie.name]
            updated_dict[nom_pk] = updates

        #--- OPERATIONS EN BASE
        try:
            impacted_records = insert_categories(session, state.get("added_rows", []),
                                                 not st.session_state.test_mode)
            log_success(f"Catégories {'.'.join(new_categories)} créées, {impacted_records} au total")
        except Exception as e:
            log_detailed_error("Erreur au moment de l'insertion de nouvelles catégories", e, True)
            log_failure(f"Erreur en tentant de mettre à jour les catégories {'.'.join(new_categories)}")


        # Application des modifications
        try:
            impacted_records = update_categories(session, updated_dict, not st.session_state.test_mode)
            log_success(f"Catégories {'.'.join(updated_dict.keys())} mises à jour, {impacted_records} au total")
        except Exception as e:
            log_detailed_error('Erreur au moment des mises à jour de catégorie', e, True)
            log_failure(f"Erreur en tentant de mettre à jour les catégories {'.'.join(updated_dict.keys())}")

        # Update
        st.rerun()

    # --- CHECK IF CATEGORY HAS TRANSACTIONS
    category = st.selectbox("Test a category", options=df_current[Categorie.categorie.name].tolist(), index=None)
    if category:
        mvts = read_mouvements_df(session, view=['index', 'Description', 'Catégorie', 'Solde', 'Date', 'Mois'],
                                  offset_size=20, offset=0, category_filter=category, sort_column='Date',
                                  sort_order='desc')
        if len(mvts) > 0:
            st.dataframe(mvts, width='stretch', hide_index=True)
        else:
            st.error("Pas de mouvements trouvés pour ce filtre")
