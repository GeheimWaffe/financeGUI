Quel est le problème ?

- Je splitte une dépense
- Qui correspond initialement à une transaction bancaire
- le mécanisme d'import tente de retrouver dans le fichier bancaire les deux dépenses splittées
- il ne les trouve pas, logique.

Correction :
- le mécanisme d'import devrait simplement ignorer les dépenses correspondant à un split.