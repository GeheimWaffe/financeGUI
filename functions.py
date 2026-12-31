import datetime
import datetime as dt
from datetime import date, datetime, timedelta
from typing import Iterable
from pathlib import Path

import pandas as pd
from sqlalchemy import Engine, select, and_, or_, not_, MetaData, Table, Column, String, func, Date, Numeric, case
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session

import database
from datamodel import Compte, Mouvement, Job, Categorie, MapCategorie, LabelPrettifier, MapSalaire, \
    ViewBilansAgregation, VDepense
from dateutil import relativedelta

from finance_streamlit.services.exceptions import RepositoryIntegrityError, RepositoryError, RepositoryOperationalError

from datamodel import ImportJob
from dataclasses import dataclass, field


# ---------------
# READ functions
# ---------------
def read_index_from_database(s: Session) -> int:
    value = s.scalar(select(func.max(Mouvement.no)).where(not_(Mouvement.no is None)))
    return int(value)


def read_map_categories(s: Session):
    return s.scalars(select(MapCategorie)).all()


def read_map_categories_df(s: Session, active: bool = True) -> pd.DataFrame:
    return pd.read_sql(select(MapCategorie).where(MapCategorie.inactif == False), s.connection())


def read_matching_keywords(e: Engine, description: str) -> list:
    """ filters all the keywords to find the ones corresponding to the description"""
    stmt = select(MapCategorie)
    with Session(e) as session:
        mcs = session.scalars(stmt).all()

    # filters the keywords
    result = [mc for mc in mcs if mc.keyword in description]

    # return the results
    return result


def read_keywords(e: Engine, active_flag: bool) -> pd.DataFrame:
    """ Retrieves all the keywords"""
    return pd.read_sql(select(MapCategorie).where(MapCategorie.inactif != active_flag).order_by(MapCategorie.categorie),
                       e)


def read_yearly_bilan(session: Session, annee: int, is_courant: bool) -> pd.DataFrame:
    """
        Génère un bilan financier annuel comparatif (A vs A-1) par catégorie.

        Cette fonction extrait et fusionne les données de la table `Categorie` et de la
        vue d'agrégation `view_bilans_agregation`. Elle calcule les enveloppes réelles globales
        (flux + restants provisionnés) pour l'année précédente (A-1) et extrait les cibles
        provisionnées globales de l'année en cours (A), selon le mode choisi (Courant ou Économisé).

        Parameters
        ----------
        session : Session
            Instance de session SQLAlchemy active pour interroger la base de données.
        annee : int
            L'année cible (A) pour le bilan (ex: 2026). Détermine aussi l'année A-1 (ex: 2025).
        is_courant : bool
            Si True, traite les flux du mode 'Courante'.
            Si False, traite les flux du mode 'Économisée'.

        Returns
        -------
        pd.DataFrame
            Un DataFrame trié par l'ordre des catégories contenant les colonnes suivantes :

            * `categorie` (str) :
                Le nom de l'axe budgétaire / catégorie (provenant de `Categorie.categorie`).
            * `categorie_groupe` (str) :
                Le groupe d'appartenance de la catégorie (ex: 'Fixe', 'Variable').
            * `categorie_order` (int) :
                L'index numérique servant à ordonner le tableau pour l'affichage.
            * `Dépense [Courante|Économisée] [annee - 1]` (float) :
                Cumul pour l'année A-1 des dépenses réelles et des provisions restantes.
                (Calculé via : Dépense + Dépense Provisionnée restante).
            * `Dépense [Courante|Économisée] [annee]` (float) :
                Enveloppe totale théorique provisionnée pour les dépenses de l'année en cours A.
                (Mappé depuis la colonne Provisionnée globale de l'année A).
            * `Recette [Courante|Économisée] [annee - 1]` (float) :
                Cumul pour l'année A-1 des recettes réelles et des provisions restantes.
                (Calculé via : Recette + Recette Provisionnée restante).
            * `Recette [Courante|Économisée] [annee]` (float) :
                Enveloppe totale théorique provisionnée pour les recettes de l'année en cours A.
                (Mappé depuis la colonne Provisionnée globale de l'année A).

        Notes
        -----
        - Les en-têtes financiers s'adaptent de manière dynamique. Par exemple, si `annee=2026`
          et `is_courant=True`, les colonnes générées seront :
          `Dépense Courante 2025`, `Dépense Courante 2026`, `Recette Courante 2025`, `Recette Courante 2026`.
        - Toutes les valeurs manquantes (NaN) issues des jointures à gauche (`LEFT JOIN`)
          sont nettoyées et remplacées par `0.0`.
        """

    # --- Code de la fonction ---
    mode_label = "Courante" if is_courant else "Économisée"

    col_cat = Categorie.categorie.name
    col_dep_a_1 = f"Dépense {mode_label} {annee - 1}"
    col_rec_a_1 = f"Recette {mode_label} {annee - 1}"
    col_dep_a = f"Dépense {mode_label} {annee}"
    col_rec_a = f"Recette {mode_label} {annee}"

    # --- Récupérer les catégories
    cat_stmt = (
        select(
            Categorie.categorie_groupe,
            Categorie.categorie_order,
            Categorie.categorie
        )
    )
    df_categories = pd.read_sql_query(cat_stmt, session.bind)

    # Enveloppes de recettes et dépenses réelles (A-1)
    prop_recette = ViewBilansAgregation.Recette_Courante if is_courant else ViewBilansAgregation.Recette_Economisee
    prop_depense = ViewBilansAgregation.Dépense_Courante if is_courant else ViewBilansAgregation.Dépense_Economisee

    # Enveloppes restantes (A-1 ou A selon la colonne)
    prop_recette_restante = ViewBilansAgregation.Recette_Courante_Provisionnée_restante if is_courant else ViewBilansAgregation.Recette_Economisée_Provisionnée_restante
    prop_depense_non_epui = ViewBilansAgregation.Dépense_Courante_Provisionnée_non_épuisée if is_courant else ViewBilansAgregation.Dépense_Economisée_Provisionnée_restante

    # Enveloppes globales de provisions (Année A)
    prop_prov_depense_a = ViewBilansAgregation.Dépense_Courante_Provisionnée if is_courant else ViewBilansAgregation.Dépense_Economisée_Provisionnée
    prop_prov_recette_a = ViewBilansAgregation.Recette_Courante_Provisionnée if is_courant else ViewBilansAgregation.Recette_Economisée_Provisionnée

    data_stmt = (
        select(
            ViewBilansAgregation.Catégorie.label(col_cat),
            ViewBilansAgregation.Mois_Year.label("Annee"),
            (prop_recette + prop_recette_restante).label(col_rec_a_1),
            (prop_depense + prop_depense_non_epui).label(col_dep_a_1),
            prop_prov_depense_a.label(col_dep_a),
            prop_prov_recette_a.label(col_rec_a)
        )
        .where(
            or_(
                ViewBilansAgregation.Mois_Year == float(annee),
                ViewBilansAgregation.Mois_Year == float(annee - 1)
            )
        )
    )
    df_data = pd.read_sql_query(data_stmt, session.bind)

    cols_finales = list(df_categories.columns) + [col_dep_a_1, col_dep_a, col_rec_a_1, col_rec_a]

    if df_data.empty:
        return pd.DataFrame(columns=cols_finales)

    df_a_moins_1 = df_data[df_data["Annee"] == float(annee - 1)][[
        col_cat, col_dep_a_1, col_rec_a_1]]

    df_annee_a = df_data[df_data["Annee"] == float(annee)][[
        col_cat, col_dep_a, col_rec_a]]

    df_a_moins_1 = df_a_moins_1.groupby(col_cat, as_index=False).sum()
    df_annee_a = df_annee_a.groupby(col_cat, as_index=False).sum()

    result = pd.merge(df_categories, df_a_moins_1, on=col_cat, how="left")
    result = pd.merge(result, df_annee_a, on=col_cat, how="left")

    cols_numeriques = cols_finales[3:]
    result[cols_numeriques] = result[cols_numeriques].fillna(0.0)

    # Calculer l'indicateur
    # =========================================================================
    # AJOUT DES COLONNES CONDITIONNELLES (ALERTES / STATUTS)
    # =========================================================================
    col_statut_dep = f"Statut Dépense {annee}"
    col_statut_rec = f"Statut Recette {annee}"

    # Condition pour les Dépenses : Présente en A-1 mais absente/nulle en A
    # Logique NumPy : np.where(condition, valeur_si_vrai, valeur_si_faux)
    result[col_statut_dep] = np.where(
        (result[col_dep_a_1] != 0.0) & (result[col_dep_a] == 0.0),
        "⚠️",
        "✅"
    )

    result[col_statut_rec] = np.where(
        (result[col_rec_a_1] != 0.0) & (result[col_rec_a] == 0.0),
        "⚠️",
        "✅"
    )
    # On met à jour la liste des colonnes finales pour inclure nos statuts
    cols_finales.extend([col_statut_dep, col_statut_rec])

    # Sorting and final result
    result = result.sort_values(by=Categorie.categorie_groupe.name).reset_index(drop=True)

    return result[cols_finales]


