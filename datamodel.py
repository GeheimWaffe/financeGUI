import datetime as dt
from datetime import datetime, date
from typing import List, Optional
from pathlib import Path
from sqlalchemy import Boolean, ForeignKey
from sqlalchemy.orm import DeclarativeBase, Mapped, relationship, mapped_column, validates
from sqlalchemy.types import String, Integer, Date, Numeric, Float


class Base(DeclarativeBase):
    pass


class Compte(Base):
    __tablename__ = 'compte_types'

    compte: Mapped[str] = mapped_column('compte', String, primary_key=True, nullable=False)
    compte_minuscule: Mapped[str] = mapped_column('Compte Minuscule', String)
    compte_type: Mapped[str] = mapped_column('compte_type', String, nullable=False)
    compte_actif: Mapped[bool] = mapped_column('compte_actif', Boolean, default=True, nullable=True)

    mouvements: Mapped[List["Mouvement"]] = relationship(back_populates="compte_object", cascade="all, delete-orphan")
    map_salaires: Mapped[List["MapSalaire"]] = relationship(back_populates="compte_object",
                                                            cascade="all, delete-orphan")
    imports: Mapped[List["ImportJob"]] = relationship(back_populates="compte_object", cascade="all, delete-orphan")

    def __repr__(self):
        return f"Compte Nom={self.compte!r}, Minuscule={self.compte_minuscule!r}, Type={self.compte_type!r}"


class Categorie(Base):
    __tablename__ = 'categories_groupes'

    categorie: Mapped[str] = mapped_column('catégorie', String, primary_key=True)
    categorie_groupe: Mapped[str] = mapped_column('catégorie_groupe', String)
    categorie_order: Mapped[int] = mapped_column('catégorie_order', Integer)
    provision_type: Mapped[str] = mapped_column('provision_type', String)

    mouvements: Mapped[List["Mouvement"]] = relationship(back_populates="categorie_object",
                                                         cascade="all, delete-orphan")
    maps: Mapped[List["MapCategorie"]] = relationship(back_populates="categorie_object", cascade="all, delete-orphan")

    def __repr__(self):
        return f"Catégorie Nom={self.categorie.ljust(30, ' ')}, Groupe={self.categorie_groupe!r}, Ordre={self.categorie_order!r}, Type Provision={self.provision_type!r}"


class Job(Base):
    __tablename__ = 'jobs'

    type_salary = 'salaire'
    type_import = 'import'
    type_split = 'split'
    type_shut = 'shutdown'
    type_provision = 'provision'

    job_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    job_key: Mapped[str]
    job_timestamp: Mapped[datetime]
    job_mois: Mapped[datetime] = mapped_column(Date, nullable=True)

    mouvements: Mapped[List["Mouvement"]] = relationship(back_populates="job", cascade="all, delete-orphan")

    def __repr__(self):
        return f'Job id {self.job_id!r} | timestamp {self.job_timestamp.strftime('%d/%m/%Y %H:%M')} | type {self.job_key}'


