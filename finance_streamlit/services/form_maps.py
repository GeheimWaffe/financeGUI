import streamlit as st
import pandas as pd
from sqlalchemy import select
from datamodel import MapCategorie
from finance_streamlit.common import log_success, log_failure
from functions import find_active_maps, read_mouvements_df, read_categories, insert_map, update_maps


def manage_maps(session):
    st.title("📑️ Configuration des Maps")

    # Display
    if not 'log' in st.session_state:
        st.session_state.log = []

    if 'label_mouvement' in st.session_state:
        selected_label = st.session_state.label_mouvement
    else:
        selected_label = ''

    c1, c2, c3 = st.columns([6, 2, 1])
    with c1:
        sort_order = st.selectbox("Ordre de tri", options=['keyword', 'Catégorie'])
    with c2:
        search_term = st.text_input("Filtre par mot-clé", value=selected_label)
    with c3:
        st.space()
        actif = st.toggle("Records actifs", value=True)

    # 1. Chargement des données
    if sort_order == 'keyword':
        df_current = pd.read_sql(
            select(MapCategorie).where(MapCategorie.inactif != actif).where(
                MapCategorie.keyword.contains(search_term)).order_by(MapCategorie.keyword),
            session.connection())
    else:
        df_current = pd.read_sql(
            select(MapCategorie).where(MapCategorie.inactif != actif).where(
                MapCategorie.keyword.contains(search_term)).order_by(MapCategorie.categorie),
            session.connection())

    # Catégories
    categories = read_categories(session)
    cat_list = [c.categorie for c in categories]

    # 2. L'éditeur de données
    # On bloque la modification de 'compte' et 'compte_minuscule' pour les lignes existantes
    edited_result = st.data_editor(
        df_current,
        key="editor_maps",
        num_rows="dynamic",
        width='stretch',
        hide_index=True,
        column_config={
            MapCategorie.keyword.name: st.column_config.TextColumn(
                "Mot-Clé (Clé)",
                required=True,
            ),
            MapCategorie.categorie.name: st.column_config.SelectboxColumn(
                "Catégorie",
                required=True,
                options=cat_list
            ),
            MapCategorie.declarant.name: st.column_config.TextColumn(
                "Déclarant"
            ),
            MapCategorie.organisme.name: st.column_config.TextColumn(
                "Organisme"
            ),
            MapCategorie.monthshift.name: st.column_config.NumberColumn(
                "Monthly Shift",
                min_value=-12,
                max_value=12
            ),
            MapCategorie.employeur.name: st.column_config.TextColumn(
                "Employeur"
            ),
            MapCategorie.inactif.name: st.column_config.CheckboxColumn(
                "Inactif"
            )
        }
    )

    # 3. Logique de sauvegarde
    if st.button("Enregistrer les modifications", type="primary"):
        state = st.session_state.editor_maps

        try:
            # --- AJOUTS (Ici on récupère bien le minuscule saisi) ---
            added = state.get("added_rows", [])
            if len(added) > 0:
                log_success(f"🔍 {len(state.get('added_rows', []))} nouvelles lignes créées. Analyse... ")
                objectstring, number_of_conflicts = insert_map(session, added)

                if number_of_conflicts == 0:
                    log_success(f"Map Categorie créée : {objectstring}")
                else:
                    log_failure(f"the map {objectstring} is in conflict with {number_of_conflicts} other maps")

            # --- MODIFICATIONS (Seuls le groupe et l'ordre seront mis à jour) ---
            updated = state.get("edited_rows", {})
            if len(updated) > 0:
                log_success(f"🔍{len(state.get('edited_rows', []))} lignes mises à jour. Analyse...")

                # ------ MODIFICATIONS
                updated_dict = {}
                for index_pos, updates in state.get("edited_rows", {}).items():
                    nom_pk = df_current.iloc[index_pos][MapCategorie.keyword.name]
                    updated_dict[nom_pk] = updates

                results = update_maps(session, updated_dict)

                for res in results:
                    if res.success:
                        cible = res.keyword_id
                        log_success(f"Map '{cible}' updated")
                    elif res.reason == "conflict_active_maps":
                        conflits = ", ".join(res.conflicting_keywords)
                        log_failure(
                            f"The map {res.keyword_id} is conflicting with others. maps found : {conflits}"
                        )
                    else:
                        detail = f" ({res.reason})" if res.reason else ""
                        log_failure(f"Update failed for map {res.keyword_id}{detail}.")

            st.rerun()

        except Exception as e:
            session.rollback()
            st.error(f"Erreur : {e}")

    if st.button("Test the map", type='secondary'):
        mvts = read_mouvements_df(session, view=['index', 'Description', 'Catégorie', 'Solde', 'Date', 'Mois'],
                                  offset_size=20, offset=0, search_filter=search_term, sort_column='Date',
                                  sort_order='desc')
        mvts = mvts.loc[mvts['Solde'] != 0]
        if len(mvts) > 0:
            st.dataframe(mvts, width='stretch', hide_index=True)
        else:
            st.error("Pas de mouvements trouvés pour ce filtre")