def read_provisions_for_month(s: Session, month: date, is_courant: bool = True) -> pd.DataFrame:
    """ Returns all the aggregated provisions for a specific month.

    The returned DataFrame dynamically adapts its data source (Courant vs Economisée)
    depending on the `is_courant` flag, but unifies and renames the output columns
    to maintain a consistent contract for UI rendering components.

    :param s: An active SQLAlchemy Session object used to hook into the database connection.
    :type s: sqlalchemy.orm.Session
    :param month: The targeted month filtering the view (`view_bilans_agregation`).
    :type month: datetime.date
    :param is_courant: If True, queries operational columns. If False, queries savings columns.
    :type is_courant: bool, optional

    :returns: A DataFrame sorted by 'Catégorie Groupe' and 'Catégorie' containing:
        **Catégorie Groupe** (str) : The high-level grouping category.
        **Catégorie** (str) : The specific sub-category name.
        **Recette** (float) : Realized revenue.
        **Recette Provisionnée** (float) : Initially provisioned revenue.
        **Recette Reste** (float) : Remaining provisioned revenue left to be realized.
        **Dépense** (float) : Realized expenses.
        **Dépense Provisionnée** (float) : Initially provisioned expenses.
        **Dépense Reste** (float) : Non-exhausted or remaining provisioned expenses.
        **Solde sans provisions** (float) : Raw balance excluding provisions.
        **Solde avec provisions** (float) : Forecasted balance integrating provisions.
    :rtype: pandas.DataFrame
    """
    metadata_obj = MetaData()
    provisions = Table('view_bilans_agregation',
                       metadata_obj,
                       Column('Catégorie Groupe', String),
                       Column('Catégorie', String),
                       Column('Mois', Date),
                       Column('Recette Courante', Numeric),
                       Column('Recette Courante Provisionnée', Numeric),
                       Column('Recette Courante Provisionnée restante', Numeric),
                       Column('Dépense Courante', Numeric),
                       Column('Dépense Courante Provisionnée', Numeric),
                       Column('Dépense Courante Provisionnée non épuisée', Numeric),
                       Column('Recette Economisée', Numeric),
                       Column('Recette Economisée Provisionnée', Numeric),
                       Column('Recette Economisée Provisionnée restante', Numeric),
                       Column('Dépense Economisée', Numeric),
                       Column('Dépense Economisée Provisionnée', Numeric),
                       Column('Dépense Economisée Provisionnée restante', Numeric),
                       Column('Solde Courant + Provision', Numeric),
                       Column('Solde Courant', Numeric),
                       Column('Solde Total', Numeric),
                       Column('Solde Total + Provision', Numeric),
                       schema='dbview_schema')

    if not is_courant:
        stmt = select(provisions.c['Catégorie Groupe'], provisions.c['Catégorie'], provisions.c['Recette Economisée'],
                      provisions.c['Recette Economisée Provisionnée'],
                      provisions.c['Recette Economisée Provisionnée restante'],
                      provisions.c['Dépense Economisée'], provisions.c['Dépense Economisée Provisionnée'],
                      provisions.c['Dépense Economisée Provisionnée restante'],
                      provisions.c['Solde Total'],
                      provisions.c['Solde Total + Provision'])
    else:
        stmt = select(provisions.c['Catégorie Groupe'], provisions.c['Catégorie'], provisions.c['Recette Courante'],
                      provisions.c['Recette Courante Provisionnée'],
                      provisions.c['Recette Courante Provisionnée restante'],
                      provisions.c['Dépense Courante'], provisions.c['Dépense Courante Provisionnée'],
                      provisions.c['Dépense Courante Provisionnée non épuisée'],
                      provisions.c['Solde Courant'],
                      provisions.c['Solde Courant + Provision'])

    stmt = stmt.where(
        provisions.c['Mois'] == month).order_by(
        provisions.c['Catégorie Groupe'], provisions.c['Catégorie'])

    result = pd.read_sql(stmt, s.connection(), coerce_float=True, parse_dates=('Mois'))

    if not is_courant:
        result.rename(inplace=True, columns={'Recette Economisée': 'Recette',
                                             'Recette Economisée Provisionnée': 'Recette Provisionnée',
                                             'Recette Economisée Provisionnée restante': 'Recette Reste',
                                             'Dépense Economisée': 'Dépense',
                                             'Dépense Economisée Provisionnée': 'Dépense Provisionnée',
                                             'Dépense Economisée Provisionnée restante': 'Dépense Reste',
                                             'Solde Total': 'Solde sans provisions',
                                             'Solde Total + Provision': 'Solde avec provisions'})
    else:
        result.rename(inplace=True, columns={'Recette Courante': 'Recette',
                                             'Recette Courante Provisionnée': 'Recette Provisionnée',
                                             'Recette Courante Provisionnée restante': 'Recette Reste',
                                             'Dépense Courante': 'Dépense',
                                             'Dépense Courante Provisionnée': 'Dépense Provisionnée',
                                             'Dépense Courante Provisionnée non épuisée': 'Dépense Reste',
                                             'Solde Courant': 'Solde sans provisions',
                                             'Solde Courant + Provision': 'Solde avec provisions'}
                      )

    return result


def read_comptes(s: Session):
    """ Returns a list of accounts (class Compte)

    :returns:a list of objects of type Compte"""
    result = s.scalars(select(Compte).order_by(Compte.compte)).all()

    return result


def read_type_comptes(s: Session) -> list:
    """ returns the various compte types"""
    result = s.scalars(select(Compte.compte_type.distinct())).all()
    return result


def read_mouvements_df(s: Session, view: Iterable, offset_size, offset=0, search_filter="", sort_column=None,
                       sort_order: str = 'asc',
                       category_filter: str = None,
                       compte_filter: str = None,
                       month_filter: date = None,
                       reimbursable: bool = False,
                       affectable: bool = False, provisions: bool = False, transactions: bool = False,
                       economy_mode: bool = False,
                       job_id: int = 0,
                       tag_filter: str = None, faits_marquants: bool = False, skip_columns=None,
                       specific_date: date = None,
                       deactivated: bool = False,
                       specific_month: date = None,
                       specific_amount: float = None) -> pd.DataFrame:
    """ Utilisation de l'ORM """
    if skip_columns is None:
        skip_columns = []
    stmt = select(Mouvement.index, Mouvement.description, Mouvement.label_utilisateur, Mouvement.categorie,
                  Mouvement.compte,
                  Mouvement.date, Mouvement.mois, Mouvement.depense, Mouvement.recette, Mouvement.provision_payer,
                  Mouvement.provision_recuperer, Mouvement.no_de_reference, Mouvement.fait_marquant,
                  Mouvement.taux_remboursement, Mouvement.economie).where(
        Mouvement.date_out_of_bound == deactivated)

    if search_filter:
        pattern = f"%{search_filter}%"
        stmt = stmt.where(or_(Mouvement.description.ilike(pattern),
                              Mouvement.label_utilisateur.ilike(pattern)))
    if not category_filter is None:
        stmt = stmt.where(Mouvement.categorie == category_filter)
    if not compte_filter is None:
        stmt = stmt.where(Mouvement.compte == compte_filter)
    if economy_mode:
        stmt = stmt.where(Mouvement.economie == 'true')
    if reimbursable:
        stmt = stmt.where(and_(Mouvement.depense > 0,
                               or_(Mouvement.taux_remboursement == None, Mouvement.label_utilisateur == None,
                                   Mouvement.date_remboursement == None)))
    if affectable:
        stmt = stmt.where(
            and_(Mouvement.recette > 0, or_(Mouvement.label_utilisateur == None, Mouvement.date_remboursement == None)))
    if provisions:
        stmt = stmt.where(not_(and_(Mouvement.provision_payer == None, Mouvement.provision_recuperer == None)))
    if transactions:
        stmt = stmt.where(or_(Mouvement.depense != 0, Mouvement.recette != 0))
    if month_filter:
        stmt = stmt.where(Mouvement.mois == month_filter)
    if job_id > 0:
        stmt = stmt.where(Mouvement.job_id == job_id)
    if tag_filter:
        stmt = stmt.where(Mouvement.no_de_reference == tag_filter)
    if faits_marquants:
        stmt = stmt.where(Mouvement.fait_marquant != None)
    if specific_date:
        stmt = stmt.where(Mouvement.date == specific_date)
    if specific_month:
        stmt = stmt.where(Mouvement.mois == specific_month.replace(day=1))
    if specific_amount:
        stmt = stmt.where(or_(Mouvement.depense == specific_amount, Mouvement.recette == specific_amount))

    if sort_column and sort_column in Mouvement.__table__.c:
        col = Mouvement.__table__.c[sort_column]
        stmt = stmt.order_by(col.desc() if sort_order.lower() == 'desc' else col.asc())

    # Limiting and offsetting
    stmt = stmt.limit(offset_size).offset(offset)

    # returing the result
    df = pd.read_sql(stmt, s.connection())

    # Massaging the result
    df.fillna(
        value={'Recette': 0, 'Dépense': 0, 'Taux remboursement': 0, 'Provision à payer': 0, 'Provision à récupérer': 0},
        inplace=True)
    df['Solde'] = df['Recette'] - df['Dépense']
    df['Provision'] = df['Provision à récupérer'] - df['Provision à payer']
    if not view is None:
        df = df[view]

    return df


def read_mouvements(s: Session, start_date: date, end_date: date, account_name: str, transaction_only: bool = False) -> \
        list[Mouvement]:
    # Build the statement
    stmt = select(Mouvement).where(
        and_(Mouvement.date >= start_date, Mouvement.date <= end_date, Mouvement.date_out_of_bound == False)).where(
        Mouvement.compte == account_name)

    if transaction_only:
        stmt = stmt.where(not_(and_(Mouvement.depense == None, Mouvement.recette == None)))

    # execute the query
    return s.scalars(stmt).all()