class Mouvement(Base):
    __tablename__ = 'comptes'

    index: Mapped[int] = mapped_column('index', Integer, primary_key=True)
    date: Mapped[datetime] = mapped_column('Date', Date, nullable=True)
    description: Mapped[str] = mapped_column('Description', String)
    recette: Mapped[float] = mapped_column('Recette', Numeric, nullable=True)
    depense: Mapped[float] = mapped_column('Dépense', Numeric, nullable=True)
    compte: Mapped[str] = mapped_column('Compte', ForeignKey('compte_types.compte'), nullable=True)
    categorie: Mapped[str] = mapped_column('Catégorie', ForeignKey('categories_groupes.catégorie'))
    economie: Mapped[str] = mapped_column('Economie', String, nullable=True, default='false')
    regle: Mapped[str] = mapped_column('Réglé', String, nullable=True, default='false')
    mois: Mapped[datetime] = mapped_column('Mois', Date, comment='Le mois auquel se réfère la transaction')
    date_insertion: Mapped[datetime] = mapped_column("Date insertion", Date)
    provision_payer: Mapped[float] = mapped_column('Provision à payer', Numeric, nullable=True)
    provision_recuperer: Mapped[float] = mapped_column('Provision à récupérer', Numeric, nullable=True)
    date_remboursement: Mapped[datetime] = mapped_column('Date remboursement', Date, nullable=True)
    organisme: Mapped[str] = mapped_column('Organisme', String, nullable=True)
    date_out_of_bound: Mapped[bool] = mapped_column('Date Out of Bound', Boolean, nullable=True, default=False)
    taux_remboursement: Mapped[float] = mapped_column('Taux remboursement', Numeric, nullable=True)
    fait_marquant: Mapped[str] = mapped_column('Fait marquant', String, nullable=True)
    no: Mapped[int] = mapped_column('No', Integer)
    no_de_reference: Mapped[str] = mapped_column('Numéro de référence', String, nullable=True)
    index_parent: Mapped[int] = mapped_column('index parent', Integer, nullable=True, comment='Parent transaction')
    depense_initiale: Mapped[float] = mapped_column('Dépense initiale', Numeric, nullable=True,
                                                    comment="La dépense d'origine")
    recette_initiale: Mapped[float] = mapped_column('Recette initiale', Numeric, nullable=True,
                                                    comment="La recette d'origine")
    label_utilisateur: Mapped[str] = mapped_column('Label utilisateur', String, nullable=True)
    job_id: Mapped[int] = mapped_column(ForeignKey('jobs.job_id'))
    declarant: Mapped[str] = mapped_column('déclarant', String, nullable=True,
                                           comment="Désigne le déclarant pour un contexte d'impôts")
    employeur: Mapped[str] = mapped_column('employeur', String, nullable=True,
                                           comment="Désigne l'employeur et permet de déterminer les salaires")

    # --- Nouveaux attributs d'abandon de créance ---
    remboursement_abandonne: Mapped[bool] = mapped_column(
        'Remboursement abandonné', Boolean, nullable=False, default=False,
        comment="Indique si le remboursement a été acté comme perdu/abandonné"
    )
    date_abandon_remboursement: Mapped[datetime] = mapped_column(
        'Date abandon remboursement', Date, nullable=True,
        comment="Date à laquelle l'abandon du remboursement a été décidé"
    )

    compte_object: Mapped[Compte] = relationship(back_populates="mouvements")
    categorie_object: Mapped[Categorie] = relationship(back_populates="mouvements")
    job: Mapped[Job] = relationship(back_populates="mouvements")

    def __repr__(self):
        if self.compte is None:
            typ = 'Provision'
        elif self.categorie is None:
            typ = 'Virement'
        else:
            typ = 'Transaction'

        return f'{typ} {self.description!r}, Compte : {self.compte}, Catégorie : {self.categorie}, Solde : {self.get_solde()}, Provisions : {self.get_provision()}'

    @validates('economie')
    def validate_economie(self, key, value):
        # si c'est un booléen, on applique une règle spéciale
        if isinstance(value, bool):
            value = 'true' if value else 'false'

        return value

    @validates('mois')
    def validate_mois(self, key, value):

        # Si c'est un objet datetime, on le convertit en date
        if isinstance(value, datetime):
            value = value.date()

        # On force le jour au 1er du mois
        if isinstance(value, date):
            value = value.replace(day=1)

        return value

    @validates('depense')
    def validate_depense(self, key, value):
        return float(value)

    @validates('recette')
    def validate_recette(self, key, value):
        return float(value)

    def is_cheque(self) -> bool:
        return self.no_de_reference is not None

    def get_solde(self) -> float:
        result = self.recette if self.recette else 0
        result -= self.depense if self.depense else 0
        return float(result)

    def get_provision(self) -> float:
        result = self.provision_recuperer if self.provision_recuperer else 0
        result -= self.provision_payer if self.provision_payer else 0
        return float(result)

    def get_depense_initiale(self) -> float:
        return 0 if self.depense_initiale is None else self.depense_initiale

    def get_recette_initiale(self) -> float:
        return 0 if self.recette_initiale is None else self.recette_initiale

    def get_solde_initial(self) -> float:
        return self.get_recette_initiale() - self.get_depense_initiale()

    def get_inverted(self):
        result = Mouvement()
        result.date = self.date + dt.timedelta(days=2)
        result.description = self.description
        result.compte = self.compte
        result.categorie = self.categorie
        result.regle = self.regle
        result.mois = self.mois
        result.no = self.no
        result.label_utilisateur = self.label_utilisateur
        result.declarant = self.declarant
        # inverting the amounts
        if self.get_solde() > 0:
            result.depense = self.recette

        if self.get_solde() < 0:
            result.recette = self.depense

        return result

    def set_economy(self, value: bool):
        self.economie = 'true' if value else 'false'

    def check_myself(self):
        """ Dernières vérifications avant de sauvegarder
        - inclut : calcul de la provision à récupérer, sur la base du taux de remboursement"""
        if self.depense and self.taux_remboursement:
            self.provision_recuperer = self.depense * self.taux_remboursement

    def suppress_pattern(self, to_suppress: str):
        self.label_utilisateur = self.label_utilisateur.replace(to_suppress, '')


