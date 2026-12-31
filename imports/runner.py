import math
import random
from dataclasses import dataclass, field
from datetime import datetime, date, timedelta
from typing import Dict, List, Optional

from sqlalchemy.orm import Session
import pandas as pd
from datamodel import ImportJob, Job, Mouvement
from functions import read_index_from_database, get_last_updates_by_account, read_map_categories_df, read_mouvements, \
    create_new_job_import, is_equal_amount_compte
from imports.extractors import ExtractorCreditAgricole, ExtractorBoursorama, ExtractorLiquide
from imports.coremodel import Extractor, check_duplicates, add_extra_columns, filter_by_date, \
    format_description, load_keywords_to_remove, remove_useless_words, parse_numero_cheque, remove_zeroes, map_keywords, \
    map_extradata, add_insertdate, split_dataframes, set_index, ready_frame_for_insert


@dataclass
class StepLog:
    timestamp: datetime
    action: str


@dataclass
class JobExecutionResult:
    job_id: int
    success: bool
    rows_processed: int
    generated_job_id: Optional[int]
    logs: List[StepLog] = field(default_factory=list)


def generate_extractor(value: ImportJob) -> Extractor:
    if value.type == 'CA':
        return ExtractorCreditAgricole(value.compte, value.in_folder, value.ok_folder)
    elif value.type == 'Boursorama':
        e = ExtractorBoursorama(value.compte, value.in_folder, value.ok_folder)
    elif value.type == 'Google Sheets':
        e = ExtractorLiquide(value.compte, value.in_folder, value.ok_folder, value.key_google)
    else:
        e = None

    return e


def run_bulk_import(s: Session, import_jobs: list, test_mode: bool, simulate: bool = False) -> Dict[
    int, JobExecutionResult]:
    i: ImportJob
    extractor_list = []
    results = {}

    # set expected columns
    headers = ['Date', 'Index', 'Description', 'Dépense', 'Numéro de référence',
               'Recette', 'Compte', 'Catégorie',
               'excluded']

    # map categories
    mapcategories = read_map_categories_df(s)

    for i in import_jobs:
        extractor_list.append(generate_extractor(i))

        # create result
        if not test_mode:
            exresult = run_import(s, i, headers, mapcategories, simulate)
            results[i.id] = exresult
        else:
            # Génération d'un résultat fictif (2 chances sur 3 de réussir)
            is_success = random.choice([True, True, False])
            rows = random.randint(15, 450) if is_success else 0
            gen_job_id = random.randint(5000, 9999) if is_success else None

            # Création de logs fictifs
            mock_logs = [
                StepLog(timestamp=datetime.now(),
                        action=f"Démarrage de l'import fictif pour le compte {i.compte}"),
                StepLog(timestamp=datetime.now(), action="Extraction des données simulée...")
            ]

            if is_success:
                mock_logs.append(StepLog(timestamp=datetime.now(), action=f"Succès : {rows} lignes intégrées."))
            else:
                mock_logs.append(
                    StepLog(timestamp=datetime.now(), action="Échec : Fichier introuvable ou format invalide."))

            results[i.id] = JobExecutionResult(
                job_id=i.id,
                success=is_success,
                rows_processed=rows,
                generated_job_id=gen_job_id,
                logs=mock_logs
            )

    return results


from datetime import date, datetime, timedelta
import pandas as pd
from sqlalchemy.orm import Session


