import shutil
from pathlib import Path
import base64
import streamlit as st
from sqlalchemy.orm import Session
from streamlit.elements.lib.column_types import ImageColumn
import pandas as pd
from datetime import datetime, timedelta

from datamodel import ImportJob
from finance_streamlit.common import log_success, log_detailed_error
from functions import check_job_access, read_import_jobs_df, save_import_job, read_comptes, read_import_jobs
# Simulation du module d'importation
from imports.runner import run_bulk_import, JobExecutionResult

# Liste des colonnes de votre modèle ImportJob
COLONNES_IMPORT_JOB = [
    ImportJob.id.name,
    ImportJob.type.name,
    ImportJob.compte.name,
    ImportJob.address_gsheets.name,
    ImportJob.page_gsheets.name,
    ImportJob.key_google.name,
    ImportJob.in_folder.name,
    ImportJob.ok_folder.name,
    ImportJob.ko_folder.name,
    ImportJob.active.name,
    ImportJob.logo_filename.name
]

# Définition absolue du dossier des assets
ASSETS_DIR = Path(__file__).resolve().parent / "assets"


def check_folder_status(folder_path: str | None) -> str:
    """Vérifie la présence du dossier d'entrée sur le système local."""
    if not folder_path or folder_path == '':
        return "⚠️ Non défini"

    path = Path(folder_path)
    if path.exists() and path.is_dir():
        return "📁 Valide"
    else:
        return "❌ Introuvable"


def get_logo_data_url(filename: str) -> str | None:
    """Convertit une image locale en Data URL Base64 pour ImageColumn."""
    if not filename:
        return None
    else:
        # Construction propre du chemin absolu
        file_path = ASSETS_DIR / filename

        if not file_path.is_file():
            return None

        ext = file_path.suffix.lower().replace(".", "")
        mime_type = "png" if ext == "png" else "jpeg"

        with open(file_path, "rb") as image_file:
            encoded_string = base64.b64encode(image_file.read()).decode()
            return f"data:image/{mime_type};base64,{encoded_string}"


