# Music Finder

Donne un titre, l'outil trouve des morceaux qui s'en rapprochent vraiment, explique pourquoi et les fait écouter en entier sur place.

## Lancer

```bash
./run.sh
```

Puis ouvrir <http://localhost:8000>. Le premier lancement installe les dépendances. Il faut Python 3.11 à 3.13 et Node.js. Pour un autre port : `PORT=9000 ./run.sh`.

Aucune clé n'est nécessaire. Pour enrichir les tags avec Last.fm, copier `.env.example` en `.env` et y mettre une [clé gratuite](https://www.last.fm/api/account/create).

## Ce que l'outil propose

- Titres entiers dans le lecteur officiel de YouTube, avec Spotify et Deezer en relais, écoute continue, reprise et historique.
- Recherche à partir d'un, deux ou trois titres à la fois, puis « Chercher plus loin » pour dépasser les 60 premiers.
- Article complet sur chaque artiste, à lire sur place pendant l'écoute.
- Résultats progressifs, triés en direct par cinq curseurs et des préréglages (tempo, mix DJ, ambiance, texture).
- Détail de chaque rapprochement : raisons, radar et formes d'onde des deux extraits.
- Lecteur avec comparaison au même instant, volume égalisé et enchaînement des extraits.
- Filtres : popularité, tempo assez proche pour mixer (±6 %), tonalité compatible, titres par artiste.
- Sélection conservée dans le navigateur, ou dans un compte Google pour la retrouver sur chaque appareil.
- Création de playlists Spotify, YouTube et SoundCloud, depuis les résultats ou la sélection. Pour Deezer et Apple Music, l'outil guide vers un service de transfert. Export en texte et en CSV.
- Tout au clavier : la touche `?` affiche les raccourcis.

## Comment ça marche

1. **Résolution** : un texte ou un lien Deezer, Spotify ou YouTube devient un titre Deezer avec son ISRC.
2. **Candidats** (200 à 400) : co-écoutes ListenBrainz, playlists Deezer qui contiennent le titre, artistes proches, Last.fm si la clé est présente. Reprises, karaokés, versions traduites et autres versions du même titre sont écartés, d'après leur nom puis à l'oreille.
3. **Présélection** de 60 titres : les meilleurs au global, puis les meilleurs de chaque critère et des titres peu connus.
4. **Écoute** des extraits de 30 s : descripteurs librosa et embedding Discogs-EffNet. Les MP3 ne sont pas conservés.
5. **Score**, recalculé dans le navigateur à chaque mouvement de curseur.

| Critère | Mesure | Poids par défaut |
|---|---|---|
| Tempo | Écart de BPM en octaves ; 75 et 150 BPM valent 0,92 | 10 % |
| Tonalité | Distance sur la roue de Camelot | 5 % |
| Ambiance | Distance pondérée sur énergie, danse, positivité, acoustique, instrumental, parole | 15 % |
| Texture sonore | Cosinus : 80 % embedding, 20 % MFCC, contraste, brillance et rythme | 40 % |
| Affinités | Tags TF-IDF, co-écoutes et playlists | 30 % |

Ces poids viennent d'une mesure sur 12 recherches et 565 titres : à quel point chaque critère, seul, reconnaît les titres réellement écoutés avec celui de départ (0,5 = hasard). Affinités 0,69 ; texture 0,61 ; tempo, tonalité et ambiance 0,50.

Avec plusieurs titres de départ, chaque critère vaut 60 % de la moyenne et 40 % du lien le plus faible : la copie d'un seul des titres ne passe pas devant.

`score = Σ(poids × confiance × score) / Σ(poids × confiance)`, réduit jusqu'à 40 % quand des critères manquent : un titre jugé sur un seul critère ne peut pas finir premier par hasard.

## Écoute des titres entiers

Le serveur ne télécharge et ne relaie aucune musique : il donne un identifiant, et le lecteur officiel du service joue le titre dans la page.

1. **YouTube** : la vidéo officielle vient de Wikidata, puis de MusicBrainz, puis de l'API YouTube si `YOUTUBE_API_KEY` est renseignée. Chaque vidéo est vérifiée (elle existe, son auteur permet l'intégration, ce n'est ni un concert ni un remix).
2. **Spotify**, puis **Deezer** : en entier pour qui est connecté chez eux dans son navigateur, 30 secondes sinon.
3. L'utilisateur peut coller lui-même le lien de la bonne vidéo. Son navigateur la retient.

Sans clé YouTube, environ un titre sur trois a une vidéo, et jusqu'à sept sur dix pour les plus connus. Pour couvrir presque tout, créer une [clé d'API](https://console.cloud.google.com/apis/credentials) dans le même projet Google que la connexion, la limiter à « YouTube Data API v3 » et la mettre dans `YOUTUBE_API_KEY`. Elle permet 100 nouveaux titres par jour ; les résultats sont gardés 30 jours, dans la base Postgres si elle existe.

Règles suivies : rien n'est chargé chez un service avant l'accord de l'utilisateur, le lecteur YouTube fait au moins 200 px de haut, n'est jamais recouvert et ne joue jamais caché. Le script de Spotify exige `eval` : il vit dans une page à part (`frontend/public/lecteur-spotify.html`), seule à l'autoriser. Cette page garde la même origine que le site : le script de Spotify reçoit donc la même confiance que celui de YouTube.

## Sources

| Source | Usage | Clé |
|---|---|---|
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
- Le serveur garde le nom, l'e-mail, la sélection et les recherches récentes, dans `data/accounts.sqlite`. Ce fichier, contrairement au cache, ne se recrée pas : ne pas le supprimer.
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
- `backend/app/audio/` : analyse des extraits et calibration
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
- Les titres très peu écoutés ont peu de candidats.
