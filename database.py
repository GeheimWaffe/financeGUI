import os
from pathlib import Path
from dotenv import load_dotenv
from sqlalchemy import URL, create_engine
from sqlalchemy.orm import Session, sessionmaker

# Chargement discret du fichier .env s'il existe
load_dotenv()

# --- Configuration par défaut ou Variables d'Environnement ---
PG_USER = os.getenv("PGFIN_USER", "regular_user")
PG_PASSWORD = os.getenv("PGFIN_PASSWORD", "userpassword")
PG_HOST = os.getenv("PGFIN_HOST", "localhost")
PG_PORT = int(os.getenv("PGFIN_PORT", "5432"))
PG_DB = os.getenv("PGFIN_DB", "finance")

# --- Moteurs de Base de Données (Singletons) ---
_PGFIN_ENGINE = None


def get_pgfin_engine(echo: bool = False):
    """Retourne (ou instancie) le moteur PostgreSQL unique."""
    global _PGFIN_ENGINE
    if _PGFIN_ENGINE is None:
        url_object = URL.create(
            drivername="postgresql",
            username=PG_USER,
            password=PG_PASSWORD,
            host=PG_HOST,
            port=PG_PORT,
            database=PG_DB,
        )
        _PGFIN_ENGINE = create_engine(url_object, echo=echo)
    return _PGFIN_ENGINE


def get_sqlite_engine(dbpath: list[str], echo: bool = False):
    """Génère un moteur SQLite à partir d'un chemin relatif au Home."""
    abs_path = Path.home().joinpath(*dbpath).as_posix()
    # Utilisation d'une URL SQLAlchemy propre
    return create_engine(f"sqlite+pysqlite:///{abs_path}", echo=echo)


# --- Gestionnaire de Sessions ---
# On réutilise le même Engine et on configure le sessionmaker une seule fois
SessionFactory = sessionmaker(bind=get_pgfin_engine())


def makesession() -> Session:
    """Fournit une nouvelle session ORM reliée au pool de connexion unique."""
    return SessionFactory()