def render_import_interface(s: Session):
    # Prérequis : récupérer la liste des comptes
    comptes_disponibles = read_comptes(s)
    clist = [c.compte for c in comptes_disponibles]

    # Dictionnaire de configuration des colonnes Streamlit
    import_job_column_config = {
        # 1. ID (Read-only, incrémenté par la base)
        ImportJob.id.name: st.column_config.NumberColumn(
            "ID Job",
            help="Identifiant unique du mécanisme d'importation (auto-généré)",
            disabled=True,
            format="%d",
        ),
        # 2. Type (Selectbox)
        ImportJob.type.name: st.column_config.SelectboxColumn(
            "Format",
            help="Sélectionnez le format",
            options=["CA", "Boursorama", "Google Sheets"],
            required=True,
        ),
        # 3. Compte (Selectbox dynamique basée sur la table Compte)
        ImportJob.compte.name: st.column_config.SelectboxColumn(
            "Compte bancaire",
            help="Compte bancaire auquel est rattaché cet import",
            options=clist,
            required=True,
        ),
        # 4. Adresse GSheets (URL)
        ImportJob.address_gsheets.name: st.column_config.LinkColumn(
            "Adresse GSheets",
            help="Lien URL complet vers le document Google Sheets"
        ),
        # 5. Page GSheets (Texte)
        ImportJob.page_gsheets.name: st.column_config.TextColumn(
            "Page GSheets",
            help="Nom de l'onglet contenant les données (ex: Feuille 1)"
        ),
        # 6. Clé Google (Texte)
        ImportJob.key_google.name: st.column_config.TextColumn(
            "Clé Google / API",
            help="Clé d'accès ou Identifiant API Google (si requis)"
        ),
        # 7. Dossier IN (Chemin Fichier)
        ImportJob.in_folder.name: st.column_config.TextColumn(
            "Dossier Entrant (IN)",
            help="Répertoire scanné pour les nouveaux relevés"
        ),
        # 8. Dossier OK (Chemin Fichier)
        ImportJob.ok_folder.name: st.column_config.TextColumn(
            "Dossier Traités (OK)",
            help="Répertoire d'archivage des fichiers importés avec succès"
        ),
        # 9. Dossier KO (Chemin Fichier)
        ImportJob.ko_folder.name: st.column_config.TextColumn(
            "Dossier Erreurs (KO)",
            help="Répertoire d'archivage en cas d'échec d'extraction"
        ),
        # 10. Statut Actif (Booléen Checkbox)
        ImportJob.active.name: st.column_config.CheckboxColumn(
            "Actif ?",
            help="Cochez pour inclure ce job lors de l'exécution automatique",
            default=True
        ),
        # 11. Nom du Logo (Asset visuel)
        ImportJob.logo_filename.name: st.column_config.TextColumn(
            "Logo Banque",
            help="Nom du fichier image dans assets/bank_logos (ex: boursorama.png)"
        ),
    }

    st.title("📥 Interface d'importation des relevés")

    # Initialisation de l'état de la page
    if "show_mdm" not in st.session_state:
        st.session_state.show_mdm = False
    if "last_results" not in st.session_state:
        st.session_state.last_results = None

    # Header avec roue dentée en haut à droite
    col_title, col_gear = st.columns([0.9, 0.1])
    with col_gear:
        if st.button("⚙️", help="Gestion des Master Data (Import Jobs)"):
            st.session_state.show_mdm = not st.session_state.show_mdm
            st.rerun()

    # --- MODULE MDM (Création / Modification) ---
    if st.session_state.show_mdm:
        st.subheader("🛠️ Administration des mécanismes d'import (MDM)")
        df_jobs = read_import_jobs_df(s)
        if df_jobs.empty:
            df_jobs = pd.DataFrame(columns=COLONNES_IMPORT_JOB)

        st.write("### Liste des jobs existants")
        edited_df = st.data_editor(
            df_jobs, column_config=import_job_column_config, num_rows="dynamic", key="editor_jobs"
        )
        # Saving
        if st.button("💾 Enregistrer les modifications MDM"):
            # Sauvegarde des lignes éditées
            for _, row in edited_df.iterrows():
                save_import_job(s, row.to_dict())
            st.success("Modifications enregistrées.")
            st.rerun()

        st.divider()

    # --- MODULE DE TRI ---
    source_folder = Path.home() / "Téléchargements"
    import_folder = Path.home() / "Téléchargements" / "Imports"
    render_file_sorter(source_folder, import_folder)

    # --- MODULE D'EXÉCUTION ET SUPERVISION ---
    st.subheader("📊 Supervision & Exécution")
    active_jobs = read_import_jobs(s)
    if not active_jobs:
        st.warning("Aucun mécanisme d'import actif.")
        return

    # Génération dynamique du DataFrame à partir de la liste des instances ImportJob
    data = [
        {
            "id": job.id,
            "Compte": job.compte,
            "logo_filename": job.logo_filename,
            "in_folder": job.in_folder,
            "pending_count": job.pending_count,  # Appel direct de votre nouvelle propriété !
        }
        for job in active_jobs
    ]

    display_df = pd.DataFrame(data)

    # 2. Conversion de la colonne logo_filename en Data URL Base64
    display_df["logo_filename"] = display_df["logo_filename"].apply(get_logo_data_url)
    display_df["Répertoire"] = display_df["in_folder"].apply(check_folder_status)
    display_df.drop(columns=["in_folder"], inplace=True)

    display_config = {ImportJob.logo_filename.name: ImageColumn("Logo", width="large")
                      }

    # Si une exécution a eu lieu, on enrichit le tableau
    if st.session_state.last_results:
        results: dict[int, JobExecutionResult] = st.session_state.last_results

        def get_statut(j_id: int) -> str:
            res = results.get(j_id)
            if res is None:
                return "⚪ Non exécuté"
            return "✅ Succès" if res.success else "❌ Échec"

        def get_rows(j_id: int) -> int:
            res = results.get(j_id)
            return res.rows_processed if res else 0

        def get_job_id(j_id: int) -> str | int:
            res = results.get(j_id)
            if res and res.generated_job_id is not None:
                return res.generated_job_id
            return "N/A"

        display_df["Statut"] = display_df["id"].apply(get_statut)
        display_df["Lignes traitées"] = display_df["id"].apply(get_rows)
        display_df["Job ID généré"] = display_df["id"].apply(get_job_id)

    # Affichage du tableau interactif
    dt_jobs = st.dataframe(
        display_df,
        column_config=display_config,
        width='stretch',
        hide_index=True,
        on_select="rerun",
        selection_mode="single-cell",
        row_height=100
    )

    # --- ACTIONS
    col_simulate, col_execute, _ = st.columns([1, 1, 5])

    with col_simulate:
        if st.button("Simuler l'Import"):
            st.toast("Simulation launched")
            try:
                st.session_state.last_results = run_bulk_import(s, active_jobs, st.session_state.test_mode,
                                                                simulate=True)
                log_success("Import operation simulated")
            except Exception as e:
                st.error("Warning ! Check error log")
                log_detailed_error("Simulation d'un import", e, True)

            st.rerun()

    with col_execute:
        if st.button("🚀 Lancer l'Import"):
            # Simulation de la création des Extractors et de l'appel run_import
            try:
                st.session_state.last_results = run_bulk_import(s, active_jobs, st.session_state.test_mode,
                                                                simulate=False)
                log_success("Import operation executed")
            except Exception as e:
                st.error("Warning ! Check error log")
                log_detailed_error("Lancement d'un import", e, True)

            st.rerun()

    # --- RAPPORT DÉTAILLÉ ---
    selected_rows = dt_jobs.selection['cells']
    if selected_rows:
        selected_index = selected_rows[0][0]
        selected_job_id = display_df.iloc[selected_index]["id"]

        st.info(f"Job selected : {active_jobs[selected_index]}")

        if st.session_state.last_results:
            st.subheader(f"📋 Détail du rapport pour le Job #{selected_job_id}")

            # Récupération de l'objet JobExecutionResult
            results: dict[int, JobExecutionResult] = st.session_state.last_results
            job_result = results.get(selected_job_id)

            # Accès direct à l'attribut .logs de la dataclass
            if job_result and job_result.logs:
                # Transformation des instances StepLog en dictionnaire pour Pandas
                logs_data = [
                    {
                        "Horodatage": log.timestamp.strftime("%Y-%m-%d %H:%M:%S"),
                        "Action": log.action,
                    }
                    for log in job_result.logs
                ]
                df_logs = pd.DataFrame(logs_data)
                st.table(df_logs)


