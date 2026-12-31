import streamlit as st
from datetime import date
from datamodel import Mouvement
from database import makesession
from finance_streamlit.common import log_success, log_failure, log_detailed_error
from functions import read_transaction, read_comptes, read_categories, insert_mouvement, split_value, simple_split, \
    split_mouvement, update_mouvements

declarants = ['Vincent', 'Aurélie']
from common import PAGE_MAIN

key_ref = 'key_ct_ref'


def cb_reset_ref():
    st.session_state[key_ref] = None


def cb_valider_transaction(index: int, is_new: bool, mvt_key_values: dict):
    """Callback exécuté lors de la validation."""
    # 1. Mise à jour de l'objet (Logique métier issue de ton code)
    template = Mouvement()
    try:
        for k, v in mvt_key_values.items():
            setattr(template, k, v)

    except ValueError:
        st.error("❌ Veuillez entrer des montants valides !")

    # --- VERIFICATION OF COMPLETENESS
    if template.date is None:
        st.error('Missing Date !')
    elif template.description is None:
        st.error('Missing Description !')
    elif template.categorie is None:
        st.error('Missing Catégorie !')
    elif template.mois is None:
        st.error('Missing Mois !')
    else:
        try:
            with makesession() as s:
                if is_new:
                    # Case 1 : new movement
                    insert_mouvement(s, template, not st.session_state.test_mode)
                    # 3. Changement de page
                    log_success(f"Transaction créée")
                else:
                    # Case 2 : update
                    # 3. Changement de page
                    updated_mvt = update_mouvements(s, [index], mvt_key_values,
                                                    not st.session_state.test_mode)
                    for i, u in enumerate(updated_mvt):
                        log_success(f"Transaction {i} mise à jour : {u}")

            # Retour à la page d'origine
            st.session_state.page = PAGE_MAIN if st.session_state.previous_page == '' else st.session_state.previous_page
        except Exception as e:
            log_failure(str(e))
            log_detailed_error(f'Attempt to edit transaction {template}', e, False)


def cb_retour_main():
    """Callback simple pour l'annulation."""
    st.session_state.page = PAGE_MAIN if st.session_state.previous_page == '' else st.session_state.previous_page


def cb_split_custom(index: int, splitted_values, splitted_months):
    with makesession() as session:
        try:
            simple_split(session, index, splitted_values, splitted_months)
            if not st.session_state.test_mode:
                session.commit()
                log_success(f"Transaction {index} split in {len(splitted_values)} parts")
                st.session_state.page = PAGE_MAIN
        except ValueError as e:
            log_failure(str(e))
            st.error(e)


def cb_split_yearly(index: int):
    with makesession() as session:
        split_mouvement(session, index)
        if not st.session_state.test_mode:
            session.commit()

    # Changement de page
    log_success(f"Transaction {index} splitted in yearly mode")
    st.session_state.page = PAGE_MAIN