class VDepense(Base):
    __tablename__ = 'view_comptes'
    __table_args__ = {'extend_existing': True, 'schema': 'dbview_schema'}

    # Utilisation d'un attribut sans accent en Python, mappé sur le nom exact de la colonne SQL
    # 'index' est supposé être la clé unique de la vue (colonne #16 int8)
    index: Mapped[int] = mapped_column("index", primary_key=True)

    date_remboursement: Mapped[Optional[date]] = mapped_column("Date remboursement", Date, nullable=True)
    categorie: Mapped[Optional[str]] = mapped_column("Catégorie", String, nullable=True)
    description: Mapped[Optional[str]] = mapped_column("Description", String, nullable=True)
    depense: Mapped[float] = mapped_column("Dépense", Float, nullable=False)
    recette: Mapped[float] = mapped_column("Recette", Float, nullable=False)
    du_by_remboursement: Mapped[Optional[float]] = mapped_column("du_by_remboursement", Float, nullable=True)
    recette_by_remboursement: Mapped[Optional[float]] = mapped_column("recette_by_remboursement", Float, nullable=True)
    date_operation: Mapped[Optional[date]] = mapped_column("Date", Date, nullable=True)
    mois: Mapped[Optional[date]] = mapped_column("Mois", Date, nullable=True)
    organisme: Mapped[Optional[str]] = mapped_column("Organisme", String, nullable=True)
    # --- Nouveaux attributs d'abandon de créance ---
    remboursement_abandonne: Mapped[bool] = mapped_column(
        'Remboursement abandonné', Boolean, nullable=False, default=False,
        comment="Indique si le remboursement a été acté comme perdu/abandonné"
    )
    date_abandon_remboursement: Mapped[datetime] = mapped_column(
        'Date abandon remboursement', Date, nullable=True,
        comment="Date à laquelle l'abandon du remboursement a été décidé"
    )




