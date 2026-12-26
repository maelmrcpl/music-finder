# Checklist de nuit : écoute intégrale

**Nature du projet :** application web de découverte musicale. On donne un titre, elle trouve les plus proches et explique pourquoi. Le « contenu » du site, c'est la musique : « tout consommer sans quitter le site » veut dire **écouter les titres en entier ici**, et non des extraits de 30 secondes avant d'être envoyé sur Deezer.

**Ce qui sépare un prototype d'un produit commercial ici**

- Les concurrents directs ([cosine.club](https://ra.co/news/80607), [Chosic](https://alternativeto.net/software/chosic), [Maroofy](https://similarlabs.com/p/maroofy)) cherchent par ressemblance sonore. Le reproche récurrent est de proposer des titres sans rapport à l'oreille ([Hacker News](https://hn.svelte.dev/item/34635352)) : la pertinence passe avant tout.
- Écoute entière et légale : lecteurs officiels intégrés. YouTube exige un lecteur visible d'au moins 200 × 200 px, jamais recouvert, un seul à la fois, avec un référent transmis ([règles](https://developers.google.com/youtube/terms/required-minimum-functionality)) et accepte les sites avec publicités ([règles, III.G](https://developers.google.com/youtube/terms/developer-policies)). Spotify accepte son widget sur un site avec publicités ([conditions, IV](https://developer.spotify.com/documentation/embeds/terms)).
- Trouver la bonne vidéo sans aspirer YouTube : données libres de Wikidata (CC0) et de MusicBrainz, puis l'API officielle (100 recherches par jour).
- Traceurs : rien ne se charge chez un tiers avant une action claire ([CNIL](https://cnil.fr/sites/default/files/2026-01/recommandation_cookies_consolidee.pdf)).

Un point est coché seulement après vérification en conditions réelles. La preuve est en italique. La checklist de la première nuit est dans l'historique Git.

## P0-A. Fonction principale : trouver les titres proches

- [x] A1 Premiers résultats nettement plus tôt (départ : 5 à 8 s, fin en 11 à 15 s) — *cache vide, avant la forte charge de la machine : titre de départ en 0,1 à 0,2 s, fin en 9,6 à 9,9 s*
- [x] A2 Poids par défaut fondés sur une mesure, pas sur une intuition : chaque critère évalué face aux écoutes réelles — *565 titres, 12 recherches ; 11 sur 12 améliorées*
- [x] A3 Plusieurs titres de départ, pour chercher ce qui les relie — *tests et navigateur ; affichage à revoir, voir H3*
- [ ] A4 Aller au-delà des 60 premiers titres sans recommencer la recherche
- [x] A5 Titres peu connus : assez de candidats, ou une explication utile — *Emahoy, Hiroshi Yoshimura, Los Wembler’s : 138 à 324 candidats*

## P0-B. Écoute intégrale sur le site

- [ ] B1 Chaque titre s'écoute en entier depuis les résultats, la sélection et l'accueil
- [x] B2 Vidéo trouvée par des voies autorisées, vérifiée (bon titre, bon artiste, intégration permise), gardée en cache — *vrais titres et tests ; un accord de YouTube n’exclut pas un refus à la lecture*
- [x] B3 Relais automatique quand une vidéo manque ou est bloquée : YouTube, Spotify, Deezer — *« Numb » refusé par YouTube, Spotify prend le relais*
- [x] B4 Écoute continue : le titre suivant s'enchaîne, la file survit au changement de page — *deux titres enchaînés avec « Titre suivant », sans clic d’accord ; fin naturelle testée avec un faux lecteur*
- [ ] B5 Lecteur conforme : visible, assez grand, jamais recouvert, un seul son à la fois
- [ ] B6 Reprise de l'écoute et historique à l'accueil
- [x] B7 Mauvaise vidéo : l'utilisateur colle le bon lien, retenu ensuite — *tests ; adresse vérifiée par le serveur*
- [x] B8 Lire l'histoire de l'artiste sur place, texte complet, source et licence citées — *article de Portishead lu en entier*

## C. Parcours

- [ ] C1 Un nouveau venu comprend extrait et titre entier sans mode d'emploi
- [ ] C2 Erreurs, états vides et sources bloquées expliqués, avec une issue
- [ ] C3 Clavier, lecteur d'écran, mobile et tablette pour tout ce qui est ajouté

## D. Visuel

- [ ] D1 Lecteur entier dans l'identité du site, deux thèmes, sans rien poser sur la vidéo

## E. Prêt pour la production

- [x] E1 Politique de sécurité ouverte au strict nécessaire pour les lecteurs — *tests des en-têtes, console sans erreur*
- [ ] E2 Pages « Confidentialité » et « Mentions légales » à jour avec les lecteurs tiers
- [x] E3 SEO et partage : titres, descriptions, image de partage, robots, plan du site — *balises, robots.txt et plan du site produits à la construction*
- [x] E4 README et variables d'environnement à jour — *relu*

## F. Performance et stabilité

- [ ] F1 0 erreur en console, build propre, taille initiale stable
- [x] F2 Tests automatiques : recherche, liens vidéo, lecteur entier, relais, file — *198 tests serveur, 78 tests d’interface*

## G. Audits indépendants

- [ ] G1 QA : plus aucun défaut critique ou majeur
- [ ] G2 Produit et UX : idem
- [ ] G3 Code et sécurité : idem

## H. Trouvé par les audits, à corriger

Session arrêtée par la limite d'utilisation. L'audit QA (G1) a été interrompu, et la seconde passe d'audits n'a pas eu lieu.

- [x] H0 Code et sécurité : cycle de vie des lecteurs (M2 à M6), quota YouTube (M7), fenêtre de playlist devant la vidéo (M8), positions et fins tardives — *tests de non-régression*
- [x] H1 Écoute continue coupée par un aperçu ou une demande d'accord — *navigateur et tests*
- [ ] H2 Mots « Proche », « Éloigné » à recalibrer : les scores ont baissé avec les nouveaux poids
- [ ] H3 Plusieurs titres de départ : la note mélange les liens, le texte ne décrit que le meilleur ; onde et radar limités au premier titre
- [ ] H4 Lecteur qui recouvre environ 50 px du texte de l'article à 1440 px, et la moitié de l'écran sur mobile
- [ ] H5 Extrait et titre entier difficiles à distinguer sans infobulle
- [ ] H6 Reprise : la file n'est pas retenue, et des titres refusés entrent dans l'historique
- [ ] H7 « Chercher plus loin » : progression loin du bouton, nouveaux titres sans repère
- [ ] H8 Raisons affichées qui ne suivent pas toujours les critères les plus lourds
- [ ] H9 Contact absent des pages légales ; textes à préciser (extraits analysés par le serveur, hébergeurs, conditions de YouTube)
- [ ] H10 Mineurs du rapport produit (libellés, menus, nettoyage des articles)