def run_import(
        s: Session,
        import_job: ImportJob,
        expected_headers: list,
        mapcategoriesdf: pd.DataFrame,
        simulate: bool,
) -> JobExecutionResult:
    """Exécute le pipeline d'importation, de transformation et de stockage des transactions."""
    jex = JobExecutionResult(
        job_id=import_job.id,
        success=False,
        rows_processed=0,
        generated_job_id=0,
        logs=[],
    )

    def log(action: str) -> None:
        """Helper interne pour consigner les étapes avec horodatage."""
        jex.logs.append(StepLog(timestamp=datetime.now(), action=action))

    # 1. Initialisation de l'extracteur et de l'index
    ex = generate_extractor(import_job)
    log(f"ℹ️ Extractor initialized: {ex.name}")

    start_index = read_index_from_database(s)
    log(f"ℹ️ Last index retrieved: {start_index}")

    # 2. Extraction et validation initiale des données
    df = ex.get_data()

    if df is None or len(df) == 0:
        log("❌ Dataframe empty or zero rows. Stopping import.")
        return jex

    log(f"✅ Extract found: {len(df)} rows")

    # 3. Vérification de la structure des colonnes
    try:
        df = df[expected_headers]
    except KeyError as e:
        log(
            f"❌ Missing expected columns in extraction from {ex.name}: {e}"
        )
        raise KeyError(
            f"Missing columns in dataframe extracted by {ex.name}"
        ) from e

    log(check_duplicates(df))

    # 4. Détermination de la plage temporelle
    lastdate = get_last_updates_by_account(
        s, import_job.compte, Job.type_import
    )
    end_date: date | None = None

    df = add_extra_columns(df)
    log("✅ Added extra columns: économie, réglé, mois")

    if lastdate is not None:
        end_date = date.today() + timedelta(days=7)
        df = filter_by_date(df, lastdate, end_date)
        log(f"✅ Dataset filtered between {lastdate} and {end_date}")
    else:
        log("❌ No previous transactions found. Skipping date filtering.")

    # 5. Nettoyage et enrichissement du contenu
    df["Description"] = format_description(df["Description"])
    log("ℹ️ Description formatted to camelcase")

    to_remove = load_keywords_to_remove()
    log(
        f"ℹ️ Creating Label utilisateur (excluding: {', '.join(to_remove)})"
    )
    df = remove_useless_words(df, to_remove)

    # Parsing des chèques
    df["Numéro de référence"] = parse_numero_cheque(df["Description"])
    parsed_checks = df["Numéro de référence"].notna().sum()
    log(f"ℹ️ Parsed check numbers: {parsed_checks} checks found")

    # Nettoyage des montants nuls et mapping
    df = remove_zeroes("Dépense", df)
    df = remove_zeroes("Recette", df)
    log("ℹ️ Removed zero amounts")

    keywords = mapcategoriesdf["Keyword"].tolist()
    df = map_keywords(df, "Description", keywords)
    log("ℹ️ Mapped keywords from categories table")

    dedup_categories = mapcategoriesdf.drop_duplicates(subset=["Keyword"])
    df = map_extradata(df, "Keyword", dedup_categories)
    log("ℹ️ Enriched with metadata from categories table")

    # 6. Préparation pour insertion
    df = add_insertdate(df, date.today())
    log("ℹ️ Added insertion date")

    current, excluded, anterior = split_dataframes(df)
    log(
        f"ℹ️ Dataframes split — Current: {len(current)}, Excluded: {len(excluded)}, Anterior: {len(anterior)}"
    )

    current = set_index("Index", start_index, current)
    log(f"ℹ️ Index starting at {start_index}")

    current = ready_frame_for_insert(current)
    log(f"✅ Table ready for insert (columns: {', '.join(current.columns)})")

    # 7. Persistance en base de données
    jex = store_import_to_database(
        s,
        ex.name,
        current,
        lastdate,
        end_date,
        start_index,
        jex,
        simulate=simulate,
    )

    # 8. Archiving / Flush
    if not simulate:
        log(f"✅ Archiving content for extractor {ex.name}")

    archived_files = ex.flush()
    for f in archived_files:
        log(f"✅ File archived: {f}")

    return jex


