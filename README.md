# Comptage rouleaux

Petit site pour l'inventaire des rouleaux de 2 m et 4 m.

**Calcul :** (tour du rouleau + 0,34) ÷ 2 × nombre de spires × largeur (2 ou 4 m) = quantité en m².

## Fonctions
- Saisie du tour et du nombre de spires, résultat en direct
- Inventaire avec totaux 2 m / 4 m / général (enregistré dans le navigateur)
- Export PDF du stock
- Copie du récapitulatif

Page : `comptage/`. Le comptage des spires par photo ne fonctionne que dans la version ouverte depuis claude.ai.

# Fiches palette

Dossier `fiches-palette/` : page pour créer en quelques secondes une fiche palette A4 à imprimer (quantité en gros, code-barres EAN-13, poids total).

- **Un article** : fiche A4 paysage.
- **Plusieurs articles** : lignes compactes en A4 portrait, 7 par page, avec la quantité et le code-barres de chaque article.
- Contrôle de la clé du code EAN, articles récents gardés dans le navigateur, PDF généré sur place.

La recherche automatique de l'article sur castorama.fr ne fonctionne que dans la version ouverte depuis claude.ai. Ici, la désignation se tape une fois, puis l'article est retrouvé dans les récents.

# Catalogue

Dossier `catalogue/` : catalogue salle de bain et sol (références et prix relevés sur castorama.fr le 21/11/2026, promos, devis). Outil non officiel : prix à vérifier en magasin.

# Promos et mise à jour quotidienne

- Dossier `promos/` : offres en cours relevées sur castorama.fr, par rayon (`promos/promos.json`).
- Chaque matin vers 6 h, une tâche programmée relit les promos et une partie des prix du catalogue (environ une semaine pour tout relire), puis publie ici.
- Procédure : `maj/CONSIGNES.md`. Outils : `maj/maj.py`. Compte rendu du dernier passage : `maj/rapport.md`.
