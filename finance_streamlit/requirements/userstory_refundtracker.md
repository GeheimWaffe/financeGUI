# User Story - Refund tracker

En tant qu'utilisateur de l'application, je souhaite pouvoir visualiser mes remboursements en attente, prendre des notes 
pour tracer les actions que j'ai entreprises ou qu'il me reste à entreprendre pour aller au bout des remboursements, 
et savoir dire pour chaque dépense ce qui a déjà été remboursé. 

Pour cela une page dédiée, appelée "Remboursements", me permet d'avoir une vision globale. 
Dans cette page, je peux voir un tableau qui me liste l'ensemble des dépenses pour lesquelles j'attendais un remboursement, 
qui n'a pas encore été effectué. Ce tableau est alimenté par une fonction, get_refundable_expenses, dont voici la définition :

Un toggle button, "Inclure dépenses déjà remboursées", permet optionnellement d'afficher toutes les dépenses y compris celles
qui ont fait l'objet d'un remboursement. 
Le tableau affiche les champs du dataframe renvoyé par get_refundable_expenses, ainsi que deux champs calculés :
- Le pourcentage déjà remboursé, affiché sous forme graphique (progress bar), calculé comme le ratio recette_by_remboursement / du_by_remboursement
- Le montant restant à rembourser, calculé comme le maximum de la différence entre du_by_remboursement et recette_by_remboursement et 0.

Des métriques globales affichent:
- le nombre total de dépenses attendant un remboursement
- la somme des dépenses correspondantes

# Consignes d'architecture
tout le code doit tenir dans une fonction show_refund_tracker
Il faut que ce soit looké pour un design propre et élégant.
Les dataframes doivent être en mode 'single-cell'


Lorsque je clique sur une dépense, je peux voir plus bas deux sections. 
La section deja_remboursé affiche les remboursements déjà rattachés à cette dépense sous la forme d'un tableau comportant
- index de la recette
- Organisme
- Description de la transaction
- Recette
- *à compléter..**

Une autre section, attach_remboursements, permet de rattacher des remboursements à cette dépense. 
Elle comporte une barre de recherche permettant de chercher par description ou libellé
Un autre filtre de date permet de filtrer les transactions
Deux filtres min & max permettent de borner le montant de la recette recherchée
Ces filtres s'appliquent à une table affichant les Mouvement de type recette (Recette > 0) avec les colonnes suivantes 
- index de la transaction
- Organisme
- Description de la transaction
- Recette

# User Story - Suite
Lorsque j'arrive sur l'interface, j'aimerais bien pouvoir voir un ensemble de tuiles interactives, 
avec une tuile par catégorie. Chaque tuile afficherait la somme des remboursements attendus pour les dépenses relevant de la catégorie en question
Lorsque je clique sur la tuile, cela filtrerait le dataframe sur les dépenses de la catégorie correspondante. 


