import traceback
from datetime import datetime, date
import streamlit as st

# --- REFERENTIEL DES PAGES ---
PAGE_MAIN = 'Main'
PAGE_DASHBOARD = 'Dashboard'
PAGE_MONTHLY_PROVISIONS = 'Budget Monitoring'
PAGE_YEARLY_PROVISIONS = 'Budget Planning'
PAGE_SALARIES = 'Salaries'
PAGE_PATTERN_CHECK = 'Pattern Check'
PAGE_MAPS = 'Maps'
PAGE_FACTS = 'Facts'
PAGE_COMPTES = 'Comptes'
PAGE_CATEGORIES = 'Catégories'
PAGE_JOBS = 'Jobs'
PAGE_IMPOTS = 'Impôts'
PAGE_NEW_TRANSACTION = 'New Transaction'
PAGE_EDIT_TRANSACTION = 'Edit Transaction'
PAGE_NEW_PROVISION = 'New Provision'
PAGE_LINK = 'Link'
PAGE_REFUND = 'Refundable Expenses'
PAGE_ERROR_LOG = 'Error Log'
PAGE_IMPORT_JOBS = 'Import'

background_black = "#1E293B"
background_white = "#FFFFFF"
background_lightgrey = "#F8FAFC"


class DatabaseOperation:
    def __init__(self, operation_time: datetime, operation_description: str, success: bool):
        self.operation_time = operation_time
        self.operation_description = operation_description
        self.success = success

    def __str__(self):
        return f"{self.operation_time.strftime('%Y-%m-%d %H:%M:%S')}: {'✅' if self.success else '❌'} : {self.operation_description}"


def log_success(msg: str):
    log_operation(DatabaseOperation(datetime.now(), msg, True))


def log_failure(msg: str):
    log_operation(DatabaseOperation(datetime.now(), msg, False))


def log_detailed_error(context: str, error: Exception, is_critical: True):
    full_stack_trace = "".join(traceback.format_exception(error))
    st.session_state.error_log += [
        {'timestamp': datetime.now(), 'context': context, 'error_name': type(error).__name__, 'error': full_stack_trace,
         'level': 'CRITICAL' if is_critical else 'NORMAL'}]


def log_operation(value: DatabaseOperation):
    """ Logs an operation into the 'log' variable of the session state in streamlit"""
    st.session_state.log = [value] + st.session_state.log


def cb_set_filter(filter_name: str, widget_key: str):
    st.toast(f"setting '{filter_name}' filter !")
    st.session_state.global_filters[filter_name] = st.session_state[widget_key]


def colorize_red_or_green(val: float) -> str:
    return "#10B981" if val >= 0 else "#EF4444"


def custom_label_red_or_green(label: str, val: float) -> str:
    custom_color = colorize_red_or_green(val)
    formatted_value = f"{val:,.2f} €".replace(",", " ")

    return f"""
        <div style="
            background-color: {background_lightgrey}; 
            padding: 15px; 
            border-radius: 8px; 
            border-left: 5px solid {custom_color};
            box-shadow: 2px 2px 5px rgba(0,0,0,0.1);
        ">
            <p style="margin: 0; font-size: 14px; color: #94A3B8; font-weight: bold; text-transform: uppercase;">
                {label}
            </p>
            <p style="margin: 5px 0 0 0; font-size: 36px; font-weight: 800; color: {custom_color}; font-family: monospace;">
                {formatted_value}
            </p>
        </div>
        """


def format_mois_qui_claque(d: date) -> str:
    """Transforme une date en une chaîne 'Mois Année' explicite en français."""
    mois_fr = {
        1: "Janvier", 2: "Février", 3: "Mars", 4: "Avril",
        5: "Mai", 6: "Juin", 7: "Juillet", 8: "Août",
        9: "Septembre", 10: "Octobre", 11: "Novembre", 12: "Décembre"
    }
    if not isinstance(d, date):
        return str(d)

    nom_mois = mois_fr[d.month]
    annee = d.year
    return f"{nom_mois} {annee}"


def custom_label_month(month: date) -> str:
    mois_texte = format_mois_qui_claque(month)
    label = 'Période Sélectionnée'
    return f"""
    <div style="
            background-color: {background_lightgrey}; 
            padding: 15px; 
            border-radius: 8px; 
            border-left: 5px solid {background_black};
            box-shadow: 2px 2px 5px rgba(0,0,0,0.1);
        ">
            <p style="margin: 0; font-size: 14px; color: #94A3B8; font-weight: bold; text-transform: uppercase;">
                {label}
            </p>
            <p style="margin: 5px 0 0 0; font-size: 36px; font-weight: 800; color: {background_black}; font-family: monospace;">
                {mois_texte}
            </p>
        </div>
    """