def read_recettes(s: Session, view: Iterable, offset_size, offset=0, search_filter="", sort_column=None,
                  category_filter: str = None,
                  month_filter: date = None) -> pd.DataFrame:
    """ Récupère l'ensemble des recettes avec un offset """
    stmt = select(Mouvement.index, Mouvement.organisme, Mouvement.description, Mouvement.label_utilisateur,
                  Mouvement.categorie,
                  Mouvement.date, Mouvement.mois, Mouvement.recette, Mouvement.date_remboursement).where(
        Mouvement.date_out_of_bound == False).where(Mouvement.recette > 0)

    if search_filter:
        stmt = stmt.where(or_(Mouvement.description.ilike(f"%%{search_filter}%%"),
                              Mouvement.label_utilisateur.ilike(f"%%{search_filter}%%")))
    if not category_filter is None:
        stmt = stmt.where(Mouvement.categorie == category_filter)
    if month_filter:
        stmt = stmt.where(Mouvement.date.between(month_filter.replace(day=1),
                                                 month_filter.replace(day=1) + relativedelta.relativedelta(months=1)))
    if sort_column:
        stmt = stmt.order_by(Mouvement.__table__.c[sort_column].desc())

    # Limiting and offsetting
    stmt = stmt.limit(offset_size).offset(offset)

    # returing the result
    df = pd.read_sql(stmt, s.connection())

    # Massaging the result
    if not view is None:
        df = df[view]

    return df


def read_refundable_expenses(session: Session, included_all_refunded: bool, included_cancelled: bool) -> pd.DataFrame:
    """
        Récupère sous forme de DataFrame Pandas la liste des dépenses éligibles à un remboursement
        issues de la vue 'dbview_schema.view_comptes'.

        :param session: Session SQLAlchemy active connectée à la base de données.
        :param included_all_refunded: Si False, exclut les dépenses dont le montant déjà remboursé
                                      (recette_by_remboursement) est supérieur ou égal au montant attendu
                                      (du_by_remboursement). Si True, inclut toutes les dépenses éligibles,
                                      même totalement remboursées.
        :param included_cancelled: Si False, exclut les dépenses explicitement flaggées comme abandonnées (remboursement a échoué)

        :returns: Un DataFrame Pandas contenant l'ensemble des attributs du modèle VDepense pour les lignes filtrées :
            - index (int) : Identifiant unique de l'opération dans la vue.
            - Date remboursement (date, optional) : Date effective ou estimée du remboursement.
            - Catégorie (str, optional) : Catégorie budgétaire associée à la dépense.
            - Dépense (float) : Montant de la dépense engagée (strictement supérieur à 0).
            - du_by_remboursement (float, optional) : Montant théorique devant faire l'objet d'un remboursement (strictement supérieur à 0).
            - recette_by_remboursement (float, optional) : Montant du remboursement déjà perçu à ce jour.
            - Date (date, optional) : Date d'exécution de la dépense originale.
            - Mois (date, optional) : Mois comptable de l'opération.
        """

    # Construction de la requête avec sélection stricte des colonnes demandées
    stmt = select(VDepense).where(VDepense.depense > 0).where(VDepense.du_by_remboursement > 0)

    if not included_all_refunded:
        stmt = stmt.where(or_(VDepense.recette_by_remboursement.is_(None),
                              VDepense.recette_by_remboursement < VDepense.du_by_remboursement - 0.1))

    if not included_cancelled:
        stmt = stmt.where(or_(not_(VDepense.remboursement_abandonne), VDepense.remboursement_abandonne.is_(None)))

    stmt = stmt.order_by(VDepense.date_operation.desc())

    # Exécution de la requête via pandas.read_sql
    df = pd.read_sql(sql=stmt, con=session.bind)

    return df


def read_attached_expenses(s: Session, parent_label: str, parent_date_remboursement: date) -> pd.DataFrame:
    """
    Récupère l'ensemble des recettes attachées à un tuple (label, date de remboursement)

    :param parent_date_remboursement: Date de remboursement de la dépense parente
    :param parent_label: Label de la dépense parente
    :param s: la session
    :return: un dataframe avec les informations clé
    - index de la recette
    - Organisme
    - Description de la transaction
    - Recette
    - Date de la transaction
    - Mois de la transaction

    """
    # Construction de la requêete
    stmt = select(VDepense.index, VDepense.organisme, VDepense.description, VDepense.recette, VDepense.date_operation,
                  VDepense.mois).where(VDepense.recette > 0).where(VDepense.description == parent_label).where(
        VDepense.date_remboursement == parent_date_remboursement)
    # Exécution de la requête
    df = pd.read_sql(sql=stmt, con=s.bind)

    return df


def read_groups(s: Session) -> pd.DataFrame:
    """ Returns a dataframe with two columns : patterns, and classes"""
    # Selection of the patterns
    metadata_obj = MetaData()
    classes = Table('classifiers', metadata_obj,
                    Column('patterns', String),
                    Column('classes', String),
                    schema='public')
    stmt = select(classes).order_by(classes.c['classes'])
    df_classes = pd.read_sql(stmt, s.connection())
    return df_classes


def read_categorized_provisions(s: Session, category_filter: str, month: date, number_months: int,
                                economy_mode: bool) -> pd.DataFrame:
    """ This function calculates, for a given category, the total expenses and recipes, comparing between actual and forecast

    :returns: A dataframe with following columns :
    - Group
    - Année (int)
    - Mois (int)
    - Provision à payer
    - Dépense
    - Provision à récupérer
    - Recette
    - Δ Dépense
     - Δ Recette"""
    end_month = month + relativedelta.relativedelta(months=number_months)
    str_economy = 'true' if economy_mode else 'false'
    stmt = select(Mouvement.description, Mouvement.depense, Mouvement.provision_payer, Mouvement.recette,
                  Mouvement.provision_recuperer, Mouvement.mois).where(Mouvement.date_out_of_bound == False,
                                                                       Mouvement.categorie == category_filter,
                                                                       Mouvement.mois >= month,
                                                                       Mouvement.mois < end_month,
                                                                       Mouvement.economie == str_economy)

    df_classes = read_groups(s)

    # reading the dataframe
    df = pd.read_sql(stmt, s.connection(), parse_dates='Mois')

    # Classifying
    df['Group'] = df['Description'].apply(classify, classification_matrix=df_classes.values)

    # Grouping
    df = df.drop(['Description', 'Mois'], axis=1).groupby(['Group', df['Mois'].dt.month], as_index=False).sum()

    # Calculating differences
    df['Δ Dépense'] = df['Provision à payer'] - df['Dépense']
    df['Δ Recette'] = df['Recette'] - df['Provision à récupérer']
    # Rounding
    df = df.round(2)
    # returning the result
    return df


def read_groups_by_categories(s: Session, category_filter: str, economy_mode: bool) -> pd.DataFrame:
    """ This function calculates, for a given category, which groups are used

    :returns: A dataframe with following columns :
    - Group"""
    str_economy = 'true' if economy_mode else 'false'
    stmt = select(Mouvement.description.distinct()).where(Mouvement.date_out_of_bound == False,
                                                          Mouvement.categorie == category_filter,
                                                          Mouvement.economie == str_economy)

    df_classes = read_groups(s)

    # reading the dataframe
    df = pd.read_sql(stmt, s.connection())

    # Classifying
    df['Group'] = df['Description'].apply(classify, classification_matrix=df_classes.values)

    # Grouping
    df = df[['Group']].drop_duplicates()

    # returning the result
    return df


def read_categories(s: Session):
    """ Returns a list of categories (class Catégorie)

    :returns:a list of object of type Catégorie"""
    return s.scalars(select(Categorie).order_by(Categorie.categorie)).all()


def read_events(s: Session, category: str = None):
    """ returns a tuple of headers, data, for use in a dataframe"""
    stmt = select(Mouvement.date_remboursement, Mouvement.label_utilisateur,
                  func.sum(Mouvement.depense).label("Dépense"),
                  func.sum(Mouvement.recette).label("Recette")).where(
        and_(Mouvement.date_remboursement != None, Mouvement.categorie == category,
             Mouvement.date_out_of_bound == False)).group_by(
        Mouvement.date_remboursement, Mouvement.label_utilisateur).order_by(
        Mouvement.date_remboursement.desc()).limit(50)

    return pd.read_sql(stmt, s.connection())


def read_transaction(session: Session, index: int) -> Mouvement:
    return session.scalar(select(Mouvement).where(Mouvement.index == int(index)))


def read_yearly_realise(session: Session, is_provision: bool, is_depense: bool, is_economie: bool, category: str,
                        annee: int,
                        group: str = None) -> pd.DataFrame:
    # récupérer les mouvements
    stmt = select(Mouvement.mois, Mouvement.description, Mouvement.depense, Mouvement.recette,
                  Mouvement.provision_payer.label('Dépense Provisionnée'),
                  Mouvement.provision_recuperer.label('Recette Provisionnée')).where(
        Mouvement.date_out_of_bound == False).where(Mouvement.categorie == category).where(
        Mouvement.mois.between(date(annee, 1, 1), date(annee, 12, 1)))
    if is_economie:
        stmt = stmt.where(Mouvement.economie == 'true')

    df = pd.read_sql(stmt, session.connection())
    # récupérer les classes
    classes = read_groups(session)

    # classifier
    df['Classe'] = df['Description'].apply(classify, classification_matrix=classes.values)

    # If a group is specified, filter
    if not group is None:
        df = df.loc[df['Classe'] == group]

    # Aggregate
    if is_provision:
        df = df.groupby(['Mois'], as_index=False)[
            ['Dépense Provisionnée' if is_depense else 'Recette Provisionnée']].sum().round(2)
    else:
        df = df.groupby(['Mois'], as_index=False)[['Dépense' if is_depense else 'Recette']].sum().round(2)

    return df


