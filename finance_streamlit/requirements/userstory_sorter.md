Je souhaiterais définir un composant d'interface streamlit me permettant de rapidement dispatcher
des fichiers vers leurs répertoires d'import. 

L'ensemble du composant devrait être logé dans une fonction, render_file_sorter. Si tu penses
que c'est opportun, tu peux en faire un fragment dans streamlit.

Cette fonction prend en paramètre source_folder : répertoire dans lequel se trouve un ensemble de fichiers, 
et import_folder : un autre répertoire. 

Lorsque la fonction est appelée, elle récupère la liste de l'ensemble des fichiers déposés dans source_folder depuis une heure. 
en parallèle, elle récupère la liste des sous-répertoires de import_folder. 

Elle affiche ensuite un dataframe avec en colonne 1 (Fichier) : chaque fichier récupéré, en colonne 2 (Cible) : un champ vide
mais basé sur une liste de choix constitué de la liste des sous-répertoires. 

Il doit être possible de déclencher un rafraîchissement du scan réalisé par la fonction grâce à un bouton astucieusement placé.
Il est ensuite possible de déclencher une action via un bouton, "Push".

Lorsque je clique sur Push, alors, pour chaque ligne du dataframe :
- si le chamb Cible a été rempli
- alors le fichier correspondant dans la colonne 1 est déplacé vers le sous-répertoire de import_folder correspondant

Et un rafraîchissement est déclenché. 

Je dois pouvoir intégrer cette fonction à l'intérieur de mon form_import.