class MapCategorie(Base):
    __tablename__ = 'map_categories'

    keyword: Mapped[str] = mapped_column('Keyword', String, primary_key=True,
                                         comment="Le mot-clé à chercher dans la transaction")
    categorie: Mapped[str] = mapped_column('Catégorie', ForeignKey('categories_groupes.catégorie'),
                                           comment="La catégorie sur laquelle on va mapper la transaction")
    declarant: Mapped[str] = mapped_column('déclarant', String, nullable=True,
                                           comment='Le déclarant sur lequel mapper le mouvement')
    organisme: Mapped[str] = mapped_column('organisme', String, nullable=True,
                                           comment="L'oragnisme sur lequel mapper le mouvement")
    monthshift: Mapped[str] = mapped_column('monthshift', Integer, nullable=True,
                                            comment='Un entier positif ou négatif pour décaler le mois de la transaction')
    inactif: Mapped[bool] = mapped_column('inactif', Boolean, default=False,
                                          comment='Indique si le mapping a été inactivé')
    employeur: Mapped[str] = mapped_column('employeur', String, nullable=True,
                                           comment="Permet de rattacher à un employeur et d'identifier la ligne comme un salaire")

    categorie_object: Mapped[Categorie] = relationship(back_populates='maps')

    def __repr__(self):
        return f'Map {self.keyword} to {self.categorie}'


class Classifier(Base):
    __tablename__ = 'classifiers'

    patterns: Mapped[str] = mapped_column('patterns', String, primary_key=True, comment='Classificateur')
    classes: Mapped[str] = mapped_column('classes', String, comment='Le groupe sur lequel agréger')

    def __repr__(self):
        return f'Classificateur: {self.patterns} pour groupe {self.classes}'


class MapOrganisme(Base):
    __tablename__ = 'map_organismes'

    keyword: Mapped[str] = mapped_column('Keyword', String, primary_key=True,
                                         comment="Le mot-clé à chercher dans la transaction")
    organisme: Mapped[str] = mapped_column('Organisme', String,
                                           comment="Organisme qui fournit une prestation de remboursement médical")

    def __repr__(self):
        return f'Map Organisme : keyword {self.keyword} to {self.organisme}'


class Salaire(Base):
    __tablename__ = 'salaires'

    index: Mapped[int] = mapped_column(Integer, primary_key=True)
    categorie: Mapped[str] = mapped_column(String)
    poste: Mapped[str] = mapped_column(String)
    mois: Mapped[datetime] = mapped_column(Date)
    valeur: Mapped[str] = mapped_column(String, nullable=True)
    valeur_numerique: Mapped[datetime] = mapped_column('Valeur Numérique', Numeric, nullable=True)


class MapSalaire(Base):
    __tablename__ = 'map_salaires'

    map_salaire_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    pattern: Mapped[str] = mapped_column(String, unique=True,
                                         comment='Pattern de recherche dans les transactions')
    declarant: Mapped[str] = mapped_column(String,
                                           comment='Déclarant associé à la règle')
    compte: Mapped[str] = mapped_column(String, ForeignKey('compte_types.compte'),
                                        comment='Compte sur lequel rechercher')
    active: Mapped[bool] = mapped_column(Boolean, default=True,
                                         comment='Indicates if the rule is active')
    last_job_id: Mapped[int] = mapped_column(Integer, nullable=True,
                                             comment='The last id of the scanned jobs')

    compte_object: Mapped[Compte] = relationship(back_populates="map_salaires")


