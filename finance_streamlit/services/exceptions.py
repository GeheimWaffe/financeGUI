# domain/exceptions.py

class RepositoryError(Exception):
    """Exception de base pour toutes les erreurs de la couche de données."""
    pass

class RepositoryIntegrityError(RepositoryError):
    """Levée lorsqu'une contrainte d'unicité ou de clé étrangère est violée."""
    pass

class RepositoryOperationalError(RepositoryError):
    """Levée lorsque la base de données est injoignable ou plante."""
    pass