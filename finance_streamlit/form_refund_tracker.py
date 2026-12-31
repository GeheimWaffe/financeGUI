import streamlit as st
from sqlalchemy.orm import Session
import pandas as pd
from datamodel import VDepense, Mouvement
from finance_streamlit.common import PAGE_REFUND, PAGE_EDIT_TRANSACTION, log_success, cb_set_filter
from functions import read_refundable_expenses, read_attached_expenses, read_recettes, update_mouvements, \
    update_detach_transaction, update_cancel_refund
from datetime import date
import plotly.express as px
import plotly.graph_objects as go

st_refund_category = "refund_category"
st_refund_category_selectbox = "selectbox_refund_category"


def cb_edit_transaction():
    """Callback simple pour l'annulation."""
    st.session_state.previous_page = PAGE_REFUND
    st.session_state.page = PAGE_EDIT_TRANSACTION


@st.fragment
def render_refund_rates(recettes_by_organisme: pd.DataFrame, col_recette: str, col_organisme: str, restant_du: float):
    """
    Affiche deux graphiques côte à côte.
    Le graphique de gauche est un barchart horizontal empilé qui empile deux chiffres :
     - le remboursé = la somme des valeurs de la colonne 'col_recette' du dataframe recettes_by_organisme
     - le restant_du
     l'abscisse étant comprise entre zéro et remboursé + restant_du
     Le graphique de droite est un barchart horizontal qui affiche, par valeur distincte de la colonne col_organisme du dataframe recettes_by_organisme, le sous-total de col_recette,
     ainsi qu'une valeur en plus : le restant dû. La légende comprend chaque organisme ainsi qu'un label spécial, "Restant Dû".
    :param recettes_by_organisme: un dataframe comprenant au moins deux colonnes, col_recette et col_organisme
    :param col_recette: le nom du champ contenant la recette
    :param col_organisme: le nom du champ contenant l'organisme
    :param restant_du: un chiffre
    :return: pas de retour, cela affiche des graphes streamlit
    """
    # --- 1. PRÉPARATION ET CALCUL DES DONNÉES ---
    # Sécurisation du montant restant dû
    restant_du = max(float(restant_du or 0.0), 0.0)

    # Calcul du total remboursé
    if not recettes_by_organisme.empty and col_recette in recettes_by_organisme.columns:
        total_rembourse = float(recettes_by_organisme[col_recette].fillna(0.0).sum())
    else:
        total_rembourse = 0.0

    total_global = total_rembourse + restant_du

    # Disposition en deux colonnes de taille égale
    col_gauche, col_droite = st.columns(2)

    # --- 2. GRAPHIQUE DE GAUCHE : BARCHART HORIZONTAL EMPILÉ GLOBAL ---
    with col_gauche:
        st.markdown("##### ⚖️ Avancement Global du Recouvrement")

        fig_left = go.Figure()

        # Barre "Remboursé"
        fig_left.add_trace(go.Bar(
            y=["Global"],
            x=[total_rembourse],
            name="Remboursé",
            orientation='h',
            text=[f"{total_rembourse:,.2f} €".replace(",", " ")],
            textposition='inside',
            marker=dict(color='#2ECC71')  # Vert élégant
        ))

        # Barre "Restant Dû"
        fig_left.add_trace(go.Bar(
            y=["Global"],
            x=[restant_du],
            name="Restant Dû",
            orientation='h',
            text=[f"{restant_du:,.2f} €".replace(",", " ")],
            textposition='inside',
            marker=dict(color='#E74C3C')  # Rouge feutré
        ))

        fig_left.update_layout(
            barmode='stack',
            xaxis=dict(range=[0, total_global if total_global > 0 else 1], title="Montant (€)"),
            yaxis=dict(showticklabels=False),
            height=300,
            margin=dict(l=10, r=10, t=30, b=30),
            legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1)
        )

        st.plotly_chart(fig_left, width='stretch')

    # --- 3. GRAPHIQUE DE DROITE : RÉPARTITION PAR ORGANISME + RESTANT DÛ ---
    with col_droite:
        st.markdown("##### 🏛️ Ventilation par Organisme & Restant Dû")

        # Agrégation par organisme
        if not recettes_by_organisme.empty and col_organisme in recettes_by_organisme.columns:
            df_grouped = (
                recettes_by_organisme.groupby(col_organisme, as_index=False)[col_recette]
                .sum()
                .rename(columns={col_organisme: "Organisme", col_recette: "Montant"})
            )
        else:
            df_grouped = pd.DataFrame(columns=["Organisme", "Montant"])

        # Ligne additionnelle spéciale pour le "Restant Dû"
        df_restant = pd.DataFrame([{"Organisme": "Restant Dû", "Montant": restant_du}])
        df_right_data = pd.concat([df_grouped, df_restant], ignore_index=True)

        # Construction du barchart horizontal
        fig_right = px.bar(
            df_right_data,
            x="Montant",
            y="Organisme",
            color="Organisme",
            orientation='h',
            text_auto=',.2f',
            color_discrete_sequence=px.colors.qualitative.Pastel
        )

        fig_right.update_layout(
            xaxis_title="Montant (€)",
            yaxis_title="",
            height=300,
            margin=dict(l=10, r=10, t=30, b=30),
            legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1)
        )

        st.plotly_chart(fig_right, width='stretch')