def read_groups_of_category(session: Session, category: str, annee: int,
                            group: str = None) -> pd.DataFrame:
    # récupérer les mouvements
    stmt = select(Mouvement.description.distinct()).where(
        Mouvement.date_out_of_bound == False).where(Mouvement.categorie == category).where(
        Mouvement.mois.between(date(annee, 1, 1), date(annee, 12, 1)))
    df = pd.read_sql(stmt, session.connection())
    # récupérer les classes
    classes = read_groups(session)

    # classifier
    df['Classe'] = df['Description'].apply(classify, classification_matrix=classes.values)

    df = df[['Classe']].drop_duplicates()

    return df


def read_solde(s: Session, compte: str, period_begin: date, period_end: date) -> pd.DataFrame:
    """ calculates the running saldo"""
    stmt = select(Mouvement.date, Mouvement.depense, Mouvement.recette).where(Mouvement.compte == compte).where(
        Mouvement.date_out_of_bound == False)
    df = pd.read_sql(stmt, s.connection(), coerce_float=True, parse_dates='Date')

    # Transformation
    df = df.fillna(0)
    df['Solde'] = df['Recette'] - df['Dépense']
    df = df.groupby('Date')[['Solde']].sum()
    df = df.loc[df.index.date <= period_end]
    df = df.sort_index()
    df['Cumul'] = df['Solde'].cumsum()
    df = df.loc[df.index.date >= period_begin]
    # rounding
    df = df.round(2)

    # extra date
    df['Jour'] = df.index.date

    # End
    return df[['Jour', 'Solde', 'Cumul']].sort_index(ascending=True)


def read_grouped_transactions(s: Session, compte_type: str, period_begin: date, period_end: date) -> pd.DataFrame:
    """ calculates the running saldo for all accounts"""
    # --- STEP 1 : calculates the starting saldos
    stmt = select(Mouvement.compte, Mouvement.depense, Mouvement.recette).join(
        Compte).where(
        Mouvement.date_out_of_bound == False).where(Mouvement.date < period_begin).where(
        Compte.compte_type == compte_type).where(Compte.compte_actif == True)
    df = pd.read_sql(stmt, s.connection(), coerce_float=True, parse_dates='Date')

    # aggregate
    df = df.groupby(['Compte'])[['Dépense', 'Recette']].sum().fillna(0).round(2)
    df['Solde'] = df['Recette'] - df['Dépense']
    df = df.drop(columns=['Dépense', 'Recette'])
    df = df.reset_index()
    df['Date'] = period_begin

    # 2. Création de la plage de dates complète
    all_dates = pd.date_range(start=period_begin, end=period_end, freq='D')

    # Création d'un MultiIndex complet
    full_index = pd.MultiIndex.from_product(
        [df['Compte'].unique(), all_dates],
        names=['Compte', 'Date']
    )

    # 4. On réindexe le dataframe
    # On met d'abord l'index sur Compte et Date, puis on réindexe avec le complet
    df_exploded = (
        df.set_index(['Compte', 'Date'])
        .reindex(full_index)
        .sort_index()
    )

    # 5. REMPLISSAGE (La partie magique)
    # On groupe par compte pour ne pas mélanger les soldes, et on remplit vers le bas
    df_exploded['Solde'] = df_exploded.groupby(level='Compte')['Solde'].ffill().fillna(0)

    #  --- STEP 2 : calculates the variations in the period ---
    stmt = select(Mouvement.compte, Mouvement.date, Mouvement.depense, Mouvement.recette).join(
        Compte).where(
        Mouvement.date_out_of_bound == False).where(Mouvement.date >= period_begin).where(
        Mouvement.date <= period_end).where(
        Compte.compte_type == compte_type)
    df = pd.read_sql(stmt, s.connection(), coerce_float=True, parse_dates='Date')

    # aggregate
    df = df.groupby(['Compte', 'Date'])[['Dépense', 'Recette']].sum().fillna(0).round(2).sort_index()
    df['Delta'] = pd.to_numeric(df['Recette'] - df['Dépense'])
    df['Cumul'] = df.groupby(level='Compte')['Delta'].cumsum()
    df = df.drop(columns=['Dépense', 'Recette', 'Delta'])

    # --- STEP 3 : join the saldos and the variations ---
    df_all = df_exploded.join(df)
    df_all['Cumul'] = df_all.groupby(level='Compte')['Cumul'].ffill().fillna(0)

    # --- END : calculation
    df_all['Solde'] = df_all['Solde'] + df_all['Cumul']

    return df_all


def read_soldes(s: Session, compte_type: str) -> pd.DataFrame:
    """ Récupère les soldes des comptes courants"""
    """ Returns the current accounts"""
    metadata_obj = MetaData()
    soldes = Table('view_solde_actuel',
                   metadata_obj,
                   Column('Compte', String),
                   Column('Type Compte', String),
                   Column('Date', Date),
                   Column('Solde Compte Actuel', Numeric),
                   schema='dbview_schema'
                   )

    values = pd.read_sql(select(soldes.c["Compte"], soldes.c["Date"], soldes.c["Solde Compte Actuel"]).where(
        soldes.c['Type Compte'] == compte_type), s.connection())

    return values


def read_salaries(s: Session, mois: date = None) -> list:
    """ calls the salaries and provides a list of values"""
    metadata_obj = MetaData()
    salaires = Table('view_salaires_nets',
                     metadata_obj,
                     Column('mois', Date),
                     Column('salaire_net', Numeric),
                     Column('prime_net', Numeric),
                     Column('impot_salaire', Numeric),
                     Column('impot_prime', Numeric),
                     Column('logement', Numeric),
                     Column('autre', Numeric),
                     Column('total', Numeric),
                     schema='dbview_schema')

    if mois == None:
        return pd.read_sql(select(salaires), s.connection(), parse_dates='mois')
    else:
        return pd.read_sql(select(salaires).where(salaires.c['mois'] == mois), s.connection(), parse_dates='mois')


def read_max_number(s: Session) -> int:
    result = s.scalar(select(Mouvement.no).order_by(Mouvement.no.desc()))
    return int(result)


def read_remaining_provisioned_expenses(s: Session):
    """ function to get an ordered list of remaining provisioned expenses
    :returns: set of tuples (Mois, Catégorie, Dépenses Courante Provisionnée Non Epuisée)"""
    metadata_obj = MetaData()
    remaining_table = Table('view_bilans_agregation',
                            metadata_obj,
                            Column('Mois', Date),
                            Column('Catégorie', String),
                            Column('Dépense Courante Provisionnée non épuisée', Numeric),
                            Column('Recette Economisée Provisionnée restante', Numeric),
                            schema='dbview_schema')

    results = s.execute(
        select(remaining_table).where(
            and_(
                remaining_table.c['Dépense Courante Provisionnée non épuisée'] > 0,
                remaining_table.c['Mois'] < date.today() - timedelta(days=date.today().day - 1),
                remaining_table.c['Dépense Courante Provisionnée non épuisée'] != remaining_table.c[
                    'Recette Economisée Provisionnée restante']
            )).order_by(remaining_table.c['Mois'].desc())
    )
    return results


# ---------------------------
# INSERT or UPDATE functions
# ---------------------------
def create_new_job_import() -> Job:
    """ Initialises a new job with a specific keyword"""
    return Job(job_key=Job.type_import, job_timestamp=datetime.now())


def insert_comptes(s: Session, new_rows, commit: bool = True) -> int:
    for row in new_rows:
        nouvel_obj = Compte(
            compte=row.get(Compte.compte.name),
            compte_minuscule=row.get(Compte.compte_minuscule.name),
            compte_type=row.get(Compte.compte_type.name, "Courant"),
            compte_actif=row.get(Compte.compte_actif.name, True)
        )
        s.add(nouvel_obj)

    # end, we commit
    try:
        if commit:
            s.commit()
            return len(new_rows)
        else:
            return int(0)
    except IntegrityError as e:
        s.rollback()
        raise RepositoryIntegrityError("Violation d'intégrité au moment d'insérer de nouvelles catégories") from e
    except OperationalError as e:
        s.rollback()
        raise RepositoryOperationalError("Erreur opérationnelle pour la classe Catégorie") from e
    except Exception as e:
        s.rollback()
        raise RepositoryError("Erreur générale au moment de la sauvegarde dans Catégorie") from e