@st.fragment
def render_file_sorter(source_folder: str | Path, import_folder: str | Path):
    """Affiche un composant d'aiguillage de fichiers vers des sous-répertoires d'importation.

    Args:
        source_folder (str | Path): Répertoire source contenant les fichiers à dispatcher.
        import_folder (str | Path): Répertoire contenant les sous-dossiers cibles.
    """
    st.subheader("📁 Aiguillage rapide des fichiers")

    src_path = Path(source_folder)
    imp_path = Path(import_folder)

    # Vérification et sécurité des répertoires
    if not src_path.exists() or not src_path.is_dir():
        st.error(f"Le répertoire source n'existe pas : `{src_path}`")
        return

    if not imp_path.exists() or not imp_path.is_dir():
        st.error(f"Le répertoire d'import n'existe pas : `{imp_path}`")
        return

    # 1. Récupération des sous-dossiers cibles
    subfolders = sorted(
        [d.name for d in imp_path.iterdir() if d.is_dir()]
    )

    if not subfolders:
        st.warning(
            f"Aucun sous-répertoire trouvé dans `{imp_path.name}` pour servir de cible."
        )
        return

    # 2. Récupération des fichiers déposés depuis moins d'une heure (3600 sec)
    now = datetime.now()
    one_hour_ago = now - timedelta(hours=1)

    recent_files = [
        f.name
        for f in src_path.iterdir()
        if f.is_file()
           and datetime.fromtimestamp(f.stat().st_mtime) >= one_hour_ago
    ]

    # En-tête avec bouton de rafraîchissement manuel
    col_info, col_btn = st.columns([3, 1], vertical_alignment="bottom")

    with col_info:
        st.caption(
            f"**{len(recent_files)}** fichier(s) récent(s) détecté(s) dans `{src_path.name}`"
        )

    with col_btn:
        if st.button("🔄 Scanner", use_container_width=True):
            st.rerun(scope="fragment")

    if not recent_files:
        st.info("Aucun fichier récent déposé au cours de la dernière heure.")
        return

    # 3. Préparation du DataFrame pour l'édition
    df_init = pd.DataFrame({"Fichier": recent_files, "Cible": None})

    # Affichage du Data Editor
    edited_df = st.data_editor(
        df_init,
        column_config={
            "Fichier": st.column_config.TextColumn("Fichier", disabled=True),
            "Cible": st.column_config.SelectboxColumn(
                "Dossier Cible",
                help="Sélectionnez le sous-dossier de destination",
                options=subfolders,
                required=False,
            ),
        },
        hide_index=True,
        use_container_width=True,
        key="file_sorter_editor",
    )

    # 4. Action Push
    if st.button("🚀 Push", type="primary", use_container_width=True):
        moved_count = 0

        for _, row in edited_df.iterrows():
            filename = row["Fichier"]
            target_subfolder = row["Cible"]

            # Si une cible a été sélectionnée (non vide / non None)
            if pd.notna(target_subfolder) and target_subfolder:
                file_to_move = src_path / filename
                destination = imp_path / target_subfolder / filename

                if file_to_move.exists():
                    shutil.move(str(file_to_move), str(destination))
                    moved_count += 1

        if moved_count > 0:
            st.success(
                f"{moved_count} fichier(s) déplacé(s) avec succès !"
            )
            st.rerun(scope="fragment")
        else:
            st.warning("Aucune cible n'a été sélectionnée pour le transfert.")
