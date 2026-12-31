import streamlit as st
import sys
import os
import pandas as pd
import numpy as np
from datetime import date, timedelta

from datamodel import Mouvement, Job
from finance_streamlit.common import cb_set_filter, log_success, PAGE_NEW_TRANSACTION, PAGE_MAIN, PAGE_EDIT_TRANSACTION, \
    log_failure, log_detailed_error, get_job_label_list
from functions import read_mouvements_df, read_soldes, read_type_comptes, read_categories, read_comptes, \
    get_numeros_reference, get_jobs, deactivate_mouvement, read_transaction, insert_mouvement, \
    update_mouvements, get_balances, cleanup_mouvements

# Récupère le chemin du dossier parent (FinanceGUI)
parent_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))

# L'ajoute au chemin de recherche de Python s'il n'y est pas déjà
if parent_dir not in sys.path:
    sys.path.insert(0, parent_dir)

from database import makesession

# Colonnes à voir dans le formulaire
view_columns = ["index", "Label utilisateur",
                "Catégorie", "Compte", "Date", "Mois", "Solde", "Numéro de référence", "Taux remboursement",
                Mouvement.economie.name]

# ELEMENTS DU SESSION STATE
st_categorie = 'new_categorie'
st_compte = 'new_compte'
st_mois = 'new_mois'
st_ref = 'new_ref'
st_filters = 'filters'
st_label_filter = 'main_widget_label'
st_empty_transactions = 'main_widget_empty'
st_categorie_filter = 'main_widget_categorie'
st_compte_filter = 'main_widget_compte'
st_ref_filter = 'main_widget_ref'
st_job_filter = 'main_widget_job'
st_reimbursable_filter = 'main_widget_reimbursable'
st_affectable_filter = 'main_widget_affectable'
st_economy_filter = 'main_widget_economy'
st_deactivated_filter = 'main_widget_deactivated'
st_mois_filter = 'main_widget_mois'


def color_sur_valeur(val):
    color = 'red' if val < 0 else 'green'
    return f'color: {color}'


def cb_cleanup_labels(impacted_pks: list, to_suppress: str):
    with makesession() as session:
        try:
            cleanup_mouvements(session, impacted_pks, to_suppress)
            log_success(f"{len(impacted_pks)} cleaned up")
        except Exception as e:
            log_failure("Cleanup operation failed")
            log_detailed_error(f"attempt to remove the pattern '{to_suppress}' from {len(impacted_pks)} mouvements", e,
                               False)


def cb_new_transaction():
    st.session_state.previous_page = PAGE_MAIN
    st.session_state.page = PAGE_NEW_TRANSACTION


def cb_edit_transaction():
    if not st.session_state.index_mouvement is None:
        st.session_state.previous_page = PAGE_MAIN
        st.session_state.page = PAGE_EDIT_TRANSACTION


def cb_new_keyword():
    st.session_state.page = 'Maps'


def cb_link():
    st.session_state.page = 'Link'


def cb_invert_transaction():
    if not st.session_state.index_mouvement is None:
        with makesession() as session:
            existing = read_transaction(session, st.session_state.index_mouvement)
            inverted = existing.get_inverted()
            insert_mouvement(session, inverted)
            log_success(f"Transaction {existing} inverted !")


def cb_deactivate_transactions(pks_to_update: list[int]):
    # deactivate the transactions
    with makesession() as s:
        deactivate_mouvement(s, pks_to_update)
    log_success(f"Désactivation de {len(pks_to_update)} transactions")


def ajouter_colonne_nature_economie(
        df: pd.DataFrame,
        col_economie: str,
        col_nouvelle: str = "Economie ?",
        icone_transaction: str = "🪙",
) -> pd.DataFrame:
    """Ajoute une colonne visuelle d'indicateur d'économie dans un DataFrame et supprime l'originale.

    Cette fonction évalue la valeur de la colonne source (de type chaîne) :
    si elle contient la valeur 'true' (sensible à la casse), l'icône fournie est appliquée.
    Dans le cas contraire, un espace vide (" ") est assigné. La colonne d'origine est
    ensuite retirée du DataFrame.

    :param df: Le DataFrame Pandas contenant les données bancaires.
    :param col_economie: Le nom de la colonne d'origine à évaluer (ex: 'economie').
    :param col_nouvelle: Le nom de la nouvelle colonne visuelle. Par défaut "Economie ?".
    :param icone_transaction: Le symbole ou symbole Unicode à afficher. Par défaut "🪙".
    :return: Le DataFrame modifié avec la nouvelle colonne et sans l'ancienne.
    :rtype: pd.DataFrame
    """
    if col_economie not in df.columns:
        return df

    # Transformation vectorisée avec np.where (ou str.lower() pour être tolérant)
    # Si la valeur vaut 'true', on insère l'icône, sinon un espace vide
    is_true = df[col_economie].astype(str).str.lower() == "true"
    valeurs = is_true.map({True: icone_transaction, False: " "})

    # Insertion en 3ème position (index 2)
    df.insert(loc=2, column=col_nouvelle, value=valeurs)

    # Suppression de la colonne d'origine
    df = df.drop(columns=[col_economie])

    return df