class ViewBilansAgregation(Base):
    __tablename__ = 'view_bilans_agregation'
    __table_args__ = {'schema': 'dbview_schema'}

    # --- Métadonnées et Clés de regroupement ---
    # Clé primaire composite nécessaire pour que l'ORM mappe une vue SQL
    Catégorie: Mapped[str] = mapped_column(String, primary_key=True)
    Mois: Mapped[Date] = mapped_column(Date, primary_key=True)  # Type date d'après la capture

    # Autres métadonnées de regroupement
    Catégorie_Groupe: Mapped[str] = mapped_column("Catégorie Groupe", String)
    Catégorie_Order: Mapped[int] = mapped_column("Catégorie Order", Integer)  # int4 d'après la capture
    Type_Provision: Mapped[str] = mapped_column("Type Provision", String)
    Mois_Year: Mapped[float] = mapped_column("Mois Year", Float)  # float8 d'après la capture

    # --- Données du Mode "Courant" (float8) ---
    Recette_Courante: Mapped[float] = mapped_column("Recette Courante", Float)
    Recette_Courante_Provisionnée: Mapped[float] = mapped_column("Recette Courante Provisionnée", Float)
    Recette_Courante_Provisionnée_restante: Mapped[float] = mapped_column("Recette Courante Provisionnée restante",
                                                                          Float)
    Dépense_Courante: Mapped[float] = mapped_column("Dépense Courante", Float)
    Dépense_Courante_Provisionnée: Mapped[float] = mapped_column("Dépense Courante Provisionnée", Float)
    Dépense_Courante_Provisionnée_non_épuisée: Mapped[float] = mapped_column(
        "Dépense Courante Provisionnée non épuisée", Float)

    # --- Données du Mode "Économisé" (float8) ---
    Recette_Economisee: Mapped[float] = mapped_column("Recette Economisée", Float)
    Recette_Economisée_Provisionnée: Mapped[float] = mapped_column("Recette Economisée Provisionnée", Float)
    Recette_Economisée_Provisionnée_restante: Mapped[float] = mapped_column("Recette Economisée Provisionnée restante",
                                                                            Float)
    Dépense_Economisee: Mapped[float] = mapped_column("Dépense Economisée", Float)
    Dépense_Economisée_Provisionnée: Mapped[float] = mapped_column("Dépense Economisée Provisionnée", Float)
    Dépense_Economisée_Provisionnée_restante: Mapped[float] = mapped_column("Dépense Economisée Provisionnée restante",
                                                                            Float)

    # --- Soldes et Totaux (float8) ---
    Solde_Courant_Provisionné: Mapped[float] = mapped_column("Solde Courant Provisionné", Float)
    Solde_Courant: Mapped[float] = mapped_column("Solde Courant", Float)
    Solde_Courant_plus_Provision: Mapped[float] = mapped_column("Solde Courant + Provision", Float)
    Solde_Total: Mapped[float] = mapped_column("Solde Total", Float)
    Solde_Total_plus_Provision: Mapped[float] = mapped_column("Solde Total + Provision", Float)

    def __repr__(self) -> str:
        return f"<ViewBilansAgregation {self.Catégorie} ({self.Mois})>"


class LabelPrettifier:
    __replacements__ = {}

    def __init__(self):
        self.__replacements__ = {'Paiement Par Carte X5799 ': '',
                                 'Paiement Par Carte X6957 ': '',
                                 'Virement En Votre Faveur': '',
                                 'Prelevement ': '',
                                 'Virement Emis Web ': ''}

    def clean_label(self, label: str) -> str:
        result = label
        for k, v in self.__replacements__.items():
            result = result.replace(k, v)
        # end
        return result


class Impot(Base):
    __tablename__ = 'impots'  # Adapte le nom de la table si nécessaire

    # int4 / Identity Always / Not Null [v] -> Clé primaire
    id_impot: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    # int4 / Not Null [v]
    annee: Mapped[int] = mapped_column(Integer, nullable=False)

    # float4 / Not Null [v]
    revenu_imposable_1: Mapped[float] = mapped_column(Float, nullable=False)
    revenu_imposable_2: Mapped[float] = mapped_column(Float, nullable=False)

    # float4 / Nullable [ ]
    impot_avant_reduction: Mapped[Optional[float]] = mapped_column(Float, nullable=True,
                                                                   comment="L'impôt avant réduction")
    dons: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    impot_proportionnel: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    prelevement_forfaitaire: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    emploi_salarie: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    tx_deduction_emploi: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    csg: Mapped[Optional[float]] = mapped_column(Float, nullable=True, comment="Montant de la CSG déductible, en euros")

    # float4 / Nullable [ ] / Default: 0
    dons_deductible: Mapped[Optional[float]] = mapped_column(Float, nullable=True,
                                                             comment="% de réduction d'impôt applicable")
    retenue_source: Mapped[Optional[float]] = mapped_column(Float, nullable=True,
                                                            comment="Montant de l'impôt retenu à la source")
    acompte: Mapped[Optional[float]] = mapped_column(Float, nullable=True,
                                                     comment="Acompte prélevé sur le compte bancaire")
    avance: Mapped[Optional[float]] = mapped_column(Float, nullable=True,
                                                    comment="Avance perçue sur les réductions et crédits d'impôt")
    prelevements_sociaux: Mapped[Optional[float]] = mapped_column(Float, nullable=True,
                                                                  comment="Somme des prélèvements sociaux")

    # float4 / Nullable [ ] / Default: 0
    syndicat_deductible: Mapped[Optional[float]] = mapped_column(Float, nullable=True, default=0.0, server_default="0",
                                                                 comment="Montant de la cotisation syndicale qui peut être déduit")

    def __repr__(self) -> str:
        return f"<Impot(id_impot={self.id_impot}, annee={self.annee})>"


