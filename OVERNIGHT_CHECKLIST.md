# Checklist de nuit

**Nature du projet :** application web locale de découverte musicale (recherche de morceaux similaires expliquée), pour auditeurs curieux et DJ.

**Ce qui sépare un prototype d'un vrai produit ici**, d'après la recherche :

- Le reproche récurrent aux recommandations est de resservir les mêmes titres connus ([gov.uk](https://www.gov.uk/government/publications/research-into-the-impact-of-streaming-services-algorithms-on-music-consumption/the-impact-of-algorithmically-driven-recommendation-systems-on-music-consumption-and-production-a-literature-review), [forum Spotify](https://community.spotify.com/t5/Your-Library/Issues-with-Spotify-s-recommendation-algorithms/td-p/5646049)). Il faut pouvoir écarter les tubes.
- Les outils établis ([cosine.club](https://alternativeto.net/software/cosine-club/), [Chosic](https://alternativeto.net/software/chosic)) laissent filtrer, écouter à la chaîne et emporter les titres trouvés.
- Socle web : WCAG 2.2, en-têtes de sécurité, LCP < 2,5 s, INP < 200 ms, CLS < 0,1 ([checklist 2026](https://pasqualepillitteri.it/en/news/3553/web-app-pre-launch-checklist-go-live-2026), [Vercel](https://vercel.com/docs/production-checklist)).

Un point est coché seulement après vérification en conditions réelles. La colonne « Preuve » dit laquelle.

## 1. Expérience et parcours

- [ ] 1.1 Accueil qui montre le résultat attendu avant toute recherche, avec un exemple réel
- [ ] 1.2 Recherches récentes retrouvées à l'accueil, effaçables
- [ ] 1.3 États vides, chargement, erreur et hors ligne : message clair et action possible
- [ ] 1.4 Navigation au clavier : `/`, flèches dans les résultats, espace, aide des raccourcis
- [ ] 1.5 Mobile, tablette et bureau sans débordement, cibles tactiles d'au moins 24 px (WCAG 2.2)
- [ ] 1.6 Retour et avance du navigateur, rechargement et lien direct vers un titre

## 2. Qualité visuelle et sonore

- [ ] 2.1 Forme d'onde réelle des extraits, dans le lecteur et en comparaison source / résultat
- [ ] 2.2 Volume réglable et niveau égalisé entre deux extraits comparés
- [ ] 2.3 Icônes d'application (favicon, écran d'accueil) et manifeste
- [ ] 2.4 Thèmes clair et sombre contrôlés, contrastes d'au moins 4,5:1
- [ ] 2.5 Mouvement réduit respecté

## 3. Prêt pour la production

- [ ] 3.1 En-têtes de sécurité (CSP, Referrer-Policy, nosniff, frame) et contrôle de l'hôte
- [ ] 3.2 Page « À propos » : fonctionnement, sources, licences, confidentialité, état des services
- [ ] 3.3 Deux recherches identiques simultanées ne font le travail qu'une fois
- [ ] 3.4 Lancement en une commande : port occupé signalé, navigateur ouvert, arrêt propre
- [ ] 3.5 Cache borné en taille
- [ ] 3.6 Erreurs d'API au format homogène, page introuvable gérée

## 4. Fonctions à forte valeur

- [ ] 4.1 Filtre de popularité, pour écarter les tubes
- [ ] 4.2 Sélection de titres conservée, exportable en texte et en CSV (ISRC, BPM, tonalité)
- [ ] 4.3 Écoute à la chaîne des résultats
- [ ] 4.4 Filtres BPM et tonalité compatible, pour préparer un mix

## 5. Performance, stabilité et justesse

- [ ] 5.1 LCP < 2,5 s, CLS < 0,1, réglages fluides (< 200 ms)
- [ ] 5.2 0 erreur et 0 avertissement en console
- [ ] 5.3 Pas de fuite mémoire après de nombreuses recherches
- [ ] 5.4 Tests automatisés des flux critiques (backend, API, interface)
- [ ] 5.5 Résultats jugés sur au moins 12 titres de styles variés

## 6. Audits

- [ ] 6.1 Sous-agent QA : plus aucun défaut critique ou majeur
- [ ] 6.2 Sous-agent produit, UX et esthétique : idem
- [ ] 6.3 Sous-agent code et sécurité : idem