def store_import_to_database(
        s: Session,
        account_name: str,
        insertable: pd.DataFrame,
        start_date: date | None,
        end_date: date | None,
        start_index: int,
        jex: JobExecutionResult,
        simulate: bool = False,
) -> JobExecutionResult:
    """Traite et enregistre les mouvements bancaires importés dans la base de données.

        Cette fonction effectue le rapprochement entre les transactions candidates
        extraites d'un DataFrame et les mouvements futurs déjà planifiés (chèques et
        virements/dépenses similaires). Elle ajuste les dates des mouvements non
        raprochés en fin de période et consigne l'ensemble des étapes dans le journal
        d'exécution.

        Args:
            s (Session): Session SQLAlchemy active pour les transactions en base.
            account_name (str): Nom du compte bancaire concerné par l'import.
            insertable (pd.DataFrame): DataFrame contenant les nouvelles transactions
                à insérer.
            start_date (date | None): Date de début de la période d'importation.
            end_date (date | None): Date de fin de la période d'importation.
            start_index (int): Index de départ pour la numérotation séquentielle des
                mouvements.
            jex (JobExecutionResult): Objet de suivi recevant les journaux de bord et
                les métriques d'exécution.
            simulate (bool, optional): Si True, exécute l'ensemble des validations et
                des logs sans valider (commit) les modifications en base. Par défaut False.

        Returns:
            JobExecutionResult: L'instance de suivi mise à jour avec le statut de succès,
                le nombre de lignes traitées et les logs détaillés.

        Raises:
            ValueError: Si le type d'import associé n'est pas conforme aux spécifications.
        """
    # 1. Récupération des mouvements futurs
    if start_date is not None and end_date is not None:
        mvt_futurs = read_mouvements(s, start_date, end_date, account_name)
    else:
        mvt_futurs = []

    jex.logs.append(
        StepLog(
            timestamp=datetime.now(),
            action=f"✅ retrieved {len(mvt_futurs)} over the period {start_date}, {end_date} for account {account_name}" if len(
                mvt_futurs) > 0 else f"ℹ️ No corresponding transactions found",
        )
    )

    # 2. Création du job d'import
    importjob = create_new_job_import()
    candidates = convert_frame_to_mouvements(insertable, importjob)

    # Helper interne pour la mise à jour des correspondances
    def update_matched_movement(existing_mvt, cand):
        existing_mvt.date = cand.date
        if existing_mvt.label_utilisateur is None:
            existing_mvt.label_utilisateur = existing_mvt.description
        existing_mvt.description = cand.description
        cand.date_out_of_bound = True
        s.add(existing_mvt)

    # 3. Boucle principale sur les candidats d'import
    for i, candidate in enumerate(candidates):
        jex.logs.append(
            StepLog(
                timestamp=datetime.now(), action=f"*** Candidate n°{i} ***"
            )
        )
        jex.logs.append(
            StepLog(
                timestamp=datetime.now(),
                action=f"ℹ️ checking candidate | {candidate}...",
            )
        )

        matched = False

        if candidate.is_cheque():
            jex.logs.append(
                StepLog(
                    timestamp=datetime.now(),
                    action=f"🏦 candidate is cheque (ref: {candidate.no_de_reference})",
                )
            )
            cheques = [
                c
                for c in mvt_futurs
                if c.no_de_reference == candidate.no_de_reference
            ]
            if cheques:
                cheque = cheques[0]
                jex.logs.append(
                    StepLog(
                        timestamp=datetime.now(),
                        action=f"🏦 corresponding cheque found (ID: {cheque.index})",
                    )
                )
                update_matched_movement(cheque, candidate)
                mvt_futurs.remove(cheque)
                matched = True
            else:
                jex.logs.append(
                    StepLog(
                        timestamp=datetime.now(),
                        action="ℹ️ no corresponding cheque found",
                    )
                )
        else:
            similars = [
                sim
                for sim in mvt_futurs
                if is_equal_amount_compte(sim, candidate)
            ]
            if similars:
                similar = similars[0]
                jex.logs.append(
                    StepLog(
                        timestamp=datetime.now(),
                        action=f"🛑 similar transaction found: {similar}",
                    )
                )
                update_matched_movement(similar, candidate)
                mvt_futurs.remove(similar)
                matched = True
            else:
                jex.logs.append(
                    StepLog(
                        timestamp=datetime.now(),
                        action="✅ no corresponding transaction found",
                    )
                )

        # Ajout du candidat à la session
        candidate.no = start_index
        start_index += 1
        s.add(candidate)
        jex.logs.append(
            StepLog(
                timestamp=datetime.now(),
                action="✅ candidate added to session" if not candidate.date_out_of_bound else f"🔇 transaction deactivated but added to session",
            )
        )

    # 4. Traitement des mouvements futurs restants (HORS de la boucle candidate)
    jex.logs.append(
        StepLog(
            timestamp=datetime.now(), action="*** Handling stragglers ***"
        )
    )
    for m in mvt_futurs:
        if m.get_solde() != 0 and (m.index_parent or 0) < 1:
            if end_date:
                jex.logs.append(
                    StepLog(
                        timestamp=datetime.now(),
                        action=f"🛑 future movement found: {m}. Shifting date...",
                    )
                )
                m.date = end_date + timedelta(days=1)
                s.add(m)
        else:
            jex.logs.append(
                StepLog(
                    timestamp=datetime.now(),
                    action=f"ℹ️ movement with 0 solde/parent found: {m}. Doing nothing.",
                )
            )

    # 5. Finalisation de la transaction (HORS de la boucle candidate)
    s.flush()
    jex.generated_job_id = getattr(importjob, "job_id", None)
    jex.rows_processed = len(candidates)

    if not simulate:
        s.commit()
        jex.logs.append(
            StepLog(
                timestamp=datetime.now(),
                action="✅ changes committed to database",
            )
        )
        jex.success = True
    else:
        s.rollback()  # Ou simplement pas de commit
        jex.logs.append(
            StepLog(
                timestamp=datetime.now(), action="🎮 simulation mode: no commit"
            )
        )
        jex.success = True  # En simulation, le succès indique que le traitement s'est déroulé sans erreur

    return jex


