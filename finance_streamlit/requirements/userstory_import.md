# Interface d'import de relevés bancaires

En tant qu'utilisateur, j'accède à une interface me permettant de définir & gérer des mécanismes d'import, et de les exécuter.

## Définition et gestion
Un mécanisme d'import est stocké sous forme de table dans la base de données nommée import_jobs et modélisé par une classe SQL alchemy appelée ImportJob avec les propriétés suivantes :
- type : fichier / Google Sheets (obligatoire)
- Compte : compte bancaire, lié par une clé étrangère à la table Compte (obligatoire)
- Adresse GSheets : l'adresse du fichier
- Page GSheets : la page contenant les données
- Clé Google : clé d'identification
- IN_Folder : répertoire contenant les fichiers à scanner
- OK_Folder : répertoire contenant les fichiers traités et OK
- KO_Folder : répertoire contenant les fichiers ayant rencontré des erreurs
- Active : booléen, permettant de déterminer si le job est actif ouu non

Dans l'interface, je peux activer un module de création, modification. Ce module affiche la liste des jobs. Il permet de créer un nouveau job, de modifier des jobs existants.

Un bouton permet, lorsqu'une ligne du dataframe est sélectionnée, de tester si le répertoire est bien présent (si c'est un mécanisme fichier) ou si l'accès au fichier Google marche bien.

## Exécution et supervision des imports
Un autre module permet d'exécuter les mécanismes d'import. Il fonctionne ainsi
Il affiche la liste des jobs avec un tableau, liste_imports, comprenant le compte, le type
Un bouton "Import" permet de lancer l'import.
A ce moment-là, l'application itère sur chaque job et instancie une classe Extractor. Elle appelle ensuite une fonction run_import, prenant en argument la liste des extractors.
Ne te préoccupe pas du code de run_import. Suppose simplement que la fonction existe dans un module appelé import.
Cette fonction retourne un ensemble d'informations. Basé sur ces informations, l'IHM actualise liste_imports en affichant pour chaque job
- une icône symbolisant le succès ou l'échec de l'import
- le nombre de lignes traitées
- le job ID associé

Lorsque je clique sur une des lignes: un bouton "Detailed Report" permet d'afficher un compte rendu de l'import, sous forme de tableau ou bien de série de lignes.
Le tableau affiche le timestamp de l'étape, et un texte décrivant l'action réalisée.

## Comportement de la page
Lorsque j'arrive sur la page, la première chose que je vois est le module d'exécution et supervision des imports.
Une petite roue dentée en haut à droite permet de gérer les imports (création, suppression). Lorsqu'elle est cliquée, cela affiche l'interface de master data management.

## Exigences
Propose le code de la classe ImportJob
Propose la structure des données que doit renvoyer la fonction run_import dans ce modèle.
Propose une structure d'organisation des répertoires dans mon projet qui permettrait de bien isoler l'ensemble du code d'importation.
Définis des fonctions permettant de lire sous forme de Dataframe pandas le contenu de la table des ImportJob, et permettant d'insérer et de mettre à jour des modifications transmises.
Propose-moi une manière de faire pour pouvoir stocker un logo de la banque associée, pour chaque mécanisme d'import.
Propose ensuite le code de l'IHM, afin qu'elle soit stockée dans un module que j'appellerais form_import.