def ajouter_colonne_nature_flux(
        df: pd.DataFrame,
        col_compte: str,
        col_categorie: str,
        col_economie: str,
        col_nouvelle: str = "nature",
        icone_transaction: str = "💳",
        icone_virement: str = "↔️",
        icone_provision: str = "🏦",
        icone_economie: str = "🪙"
) -> pd.DataFrame:
    """Ajoute une colonne d'icônes à un DataFrame selon la présence d'un compte.

    Parameters
    ----------
    df : pd.DataFrame
        Le DataFrame source.
    col_compte : str
        Nom de la colonne contenant le compte.
    col_nouvelle : str
        Nom de la nouvelle colonne d'icônes à créer.
    icone_transaction : str
        Symbole si le compte est renseigné (transaction).
    icone_virement : str
        Symbole si le compte est vide/NaN (virement/déplacement).

    Returns
    -------
    pd.DataFrame
        Le DataFrame enrichi de sa colonne visuelle.
    """
    """Ajoute une colonne d'icônes en 2ème position selon la présence du compte et de la catégorie.

        Logique :
        - Compte vide -> Provision
        - Compte présent & Catégorie vide -> Virement
        - Compte présent & Catégorie présente -> Transaction
        """
    df_result = df.copy()

    # Détection des présences (non nul et non chaîne vide)
    compte_present = (
            df_result[col_compte].notna() & (df_result[col_compte] != "")
    )
    categorie_presente = (
            df_result[col_categorie].notna() & (df_result[col_categorie] != "")
    )

    # Conditions dans l'ordre de priorité
    conditions = [
        ~compte_present,  # 1. Compte vide
        compte_present & ~categorie_presente,  # 2. Compte présent, catégorie vide
        compte_present & categorie_presente,  # 3. Les deux présentés
    ]

    choix = [
        icone_provision,
        icone_virement,
        icone_transaction,
    ]

    valeurs = np.select(conditions, choix, default=icone_virement)

    # Transformation vectorisée avec np.where (ou str.lower() pour être tolérant)
    # Si la valeur vaut 'true', on insère l'icône, sinon un espace vide
    is_true = df[col_economie].astype(str).str.lower() == "true"
    valeurs2 = is_true.map({True: icone_economie, False: " "})

    valeurfinale = valeurs + valeurs2

    # Insertion en 2ème position (index 1)
    df_result.insert(loc=1, column=col_nouvelle, value=valeurfinale)

    return df_result


def cb_mass_update(pks_to_update: list[int]):
    # Récupération des attributs
    # On collecte les valeurs
    mvt_key_values = {}
    mvt_key_values[Mouvement.compte.key] = st.session_state[st_compte]
    mvt_key_values[Mouvement.categorie.key] = st.session_state[st_categorie]
    mvt_key_values[Mouvement.mois.key] = st.session_state[st_mois]
    mvt_key_values[Mouvement.no_de_reference.key] = st.session_state[st_ref]

    # Remove the empty keys
    empty_keys = [k for k in mvt_key_values.keys() if mvt_key_values[k] is None]
    for k in empty_keys:
        mvt_key_values.pop(k)

    # mise à jour
    with makesession() as s:
        try:
            results = update_mouvements(s, pks_to_update, mvt_key_values, not st.session_state.test_mode)
            for i, r in enumerate(results):
                log_success(f"Update N°{i + 1} : {r}")
        except Exception as e:
            log_failure(str(e))
            log_detailed_error(f'Attempt to bulk edit transactions', e, False)