def update_comptes(s: Session, dict_pk_updates: dict, commit: bool = True) -> int:
    """Met à jour en masse les propriétés des comptes spécifiés.

        Args:
            s (Session): La session SQLAlchemy active.
            dict_pk_updates (Dict[Any, Dict[str, Any]]): Dictionnaire dont les clés sont
                les clés primaires des catégories et les valeurs sont les dictionnaires
                des propriétés à modifier (ex: {'categorie_groupe': 'VIP'}).
            commit (bool, optional): Si True, valide la transaction en BDD à la fin
                des traitements. Par défaut à True.

        Returns:
            int: Le nombre de catégories effectivement modifiées.

        Raises:
            RepositoryIntegrityError: En cas de violation de contrainte BDD.
            RepositoryError: En cas d'erreur de persistance inattendue.
        """
    impacted_records = int(0)

    # Whitelist des attributs autorisés pour éviter tout SettingAttribute non désiré
    allowed_fields = {
        Compte.compte_type.name: Compte.compte_type.key,
        Compte.compte_actif.name: Compte.compte_actif.key}

    try:
        for key, updates in dict_pk_updates.items():
            # récupérer l'objet impacté
            cmp = s.get(Compte, key)

            if cmp and updates:
                has_changed = False
                for field_name, field_key in allowed_fields.items():
                    if field_name in updates:
                        print(f"field {field_name} found")
                        setattr(cmp, field_key, updates[field_name])
                        has_changed = True
                if has_changed:
                    impacted_records += 1
                    s.add(cmp)
            else:
                print(f"compte {key} not found")

        # Fin des modifications
        if commit:
            s.commit()
            return impacted_records
        else:
            return int(0)
    except IntegrityError as e:
        s.rollback()
        raise RepositoryIntegrityError("Violation d'intégrité pour la classe Compte") from e
    except OperationalError as e:
        s.rollback()
        raise RepositoryOperationalError("Erreur opérationnelle pour la classe Compte") from e
    except Exception as e:
        s.rollback()
        raise RepositoryError("Erreur générale au moment de la sauvegarde dans Compte") from e


def insert_categories(s: Session, new_rows, commit: bool = True) -> int:
    for row in new_rows:
        nom = row.get(Categorie.categorie.name)
        groupe = row.get(Categorie.categorie_groupe.name)
        ordre = row.get(Categorie.categorie_order.name)
        type = row.get(Categorie.provision_type.name)

        nouvel_obj = Categorie(
            categorie=nom,
            categorie_groupe=groupe,
            categorie_order=ordre,
            provision_type=type
        )
        s.add(nouvel_obj)

    # end, we commit
    try:
        if commit:
            s.commit()
            return len(new_rows)
        else:
            return int(0)
    except IntegrityError as e:
        s.rollback()
        raise RepositoryIntegrityError("Violation d'intégrité au moment d'insérer de nouvelles catégories") from e
    except OperationalError as e:
        s.rollback()
        raise RepositoryOperationalError("Erreur opérationnelle pour la classe Catégorie") from e
    except Exception as e:
        s.rollback()
        raise RepositoryError("Erreur générale au moment de la sauvegarde dans Catégorie") from e


def update_categories(s: Session, dict_pk_updates: dict, commit: bool = True) -> int:
    """Met à jour en masse les propriétés des catégories spécifiées.

        Args:
            s (Session): La session SQLAlchemy active.
            dict_pk_updates (Dict[Any, Dict[str, Any]]): Dictionnaire dont les clés sont
                les clés primaires des catégories et les valeurs sont les dictionnaires
                des propriétés à modifier (ex: {'categorie_groupe': 'VIP'}).
            commit (bool, optional): Si True, valide la transaction en BDD à la fin
                des traitements. Par défaut à True.

        Returns:
            int: Le nombre de catégories effectivement modifiées.

        Raises:
            RepositoryIntegrityError: En cas de violation de contrainte BDD.
            RepositoryError: En cas d'erreur de persistance inattendue.
        """
    impacted_records = int(0)

    # Whitelist des attributs autorisés pour éviter tout SettingAttribute non désiré
    allowed_fields = {
        Categorie.categorie_groupe.name: Categorie.categorie_groupe.key,
        Categorie.categorie_order.name: Categorie.categorie_order.key,
        Categorie.provision_type.name: Categorie.provision_type.key
    }
    try:
        for key, updates in dict_pk_updates.items():
            # récupérer l'objet impacté
            cat = s.get(Categorie, key)

            if cat and updates:
                has_changed = False
                for field_name, field_key in allowed_fields.items():
                    if field_name in updates:
                        setattr(cat, field_key, updates[field_name])
                        has_changed = True
                if has_changed:
                    impacted_records += 1
                    s.add(cat)

        # Fin des modifications
        if commit:
            s.commit()
            return impacted_records
        else:
            return int(0)
    except IntegrityError as e:
        s.rollback()
        raise RepositoryIntegrityError("Violation d'intégrité pour la classe Catégorie") from e
    except OperationalError as e:
        s.rollback()
        raise RepositoryOperationalError("Erreur opérationnelle pour la classe Catégorie") from e
    except Exception as e:
        s.rollback()
        raise RepositoryError("Erreur générale au moment de la sauvegarde dans Catégorie") from e


def insert_map(s: Session, new_rows, commit: bool = True):
    for row in new_rows:
        nouvel_obj = MapCategorie(
            keyword=row.get(MapCategorie.keyword.name),
            categorie=row.get(MapCategorie.categorie.name),
            declarant=row.get(MapCategorie.declarant.name),
            organisme=row.get(MapCategorie.organisme.name),
            monthshift=row.get(MapCategorie.monthshift.name),
            inactif=row.get(MapCategorie.inactif.name),
            employeur=row.get(MapCategorie.employeur.name))
        s.add(nouvel_obj)

    # Le nouvel objet ne peut être ajouté que si il n'est pas en conflit avec des objets existants
    conflicting_maps = find_active_maps(s, nouvel_obj.keyword)
    number_of_conflits = len(conflicting_maps)
    if number_of_conflits == 0:
        s.add(nouvel_obj)

    # end, we commit
    try:
        if commit:
            s.commit()
            return len(new_rows)
        else:
            return int(0)
    except IntegrityError as e:
        s.rollback()
        raise RepositoryIntegrityError("Violation d'intégrité au moment d'insérer de nouvelles maps") from e
    except OperationalError as e:
        s.rollback()
        raise RepositoryOperationalError("Erreur opérationnelle pour la classe Map") from e
    except Exception as e:
        s.rollback()
        raise RepositoryError("Erreur générale au moment de la sauvegarde dans Map") from e


@dataclass
class UpdateMapResult:
    keyword_id: object
    success: bool
    conflicting_keywords: list[str] = field(default_factory=list)
    updated_repr: str | None = None
    reason: str | None = None


def update_maps(s: Session, dict_pk_updates: dict, commit: bool = True) -> list[UpdateMapResult]:
    """Met à jour un lot d'enregistrements ``MapCategorie`` en respectant une liste blanche.

        Pour chaque clé primaire fournie, la fonction vérifie l'existence de l'objet,
        applique uniquement les attributs autorisés et contrôle la réactivation d'une
        entrée inactive afin d'éviter tout conflit avec des correspondances actives.
        En cas d'erreur SQLAlchemy, la transaction courante est annulée (``rollback``)
        avant de lever l'exception métier correspondante.

        Args:
            s: Session SQLAlchemy active utilisée pour les lectures, écritures et
                la gestion transactionnelle.
            dict_pk_updates: Correspondance ``{pk: updates}`` associant chaque clé
                primaire de ``MapCategorie`` au dictionnaire des champs à modifier
                (clés alignées sur ``MapCategorie.<champ>.name``).
            commit: Si ``True``, valide la transaction par ``commit()`` ; sinon,
                effectue un ``flush()`` pour laisser le contrôle à l'appelant.

        Returns:
            Liste ordonnée d'objets ``UpdateMapResult`` décrivant, pour chaque clé
            traitée, le succès de l'opération, les mots-clés en conflit éventuels,
            la représentation textuelle mise à jour et un code motif le cas échéant.

        Raises:
            RepositoryIntegrityError: En cas de violation de contrainte d'intégrité
                (unicité, clé étrangère, non-nullité).
            RepositoryOperationalError: En cas d'incident opérationnel de base ou
                de connexion.
            RepositoryError: Pour toute autre erreur ``SQLAlchemyError`` survenue
                durant le traitement.
        """

    # Whitelist des attributs autorisés pour éviter tout SettingAttribute non désiré
    allowed_fields = {
        MapCategorie.categorie.name: MapCategorie.categorie.key,
        MapCategorie.declarant.name: MapCategorie.declarant.key,
        MapCategorie.organisme.name: MapCategorie.organisme.key,
        MapCategorie.monthshift.name: MapCategorie.monthshift.key,
        MapCategorie.employeur.name: MapCategorie.employeur.key,
        MapCategorie.inactif.name: MapCategorie.inactif.key
    }

    results: list[UpdateMapResult] = []

    try:
        for pk, updates in dict_pk_updates.items():
            # récupérer l'objet impacté
            cmp = s.get(MapCategorie, pk)
            if cmp is None:
                results.append(UpdateMapResult(keyword_id=pk, success=False, reason="not_found"))
                continue
            if not updates:
                results.append(UpdateMapResult(keyword_id=pk, success=True, updated_repr=str(cmp)))
                continue

            conflicts: list[str] = []
            updateable = True

            if MapCategorie.inactif.name in updates:
                target_inactive = bool(updates[MapCategorie.inactif.name])
                if cmp.inactif and not target_inactive:
                    conflicting_maps = find_active_maps(s, pk)
                    conflicts = [m.keyword for m in conflicting_maps]
                    updateable = len(conflicts) == 0

            if not updateable:
                results.append(
                    UpdateMapResult(
                        keyword_id=pk,
                        success=False,
                        conflicting_keywords=conflicts,
                        reason="conflict_active_maps",
                    )
                )
                continue

            has_changed = False
            for field_name, field_key in allowed_fields.items():
                if field_name in updates:
                    new_val = updates[field_name]
                    if getattr(cmp, field_key) != new_val:
                        setattr(cmp, field_key, new_val)
                        has_changed = True

            if has_changed:
                s.add(cmp)

            results.append(
                UpdateMapResult(
                    keyword_id=pk,
                    success=True,
                    updated_repr=str(cmp),
                )
            )

        # Fin des modifications
        if commit:
            s.commit()
        else:
            s.flush()

        return results
    except IntegrityError as e:
        s.rollback()
        raise RepositoryIntegrityError("Violation d'intégrité pour la classe MapCategorie") from e
    except OperationalError as e:
        s.rollback()
        raise RepositoryOperationalError("Erreur opérationnelle pour la classe MapCategorie") from e
    except Exception as e:
        s.rollback()
        raise RepositoryError("Erreur générale au moment de la sauvegarde dans MapCategorie") from e