def render_attach_form(session: Session, parent_label: str, parent_date_remboursement: date, parent_category: str,
                       parent_mois: date):
    """
    Génère un module composé de :
    - deux composants de recherche : un textbox (Filtrer par description), un sélecteur de date (Filtrer par mois)
    - un dataframe peuplé par la fonction read_recettes, filtré par les deux composants précédents, avec une limite à 30, et affichant les colonnes suivantes :
    (index, Organisme, Description, Label Utilisateur, Date de remboursement, Recette)
    Le dataframe a comme selection mode "single-cell".
    Lorsqu'une cellule est sélectionné, le module affiche à l'utilisateur un bouton permettant d'attacher la transaction sélectionnée à la dépense parente.
    :return:,
    """
    st.markdown("### 🔗 Associer une Recette Percue")
    st.caption(
        f"Rattachement d'un remboursement à la dépense : **{parent_label}** "
        f"(Attendu le : *{parent_date_remboursement.strftime('%d/%m/%Y') if parent_date_remboursement else 'N/A'}*)"
    )

    # --- 1. BARRE DE RECHERCHE ET FILTRES ---
    c_search, c_date, c_toggle = st.columns([2, 1, 1])
    with c_search:
        filter_description = st.text_input(
            "🔎 Filtrer par description / label",
            placeholder="Rechercher un mot-clé...",
            key=f"search_desc_{parent_label}"
        )
    with c_date:
        filter_month = st.date_input(
            "📅 Filtrer par mois",
            value=parent_date_remboursement,
            help="Sélectionnez une date pour filtrer les recettes exécutées durant le même mois et la même année.",
            key=f"search_month_{parent_label}"
        )
    with c_toggle:
        toggle_orphans = st.toggle(label="Uniquement les orphelins", value=True)

    # --- 2. LECTURE ET FILTRAGE DES DONNÉES ---
    target_columns = [Mouvement.index.name, Mouvement.organisme.name, Mouvement.description.name,
                      Mouvement.label_utilisateur.name, Mouvement.date_remboursement.name, Mouvement.mois.name,
                      Mouvement.recette.name]

    df_recettes = read_recettes(session, view=target_columns, offset_size=30, offset=0,
                                search_filter=filter_description,
                                month_filter=filter_month, category_filter=parent_category)

    if toggle_orphans:
        df_recettes = df_recettes.loc[df_recettes[Mouvement.date_remboursement.name].isna()]

    if df_recettes.empty:
        st.info("Aucune recette disponible pour le rattachement, Milord.")
        return
    # --- 3. AFFICHAGE DU DATAFRAME (SINGLE-CELL SELECTION) ---
    event = st.dataframe(
        df_recettes[target_columns],
        column_config={
            Mouvement.recette.name: st.column_config.NumberColumn("Montant Recette", format="%.2f €"),
        },
        hide_index=True,
        width='stretch',
        on_select="rerun",
        selection_mode="single-cell",
    )

    # --- 4. TRAITEMENT DE LA SÉLECTION ET ACTION D'ATTACHEMENT ---
    selected_cells = event.selection.get("cells", [])

    if selected_cells:
        selected_row_idx = selected_cells[0][0]
        selected_transaction = df_recettes.iloc[selected_row_idx]
        selected_id = int(selected_transaction["index"])

        st.markdown("---")
        st.markdown(f"##### 🎯 Transaction prête pour le rattachement (ID #{selected_id})")

        if st.button("🔗 Attacher la transaction", type="primary", width='stretch'):
            # Construire le dictionnaire des propriétés
            key_values = {
                Mouvement.label_utilisateur.key: parent_label,
                Mouvement.date_remboursement.key: parent_date_remboursement,
                Mouvement.mois.key: parent_mois
            }
            update_mouvements(session, [selected_id], key_values, not st.session_state.test_mode)
            log_success(f"La transaction #{selected_id} a été dûment rattachée à la dépense, Milord !")
            st.rerun()


