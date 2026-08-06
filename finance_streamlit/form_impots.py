import streamlit as st
from sqlalchemy import select
from datetime import date
import plotly.express as px
import pandas as pd
from engines import makesession  # Repris de tes imports précédents
from datamodel import Impot  # La classe ORM générée juste avant


def view_gestion_impots():
    st.title("📑 Gestion des Impôts")

    # Vision des vignettes
    with st.expander("Rétrospective des impôts", expanded=False):
        st.text("Mes impôts")

    # liste_impots = session.query(Impot).order_by(Impot.annee).all()
        with makesession() as session:
            stmt = select(Impot.annee, (Impot.revenu_imposable_1+Impot.revenu_imposable_2).label("Revenu Imposable"),
                          Impot.impot_avant_reduction,
                          Impot.retenue_source,
                          Impot.impot_proportionnel,
                          Impot.dons,
                          Impot.emploi_salarie).order_by(Impot.annee).where(Impot.annee < date.today().year)
            df_impots = pd.read_sql(stmt, session.bind)

        st.markdown("## 🔥 MOSAÏQUE DES INDICATEURS FISCAUX — PURE VIBES!")

        # --- 2. CHOIX DES INDICATEURS À BOMBARDER DANS LA MOSAÏQUE ---
        indicateurs = df_impots.columns[1:]

        # Découpage en grille de 3 colonnes
        cols = st.columns(3)

        for i, ind in enumerate(indicateurs):
            with cols[i % 3]:
                with st.container(border=True):
                    # Récupération de la valeur la plus récente (dernière année en base)
                    derniere_valeur = df_impots[ind].iloc[-1]
                    valeur_formatee = f"{derniere_valeur:,.2f}".replace(",", " ")

                    # En-tête de la vignette
                    st.markdown(f"#### {ind}")
                    st.markdown(f"**💰 {valeur_formatee} €**")

                    # --- 3. GRAPH PLOTLY COMPACT (SPARKLINE RAGGAMUFFIN) ---
                    fig = px.line(
                        df_impots,
                        x="annee",
                        y=ind,
                        markers=True,
                        color_discrete_sequence=["#00E676"]  # Vert fluo dancehall !
                    )

                    # Épurage du layout pour un rendu vignette ultra-net
                    fig.update_layout(
                        margin=dict(l=5, r=5, t=5, b=5),
                        height=130,
                        xaxis_title="",
                        yaxis_title="",
                        showlegend=False,
                        paper_bgcolor="rgba(0,0,0,0)",
                        plot_bgcolor="rgba(0,0,0,0)"
                    )
                    fig.update_xaxes(showgrid=False, dtick=1)
                    fig.update_yaxes(showgrid=False)

                    st.plotly_chart(fig, use_container_width=True, config={'displayModeBar': False})

    # 1. Sélection de l'année (Filtre principal)
    current_year = date.today().year
    years_options = list(range(current_year - 8, current_year + 2))

    selected_year = st.selectbox(
        "Sélectionner l'année fiscale :",
        options=years_options,
        index=years_options.index(current_year)
    )

    # 2. Récupération ou initialisation de l'objet Impot pour cette année
    with makesession() as session:
        # On cherche s'il y a déjà une ligne pour cette année
        db_impot = session.scalar(
            select(Impot).where(Impot.annee == selected_year)
        )

        # Si l'objet existe, on passe en mode édition, sinon on crée une instance vierge
        if db_impot:
            st.info(f"ℹ️ Données existantes trouvées pour l'année {selected_year}. Mode Édition activé.")
            impot_data = db_impot
        else:
            st.success(f"✨ Aucun enregistrement pour {selected_year}. Mode Saisie initialisé.")
            impot_data = Impot(annee=selected_year, revenu_imposable_1=0.0, revenu_imposable_2=0.0)

    # 3. Formulaire de saisie / édition
    # Note : On utilise un st.form pour bloquer l'écriture en BDD tant qu'on n'a pas cliqué sur Valider

    with st.form(key=f"form_impots_{selected_year}"):
        st.header("Avis de Situation Déclarative")
        st.text(
            "Ici, il faut renseigner ce que l'administration indique dans l'avis de situation déclarative, qui est le premier document qu'on reçoit")

        st.subheader("💰 Détail des Revenus")
        col1, col2 = st.columns(2)
        with col1:
            rev_1 = st.number_input("Salaires",
                                    value=float(impot_data.revenu_imposable_1),
                                    min_value=0.0,
                                    format="%0.2f")
            col_label1, col_numbers1 = st.columns([3, 1])
            with col_label1:
                st.text(f"Déduction 10% ou frais réels")
                st.text(f"Salaires, pensions, rentes nets")
            with col_numbers1:
                st.text(f"{rev_1 * 0.1:0.2f}")
                st.text(f"{rev_1 * 0.9:0.2f}")

        with col2:
            rev_2 = st.number_input("Revenu Imposable Foyer 2 (€) :", value=float(impot_data.revenu_imposable_2),
                                    min_value=0.0, format="%.2f")
            col_label2, col_numbers2 = st.columns([3, 1])
            with col_label2:
                st.text(f"Déduction 10% ou frais réels")
                st.text(f"Salaires, pensions, rentes nets")
            with col_numbers2:
                st.text(f"{rev_2 * 0.1:0.2f}")
                st.text(f"{rev_2 * 0.9:0.2f}")

        # Total
        st.markdown(f"Revenu brut global : **{(rev_1 + rev_2) * 0.9:,.2f} €**".replace(",", " "))

        st.subheader("🏦 Revenu Imposable")
        impot_av_red = st.number_input("Impôt avant réduction (€) :",
                                       value=float(impot_data.impot_avant_reduction or 0.0), min_value=0.0,
                                       format="%.2f")

        st.subheader("📉 Réductions d'Impôt")
        col_dons, col_deduc = st.columns(2)
        with col_dons:
            dons = st.number_input("Dons effectués (€) :", value=float(impot_data.dons or 0.0), min_value=0.0,
                                   format="%.2f")
        with col_deduc:
            dons_deduc = st.number_input("Dons déductibles (%) :", value=float(impot_data.dons_deductible or 0.0),
                                         min_value=0.0, max_value=100.0, format="%.2f")
        # Calcul
        st.markdown(f"Total des réductions d'impôt : **{dons * dons_deduc:,.2f} €**".replace(",", " "))
        impot_prop = st.number_input("Impôt proportionnel (€) :",
                                     value=float(impot_data.impot_proportionnel or 0.0), min_value=0.0,
                                     format="%.2f")
        st.markdown(
            f"Impôt Total avant crédit d'impôt : **{impot_av_red - dons * dons_deduc + impot_prop:,.2f} €**".replace(
                ",", " "))

        st.subheader("📉 Crédits d'Impôt, Imputations")
        # Ajout du dernier champ restant de ton modèle
        prelev_forfaitaire = st.number_input("Prélèvement Forfaitaire (€) :",
                                             value=float(impot_data.prelevement_forfaitaire or 0.0),
                                             format="%.2f")

        syndicat = st.number_input("Crédit d'impôt cotisation Syndicale (€) :",
                                   value=float(impot_data.syndicat_deductible or 0.0),
                                   min_value=0.0, format="%.2f")

        col_emploi, col_emploi_deduc = st.columns(2)
        with col_emploi:
            emploi = st.number_input("Emploi salarié (€) :", value=float(impot_data.emploi_salarie or 0.0),
                                     min_value=0.0, format="%.2f")
        with col_emploi_deduc:
            tx_deduc = st.number_input("Taux déduction emploi (%) :",
                                       value=float(impot_data.tx_deduction_emploi or 0.0), min_value=0.0,
                                       max_value=100.0, format="%.2f")
        st.markdown(f"Crédit d'impôt Emploi à domicile : **{emploi * tx_deduc:,.2f} €**".replace(",", " "))

        impot_du = impot_av_red - dons * dons_deduc - syndicat - emploi * tx_deduc
        st.markdown(f"Impôt Net : **{impot_du:,.2f} €**".replace(",", " "))

        st.subheader(f"🏦 CALCUL DU SOLDE DE VOTRE IMPOT POUR {selected_year}")
        st.markdown(f"Impôt du : **{impot_du:,.2f} €**".replace(",", " "))
        retenue = st.number_input("Retenue à la source (€) :", value=float(impot_data.retenue_source or 0.0),
                                  min_value=0.0, format="%.2f")
        acompte = st.number_input("Acomptes prélevés (€) :", value=float(impot_data.acompte or 0.0), min_value=0.0,
                                  format="%.2f")
        avance = st.number_input("Avance perçue (€) :", value=float(impot_data.avance or 0.0), min_value=0.0,
                                 format="%.2f")

        solde_impots = impot_du - retenue - acompte + avance
        st.markdown(f"Solde d'impôt sur les revenus {selected_year} : **{solde_impots:,.2f} €**".replace(",", " "))

        st.subheader(f"🏦 PRELEVEMENTS SOCIAUX")
        sociaux = st.number_input("Prélèvements Sociaux (€) :",
                                  value=float(impot_data.prelevements_sociaux or 0.0),
                                  min_value=None, format="%.2f")
        montant_remb = solde_impots + sociaux
        if montant_remb > 0:
            st.markdown(f"Total de vottre imposition nette restant à payer : **{solde_impots + sociaux:,.2f} €**".replace(",", " "))
        else:
            st.markdown(f"Montant à rembourser : **{solde_impots + sociaux:,.2f} €**".replace(",", " "))

        st.divider()

        # 4. Boutons d'actions
        btn_valider, btn_annuler, _ = st.columns([1, 1, 2])

        with btn_valider:
            submit = st.form_submit_button("Sauvegarder ✅", type="primary", use_container_width=True)

        with btn_annuler:
            # st.form_submit_button est requis pour capturer un clic dans un formulaire, même pour annuler
            cancel = st.form_submit_button("Annuler ❌", use_container_width=True)

        # 5. Logique de traitement après clic
        if submit:
            with makesession() as session:
                # Si c'est une édition, on ré-attache ou fusionne l'objet dans la session en cours
                if impot_data.id_impot is not None:
                    obj_to_save = session.merge(impot_data)
                else:
                    obj_to_save = impot_data
                    session.add(obj_to_save)

                # Application des valeurs saisies dans l'interface vers l'objet ORM
                obj_to_save.revenu_imposable_1 = rev_1
                obj_to_save.revenu_imposable_2 = rev_2
                obj_to_save.emploi_salarie = emploi
                obj_to_save.tx_deduction_emploi = tx_deduc
                obj_to_save.dons = dons
                obj_to_save.dons_deductible = dons_deduc
                obj_to_save.syndicat_deductible = syndicat
                obj_to_save.impot_avant_reduction = impot_av_red
                obj_to_save.impot_proportionnel = impot_prop
                obj_to_save.retenue_source = retenue
                obj_to_save.acompte = acompte
                obj_to_save.avance = avance
                obj_to_save.prelevements_sociaux = sociaux
                obj_to_save.prelevement_forfaitaire = prelev_forfaitaire

                session.flush()
                if not st.session_state.get('test_mode', False):
                    session.commit()

                st.success(f"💾 Les données fiscales de l'année {selected_year} ont été enregistrées avec succès !")
                st.rerun()

        if cancel:
            st.warning("❌ Modifications annulées.")
            st.rerun()