def insert_mouvement(session: Session, template: Mouvement, commit: bool = True):
    """ Generates a transaction"""
    # retrieve the last valid number
    max_number = read_max_number(session)
    # create a job
    job = Job(job_key=Job.type_import, job_timestamp=datetime.now())
    # assign the movement
    template.job = job
    # add the metadata
    template.no = max_number
    template.date_insertion = date.today()
    # verify
    template.check_myself()

    session.add(template)
    # Commit
    if commit:
        try:
            session.commit()
        except IntegrityError as e:
            session.rollback()
            raise RepositoryIntegrityError(f"Violation d'intégrité en tentant d'insérer le template {template}") from e
        except OperationalError as e:
            session.rollback()
            raise RepositoryOperationalError(
                f"Erreur opérationnelle en tentant d'insérer le template {template}") from e
        except Exception as e:
            session.rollback()
            raise RepositoryError(f"Erreur générale en tentant d'insérer le template {template}") from e


def update_detach_transaction(session: Session, index: int) -> str:
    transact = session.get(Mouvement, ident=index)
    if transact is None:
        raise OperationalError(f"Couldn't find transaction with index {index}")

    transact.date_remboursement = None
    transact.label_utilisateur = transact.description
    result = str(transact)
    session.commit()
    return result


def update_cancel_refund(session: Session, index: int) -> str:
    transact = session.get(Mouvement, ident=index)
    if transact is None:
        raise OperationalError(f"Couldn't find transaction with index {index}")

    transact.remboursement_abandonne = True
    transact.date_abandon_remboursement = dt.date.today()
    result = str(transact)
    session.commit()
    return result


def update_mouvements(session: Session, indexes: list[int], key_values: dict, commit: bool = True):
    """ Applies a mass update"""
    result = []
    # retrieve the movement
    for i in indexes:
        mvt = session.get(Mouvement, ident=i)
        if not mvt is None:
            for k, v in key_values.items():
                setattr(mvt, k, v)

            mvt.check_myself()
            result += [str(mvt)]
            session.add(mvt)

    # End of the loop. Committing
    msg = f"en tentant d'insérer les mouvements indexés par : {'|'.join(result)}"
    if commit:
        try:
            session.commit()
            return result
        except IntegrityError as e:
            session.rollback()
            raise RepositoryIntegrityError(
                f"Violation d'intégrité {msg}") from e
        except OperationalError as e:
            session.rollback()
            raise RepositoryOperationalError(
                f"Erreur opérationnelle {msg}") from e
        except Exception as e:
            session.rollback()
            raise RepositoryError(f"Erreur générale {msg}") from e


def cleanup_mouvements(s: Session, indexes: list[int], to_suppress: str):
    """
    Fonction qui supprime du label utilisateur d'une transaction
    :param s: la session de base
    :param indexes:
    :param to_suppress:
    :return:
    """
    impacted_mvts = s.scalars(select(Mouvement).where(Mouvement.index.in_(indexes))).all()
    for mvt in impacted_mvts:
        mvt.suppress_pattern(to_suppress)

    try:
        s.commit()
    except IntegrityError as e:
        s.rollback()
        raise RepositoryIntegrityError(f"Violation d'intégrité") from e


def deactivate_mouvement(s: Session, indexes: list[int]):
    mvts = s.scalars(select(Mouvement).where(Mouvement.index.in_(indexes))).all()
    for m in mvts:
        m.date_out_of_bound = True
        s.add(m)
    s.flush()
    s.commit()


def close_provision(s: Session, mois: date, category: str, remaining: float):
    # and we create a transaction for it.
    # Create a new job
    job = Job(job_key=Job.type_shut, job_timestamp=datetime.now())
    s.add(Mouvement(date=date.today(),
                    description='Automatic closing of provision',
                    label_utilisateur=f'Fermeture provision pour catégorie {category}',
                    categorie=category,
                    mois=mois,
                    date_insertion=date.today(),
                    provision_payer=float(-remaining),
                    no=0,
                    job=job
                    ))


def create_salaries(s: Session, parent_id: int, mois: dt.date, simulate: bool):
    """ Créer des salaires pour un mois donné
    IMPORTANT : toujours convertir explicitement les floats !"""
    print(f'Attempting to generate salary for month : {mois}')

    # Constants
    compte = 'Crédit Agricole'
    categorie_salaire = 'Salaire'
    categorie_impot = 'Impôt Revenu'
    categorie_ail = 'Ail'
    categorie_note_de_frais = 'Notes De Frais'
    date_insertion = dt.date.today()

    # Création du numéro de transaction
    maxnumber = read_max_number(s) + 1
    print(f'max number retrieved : {maxnumber}')
    # retrieve salarial data
    print(f'trying to retrieve salaries for  {mois}')
    salaire_dataframe = read_salaries(s, mois)
    print(f'infos salaires retrieved : {salaire_dataframe}')
    # convert it to a dict
    salaire_infos = {k: s[0] for k, s in salaire_dataframe.items()}

    # try to find the original salary

    # salaire found. Do it.
    salaire_transaction = s.get(Mouvement, parent_id)
    date_salaire = salaire_transaction.date
    print(f'salary transaction found : {salaire_transaction}')

    # Create the job
    salaire_job = Job(job_key=Job.type_salary, job_mois=mois, job_timestamp=dt.datetime.now())
    s.add(salaire_job)
    print(f'Job created : {salaire_job}')

    # Create the transactions
    to_insert = []
    to_insert.append(Mouvement(description=f'Salaire net pour le mois {mois}',
                               recette=float(salaire_infos['salaire_net']),
                               depense=float(0),
                               categorie=categorie_salaire,
                               )
                     )

    to_insert.append(Mouvement(description=f'Impôt revenu sur le salaire du {mois}',
                               recette=float(0),
                               depense=float(-salaire_infos['impot_salaire']),
                               categorie=categorie_impot,
                               )
                     )

    to_insert.append(Mouvement(description=f'AIL net pour le mois {mois}',
                               recette=float(salaire_infos['logement']),
                               depense=float(0),
                               categorie=categorie_ail,
                               )
                     )

    if salaire_infos['autre'] > 0:
        to_insert.append(Mouvement(description=f'Notes de frais pour le {mois}',
                                   recette=float(salaire_infos['autre']),
                                   depense=float(0),
                                   categorie=categorie_note_de_frais,
                                   )
                         )

    if salaire_infos['prime_net'] > 0:
        to_insert.append(Mouvement(description=f'Prime nette pour le mois {mois}',
                                   recette=float(salaire_infos['prime_net']),
                                   depense=float(0),
                                   categorie=categorie_salaire,
                                   economie='true',
                                   )
                         )

        to_insert.append(Mouvement(description=f'Impôt sur la prime pour le mois {mois}',
                                   recette=float(0),
                                   depense=float(-salaire_infos['impot_prime']),
                                   categorie=categorie_impot,
                                   economie='true',
                                   )
                         )
    # add the general metadata
    for mvt in to_insert:
        mvt.date = date_salaire
        mvt.date_insertion = date_insertion
        mvt.no = maxnumber
        mvt.index_parent = parent_id
        mvt.job = salaire_job
        mvt.label_utilisateur = mvt.description
        mvt.declarant = salaire_transaction.declarant
        mvt.employeur = salaire_transaction.employeur
        mvt.mois = mois
        mvt.compte = compte
        # appending to the session
        s.add(mvt)

    # modify the original salary
    if salaire_transaction != None:
        salaire_transaction.recette_initiale = salaire_transaction.recette
        salaire_transaction.recette = 0
        s.add(salaire_transaction)
        print(f'Original transaction neutralized')

    # Closing the session and committing
    s.flush()
    if not simulate:
        s.commit()
        print(f'Salary import done')
    else:
        print(f'No import, just simulating')


def save_capital_reimbursements(e: Engine, reimbursement_scheme: pd.Series, target_account: str, target_category: str,
                                start_date: date):
    """ Loads the reimbursements"""
    # create the session
    with Session(e) as session:
        # deactivate the previous ones
        previous_payments = session.scalars(select(Mouvement).where(Mouvement.compte == target_account))
        for p in previous_payments:
            p.date_out_of_bound = True
        # Create the new ones
        # retrieve the last valid number
        max_number = read_max_number(session)
        # create a job
        job = Job(job_key=Job.type_import, job_timestamp=datetime.now())
        # Generate the initial reimbursement
        max_number += 1
        initial_date = reimbursement_scheme.index[0]
        mvt = Mouvement(date=initial_date - timedelta(days=1),
                        description=f"initialisation du remboursement",
                        compte=target_account,
                        categorie=target_category,
                        mois=initial_date,
                        date_insertion=date.today(),
                        depense=float(reimbursement_scheme.sum()),
                        no=max_number,
                        economie='true',
                        job=job
                        )
        session.add(mvt)

        # generate a set of provisions

        for d in reimbursement_scheme.index:
            max_number += 1
            mvt = Mouvement(date=d,
                            description=f"Remboursement du capital restant dû",
                            compte=target_account,
                            categorie=target_category,
                            mois=d,
                            date_insertion=date.today(),
                            recette=float(reimbursement_scheme[d]),
                            no=max_number,
                            job=job
                            )
            session.add(mvt)

        # save
        session.flush()
        session.commit()


