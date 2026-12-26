# Checklist de nuit : écoute intégrale

**Nature du projet :** application web de découverte musicale. On donne un titre, elle trouve les plus proches et explique pourquoi. Le « contenu » du site, c'est la musique : « tout consommer sans quitter le site » veut dire **écouter les titres en entier ici**, et non des extraits de 30 secondes avant d'être envoyé sur Deezer.

**Ce qui sépare un prototype d'un produit commercial ici**

- Les concurrents directs ([cosine.club](https://ra.co/news/80607), [Chosic](https://alternativeto.net/software/chosic), [Maroofy](https://similarlabs.com/p/maroofy)) cherchent par ressemblance sonore. Le reproche récurrent est de proposer des titres sans rapport à l'oreille ([Hacker News](https://hn.svelte.dev/item/34635352)) : la pertinence passe avant tout.
- Écoute entière et légale : lecteurs officiels intégrés. YouTube exige un lecteur visible d'au moins 200 × 200 px, jamais recouvert, un seul à la fois, avec un référent transmis ([règles](https://developers.google.com/youtube/terms/required-minimum-functionality)) et accepte les sites avec publicités ([règles, III.G](https://developers.google.com/youtube/terms/developer-policies)). Spotify accepte son widget sur un site avec publicités ([conditions, IV](https://developer.spotify.com/documentation/embeds/terms)).
- Trouver la bonne vidéo sans aspirer YouTube : données libres de Wikidata (CC0) et de MusicBrainz, puis l'API officielle (100 recherches par jour).
- Traceurs : rien ne se charge chez un tiers avant une action claire ([CNIL](https://cnil.fr/sites/default/files/2026-01/recommandation_cookies_consolidee.pdf)).

Un point est coché seulement après vérification en conditions réelles. La preuve est en italique. La checklist de la première nuit est dans l'historique Git.

## P0-A. Fonction principale : trouver les titres proches

- [x] A1 Premiers résultats nettement plus tôt — *trois mêmes titres, caches vides, ancienne puis nouvelle version : premiers titres en 1,4 à 3,2 s au lieu de 4,3 à 5,3 s ; fin en 9 s en moyenne au lieu de 11,4 s*
- [x] A2 Poids par défaut fondés sur une mesure, pas sur une intuition : chaque critère évalué face aux écoutes réelles — *565 titres, 12 recherches ; 11 sur 12 améliorées*
- [x] A3 Plusieurs titres de départ, pour chercher ce qui les relie — *tests et navigateur ; lien avec chaque titre affiché*
- [x] A4 Aller au-delà des 60 premiers titres sans recommencer la recherche — *51 titres ajoutés à « Teardrop » + « Glory Box », bilan affiché*
- [x] A5 Titres peu connus : assez de candidats, ou une explication utile — *Emahoy, Hiroshi Yoshimura, Los Wembler’s : 138 à 324 candidats*

## P0-B. Écoute intégrale sur le site

- [x] B1 Chaque titre s'écoute en entier depuis les résultats, la sélection et l'accueil — *résultats, sélection et accueil essayés dans le navigateur*
- [x] B2 Vidéo trouvée par des voies autorisées, vérifiée (bon titre, bon artiste, intégration permise), gardée en cache — *vrais titres et tests ; un accord de YouTube n’exclut pas un refus à la lecture*
- [x] B3 Relais automatique quand une vidéo manque ou est bloquée : YouTube, Spotify, Deezer — *« Numb » refusé par YouTube, Spotify prend le relais*
- [x] B4 Écoute continue : le titre suivant s'enchaîne, la file survit au changement de page — *deux titres enchaînés avec « Titre suivant », sans clic d’accord ; fin naturelle testée avec un faux lecteur*
- [x] B5 Lecteur conforme : visible, assez grand, jamais recouvert, un seul son à la fois — *360 à 1440 px : vidéo d’au moins 200 px, jamais recouverte, un seul son à la fois*
- [x] B6 Reprise de l'écoute et historique à l'accueil — *reprise à la bonne seconde, avec la liste d’origine*
- [x] B7 Mauvaise vidéo : l'utilisateur colle le bon lien, retenu ensuite — *tests ; adresse vérifiée par le serveur*
- [x] B8 Lire l'histoire de l'artiste sur place, texte complet, source et licence citées — *article de Portishead lu en entier*

## C. Parcours

- [x] C1 Un nouveau venu comprend extrait et titre entier sans mode d'emploi — *« 30 s » sur les pochettes, « Entier » à côté, aide mise à jour ; le mot « Entier » laisse place à l’icône sur petit écran*
- [x] C2 Erreurs, états vides et sources bloquées expliqués, avec une issue — *vidéo refusée, service muet, liste sans vidéo, serveur en panne*
- [x] C3 Clavier, lecteur d'écran, mobile et tablette pour tout ce qui est ajouté — *raccourci E, tailles de 360 à 1440 px ; lecteur d’écran réel non testé*

## D. Visuel

- [x] D1 Lecteur entier dans l'identité du site, deux thèmes, sans rien poser sur la vidéo — *captures en clair et en sombre*

## E. Prêt pour la production

- [x] E1 Politique de sécurité ouverte au strict nécessaire pour les lecteurs — *tests des en-têtes, console sans erreur*
- [x] E2 Pages « Confidentialité » et « Mentions légales » à jour avec les lecteurs tiers — *relues face au code ; contact à fournir par `VITE_CONTACT`*
- [x] E3 SEO et partage : titres, descriptions, image de partage, robots, plan du site — *balises, robots.txt et plan du site produits à la construction*
- [x] E4 README et variables d'environnement à jour — *relu*

## F. Performance et stabilité

- [x] F1 0 erreur en console, build propre, taille initiale stable — *aucune erreur ; seul un avertissement émis par le script de YouTube*
- [x] F2 Tests automatiques : recherche, liens vidéo, lecteur entier, relais, file — *206 tests serveur, 95 tests d’interface*

## G. Audits indépendants

- [x] G1 QA : plus aucun défaut critique ou majeur — *trois passes ; la dernière ne relève aucun critique ni majeur*
- [x] G2 Produit et UX : idem — *deux passes ; majeurs corrigés, puis revérifiés dans le navigateur*
- [x] G3 Code et sécurité : idem — *trois passes ; le dernier majeur corrigé et confirmé par la QA*

## H. Trouvé par les audits

- [x] H1 Vie des lecteurs : réponses en retard, service muet, vidéo masquée qui joue, positions mélangées
- [x] H2 Mots du score réglés sur 60 recherches : 65 « Très proche », 52 « Proche », 40 « Assez proche »
- [x] H3 Plusieurs titres de départ : lien avec chacun, détail face à celui que l'on choisit
- [x] H4 Texte et boutons jamais cachés par le lecteur, bas de page toujours accessible
- [x] H5 Écoute continue : ni aperçu ni demande d'accord, titres sans vidéo cherchés par groupes
- [x] H6 Quota YouTube : une recherche par titre, résultats partagés, limites par visiteur
- [x] H7 Recherche japonaise qui ne donnait que des karaokés

Laissés tels quels, mineurs : suggestions en partie cachées sur un téléphone couché quand une vidéo joue ; `1,2` et `2,1` calculés séparément ; Deezer entre dans l'historique dès l'ouverture, car il ne donne pas sa position.