def show_refund_tracker(session: Session) -> None:
    """
    Page dédiée au suivi des remboursements et des créances de Lord Sandwich.
    Affiche une synthèse globale, un tableau interactif 'single-cell' et un module de prise de notes.
    """
    # Filter setting
    st.session_state[st_refund_category_selectbox] = st.session_state.global_filters['refund_filter']

    # Rendering
    st.markdown("## 🎩 Suivi des Remboursements & Créances")
    st.markdown("*« Que chaque livre sterling engagée retrouve promptement le chemin de vos coffres, Milord. »*")
    st.markdown("---")

    # --- 1. CONTRÔLE D'AFFICHAGE (TOGGLE BUTTON) ---
    col_toggle, col_cancelled, _ = st.columns([2, 2, 5])
    with col_toggle:
        include_all = st.toggle(
            "Inclure les dépenses déjà remboursées",
            value=False,
            help="Activez pour afficher l'historique complet, y compris les créances soldées."
        )

    with col_cancelled:
        included_cancelled = st.toggle(
            "Inclure les remboursements abandonnés",
            value=False,
            help="Activez pour afficher l'historique complet, y compris les remboursements abandonnés."
        )

    # --- 2. CHARGEMENT DES DONNÉES VIA LA FONCTION OPTIMISÉE ---
    df = read_refundable_expenses(session=session, included_all_refunded=include_all,
                                  included_cancelled=included_cancelled)

    if df.empty:
        st.info("Aucune dépense en attente de remboursement n'a été trouvée dans les registres, Milord.")
        return

    # --- 3. CALCUL DES CHAMPS ADITIONNELS ---
    # Sécurisation des valeurs Nulles/None à 0.0 pour les calculs
    df["du_by_remboursement"] = df["du_by_remboursement"].fillna(0.0)
    df["recette_by_remboursement"] = df["recette_by_remboursement"].fillna(0.0)

    # Pourcentage déjà remboursé (ratio recette / du)
    df["pct_rembourse"] = (df["recette_by_remboursement"] / df["du_by_remboursement"]).fillna(0.0)
    # Alignement de la barre de progression (bornée entre 0.0 et 1.0)
    df["pct_rembourse_progress"] = df["pct_rembourse"].clip(lower=0.0, upper=1.0)

    # Montant restant à rembourser : max(du - recette, 0)
    df["reste_a_rembourser"] = (df["du_by_remboursement"] - df["recette_by_remboursement"]).clip(lower=0.0)

    df = df[[
        VDepense.index.name,
        VDepense.date_operation.name,
        VDepense.mois.name,
        VDepense.categorie.name,
        VDepense.description.name,
        VDepense.depense.name,
        VDepense.du_by_remboursement.name,
        VDepense.recette_by_remboursement.name,
        "pct_rembourse_progress",
        "reste_a_rembourser",
        VDepense.date_remboursement.name
    ]]

    # FILTRE SUR LES TYPES DE TRANSACTION
    if not df.empty:
        grouped_cat = (
            df.groupby(VDepense.categorie.name, as_index=False)[["reste_a_rembourser"]].sum().sort_values(
                "reste_a_rembourser", ascending=False)
        )
        categories_list = grouped_cat[VDepense.categorie.name].to_list()
        cat_to_reste = dict(zip(grouped_cat[VDepense.categorie.name], grouped_cat["reste_a_rembourser"]))
    else:
        categories_list = []
        cat_to_reste = {}

    # 3. Fonction de formatage pour l'affichage élégant
    def format_category_label(cat):
        if not cat:
            return ""
        montant = cat_to_reste.get(cat, 0.0)
        return f"{cat} ({montant:,.2f} €)".replace(",", " ")

    # 6. Le sélecteur obéissant
    selected_category = st.selectbox(
        "Filtrer par catégories",
        categories_list,
        index=None,
        format_func=format_category_label,
        key=st_refund_category_selectbox,
        placeholder="Toutes les catégories...",
        on_change=cb_set_filter, args=('refund_filter', st_refund_category_selectbox)
    )

    # --- 4. MÉTRIQUES GLOBALES ---
    # Filtrage des dépenses qui attendent encore au moins une livre sterling pour les métriques de synthèse
    # Filter with refund category
    if not selected_category is None:
        df_display = df.loc[df[VDepense.categorie.name] == selected_category]
    else:
        df_display = df.copy()

    df_en_attente = df_display[df_display["reste_a_rembourser"] > 0]

    total_nb_depenses = len(df_en_attente)
    total_somme_depenses = df_en_attente[VDepense.depense.name].sum()
    total_reste_du = df_en_attente["reste_a_rembourser"].sum()

    m1, m2, m3 = st.columns(3)
    with m1:
        st.metric(
            label="Dépenses en attente",
            value=f"{total_nb_depenses} opération(s)"
        )
    with m2:
        st.metric(
            label="Somme des dépenses engagées",
            value=f"{total_somme_depenses:,.2f} €".replace(",", " ")
        )
    with m3:
        st.metric(
            label="Total reste à recouvrer",
            value=f"{total_reste_du:,.2f} €".replace(",", " ")
        )

    st.markdown("---")
    st.markdown("### 📋 Registre détaillé")


    # --- 5. AFFICHAGE DU DATAFRAME (MODE SINGLE-CELL) ---
    event = st.dataframe(
        df_display,
        column_config={
            "index": st.column_config.NumberColumn("ID", format="%d"),
            VDepense.date_operation.name: st.column_config.DateColumn("Date dépense", format="DD/MM/YYYY"),
            VDepense.categorie.name: st.column_config.TextColumn("Catégorie"),
            VDepense.depense.name: st.column_config.NumberColumn("Montant Dépense", format="%.2f €"),
            VDepense.du_by_remboursement.name: st.column_config.NumberColumn("Attendu", format="%.2f €"),
            "recette_by_remboursement": st.column_config.NumberColumn("Déjà perçu", format="%.2f €"),
            "pct_rembourse_progress": st.column_config.ProgressColumn(
                "Remboursé (%)",
                help="Proportion du montant attendu déjà perçu",
                format="percent",
                min_value=0.0,
                max_value=1.0,
            ),
            "reste_a_rembourser": st.column_config.NumberColumn("Reste à percevoir", format="%.2f €"),
            VDepense.date_remboursement.name: st.column_config.DateColumn("Date estimée/effectuée",
                                                                          format="DD/MM/YYYY"),
        },
        hide_index=True,
        width='stretch',
        on_select="rerun",
        selection_mode="single-cell"
    )



    # SI TRANSACTION SELECTIONNEE : OPTIONS SUPPLÉMENTAIRES
    cells = event.selection['cells']
    if cells:
        # Une transaction a été sélectionnée
        selected_idx = cells[0][0]
        st.session_state.index_mouvement = df_display.iloc[selected_idx]['index']
        parent_label = df_display.iloc[selected_idx][VDepense.description.name]
        parent_date_remboursement = df_display.iloc[selected_idx][VDepense.date_remboursement.name]
        parent_category = df_display.iloc[selected_idx][VDepense.categorie.name]
        parent_mois = df_display.iloc[selected_idx][VDepense.mois.name]

        # Calcul du restant dû
        restant_du = df_display.iloc[selected_idx][VDepense.du_by_remboursement.name] - df_display.iloc[selected_idx][
            VDepense.recette_by_remboursement.name]
        attached_transactions_df = read_attached_expenses(session, parent_label, parent_date_remboursement)

        col_info, col_edit, col_cancel = st.columns([3, 1, 1])
        with col_info:
            st.info(f"Transaction {parent_label} avec date d'événement {parent_date_remboursement} sélectionnée")

        with col_edit:
            st.button("Edit Transaction", type='primary', on_click=cb_edit_transaction)

        with col_cancel:
            if st.button("Cancel Refund"):
                cancel_result = update_cancel_refund(session, int(st.session_state.index_mouvement))
                log_success(f"Refund cancelled: {cancel_result}")
                st.rerun()

        # -------------------------
        # AFFICHAGE DES GRAPHIQUES
        # -------------------------
        render_refund_rates(attached_transactions_df, VDepense.recette.name, VDepense.organisme.name,
                            restant_du)

        # -------------------
        # AFFICHAGE DES TABS
        # -------------------
        tab_attached, tab_new = st.tabs(['Attached Refunds', 'New'])

        with tab_attached:
            attached = st.dataframe(
                attached_transactions_df,
                column_config={
                    "index": st.column_config.NumberColumn("ID", format="%d"),
                    VDepense.recette.name: st.column_config.NumberColumn("Recette", format="%.2f €"),
                },
                hide_index=True,
                width='stretch',
                on_select="rerun",
                selection_mode="single-cell"
            )

            attached_cells = attached.selection["cells"]
            if attached_cells:
                attached_idx = attached_cells[0][0]
                index = int(attached_transactions_df.iloc[attached_idx]["index"])
                if st.button('Détacher Transaction', type="primary"):
                    result = update_detach_transaction(session, index)
                    log_success(f"{result} détachée avec succès")
                    st.rerun()

        with tab_new:
            render_attach_form(session, parent_label, parent_date_remboursement, parent_category, parent_mois)