def classify(value: str, classification_matrix):
    for pattern, result in classification_matrix:
        if pattern in value:
            return result
    return 'Common'


def import_keyword(e: Engine, value: MapCategorie):
    with Session(e) as session:
        session.add(value)
        session.commit()


def simple_split(session: Session, index: int, values: list, months: list):
    """ This is also a splitting function, but which assumes the values and months are already defined

    :param session: the session
    :param index: index of the transaction to split
    :param values: list of split values
    :param months: list of split months"""

    mvt = session.get(Mouvement, ident=index)
    if not mvt is None:
        # Vérification que le split est correcte
        split_total = round(sum(values), 2)
        if split_total != mvt.get_solde():
            raise ValueError(
                f"The total of the splitted_values : {split_total} does not match with the transaction saldo : {mvt.get_solde()}")

        # initier les variables
        mvt.recette_initiale = mvt.recette
        mvt.depense_initiale = mvt.depense
        mvt.recette = 0
        mvt.depense = 0

        # Create a new job
        job = Job(job_key=Job.type_split, job_timestamp=dt.datetime.now())

        # create the sub-transactions
        for i in range(len(values)):
            session.add(
                Mouvement(date=mvt.date,
                          description=mvt.description,
                          recette=values[i] if values[i] > 0 else 0,
                          depense=-values[i] if values[i] < 0 else 0,
                          compte=mvt.compte,
                          categorie=mvt.categorie,
                          economie=mvt.economie,
                          regle=mvt.regle,
                          mois=months[i],
                          date_insertion=mvt.date_insertion,
                          provision_payer=mvt.provision_payer,
                          provision_recuperer=mvt.provision_recuperer,
                          date_remboursement=mvt.date_remboursement,
                          organisme=mvt.organisme,
                          date_out_of_bound=mvt.date_out_of_bound,
                          taux_remboursement=mvt.taux_remboursement,
                          fait_marquant=mvt.fait_marquant,
                          no=mvt.no,
                          no_de_reference=mvt.no_de_reference,
                          index_parent=mvt.index_parent,
                          label_utilisateur=mvt.label_utilisateur,
                          declarant=mvt.declarant,
                          employeur=mvt.employeur,
                          job=job
                          )
            )

        # Update the original transaction
        session.add(mvt)


def split_mouvement(session: Session, index: int, mode: str = 'year', periods: int = 12, rounding: int = 2):
    """ The function splits a row in the database
    It has two modes :
    - year : spreads over a calendar year
    - custom : spreads over a custom number of periods (by default : 12)
    """
    mvt = session.get(Mouvement, ident=index)
    if not mvt is None:
        # initier les variables
        rec = mvt.recette
        dep = mvt.depense

        # Logique spécifique au split annuel
        if mode == 'year':
            mois = [dt.date(mvt.mois.year, i + 1, 1) for i in range(periods)]
        else:
            mois = [mvt.mois] * periods

        if rec is None:
            split_rec = None
            rest_rec = None
        else:
            split_rec = round(rec / periods, rounding)
            rest_rec = rec - (periods - 1) * split_rec
            mvt.recette_initiale = rec
            mvt.recette = 0

        if dep is None:
            split_dep = None
            rest_dep = None
        else:
            split_dep = round(dep / periods, rounding)
            rest_dep = dep - (periods - 1) * split_dep
            mvt.depense_initiale = dep
            mvt.depense = 0

        deps = [split_dep] * (periods - 1) + [rest_dep]
        recs = [split_rec] * (periods - 1) + [rest_rec]

        # Create a new job
        job = Job(job_key=Job.type_split, job_timestamp=dt.datetime.now())

        # create the sub-transactions
        for i in range(periods):
            session.add(
                Mouvement(date=mvt.date,
                          description=mvt.description,
                          recette=recs[i],
                          depense=deps[i],
                          compte=mvt.compte,
                          categorie=mvt.categorie,
                          economie=mvt.economie,
                          regle=mvt.regle,
                          mois=mois[i],
                          date_insertion=mvt.date_insertion,
                          provision_payer=mvt.provision_payer,
                          provision_recuperer=mvt.provision_recuperer,
                          date_remboursement=mvt.date_remboursement,
                          organisme=mvt.organisme,
                          date_out_of_bound=mvt.date_out_of_bound,
                          taux_remboursement=mvt.taux_remboursement,
                          fait_marquant=mvt.fait_marquant,
                          no=mvt.no,
                          no_de_reference=mvt.no_de_reference,
                          index_parent=mvt.index_parent,
                          depense_initiale=mvt.depense_initiale,
                          recette_initiale=mvt.recette_initiale,
                          label_utilisateur=mvt.label_utilisateur,
                          declarant=mvt.declarant,
                          employeur=mvt.employeur,
                          job=job
                          )
            )

        # Update the original transaction
        session.add(mvt)


def split_number(to_split: float, periods: int, rounding: int) -> Iterable:
    if to_split is None:
        split = None
        rest = None
    else:
        split = round(to_split / periods, rounding)
        rest = to_split - split * (periods - 1)
    return [split] * 11 + [rest]


def generate_provision(e: Engine, category: str, year: int, description: str, depense: float, recette: float):
    """ generate a set of provision for a given year"""
    print(f'Generating a set of provisions for category {category} in year {year} with description {description}')

    with Session(e) as session:
        # create a job
        job = Job(job_key=Job.type_provision, job_timestamp=dt.datetime.now())
        # generate a set of provisions
        for i in range(12):
            mvt = Mouvement(date=dt.date(year, 1, 1),
                            description=description,
                            categorie=category,
                            mois=dt.date(year, i + 1, 1),
                            date_insertion=dt.date.today(),
                            provision_payer=depense,
                            provision_recuperer=recette,
                            no=0,
                            job=job
                            )
            session.add(mvt)
            print(f'Transaction generated : {mvt}')

        session.flush()
        session.commit()


def get_balances(session: Session, first_month: date) -> pd.DataFrame:
    """ Calculates the balances per month"""
    stmt = select(Mouvement.mois, func.sum(Mouvement.depense).label('Dépense'),
                  func.sum(Mouvement.recette).label('Recette'),
                  (func.sum(Mouvement.recette) - func.sum(Mouvement.depense)).label("Solde")).where(
        Mouvement.categorie == '',
        Mouvement.mois >= first_month,
        Mouvement.date_out_of_bound == False).group_by(
        Mouvement.mois)

    df = pd.read_sql(stmt, session.connection())

    return df


def calculate_labels(e: Engine, indexes: []) -> int:
    """ Calculates nice labels for every transaction, and saves it to the database"""
    affected_records: int = 0
    # get the replacers
    rplc = LabelPrettifier(None)
    # retrieves the transaction
    with Session(e) as session:
        # get all transactions
        stmt = select(Mouvement).where(Mouvement.index.in_(indexes))
        # prettify the transactions
        mvts = session.scalars(stmt)
        m: Mouvement
        for m in mvts:
            if m.label_utilisateur is None:
                affected_records += 1
                m.label_utilisateur = rplc.clean_label(m.description)
            else:
                # a label is already present
                pass
        # save
        session.flush()
        session.commit()

    return affected_records


def find_salary_transaction(s: Session, mois: date, amount: float) -> Mouvement:
    """ Searches for a transaction with corresponding amount"""
    stmt = select(Mouvement).where(Mouvement.date >= mois - timedelta(days=7),
                                   or_(Mouvement.recette == amount, Mouvement.recette_initiale == round(amount, 2)))
    mvt = s.scalar(stmt)

    return mvt


def get_salary_candidates(e: Engine):
    """ Checks all the salary candidates and returns a dataframe"""
    with Session(e) as session:
        # get all salary rules
        rules = session.scalars(select(MapSalaire))
        # iterate over the rules
        result = []
        for r in rules:
            mvts = session.scalars(
                select(Mouvement).where(Mouvement.description.contains(r.pattern),
                                        Mouvement.compte == r.compte,
                                        Mouvement.declarant is None,
                                        Mouvement.recette > 0))
            result += mvts
        # Convert to a dataframe
        m: Mouvement
        data = [[m.index, m.description, m.date, m.mois] for m in result]
        df = pd.DataFrame(data=data, columns=['Index', 'Description', 'Date', 'Solde'])

    # end
    return df


def get_jobs(s: Session, limit: int = 10):
    """ Get the last jobs, ordered by execution date """
    stmt = select(Job).order_by(Job.job_id.desc()).limit(limit)
    jobs = s.scalars(stmt).all()
    return jobs


def read_jobs(s: Session, start_date: date, end_date: date) -> pd.DataFrame:
    # Jointure externe pour avoir le compte des mouvements, même s'il y en a 0 (ex: shutdown)
    jobs_stmt = (
        select(
            Job.job_id,
            Job.job_key,
            Job.job_timestamp,
            func.sum(case((Mouvement.date_out_of_bound != True, 1), else_=0)).label("Mouvements valides"),
            func.sum(case((Mouvement.date_out_of_bound == True, 1), else_=0)).label("Mouvements invalides")
        ).join(Mouvement, Job.mouvements)
        .where(
            func.date(Job.job_timestamp).between(start_date, end_date)
        )
        .group_by(Job.job_id)
        .order_by(Job.job_timestamp.desc())
    )
    jobs_results = pd.read_sql(jobs_stmt, s.connection(), parse_dates=[Job.job_timestamp.name])
    return jobs_results