def edit_transaction(is_new: bool):
    # --- DECLARE BASE VARIABLES ---
    # si je ne les déclare pas, j'ai une erreur
    key_values = []
    key_months = []

    # --- RETRIEVE TRANSACTION FROM DATABASE ---
    if is_new:
        editable = Mouvement()
        st.title(f"✍️ Nouvelle transaction")
    else:
        index_mouvement = st.session_state.index_mouvement
        with makesession() as s:
            editable = read_transaction(s, index_mouvement)
        st.title(f"✍️ Éditeur de transaction : {editable.description}")

    # --- REFERENTIELS ---
    with makesession() as s:
        comptes = read_comptes(s)
        compte_list = [None] + [c.compte for c in comptes]
        categories = read_categories(s)
        categorie_list = [None] + [c.categorie for c in categories]

    # --- VALEURS PAR DEFAUT ---
    # Préparation des textes par défaut (Logique héritée)
    depense_val = float(editable.depense) if editable.depense else 0.0
    recette_val = float(editable.recette) if editable.recette else 0.0
    try:
        compte_val = compte_list.index(str(editable.compte))
    except ValueError:
        compte_val = 0
    try:
        categorie_val = categorie_list.index(str(editable.categorie))
    except ValueError:
        categorie_val = 0

    # --- FORMULAIRE ---
    # Note : On n'utilise pas st.form ici pour pouvoir gérer les boutons
    # --- ACTIONS ---
    btn_val, btn_ann, _ = st.columns([1, 1, 2])


    # individuellement avec des callbacks on_click plus facilement.
    description = st.text_input("Description :", value=editable.description, disabled=not is_new)
    label = st.text_input("Label utilisateur :", value=editable.label_utilisateur)
    compte = st.selectbox("Compte :", options=compte_list, index=compte_val)
    categorie = st.selectbox("Catégorie :", options=categorie_list, index=categorie_val)
    depense = st.text_input("Montant Dépense (€) :", value=str(depense_val))
    # --- OPTIONAL BLOC - REMBOURSEMENT
    with st.container(border=True):
        col_t1, col_t2 = st.columns([3, 1])
        with col_t1:
            default_value_tx_remboursement = float(editable.taux_remboursement) if editable.taux_remboursement else 0.0
            # Utilisation d'un slider ou d'un number_input pour le taux
            tx_remboursement = st.slider('Taux de remboursement (%)', min_value=0.0, max_value=1.0, step=0.01,
                                         value=default_value_tx_remboursement, format="percent")
        with col_t2:
            new_provision = round(float(editable.depense) * tx_remboursement, 2) if editable.depense else 0.0
            st.metric("Remboursement attendu", f"{new_provision} €")

        if tx_remboursement > 0:
            date_remboursement = st.date_input("Date de l'événement", value=editable.date_remboursement)
        else:
            date_remboursement = None

    recette = st.text_input("Montant Recette (€) :", value=str(recette_val))
    economie = st.checkbox("Economie ?", value=(editable.economie == 'true'))
    datebox = st.date_input("Date : ", value=editable.date)
    mois = st.date_input("Mois :", value=editable.mois)

    # Référence
    selected_ref = st.session_state.nos_ref.index(editable.no_de_reference) if editable.no_de_reference else None

    col_ref, col_reset = st.columns([3, 1])
    with col_ref:
        ref = st.selectbox("Numéro de référence :", index=selected_ref, options=st.session_state.nos_ref,
                           accept_new_options=True, key=key_ref)
    with col_reset:
        st.space("small")
        st.button(label="Reset Référence", type="primary", on_click=cb_reset_ref)

    declarant = st.selectbox("Déclarant :", options=declarants, index=None)
    fait = st.text_area("Fait marquant :", value=editable.fait_marquant,
                        help="Entrez ici le fait marquant que vous souhaitez mettre en avant")

    st.divider()


    # Collect the values
    mvt_key_values = {}
    mvt_key_values[Mouvement.description.key] = description
    if label:
        mvt_key_values[Mouvement.label_utilisateur.key] = label
    mvt_key_values[Mouvement.declarant.key] = declarant
    mvt_key_values[Mouvement.compte.key] = compte
    mvt_key_values[Mouvement.categorie.key] = categorie
    if datebox:
        mvt_key_values[Mouvement.date.key] = datebox
    if depense:
        mvt_key_values[Mouvement.depense.key] = depense
    if recette:
        mvt_key_values[Mouvement.recette.key] = recette
    mvt_key_values[Mouvement.no_de_reference.key] = ref
    mvt_key_values[Mouvement.economie.key] = economie
    mvt_key_values[Mouvement.mois.key] = mois
    mvt_key_values[Mouvement.fait_marquant.key] = fait
    mvt_key_values[Mouvement.taux_remboursement.key] = tx_remboursement
    if date_remboursement:
        mvt_key_values[Mouvement.date_remboursement.key] = date_remboursement

    with btn_val:
        st.button("Valider ✅",
                  type="primary",
                  on_click=cb_valider_transaction,
                  args=(editable.index, is_new, mvt_key_values),
                  width='stretch')

    with btn_ann:
        st.button("Annuler ❌",
                  on_click=cb_retour_main,
                  width='stretch')

    # --- SPLITTING ---
    st.divider()

    c1, c2, c3 = st.columns(3)

    with c1:
        split_val = st.number_input("Split Count", value=1, min_value=1)

        if split_val > 1:
            st.text(f'Split the amount {editable.get_solde()} in {split_val} values')

            # define standard parameter
            rounding: int = 2

            # create a series of boxes
            key_values = [f"-INPUT-{split_val}-{i}" for i in range(split_val)]
            key_months = [f"-MOIS-{split_val}-{i}-" for i in range(split_val)]

            result_values = split_value(editable.get_solde(), split_val, rounding)
            result_months = [editable.mois] * split_val

            for i in range(split_val):
                col1, col2, col3 = st.columns([1, 3, 3])
                with col1:
                    st.write(f"Mois {i + 1}")
                with col2:
                    st.number_input("Montant", key=key_values[i], step=0.01, format="%.2f",
                                    value=result_values[i])
                with col3:
                    st.date_input("Mois", key=key_months[i], value=result_months[i])

            st.divider()

    with c2:
        st.space()
        st.button("✂ Split Custom", width='stretch', on_click=cb_split_custom,
                  args=(editable.index, [float(st.session_state[k]) for k in key_values],
                        [st.session_state[m] for m in key_months],))
    with c3:
        st.space()
        st.button("📅 Split Yearly", width='stretch', on_click=cb_split_yearly, args=(editable.index,))