def get_job_label_list() -> list[str]:
    d: dict
    d = st.session_state.job_dict
    return list(d.keys())


# --------------------
# GESTION DES ERREURS
# --------------------
def generate_fake_log():
    log_detailed_error('Context 1', Exception('Error Message 1'), False)
    log_detailed_error('Context 2', Exception('Error Message 2'), True)
    log_detailed_error('Context 3', Exception('Error Message 3'), False)


def render_error_log() -> None:
    """Affiche le journal des erreurs applicatives avec un rendu visuel enrichi.

    Cette fonction extrait le journal des erreurs stocké dans le
    `st.session_state.error_log`, calcule des métriques synthétiques et
    restitue les événements sous forme d'interface interactive.

    Structure attendue dans `st.session_state.error_log`:
        List[Dict[str, Any]]: Une liste de dictionnaires contenant chacun:
            - timestamp (str | datetime): L'horodatage de l'événement.
            - context (str): Le contexte métier ou technique lors de la levée d'erreur.
            - error (str): La trace d'exception ou le message d'erreur détaillé.
            - level (str, optional): Le niveau de sévérité ('INFO', 'WARNING', 'CRITICAL').

    Returns:
        None

    Raises:
        AttributeError: Si 'error_log' n'est pas présent dans `st.session_state`.
    """
    st.subheader("🔍 Analyse & Diagnostic des Erreurs")

    # Vérification de la présence et de la consistance du journal
    error_log = st.session_state.get("error_log", [])

    if not error_log:
        st.success("✨ Aucune erreur enregistrée dans le log. L'application tourne comme une horloge !")
        return

    # --- KPI & MÉTROLOGIE (Pour donner du relief au premier coup d'œil) ---
    col1, col2 = st.columns(2)
    with col1:
        st.metric(label="Total des Incidents", value=len(error_log), delta=None)
    with col2:
        # Recherche facultative d'erreurs critiques
        critical_count = sum(1 for err in error_log if err.get("level") == "CRITICAL")
        st.metric(
            label="Erreurs Critiques",
            value=critical_count,
            delta=f"{critical_count} à traiter" if critical_count else "Serein",
            delta_color="inverse" if critical_count else "normal"
        )

    if st.button("Supprimez les erreurs"):
        st.session_state.error_log = []
        st.rerun()

    st.divider()

    # --- SÉLECTION INTERACTIVE ---
    # On construit une structure d'options enrichie (Index + Timestamp)
    # L'utilisation d'une fonction d'affichage (format_func) évite les désynchronisations d'index
    options = list(range(len(error_log) - 1, -1, -1))  # Tri anti-chronologique naturel (du plus récent au plus ancien)

    def format_error_option(idx: int) -> str:
        item = error_log[idx]
        ts = item.get("timestamp", "Heure inconnue")
        level = item.get("level", "ERROR")
        icon = "🚨" if level == "CRITICAL" else "⚠️"
        return f"{icon} Incident #{idx + 1} — {ts.strftime('%d/%m/%Y')} à {ts.strftime('%H:%M:%S')}"

    selected_index = st.selectbox(
        "📜 Sélectionnez un événement à inspecter :",
        options=options,
        format_func=format_error_option,
        key="selectbox_error_log",
        help="Les événements sont classés du plus récent au plus ancien."
    )

    # --- DÉTAILS DE L'INCIDENT SÉLECTIONNÉ ---
    if selected_index is not None:
        selected_event = error_log[selected_index]

        st.markdown(f"### 🎯 Détails de l'Incident #{selected_index + 1}")

        # Conteneur visuel pour le contexte
        with st.container(border=True):
            st.markdown("##### 🛠️ **Contexte d'Exécution**")
            error_name = selected_event.get('error_name', 'Pas de nom trouvé')
            context_text = selected_event.get("context", "Aucun contexte fourni.")
            st.info(error_name)
            st.info(context_text, icon="ℹ️")

        # Conteneur visuel pour la trace d'erreur (Code block avec coloration)
        with st.container(border=True):
            st.markdown("##### 💥 **Trace du Bug / Exception**")
            error_text = selected_event.get("error", "Aucun détail d'erreur disponible.")
            # Un bloc de code 'python' ou 'log' est bien plus lisible qu'un simple text_area !
            st.code(error_text, language="python", line_numbers=True)

        # Action rapide pour l'utilisateur
        col_act1, col_act2 = st.columns([1, 4])
        with col_act1:
            if st.button("📋 Copier la trace", width='stretch'):
                st.toast("Trace copiée dans le presse-papier !", icon="✅")