def get_numeros_reference(s: Session, limit: int = 0):
    """ Get the latest tags"""
    stmt = select(Mouvement.no_de_reference, func.max(Mouvement.date)).where(
        Mouvement.no_de_reference != None).group_by(
        Mouvement.no_de_reference).order_by(func.max(Mouvement.date).desc())

    # Mécanisme optionnel de limitation
    if limit > 0:
        stmt = stmt.limit(limit)

    return s.scalars(stmt).all()


def save_map_categorie(e: Engine, value: MapCategorie, check_duplicates: bool):
    with Session(e) as session:
        existing_keys = session.scalars(select(MapCategorie.keyword)).all()
        # Check that the item to save is not already existing
        if check_duplicates and (
                any([value.keyword in k for k in existing_keys]) or any([k in value.keyword for k in existing_keys])):
            raise KeyError(f"the keyword {value.keyword} can already be found in the existing maps")

        session.add(value)
        session.commit()


def find_active_maps(s: Session, keyword: str) -> list[MapCategorie]:
    """ Checks if there are any conflicting maps """
    existing_keys = s.scalars(select(MapCategorie).where(not_(MapCategorie.inactif))).all()

    result = [mc for mc in existing_keys if (mc.keyword in keyword) or (keyword in mc.keyword)]

    return result


def identify_gaps(s: Session, value: MapCategorie):
    stmt = select(Mouvement).where(Mouvement.date_out_of_bound == False).where(
        Mouvement.description.contains(value.keyword))
    stmt = stmt.where(or_(Mouvement.employeur != value.employeur, Mouvement.declarant != value.declarant,
                          Mouvement.organisme != value.organisme))

    df = pd.read_sql(stmt, s.connection())
    return df


def spread_over_year(values_df: pd.DataFrame, colonne_pivot: str) -> pd.DataFrame:
    """ Merges with a series of twelve months"""
    months = pd.DataFrame(data=[[i + 1] for i in range(12)], columns=[colonne_pivot])
    exploded = months.merge(values_df, how='left')
    return exploded.fillna(0)


class JobMapper:
    def __init__(self):
        self.__jobs__ = []
        self.__job_dict__ = {}

    def set_jobs(self, jobs: Iterable):
        self.__jobs__ = jobs
        j: Job
        self.__job_dict__ = {
            f"Job {j.job_id} '{j.job_key}' on {j.job_timestamp.strftime('%d-%m-%y %H:%M:%S')}": j.job_id for j in jobs}

    def get_job_id(self, description: str) -> int:
        if description in self.__job_dict__:
            return self.__job_dict__[description]
        else:
            return 0

    def get_job_descriptions(self) -> Iterable:
        return list(self.__job_dict__.keys())


def makesession() -> Session:
    return Session(database.get_pgfin_engine())


def split_value(value: float, no_periods: int, rounding: int) -> Iterable:
    """ returns a correct split with rounded values"""
    result = [round(value / no_periods, rounding)] * (no_periods - 1)
    quotient = sum(result)
    result += [round(value - quotient, rounding)]
    return result


import pandas as pd
import numpy as np


def calculate_over_under(
        df: pd.DataFrame,
        column_ref: str,
        column_val: str,
        column_indicator: str
) -> pd.DataFrame:
    """
    Calcule les écarts entre deux colonnes numériques et applique un indicateur visuel.

    Cette fonction inspecte un DataFrame, vérifie la discipline des troupes (colonnes
    existantes et types numériques), puis injecte une nouvelle colonne d'indicateurs :
    - ⚠️ (Warning) : Si la valeur (column_val) dépasse la référence (column_ref).
    - ✅ (OK) : Si la valeur (column_val) est inférieure ou égale à la référence (column_ref).

    Parameters
    ----------
    df : pd.DataFrame
        Le DataFrame à traiter, aligné au garde-à-vous.
    column_ref : str
        Le nom de la colonne servant de cible ou de budget de référence.
    column_val : str
        Le nom de la colonne contenant le montant réel à inspecter.
    column_indicator : str
        Le nom de la nouvelle colonne d'indicateurs à créer.

    Returns
    -------
    pd.DataFrame
        Le DataFrame enrichi de sa nouvelle colonne de combat, prêt pour l'affichage.

    Raises
    ------
    KeyError
        Si 'column_ref' ou 'column_val' manquent à l'appel dans le DataFrame.
    TypeError
        Si les colonnes cibles contiennent de la boue textuelle au lieu de données numériques.
    """
    # 1. INSPECTION DES TROUPES : EXISTENCE DES COLONNES
    missing_cols = [col for col in [column_ref, column_val] if col not in df.columns]
    if missing_cols:
        raise KeyError(
            f"ERREUR CRITIQUE, SERGENT ! Les colonnes suivantes manquent à l'appel : {missing_cols}"
        )

    # 2. INSPECTION DES ARMES : TYPES NUMÉRIQUES EXIGÉS
    if not np.issubdtype(df[column_ref].dtype, np.number) or not np.issubdtype(df[column_val].dtype, np.number):
        raise TypeError(
            f"SABOTAGE, SERGENT ! Les colonnes '{column_ref}' et '{column_val}' "
            f"doivent être strictement numériques ! Type actuel : {df[column_ref].dtype} et {df[column_val].dtype}"
        )

    # 3. EXÉCUTION DE LA MANŒUVRE : CALCUL ET VECTORISATION
    # Copie de sécurité pour éviter de corrompre les données d'origine
    df_result = df.copy()

    # Règle d'engagement stricte : si val > ref -> ⚠️, sinon -> ✅
    df_result[column_indicator] = np.where(
        df_result[column_val] > df_result[column_ref],
        "⚠️",
        "✅"
    )

    return df_result


def read_import_jobs_df(s: Session) -> pd.DataFrame:
    """Lit la table des ImportJob et la retourne sous forme de DataFrame Pandas."""
    query = select(ImportJob)
    df = pd.read_sql(query, s.bind)
    return df


def read_import_jobs(s: Session, specific_id: int = 0) -> list[ImportJob]:
    if specific_id == 0:
        query = select(ImportJob).where(ImportJob.active == True)
        return s.scalars(query).all()
    else:
        return [s.get_one(ImportJob, int(specific_id))]


def save_import_job(s: Session, job_data: dict) -> None:
    """Insère ou met à jour un ImportJob à partir d'un dictionnaire."""
    job_id = job_data.get("id")
    if job_id:
        job = s.get(ImportJob, job_id)
        if job:
            for key, value in job_data.items():
                if hasattr(job, key):
                    setattr(job, key, value)
    else:
        job = ImportJob(type=job_data.get(ImportJob.type.name),
                        compte=job_data.get(ImportJob.compte.name),
                        in_folder=job_data.get(ImportJob.in_folder.name),
                        ok_folder=job_data.get(ImportJob.ok_folder.name),
                        ko_folder=job_data.get(ImportJob.ko_folder.name),
                        active=job_data.get(ImportJob.active.name),
                        logo_filename=job_data.get(ImportJob.logo_filename.name)
                        )
        s.add(job)
    s.commit()


def check_job_access(job: ImportJob) -> tuple[bool, str]:
    """Vérifie l'accès physique au répertoire ou au document GSheets."""
    if job.is_file:
        if not job.in_folder:
            return False, "Répertoire IN non renseigné."
        path = Path(job.in_folder).expanduser()
        if path.exists() and path.is_dir():
            return True, f"Répertoire accessible : {path.resolve()}"
        return False, f"Répertoire introuvable : {job.in_folder}"

    elif job.is_gsheets:
        address = job.address_gsheets
        if address and len(str(address).strip()) > 0:
            return True, "Adresse Google Sheets renseignée (Format valide)."
        return False, "Adresse Google Sheets absente."

    return False, "Type d'import non reconnu."


def get_last_updates_by_account(s: Session, compte: str, jobtype: str) -> date | None:
    """Renvoie la date d'insertion la plus récente pour un compte et un type de job donnés.

    Args:
        s (Session): Session SQLAlchemy active.
        compte (str): Identifiant/nom du compte bancaire concerné.
        jobtype (str): Type de job (ex: Job.type_import, Job.type_salary, etc.).

    Returns:
        date | None: La date maximale d'insertion trouvée ou None si aucun mouvement ne correspond.
    """
    stmt = (
        select(func.max(Mouvement.date_insertion))
        .join(Mouvement.job)  # Jointure vers la table 'jobs' via la relationship
        .where(
            Mouvement.date_out_of_bound == False,
            Mouvement.compte == compte,
            Job.job_key == jobtype,
        )
    )
    return s.scalar(stmt)


def equal_floats(a, b) -> bool:
    return round(float(a), 2) == round(float(b), 2)


def is_equal_amount_category_compte(a: Mouvement, b: Mouvement) -> bool:
    return ((equal_floats(a.get_solde(), b.get_solde()) or equal_floats(a.get_solde_initial(),
                                                                        b.get_solde())) and a.categorie == b.categorie and a.compte == b.compte)


def is_equal_amount_compte(a: Mouvement, b: Mouvement) -> bool:
    return (equal_floats(a.get_solde(), b.get_solde()) or equal_floats(a.get_solde_initial(),
                                                                       b.get_solde())) and a.compte == b.compte
