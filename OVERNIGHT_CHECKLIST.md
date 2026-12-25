# Checklist de nuit

**Nature du projet :** application web locale de découverte musicale (recherche de morceaux similaires expliquée), pour auditeurs curieux et DJ.

**Ce qui sépare un prototype d'un vrai produit ici**, d'après la recherche :

- Le reproche récurrent aux recommandations est de resservir les mêmes titres connus ([gov.uk](https://www.gov.uk/government/publications/research-into-the-impact-of-streaming-services-algorithms-on-music-consumption/the-impact-of-algorithmically-driven-recommendation-systems-on-music-consumption-and-production-a-literature-review), [forum Spotify](https://community.spotify.com/t5/Your-Library/Issues-with-Spotify-s-recommendation-algorithms/td-p/5646049)). Il faut pouvoir écarter les tubes.
- Les outils établis ([cosine.club](https://alternativeto.net/software/cosine-club/), [Chosic](https://alternativeto.net/software/chosic)) laissent filtrer, écouter à la chaîne et emporter les titres trouvés.
- Socle web : WCAG 2.2, en-têtes de sécurité, LCP < 2,5 s, INP < 200 ms, CLS < 0,1 ([checklist 2026](https://pasqualepillitteri.it/en/news/3553/web-app-pre-launch-checklist-go-live-2026), [Vercel](https://vercel.com/docs/production-checklist)).

Un point est coché seulement après vérification en conditions réelles. La preuve est en italique.

## 1. Expérience et parcours

- [x] 1.1 Accueil qui montre le résultat attendu avant toute recherche, avec un exemple réel — *Last Nite / Are You Gonna Be My Girl, données réelles et jouables*
- [x] 1.2 Recherches récentes retrouvées à l'accueil, effaçables — *navigateur et test d'interface*
- [x] 1.3 États vides, chargement, erreur et hors ligne : message clair et action possible — *tests d'interface, titre inexistant vu dans le navigateur*
- [x] 1.4 Navigation au clavier : `/`, J et K dans les résultats, P pour écouter, C pour comparer, S pour garder, `?` pour l'aide — *essayée dans le navigateur, tests d'interface*
- [x] 1.5 Mobile, tablette et bureau sans débordement, cibles tactiles d'au moins 24 px (WCAG 2.2) — *360, 375, 820 et 1360 px : débordement 0, cibles ≥ 24 px*
- [x] 1.6 Retour et avance du navigateur, rechargement et lien direct vers un titre — *retour, avance, rechargement et lien direct essayés*

## 2. Qualité visuelle et sonore

- [x] 2.1 Forme d'onde réelle des extraits, dans le lecteur et en comparaison source / résultat — *navigateur, deux thèmes*
- [x] 2.2 Volume réglable et niveau égalisé entre deux extraits comparés — *test d'interface, curseur de volume*
- [x] 2.3 Icônes d'application (favicon, écran d'accueil) et manifeste — *PNG générés, manifeste servi*
- [x] 2.4 Thèmes clair et sombre contrôlés, contrastes d'au moins 4,5:1 — *calcul sur les deux thèmes, minimum 4,8:1*
- [x] 2.5 Mouvement réduit respecté — *règle CSS dédiée*

## 3. Prêt pour la production

- [x] 3.1 En-têtes de sécurité (CSP, Referrer-Policy, nosniff, frame) et contrôle de l'hôte — *tests d'API, console vide avec la CSP active*
- [x] 3.2 Page « À propos » : fonctionnement, sources, licences, confidentialité, état des services — *navigateur*
- [x] 3.3 Deux recherches identiques simultanées ne font le travail qu'une fois — *test : 4 recherches, les appels d'une seule*
- [x] 3.4 Lancement en une commande : port occupé signalé, navigateur ouvert, arrêt propre — *port pris, port invalide et double lancement essayés*
- [x] 3.5 Cache borné en taille — *test*
- [x] 3.6 Erreurs d'API au format homogène, page introuvable gérée — *tests d'API*

## 4. Fonctions à forte valeur

- [x] 4.1 Filtre de popularité, pour écarter les tubes — *« Sans les tubes » et « Les moins écoutés » essayés*
- [x] 4.2 Sélection de titres conservée, exportable en texte et en CSV (ISRC, BPM, tonalité) — *tests et navigateur*
- [x] 4.3 Écoute à la chaîne des résultats — *fin d'extrait provoquée dans le navigateur*
- [x] 4.4 Filtres BPM et tonalité compatible, pour préparer un mix — *12 titres mixables sur 60*

## 5. Performance, stabilité et justesse

- [x] 5.1 LCP < 2,5 s, CLS < 0,1, réglages fluides (< 200 ms) — *LCP 0,25 s, CLS 0,013, 21 réglages en 80 ms*
- [x] 5.2 0 erreur et 0 avertissement en console — *console vide sur toutes les pages*
- [x] 5.3 Pas de fuite mémoire après de nombreuses recherches — *40 recherches, mémoire stable à 10 Mo ; analyseurs libérés au repos*
- [x] 5.4 Tests automatisés des flux critiques (backend, API, interface) — *133 tests backend, 36 tests d'interface*
- [x] 5.5 Résultats jugés sur au moins 12 titres de styles variés — *12 titres jugés, défaut des homonymes corrigé*

## 6. Audits

- [x] 6.1 Sous-agent QA : plus aucun défaut critique ou majeur — *troisième passe ; 7 majeurs puis 1 corrigés, mineurs traités*
- [x] 6.2 Sous-agent produit, UX et esthétique : idem — *deuxième passe, « niveau d'un produit prêt » ; 8 majeurs corrigés*
- [x] 6.3 Sous-agent code et sécurité : idem — *deuxième passe ; 7 majeurs et 24 mineurs traités*
