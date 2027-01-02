# Checklist : mon service d'écoute

**Nature du projet :** application web de découverte musicale, déjà complète (recherche, écoute entière, mode infini, comptes, partage). Cette session traite la suite décrite dans `docs/connexion-services.md` : écouter avec Spotify sans que le site impose YouTube. Les checklists précédentes sont dans l'historique Git.

**Ce qui sépare un prototype d'un produit commercial ici**

- Le service préféré se choisit une fois, puis il est suivi partout. Les outils qui s'en occupent ([Convusic](https://apps.apple.com/us/app/convusic/id1591366129), [SongLinkr](https://apps.apple.com/nl/app/songlinkr/id1561986085)) font tous ainsi. Siri, qui revenait seul à un autre service, a été [critiqué pour cela](https://www.macrumors.com/how-to/set-preferred-music-streaming-service-siri/).
- Un titre absent du service choisi est passé, jamais remplacé en douce : les [règles de Spotify](https://developer.spotify.com/policy) interdisent de mêler ses titres au flux d'un autre service.
- L'aperçu de 30 secondes est reconnu et expliqué. Un développeur signale que [la lecture lancée par code s'y limite](https://community.spotify.com/t5/Spotify-for-Developers/Spotify-iframe-API-play-resume-starts-preview-playback-while/td-p/7430703), alors que le bouton du lecteur donne le titre entier.
- Rien ne se charge chez un service avant l'accord de la personne.

Un point est coché seulement après vérification en conditions réelles. La preuve est en italique.

## A. Mon service d'écoute

- [x] A1 Choix YouTube ou Spotify, visible avant de lancer le mode infini, retenu dans le navigateur — *navigateur de 375 à 1440 px, juste au-dessus de « Lancer » ; rechargement*
- [x] A2 L'écoute continue et le mode infini suivent ce choix — *vrai lecteur Spotify, enchaînement de plusieurs titres ; sans compte connecté, donc des extraits*
- [x] A3 Titre absent de Spotify : passé, sans alterner avec YouTube — *« Xtal (Piano Version) », vraiment absent : annoncé d'avance, passé, nommé*
- [x] A4 Le mode infini connaît les identifiants Spotify et Deezer, demandés par groupes — *75 titres sur 84 trouvés chez Spotify, depuis 7 départs variés ; 0,3 à 1,8 s par groupe de 12*
- [x] A5 Premier accord : Spotify proposé à côté de YouTube — *navigateur ; rien ne se charge avant l'accord*
- [x] A6 YouTube reste le choix par défaut, et rien ne change pour qui n'y touche pas — *tests et navigateur ; aucune demande en plus pour les titres d'une recherche, une par titre du mode infini*

## B. Erreurs et cas limites

- [x] B1 Aperçu de 30 secondes : expliqué, avec retour à YouTube en un clic — *fin d'un vrai extrait : « Continuer avec YouTube » ou « Enchaîner les extraits »*
- [x] B2 Spotify affiché mais qui ne démarre pas : dire quoi faire — *tests en temps simulé ; un seul titre passé, jamais la liste*
- [x] B3 Spotify ou ReccoBeats en panne : message clair, pas de liste qui défile — *pannes simulées dans le navigateur et en tests, reprise seule*
- [x] B4 Changer de service en cours d'écoute, et revenir — *navigateur et tests ; la position d'avant l'extrait est gardée*

## C. Prêt pour la production

- [x] C1 `run.sh` marche sous Windows, sans abîmer l'environnement existant — *lancé trois fois depuis PowerShell avec `run.cmd` ; dossier à espaces et accents essayé*
- [x] C2 Aide, confidentialité et README à jour — *relus ; la page Confidentialité était déjà juste*
- [x] C3 Accessibilité, thèmes clair et sombre, 360 à 1440 px — *captures, focus au clavier vérifié ; lecteur d'écran réel non testé*
- [x] C4 Tests serveur et interface, construction sans erreur, console propre — *285 tests serveur, 175 tests d’interface ; aucune erreur en console*

## D. Audits indépendants

- [x] D1 QA — *deux passes ; quatre majeurs corrigés, la dernière ne relève que des mineurs, corrigés aussi*
- [x] D2 Produit et UX — *deux passes ; deux critiques et sept majeurs, puis deux majeurs, tous corrigés*
- [x] D3 Code et sécurité — *trois passes ; six majeurs, puis un, puis aucun ; tous corrigés avec un test chacun*

## E. Trouvé par les audits et les essais

- [x] E1 Page non affichée (onglet en arrière-plan) : le titre Spotify suivant ne démarrait pas — *moins d'une seconde maintenant, contre 15 s ou un échec*
- [x] E2 Fin d'un extrait annoncée deux fois par Spotify, ce qui effaçait le message — *relevé sur de vrais événements*
- [x] E3 Reprise à 1 min 30 d'un titre dont Spotify ne donne qu'un extrait : silence — *test*
- [x] E4 Lecteur qui sortait de l'écran sur une petite fenêtre ou un téléphone couché — *360×640, 812×375, 1280×640*
- [x] E5 Deux changements de profil dans la même milliseconde : le second n'allait pas au compte — *défaut ancien, test*
- [x] E6 Le lanceur téléchargeait 18 Mo de modèle audio qui ne servent pas par défaut — *lancement*