def cast_as_float(value):
    result: float
    try:
        result = float(value)
        if math.isnan(result):
            result = 0
    except TypeError:
        result = 0
    return result


def cast_as_string(value):
    """ Designed to handle a specificity of pandas : None values are cast to a nan string"""
    casted = str(value)

    return None if casted in ('nan', '') else casted


def convert_frame_to_mouvements(df: pd.DataFrame, job: Job) -> list:
    # reset the index
    df.reset_index(inplace=True)

    result = [Mouvement(date=row[1],
                        description='Description non trouvée' if cast_as_string(row[2]) == '' else cast_as_string(
                            row[2]),
                        recette=cast_as_float(row[3]),
                        depense=cast_as_float(row[4]),
                        compte=row[5],
                        categorie=row[6],
                        economie='false',
                        regle='false',
                        mois=row[8],
                        date_insertion=row[10],
                        provision_payer=None,
                        provision_recuperer=None,
                        date_remboursement=None,
                        organisme=cast_as_string(row[9]),
                        date_out_of_bound=False,
                        taux_remboursement=None,
                        fait_marquant=None,
                        no=row[0],
                        no_de_reference=cast_as_string(row[7]),
                        index_parent=None,
                        depense_initiale=None,
                        recette_initiale=None,
                        label_utilisateur=cast_as_string(row[13]),
                        declarant=cast_as_string(row[11]),
                        employeur=cast_as_string(row[12]),
                        job=job
                        )
              for row in zip(df['No'],
                             df['Date'],
                             df['Description'],
                             df['Recette'],
                             df['Dépense'],
                             df['Compte'],
                             df['Catégorie'],
                             df['Numéro de référence'],
                             df['Mois'],
                             df['Organisme'],
                             df['Date insertion'],
                             df['Déclarant'],
                             df['Employeur'],
                             df['Label utilisateur']
                             )]
    return result