class Declarant(Base):
    """
    Modélise l'identité de la personne qui déclare ses revenus (ex: Conjoint A, Conjoint B).
    """
    __tablename__ = "declarant"

    id_declarant: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    declarant: Mapped[str] = mapped_column(String, unique=True, nullable=False)

    # Relations
    salaires: Mapped[List["SalaireNew"]] = relationship("SalaireNew", back_populates="declarant_rel")

    def __repr__(self) -> str:
        return f"<Declarant(id={self.id_declarant}, nom='{self.declarant}')>"


class SalaireNew(Base):
    """
    Représente l'entête d'une fiche de paie mensuelle pour un déclarant et une entreprise donnés.
    """
    __tablename__ = "salaire"

    id_salaire: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    mois: Mapped[date] = mapped_column(Date, nullable=False)
    id_declarant: Mapped[int] = mapped_column(Integer, ForeignKey("declarant.id_declarant"), nullable=False)
    entreprise: Mapped[str] = mapped_column(String, nullable=False)

    # Relations
    declarant_rel: Mapped["Declarant"] = relationship("Declarant", back_populates="salaires")
    components: Mapped[List["SalaireComponents"]] = relationship("SalaireComponents", back_populates="salaire_rel",
                                                                 cascade="all, delete-orphan")

    def __repr__(self) -> str:
        # Formatage de la date en YYYY-MM si elle est présente
        mois_str = self.mois.strftime("%Y-%m") if isinstance(self.mois, date) else str(self.mois)
        return f"<Salaire(id={self.id_salaire}, mois={mois_str}, entreprise='{self.entreprise}')>"


class SalairePostes(Base):
    """
    Référentiel des types de lignes d'un bulletin de salaire (ex: Salaire de base, Primes, Tickets Resto).
    """
    __tablename__ = "salaire_postes"

    id_poste: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    poste: Mapped[str] = mapped_column(String, unique=True, nullable=False)
    poste_groupe: Mapped[str] = mapped_column(String, nullable=False)

    # Relations
    components: Mapped[List["SalaireComponents"]] = relationship("SalaireComponents", back_populates="poste_rel")

    def __repr__(self) -> str:
        return f"<SalairePoste(id={self.id_poste}, poste='{self.poste}', groupe='{self.poste_groupe}')>"


class SalaireComponents(Base):
    """
    Table d'association (composants) qui stocke le montant (valeur) de chaque poste pour un salaire donné.
    """
    __tablename__ = "salaire_components"

    id_component: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    id_salaire: Mapped[int] = mapped_column(Integer, ForeignKey("salaire.id_salaire"), nullable=False)
    id_poste: Mapped[int] = mapped_column(Integer, ForeignKey("salaire_postes.id_poste"), nullable=False)
    valeur: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)

    # Relations
    salaire_rel: Mapped["SalaireNew"] = relationship("SalaireNew", back_populates="components")
    poste_rel: Mapped["SalairePostes"] = relationship("SalairePostes", back_populates="components")

    def __repr__(self) -> str:
        return f"<SalaireComponent(id={self.id_component}, id_salaire={self.id_salaire}, id_poste={self.id_poste}, valeur={self.valeur})>"


