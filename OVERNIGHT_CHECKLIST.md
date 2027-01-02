# Checklist : mon service d'écoute

**Nature du projet :** application web de découverte musicale, déjà complète (recherche, écoute entière, mode infini, comptes, partage). Cette session traite la suite décrite dans `docs/connexion-services.md` : écouter avec Spotify sans que le site impose YouTube. Les checklists précédentes sont dans l'historique Git.

**Ce qui sépare un prototype d'un produit commercial ici**

- Le service préféré se choisit une fois, puis il est suivi partout. Les outils qui s'en occupent ([Convusic](https://apps.apple.com/us/app/convusic/id1591366129), [SongLinkr](https://apps.apple.com/nl/app/songlinkr/id1561986085)) font tous ainsi. Siri, qui revenait seul à un autre service, a été [critiqué pour cela](https://www.macrumors.com/how-to/set-preferred-music-streaming-service-siri/).
- Un titre absent du service choisi est passé, jamais remplacé en douce : les [règles de Spotify](https://developer.spotify.com/policy) interdisent de mêler ses titres au flux d'un autre service.
- L'aperçu de 30 secondes est reconnu et expliqué. Un développeur signale que [la lecture lancée par code s'y limite](https://community.spotify.com/t5/Spotify-for-Developers/Spotify-iframe-API-play-resume-starts-preview-playback-while/td-p/7430703), alors que le bouton du lecteur donne le titre entier.
- Rien ne se charge chez un service avant l'accord de la personne.

Un point est coché seulement après vérification en conditions réelles. La preuve est en italique.

## A. Mon service d'écoute

- [ ] A1 Choix YouTube ou Spotify, visible avant de lancer le mode infini, retenu dans le navigateur
- [ ] A2 L'écoute continue et le mode infini suivent ce choix
- [ ] A3 Titre absent de Spotify : passé, sans alterner avec YouTube
- [ ] A4 Le mode infini connaît les identifiants Spotify et Deezer, demandés par groupes
- [ ] A5 Premier accord : Spotify proposé à côté de YouTube
- [ ] A6 YouTube reste le choix par défaut, et rien ne change pour qui n'y touche pas

## B. Erreurs et cas limites

- [ ] B1 Aperçu de 30 secondes : expliqué, avec retour à YouTube en un clic
- [ ] B2 Spotify affiché mais qui ne démarre pas : dire quoi faire
- [ ] B3 Spotify ou ReccoBeats en panne : message clair, pas de liste qui défile
- [ ] B4 Changer de service en cours d'écoute, et revenir

## C. Prêt pour la production

- [ ] C1 `run.sh` marche sous Windows, sans abîmer l'environnement existant
- [ ] C2 Aide, confidentialité et README à jour
- [ ] C3 Accessibilité, thèmes clair et sombre, 360 à 1440 px
- [ ] C4 Tests serveur et interface, construction sans erreur, console propre

## D. Audits indépendants

- [ ] D1 QA
- [ ] D2 Produit et UX
- [ ] D3 Code et sécurité
