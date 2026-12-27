# Modèle économique : gratuit, payant, publicités

Une page pour en discuter. Rien n'est branché dans le site : ni paiement, ni publicité, ni e-mail. Les règles ont été relues à leur source le 27 décembre 2026 ; ce n'est pas un avis juridique.

## En bref

Aujourd'hui, le site ne peut pas gagner d'argent en règle. Trois choses bloquent, quel que soit le scénario :

1. **Deezer** fournit la recherche, les titres, les pochettes et les extraits, pour un usage non commercial seulement. Publicité et abonnement sont cités tous les deux. Il faut un accord écrit.
2. **Les radios YouTube Music**, le cœur du moteur, passent par `ytmusicapi`, une API non officielle. YouTube interdit les API non documentées sans son autorisation. Cette règle vaut déjà aujourd'hui, site gratuit compris ; gagner de l'argent rend le risque plus lourd.
3. **Le modèle audio Discogs-EffNet** est non commercial. C'est le plus facile : l'écoute des extraits est déjà coupée par défaut. Il suffit de ne plus installer le modèle, ou de demander une licence.

Conseil : rester gratuit (scénario A) tant que les points 1 et 2 ne sont pas réglés.

## Ce que disent les règles

| Service | Ce qui est interdit ou demandé | Conséquence |
|---|---|---|
| [YouTube, règles](https://developers.google.com/youtube/terms/developer-policies) | Faire payer pour regarder une vidéo dans son lecteur, ou exiger une action avant la lecture (une connexion au compte reste permise) | L'écoute reste gratuite, pour tous |
| | Récompenser le fait de regarder, d'aimer ou de partager une vidéo | Aucun cadeau contre des écoutes ou des partages |
| | Vendre de la publicité sur ou dans le lecteur | Aucune publicité collée à la vidéo |
| | Vendre de la publicité sur une page qui montre des données de YouTube, sauf si le reste de la page a assez de valeur par lui-même | Possible sur les pages de résultats, à éviter sur celle du lecteur |
| | Bloquer, remplacer ou modifier ses publicités | Ne jamais promettre « sans pub » |
| | Utiliser une API non documentée sans autorisation | Point 2 ci-dessus |
| [YouTube, guide](https://developers.google.com/youtube/terms/developer-policies-guide) | Faire payer ce qui est gratuit sur YouTube | On ne vend que nos fonctions à nous |
| [Deezer](https://developers.deezer.com/termsofuse) | Tout revenu, direct ou indirect, sans accord écrit | Point 1 ci-dessus |
| | Associer ses contenus à des images ou des vidéos | Pochettes Deezer à côté du lecteur YouTube : à faire préciser dans l'accord |
| [Modèles Essentia](https://essentia.upf.edu/models.html) | Licence CC BY-NC-SA 4.0 ; licence commerciale sur demande à l'université Pompeu Fabra | Point 3 ci-dessus |
| [Last.fm](https://www.last.fm/api/tos) (optionnel) | Usage non commercial, sauf accord | Laisser la clé vide |
| [E-mails, CNIL](https://www.cnil.fr/fr/la-prospection-commerciale-par-courrier-electronique-sms-mms-et-automate-dappel) | Accord donné avant par une case à part, non cochée d'avance ; dans chaque message, qui l'envoie et un moyen simple de refuser les suivants | Accepter les conditions du site ou se connecter avec Google ne suffit pas |

Pas encore vérifié : ReccoBeats, ListenBrainz et les règles commerciales de Spotify.

## Scénario A : gratuit, avec des dons

Tout reste ouvert. Un lien « Soutenir » mène vers une page de dons, sans rien donner en échange.

- **Pour** : rien à construire, l'écoute et la confiance ne changent pas.
- **Contre** : rapporte peu. Un don peut compter comme un revenu pour Deezer : poser la question avant de mettre le lien.
- **À faire avant** : l'accord de Deezer, même pour des dons.

## Scénario B : gratuit, plus un abonnement pour nos fonctions

L'écoute, la recherche et le mode infini restent gratuits et complets. L'abonnement ne porte que sur ce que Music Finder fabrique.

| Gratuit | Abonnement |
|---|---|
| Recherche, écoute, mode infini, avis | Pareil |
| Quelques profils | Davantage de profils |
| Historique récent | Historique complet et statistiques |
| Copie et export texte | Exports automatiques |

Ne retirer à personne ce qu'il a déjà : 20 profils sont permis aujourd'hui, l'abonnement doit ajouter.

- **Pour** : revenu régulier, pas de publicité, compatible avec les règles de YouTube sur le lecteur.
- **Contre** : paiement, factures, remboursements, TVA, conditions de vente. Demande un statut (micro-entreprise par exemple).
- **À faire avant** : accord écrit de Deezer, solution officielle ou autorisation pour les radios YouTube, modèle audio retiré ou sous licence.

## Scénario C : gratuit, avec de la publicité

Des encarts sur l'accueil et les résultats. Jamais sur le lecteur, la petite fenêtre ou le mode infini. Une lettre d'information est possible à part, pour qui coche la case.

- **Pour** : gratuit pour tous.
- **Contre** : il faut beaucoup de visites pour un revenu utile. Les régies déposent des cookies, donc un bandeau de consentement, alors que la page Confidentialité promet « pas de publicité ». Les règles de sécurité du site bloquent les scripts de publicité : il faudrait les ouvrir.
- **À faire avant** : tout ce que demande le scénario B, plus la page Confidentialité à récrire.

## Parrainage

Le site compte déjà les comptes créés avec chaque lien d'invitation. Si on récompense un jour :

- récompenser la création d'un compte, jamais une écoute, un « j'aime » ou un partage de vidéo ;
- donner une fonction à nous (un profil de plus), pas de l'argent ;
- prévoir les faux comptes avant d'annoncer quoi que ce soit.

## À décider ensemble

1. Veut-on gagner de l'argent, ou juste couvrir les frais ?
2. Qui écrit à Deezer pour demander leurs conditions ?
3. Garde-t-on les radios YouTube Music, avec leur risque, ou prépare-t-on un moteur sans elles ? L'ancien existe encore (`YOUTUBE_RADIOS=0`), en moins bon.