def show_main_form():
    # --- INITIALISATION DE L'ÉTAT (SESSION STATE) ---
    if 'offset' not in st.session_state:
        st.session_state.offset = 0
    if 'offset_size' not in st.session_state:
        st.session_state.offset_size = 20

    st.session_state[st_label_filter] = st.session_state.global_filters['label_filter']
    st.session_state[st_empty_transactions] = st.session_state.global_filters['empty_transactions']
    st.session_state[st_categorie_filter] = st.session_state.global_filters['category']
    st.session_state[st_compte_filter] = st.session_state.global_filters['compte']
    st.session_state[st_ref_filter] = st.session_state.global_filters['reference']
    st.session_state[st_job_filter] = st.session_state.global_filters['job']
    st.session_state[st_reimbursable_filter] = st.session_state.global_filters['reimbursable']
    st.session_state[st_affectable_filter] = st.session_state.global_filters['affectable']
    st.session_state[st_economy_filter] = st.session_state.global_filters['is_courant']
    st.session_state[st_deactivated_filter] = st.session_state.global_filters['deactivated']
    st.session_state[st_mois_filter] = st.session_state.global_filters['current_month']

    # Type de comptes
    with makesession() as s:
        type_comptes = read_type_comptes(s)
        default_index = type_comptes.index('Courant')
        categories = read_categories(s)
        cat_list = [c.categorie for c in categories]
        comptes = read_comptes(s)
        compte_list = [c.compte for c in comptes]
        # Numéros de référence
        st.session_state.nos_ref = get_numeros_reference(s)
        # Jobs
        if 'job_dict' not in st.session_state:
            jobs = get_jobs(s, 20)
            j: Job
            st.session_state.job_dict = {str(j): j.job_id for j in jobs}

    # --- PAGE : Main ---
    # En-tête avec titre à gauche et bouton Corbeille en haut à droite
    header_col1, header_col2 = st.columns([4, 1])
    with header_col1:
        st.subheader("Mes transactions financières")
    with header_col2:
        # Alignement vertical léger et bouton Corbeille 🗑️
        show_trash = st.button("🗑️ Corbeille", width='stretch', key="btn_trash_view")
        if show_trash:
            st.session_state.global_filters['deactivated'] = not st.session_state.global_filters['deactivated']

    # --- BARRE DE RECHERCHE
    search_term = st.text_input("🔍", placeholder="Rechercher une transaction...", label_visibility='hidden',
                                key=st_label_filter,
                                on_change=cb_set_filter, args=('label_filter', st_label_filter))
    empty_cats = st.toggle("Transactions non-catégorisées", value=False, key=st_empty_transactions,
                           on_change=cb_set_filter, args=('empty_transactions', st_empty_transactions))

    # --- ZONE DE FILTRES ---
    with st.expander("🔍 Autres Filtres et Recherche", expanded=False):
        f_col1, f_col2, f_col3, f_col4 = st.columns([2, 2, 2, 3])

        with f_col1:
            cat_filter = st.selectbox("Catégorie", cat_list, index=None, key=st_categorie_filter,
                                      on_change=cb_set_filter, args=('category', st_categorie_filter))
            date_from = st.date_input("Date", value=None)

        with f_col2:
            compte_filter = st.selectbox("Compte", compte_list, index=None, key=st_compte_filter,
                                         on_change=cb_set_filter, args=('compte', st_compte_filter))
            month_filter = st.date_input("Mois", key=st_mois_filter, on_change=cb_set_filter, args=('current_month', st_mois_filter))

        with f_col3:
            tag_filter = st.selectbox("Réf.", st.session_state.nos_ref, index=None, key=st_ref_filter,
                                      on_change=cb_set_filter, args=('reference', st_ref_filter))
            amount_filter = st.number_input("Montant", step=0.01)
            economy = st.toggle("Economy Mode", value=False, key=st_economy_filter,
                                on_change=cb_set_filter, args=('is_courant', st_economy_filter))

        with f_col4:
            job_filter = st.selectbox("Job", get_job_label_list(), index=None, key=st_job_filter,
                                      on_change=cb_set_filter, args=('job', st_job_filter))
            st.toggle("Deactivated Transactions", value=False, key=st_deactivated_filter,
                      on_change=cb_set_filter, args=('deactivated', st_deactivated_filter))

    # --- ZONE DE BILANS ---
    with st.expander("Soldes", expanded=False):
        st.text('Balances')
        st.space()
        with makesession() as s:
            balances = get_balances(s, date.today() - timedelta(weeks=12))

        st.dataframe(data=balances, hide_index=True)

    st.divider()

    # --- CORPS PRINCIPAL ---
    col_trn, col_actions = st.columns([9, 1])

    with col_trn:
        # Container pour la table des mouvements
        st.subheader(
            "🗑️ Contenu de la corbeille" if st.session_state.global_filters['deactivated'] else "Mouvements Actifs")
        mouvements_container = st.container()

        # Pagination
        p1, p2, p3 = st.columns([1, 1, 1])
        with p1:
            st.space()
            if st.button("⬅Précédent", width='stretch'):
                if st.session_state.offset >= st.session_state.offset_size:
                    st.session_state.offset -= st.session_state.offset_size
                else:
                    st.session_state.offset = 0
        with p2:
            st.session_state.offset_size = st.selectbox(label='Taille', options=[20, 50, 100], index=0)

        with p3:
            st.space()
            if st.button("Suivant➡", width='stretch'):
                st.session_state.offset += st.session_state.offset_size

        # Création du dataframe
        # FILTRES - récupération
        with mouvements_container:
            with makesession() as s:
                df_data = read_mouvements_df(s, view_columns, st.session_state.offset_size, st.session_state.offset,
                                             sort_column='index', sort_order='desc',
                                             category_filter='' if empty_cats else cat_filter,
                                             compte_filter=compte_filter, tag_filter=tag_filter,
                                             search_filter=search_term, economy_mode=economy,
                                             job_id=st.session_state.job_dict.get(job_filter, 0),
                                             specific_date=date_from,
                                             specific_month=month_filter,
                                             specific_amount=amount_filter,
                                             deactivated=st.session_state.global_filters['deactivated'])

            # Petite colonne en plus
            df_data = ajouter_colonne_nature_flux(df_data, Mouvement.compte.name, Mouvement.categorie.name,
                                                  Mouvement.economie.name)

            # Couleur
            mvt_table = st.dataframe(
                df_data.style.map(color_sur_valeur, subset=['Solde']),
                width='stretch',
                height='content',
                hide_index=True,
                column_config={"Solde": st.column_config.NumberColumn(format="%.2f €"),
                               "Taux remboursement": st.column_config.ProgressColumn(
                                   help="Proximité du remboursement total", min_value=0, max_value=1,
                                   format="percent")},
                key="main_table",
                on_select="rerun",
                selection_mode="multi-row"
            )

    # --- BARRE D'ACTIONS ---
    # GESTION DYNAMIQUE - Cas mono-ligne
    selected_rows = mvt_table.selection.rows
    st.session_state.index_mouvement = None

    with col_actions:
        st.subheader("Actions")
        st.button("➕ New", width='stretch', on_click=cb_new_transaction)

        if len(selected_rows) > 0:
            # On récupère les identifiants uniques (PK) des lignes sélectionnées
            # Supposons que votre PK est 'id' ou 'description'
            pks_to_update = [int(df_data.iloc[i]['index']) for i in selected_rows]
            labels = [df_data.iloc[i]['Label utilisateur'] for i in selected_rows]

            # On fixe l'identifiant de la transaction à adapter
            st.session_state.index_mouvement = int(pks_to_update[0])
            st.session_state.label_mouvement = str(labels[0])

            st.success(f"⚡ {len(pks_to_update)} sélectionnées")

            if len(selected_rows) == 1:
                st.button("📝 Edit", width='stretch', on_click=cb_edit_transaction)
                st.button("🔄 Invert", width='stretch', on_click=cb_invert_transaction)
                st.button("🔗 Link", width='stretch', on_click=cb_link)
                st.button("Map", width='stretch', on_click=cb_new_keyword)

            # --- BANDEAU D'ACTION ---
            st.button("Désactiver", type="primary", on_click=cb_deactivate_transactions, args=(pks_to_update,))

            st.selectbox("Nouvelle Catégorie", cat_list, key=st_categorie, index=None)
            st.selectbox("Nouveau Compte", compte_list, key=st_compte, index=None)
            st.date_input("Nouveau Mois", key=st_mois)
            st.selectbox("Nouvelle Ref.", key=st_ref, options=st.session_state.nos_ref, index=None)

            st.button("Mettre à jour", type="primary", on_click=cb_mass_update, args=(pks_to_update,))

    # CALCUL DES METRIQUES
    st.metric("Solde Total", value=df_data['Solde'].sum(), format="euro")

    # Nettoyage des labels
    st.divider()
    st.subheader("Nettoyage des labels")
    to_suppress = st.text_input(label="Texte à supprimer", help="Paiement par carte, etc..")
    if len(to_suppress) > 0:
        if st.button("Supprimer le texte", type="primary"):
            subset = df_data.loc[df_data[Mouvement.label_utilisateur.name].str.contains(to_suppress, regex=False)]
            st.metric("Lignes concernées", value=len(subset))
            if len(subset) > 0:
                impacted_pks = subset[Mouvement.index.name].to_list()
                st.button("Voulez-vous vraiment supprimer ?", type="primary", on_click=cb_cleanup_labels,
                          args=(impacted_pks, to_suppress))

    # --- STATUS BAR (FIXÉE EN BAS) ---
    st.markdown(
        f"""
        <div style="position: fixed; bottom: 0; left: 0; width: 100%; background-color: #f0f2f6; padding: 5px; text-align: center; border-top: 1px solid #ddd;">
            {"TEST MODE" if st.session_state.test_mode else "PRODUCTION"} | Offset: {st.session_state.offset} | Mode: {"Économie" if economy else "Standard"} 
        </div>
        """,
        unsafe_allow_html=True
    )
