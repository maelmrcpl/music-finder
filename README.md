# Music Finder

Donne un titre, l'outil trouve des morceaux qui s'en rapprochent vraiment, explique pourquoi et les fait écouter en entier sur place.

## Lancer

```bash
./run.sh
```

Sous Windows, avec [Git](https://git-scm.com/download/win) installé, depuis PowerShell :

```powershell
.\run.cmd
```

Puis ouvrir <http://localhost:8000>. Le premier lancement installe les dépendances. Il faut Python 3.11 à 3.14 et Node.js. Pour un autre port : `PORT=9000 ./run.sh`, ou `$env:PORT=9000; .\run.cmd`.

Aucune clé n'est nécessaire. Pour enrichir les tags avec Last.fm, copier `.env.example` en `.env` et y mettre une [clé gratuite](https://www.last.fm/api/account/create).

## Ce que l'outil propose

- Titres entiers dans le lecteur officiel de YouTube, avec Spotify et Deezer en relais, écoute continue, reprise et historique.
- Recherche à partir d'un, deux ou trois titres à la fois, puis « Chercher plus loin » pour dépasser les 30 premiers.
- Article complet sur chaque artiste, à lire sur place pendant l'écoute.
- Résultats progressifs, triés en direct par cinq curseurs et des préréglages (tempo, mix DJ, ambiance, texture).
- Détail de chaque rapprochement : raisons et radar, avec les formes d'onde si les extraits sont analysés.
- Lecteur avec comparaison au même instant et enchaînement des extraits.
- Filtres : popularité, tempo assez proche pour mixer (±6 %), tonalité compatible, titres par artiste.
- Sélection conservée dans le navigateur, ou dans un compte Google pour la retrouver sur chaque appareil.
- Création de playlists Spotify, YouTube et SoundCloud, depuis les résultats ou la sélection. Pour Deezer et Apple Music, l'outil guide vers un service de transfert. Export en texte et en CSV.
- Tout au clavier : la touche `?` affiche les raccourcis.

### Mode infini

Une écoute qui part d'un ou plusieurs titres et ne s'arrête pas. Elle commence par ces titres (les 10 premiers si on est parti d'une longue playlist), puis passe aux proches. Après chaque avis, la suite est recalculée sans couper le titre en cours (`backend/app/endless.py`) :

| Avis | Poids | Effet |
| --- | --- | --- |
| J'adore (touche 1) | 1 | Le titre devient un point de départ, autant que ceux du début |
| J'aime (2) | 0,4 | Rapproche de ce qui lui ressemble |
| Pas pour moi (3) | −1 | Retire le titre et éloigne ce qui lui ressemble |
| Trop entendue (4) | aucun | Retire le titre quatre semaines, sans juger son style |
| Écouté en entier | 0,1 | |
| Passé (N) | −0,2 | |

Réglage de découverte : **Proche** ne sort pas des plus proches voisins, **Équilibré** va un peu plus loin un titre sur sept, **Découverte** un sur trois. Ces titres viennent du deuxième quart du classement et portent la mention « Découverte ». Aimé, un tel titre devient un point de départ ; passé, il ne pénalise rien. **Surtout du nouveau** fait reculer les titres déjà entendus et les artistes déjà croisés.

Réglage slowed, un pour la recherche et un par profil : **Pareil que ma musique** (des titres ralentis seulement si on part d'un titre ralenti), **Oui** (toutes les versions, une seule par chanson), **Non** (un titre ralenti ou accéléré laisse sa place à la version normale du même artiste ; sans version normale, on passe au suivant).

Sans profil : le choix de départ, et celui du mode infini lancé depuis une recherche, la sélection ou un partage. On part d'un ou plusieurs titres, les avis guident l'écoute, puis tout est oublié : ni le navigateur ni le compte ne gardent les titres, les avis ou ce qui a été joué. Seul « Trop entendue » reste retenu. « Ajouter à un profil », dans les deux lecteurs, range le titre écouté parmi les titres de départ d'un profil, sans changer l'écoute.

Profils : Tous les jours, Jeu, Muscu, Voiture, Soirée, et ceux qu'on crée. Chacun garde ses titres de départ, ses avis, ce qu'il a joué et ses réglages ; seuls les titres « Trop entendue » valent partout. Ils restent dans le navigateur, et rejoignent le compte de qui se connecte : pour chaque profil, la version la plus récente gagne. L'**intensité** (de Tranquille à À fond) compare l'énergie mesurée par ReccoBeats, sans analyse de l'audio ; un titre sans mesure recule un peu.

Départ d'une playlist : un lien public YouTube, Deezer ou Spotify, ou une liste collée (50 titres au plus). On montre les titres reconnus, à corriger avant de lancer. Pas de moyenne entre des styles différents : à partir de trois titres, ceux dont les radios se recoupent forment un groupe, et chaque groupe passe à son tour, à proportion de sa taille. Jusqu'à six titres de départ, chacun est étudié comme dans la recherche ; au-delà, on compare seulement les radios. Spotify : les titres sont lus dans son lecteur à intégrer, qui montre les 100 premiers au plus.

Jamais deux fois la même chanson, même dans une autre version, ni le même artiste deux fois en quatre titres. Le calcul ne garde rien : le navigateur envoie les titres de départ et les avis à chaque demande.

## Comment ça marche

1. **Résolution** : un texte ou un lien Deezer, Spotify ou YouTube devient un titre Deezer avec son ISRC.
2. **Radios** : la radio YouTube Music d'un titre dit avec quoi les gens l'écoutent. On lit celle du départ, celles de ses 12 premiers voisins, puis celles des 45 titres les plus cités, et on les compare à celle du départ. Deux titres dont les radios se recoupent ont le même public, même s'ils ne se citent pas.
3. **Fiches** : les 30 plus proches, une version par chanson, sont cherchés sur Deezer pour la pochette et l'extrait. Un titre absent de Deezer est gardé avec sa seule vidéo.
4. **Mesures** : tempo, tonalité et ambiance d'après ReccoBeats, tags d'après ListenBrainz.
5. **Score**, recalculé dans le navigateur à chaque mouvement de curseur.

Sous 30 titres trouvés, ou si YouTube Music ne répond pas, les autres sources prennent le relais (200 à 400 candidats) : co-écoutes ListenBrainz, playlists Deezer qui contiennent le titre, artistes proches, Last.fm si la clé est présente. Reprises, karaokés, versions traduites et autres versions du même titre sont toujours écartés. Les versions ralenties ou accélérées ne sont proposées que si un titre de départ en est une.

| Critère | Mesure | Poids par défaut |
|---|---|---|
| Tempo | Écart de BPM en octaves ; 75 et 150 BPM valent 0,92 | 0 % |
| Tonalité | Distance sur la roue de Camelot | 0 % |
| Ambiance | Distance pondérée sur énergie, danse, positivité, acoustique, instrumental, parole | 5 % |
| Texture sonore | Cosinus : 80 % embedding, 20 % MFCC, contraste, brillance et rythme | 10 %, si les extraits sont écoutés |
| Affinités | Recoupement des radios ; à défaut, tags TF-IDF, co-écoutes et playlists | 85 % |

Ces poids viennent de 27 titres de départ comparés à des playlists humaines. Accord avec les radios seules : 0,512. En ajoutant la texture : 0,517, un écart bien plus petit que l'erreur de mesure (0,04). L'écoute des extraits est donc coupée par défaut : ni carte graphique ni gros serveur, environ une seconde de processeur par recherche. `AUDIO_ANALYSIS=1` la rallume, avec les formes d'onde. `YOUTUBE_RADIOS=0` revient à l'ancien moteur en entier : ses sources, l'écoute des extraits et ses poids.

Avec plusieurs titres de départ, chaque critère vaut 60 % de la moyenne et 40 % du lien le plus faible : la copie d'un seul des titres ne passe pas devant.

`score = Σ(poids × confiance × score) / Σ(poids × confiance)`, réduit jusqu'à 40 % quand des critères manquent : un titre jugé sur un seul critère ne peut pas finir premier par hasard.

## Écoute des titres entiers

Le serveur ne télécharge et ne relaie aucune musique : il donne un identifiant, et le lecteur officiel du service joue le titre dans la page.

1. **YouTube** : la vidéo est celle qu'a donnée la radio. Sinon, elle est cherchée sur YouTube Music, puis dans Wikidata, MusicBrainz et l'API YouTube si `YOUTUBE_API_KEY` est renseignée. Chaque vidéo est vérifiée (elle existe, son auteur permet l'intégration, ce n'est ni un concert ni un remix).
2. **Spotify**, puis **Deezer** : en entier pour qui est connecté chez eux dans son navigateur, 30 secondes sinon.
3. L'utilisateur peut coller lui-même le lien de la bonne vidéo. Son navigateur la retient.

**Service d'écoute** (Mode infini, et « Options » du lecteur) : YouTube par défaut, ou Spotify. Spotify choisi, l'écoute continue et le mode infini ne passent que par lui. Un titre qu'il n'a pas est passé, jamais remplacé par une vidéo : ses [règles](https://developer.spotify.com/policy) interdisent de mêler ses titres à ceux d'un autre service. Le mode infini écarte d'avance ceux qu'on n'y trouve pas (`/api/services`) : le code ISRC est cherché dans ReccoBeats, puis le nom dans ListenBrainz. « Introuvable » ne veut pas dire absent : sur 77 titres de genres de niche, ReccoBeats en ignorait 34, et ListenBrainz n'en retrouvait que 4. « J'ai son lien Spotify » permet de coller le bon, retenu dans le navigateur. Écouter ne demande qu'un compte gratuit. Pour trouver ces titres tout seul, il faut un compte Premium, que Spotify exige pour créer une clé : renseigner `SPOTIFY_CLIENT_SECRET` en plus de `SPOTIFY_CLIENT_ID` : la recherche officielle de Spotify remplace alors ListenBrainz (écrit d'après sa documentation et testé sans vraie clé). Rien n'est connecté à Music Finder : le lecteur utilise la session Spotify déjà ouverte dans le navigateur. Firefox la cache aux lecteurs intégrés, et son correctif (`spotify-embed.js`) demande un clic à chaque titre : « Ouvrir Spotify » ouvre donc Spotify dans une fenêtre liée au site, où un seul clic suffit pour 30 jours ([règle de Firefox](https://developer.mozilla.org/docs/Web/Privacy/Guides/State_Partitioning)). C'est pourquoi `Cross-Origin-Opener-Policy` vaut `same-origin-allow-popups`. Sur téléphone et dans Safari, Spotify s'en tient aux extraits. Sans compte connecté, il ne donne que 30 secondes : à la fin du premier extrait, le site propose de continuer avec YouTube ou d'enchaîner les extraits. Si ReccoBeats ne répond pas, aucun titre n'est écarté : l'écoute attend et réessaie seule (`identified` dans la réponse de l'API). Deezer reste au choix, titre par titre : son lecteur ne dit pas quand un titre finit.

Presque tous les titres ont ainsi une vidéo, sans clé. Sans les radios (`YOUTUBE_RADIOS=0`), environ un titre sur trois. Pour couvrir le reste, créer une [clé d'API](https://console.cloud.google.com/apis/credentials) dans le même projet Google que la connexion, la limiter à « YouTube Data API v3 » et la mettre dans `YOUTUBE_API_KEY`. Elle permet 100 nouveaux titres par jour ; les résultats sont gardés 30 jours, dans la base Postgres si elle existe.

Règles suivies : rien n'est chargé chez un service avant l'accord de l'utilisateur, le lecteur YouTube fait au moins 200 px de haut, n'est jamais recouvert et ne joue jamais caché. Petite fenêtre toujours au premier plan (`frontend/src/useMini.ts`) : Chrome et Edge sur ordinateur, Firefox depuis la version 151 ; ailleurs, le bouton n'apparaît pas. La vidéo est dans la petite fenêtre, donc toujours visible, avec les avis et leurs raccourcis. Fermée alors que la page est cachée, elle s'arrête. YouTube refuse de jouer sans adresse de site : le lecteur y vit dans une page à part (`frontend/lecteur-youtube.html`). Un jeu en plein écran exclusif passe devant : le mettre en fenêtré sans bordure.

Le script de Spotify exige `eval` : il vit dans une page à part (`frontend/public/lecteur-spotify.html`), seule à l'autoriser. Cette page garde la même origine que le site : le script de Spotify reçoit donc la même confiance que celui de YouTube.

## Partage et invitations

- **Partager** (Ma sélection, Mode infini) crée un lien `/?partage=…`, valable un an, que l'on ouvre et écoute sans compte. Il contient les titres, le nom et les réglages, rien sur la personne ni ses avis (`backend/app/share_api.py`). C'est une copie : modifier la liste ensuite ne change pas le lien.
- **Inviter** (Mon compte) donne un lien `/?parrain=…`, un par compte. Seuls les comptes créés avec lui sont comptés. Aucune récompense n'est prévue dans le code, et regarder ou écouter ne compte jamais.

Les deux demandent une base (`DATABASE_URL` sur Vercel, un fichier SQLite ailleurs).

## Sources

| Source | Usage | Clé |
|---|---|---|
| YouTube Music | Radios des titres, vidéos (API non officielle, [ytmusicapi](https://github.com/sigma67/ytmusicapi)) | non |
| Deezer | Recherche, extraits, playlists, artistes proches | non |
| ReccoBeats | BPM, tonalité, ambiance | non |
| ListenBrainz Labs | Co-écoutes, tags, identifiants | non |
| MusicBrainz, iTunes | Secours (identification, extraits) | non |
| Wikidata | Vidéo officielle des titres, article des artistes | non |
| Wikipédia | Texte des articles (CC BY-SA 4.0) | non |
| YouTube, Spotify | Titres entiers, nom du titre d'un lien collé | non |
| Last.fm | Tags et candidats en plus | optionnelle |

Une source en panne réduit la précision et affiche un avertissement, avec un bouton pour relancer ; elle n'arrête pas la recherche. Si ReccoBeats ne connaît pas un titre, tempo, tonalité et ambiance sont estimés depuis l'extrait et pèsent moins.

## Activer les comptes et l'export

Sans clé, l'application marche comme avant : pas de connexion, et toutes les playlists passent par le service de transfert. Chaque clé ajoutée dans `.env` active une fonction. Relancer ensuite l'application.

| Fonction | Clés | Où les créer | Condition |
|---|---|---|---|
| Compte | `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` | [Google Cloud](https://console.cloud.google.com/apis/credentials), type « Application Web » | gratuit |
| YouTube | les mêmes | activer aussi [YouTube Data API v3](https://console.cloud.google.com/apis/library/youtube.googleapis.com) | gratuit, 100 titres cherchés par jour pour tout le site |
| Spotify | `SPOTIFY_CLIENT_ID` | [Spotify for Developers](https://developer.spotify.com/dashboard) | Premium pour toi ; 5 autres personnes au plus, à ajouter dans « User Management » |
| SoundCloud | `SOUNDCLOUD_CLIENT_ID`, `SOUNDCLOUD_CLIENT_SECRET` | [SoundCloud](https://soundcloud.com/you/apps) | abonnement Artist Pro |

Adresses de retour à déclarer, à l'identique, chez chaque service :

| Service | Sur cette machine | En ligne |
|---|---|---|
| Google (les deux) | `http://localhost:8000/api/connect/google/callback`<br>`http://localhost:8000/api/connect/youtube/callback` | `https://TON-SITE/api/connect/google/callback`<br>`https://TON-SITE/api/connect/youtube/callback` |
| Spotify | `http://127.0.0.1:8000/api/connect/spotify/callback` | `https://TON-SITE/api/connect/spotify/callback` |
| SoundCloud | `http://localhost:8000/api/connect/soundcloud/callback` | `https://TON-SITE/api/connect/soundcloud/callback` |

- Tant que l'application Google est en mode « Test », seuls les comptes ajoutés comme testeurs peuvent se connecter. La connexion seule peut être publiée sans examen ; l'accès à YouTube affiche un avertissement tant que Google ne l'a pas validé.
- Le serveur garde le nom, l'e-mail, la sélection, les recherches récentes et les profils du mode infini, dans `data/accounts.sqlite`. Ce fichier, contrairement au cache, ne se recrée pas : ne pas le supprimer.
- Les jetons de Spotify, YouTube et SoundCloud restent une heure au plus dans un cookie du navigateur, jamais sur le serveur.
- Deezer n'accepte plus de nouvelles applications et Apple demande un abonnement développeur (99 $ par an) : ces deux services passent par TuneMyMusic.

## Mettre en ligne sur Vercel

```bash
npx vercel@latest login
```
```bash
npx vercel@latest deploy --prod
```

`vercel.json` règle tout : l'interface est servie en fichiers statiques, l'API par une fonction Python à Paris (`api/index.py`), et le modèle audio est téléchargé pendant la construction. À savoir :

- L'adresse est publique, et chaque nouvelle recherche consomme du calcul. L'offre gratuite inclut 4 h de processeur par mois.
- Les comptes demandent une base Postgres : dans le projet Vercel, onglet Storage, ajouter Neon (offre gratuite). Elle fournit `DATABASE_URL`. Ajouter ensuite les clés ci-dessus dans Settings > Environment Variables, puis redéployer. Sans base, la connexion reste masquée.
- Le cache est effacé quand la fonction s'arrête : une recherche déjà faite peut être recalculée.
- Le paquet dépasse 500 Mo : le projet Vercel doit avoir la variable `VERCEL_SUPPORT_LARGE_FUNCTIONS=1`, sinon la construction échoue.
- `ffmpeg` est absent : les rares extraits iTunes, en secours de Deezer, n'y sont pas écoutés.
- Après une mise à jour des librairies, reporter les versions testées dans `api/pyproject.toml`. Si librosa change, recopier aussi ses `__init__.pyi` dans `api/librosa_stubs/` : un test le signale.

Adresse publique : Vercel la fournit à la construction, pour l'image de partage et le plan du site. Ailleurs, la donner avec `SITE_URL`. `VITE_CONTACT` ajoute une adresse de contact aux mentions légales.

## Développer

```bash
.venv/bin/pip install -r backend/requirements-dev.txt
```
```bash
.venv/bin/python -m pytest
```
```bash
cd frontend && npm test && npm run dev
```

`npm run dev` sert l'interface avec rechargement à chaud et relaie `/api` vers le port 8000.

- `backend/app/pipeline.py` : déroulé d'une recherche
- `backend/app/scoring/engine.py` : formules de score (la moyenne finale est aussi dans `frontend/src/scoring.ts`)
- `backend/app/fulltracks.py` : où écouter chaque titre en entier
- `frontend/src/useFull.ts` et `frontend/src/full/` : file d'écoute et lecteurs officiels
- `backend/app/sources/radios.py` : lecture des radios et proximité entre deux titres
- `backend/app/audio/` : analyse des extraits et calibration, si `AUDIO_ANALYSIS=1`
- `backend/app/sources/` : une source externe par fichier
- `backend/app/user_api.py` : connexion, sélection synchronisée et export (`accounts.py`, `oauth.py`, `exports.py`)
- `data/cache.sqlite` : cache local, supprimable sans risque

Recalibrer le score de texture sur un nouvel échantillon :

```bash
.venv/bin/python -m backend.scripts.collect_calibration && .venv/bin/python -m backend.scripts.fit_calibration
```

## Limites

- Usage non commercial en l'état : le modèle Discogs-EffNet (MTG, Universitat Pompeu Fabra) est sous licence CC BY-NC-SA 4.0. Avant toute publicité ou offre payante : obtenir sa licence commerciale ou le remplacer, l'accord de Deezer pour les extraits et les pochettes, un palier payant chez MetaBrainz et Vercel, et des mentions légales nominatives.
- YouTube interdit de faire payer l'accès à son lecteur et de placer des publicités dessus. Une offre payante doit vendre autre chose que l'écoute.
- La tonalité estimée localement est exacte dans 42 % des cas et compatible dans 73 % (160 titres comparés à ReccoBeats). C'est pourquoi elle pèse peu.
- Les titres très peu écoutés ont peu de candidats, et YouTube complète alors leur radio avec des tubes du moment.
- L'accès aux radios de YouTube Music n'est pas documenté par YouTube : il peut changer ou être refusé à un hébergeur. La recherche revient alors aux autres sources, avec un avertissement.
- Un titre absent de Deezer a un identifiant propre à Music Finder, gardé un an dans la base. Sans base, il disparaît avec le cache.