class ImportJob(Base):
    __tablename__ = "import_jobs"

    # --- CONSTANTES ---
    VALID_TYPES = {"CA", "Boursorama", "Google Sheets"}

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    type: Mapped[str] = mapped_column(
        String, nullable=False, comment="fichier ou GSheets"
    )
    compte: Mapped[str] = mapped_column(
        'Compte', ForeignKey("compte_types.compte"), nullable=True
    )

    # Paramètres Google Sheets
    address_gsheets: Mapped[Optional[str]] = mapped_column(
        "address_gsheets", String, nullable=True
    )
    page_gsheets: Mapped[Optional[str]] = mapped_column(
        "page_gsheets", String, nullable=True
    )
    key_google: Mapped[Optional[str]] = mapped_column(
        "key_google", String, nullable=True
    )

    # Paramètres Fichiers
    in_folder: Mapped[Optional[str]] = mapped_column(
        "in_folder", String, nullable=True
    )
    ok_folder: Mapped[Optional[str]] = mapped_column(
        "ok_folder", String, nullable=True
    )
    ko_folder: Mapped[Optional[str]] = mapped_column(
        "ko_folder", String, nullable=True
    )

    # État et Asset
    active: Mapped[bool] = mapped_column(
        Boolean, default=True, nullable=False
    )
    logo_filename: Mapped[Optional[str]] = mapped_column(
        "logo_filename", String, nullable=True, comment="Ex: boursorama.png"
    )

    # relationship
    compte_object: Mapped[Compte] = relationship(back_populates='imports')

    # --- VALIDATION DU TYPE ---
    @validates("type")
    def validate_type(self, key: str, value: str) -> str:
        """Garantit que le type d'import appartient strictement à la liste autorisée."""
        if value not in self.VALID_TYPES:
            raise ValueError(
                f"Type d'import invalide : '{value}'. "
                f"Les valeurs autorisées sont : {', '.join(sorted(self.VALID_TYPES))}"
            )
        return value

    # --- PROPRIÉTÉS CALCULÉES ---
    @property
    def is_file(self) -> bool:
        """Renvoie True si l'import repose sur un fichier local (CA ou Boursorama)."""
        return self.type in {"CA", "Boursorama"}

    @property
    def is_gsheets(self) -> bool:
        """Renvoie True si l'import provient d'une feuille Google Sheets."""
        return self.type == "Google Sheets"

    @property
    def pending_count(self) -> int:
        """Renvoie le nombre d'éléments en attente d'importation.

        - Nombre de fichiers présents dans `in_folder` si l'import est de type
        fichier local.
        - 1 si l'import est de type Google Sheets.
        - 0 dans tous les autres cas ou si le dossier source n'existe pas.
        """
        if self.is_file:
            if not self.in_folder:
                return 0
            folder = Path(self.in_folder)
            if not folder.exists() or not folder.is_dir():
                return 0
            # Compte uniquement les fichiers réels présents dans le répertoire
            return sum(1 for item in folder.iterdir() if item.is_file())

        if self.is_gsheets:
            return 1

        return 0

    def __repr__(self) -> str:
        """Représentation fidèle et contextualisée de l'instance ImportJob."""
        state = "active" if self.active else "disabled"

        if self.is_gsheets:
            target_info = (
                f"page='{self.page_gsheets or 'N/A'}'"
                f", key='{self.key_google[:8]}...' "
                if self.key_google
                else f"page='{self.page_gsheets or 'N/A'}'"
            )
        else:
            target_info = (
                f"in='{self.in_folder or 'N/A'}'"
                f", pending={self.pending_count}"
            )

        return (
            f"<ImportJob(id={self.id}, account='{self.compte}', type='{self.type}', "
            f"status={state}, {target_info})>"
        )

