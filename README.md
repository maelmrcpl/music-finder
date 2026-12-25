# Music Finder

Donne un titre, l'outil trouve des morceaux qui s'en rapprochent vraiment et explique pourquoi : tempo, tonalité, ambiance, texture sonore et affinités d'écoute.

## Lancer

```bash
./run.sh
```

Puis ouvrir <http://localhost:8000>. Le premier lancement installe les dépendances. Il faut Python 3.11 à 3.13 et Node.js. Pour un autre port : `PORT=9000 ./run.sh`.

Aucune clé n'est nécessaire. Pour enrichir les tags avec Last.fm, copier `.env.example` en `.env` et y mettre une [clé gratuite](https://www.last.fm/api/account/create).

## Ce que l'outil propose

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
| Tempo | Écart de BPM en octaves ; 75 et 150 BPM valent 0,92 | 20 % |
| Tonalité | Distance sur la roue de Camelot | 15 % |
| Ambiance | Distance pondérée sur énergie, danse, positivité, acoustique, instrumental, parole | 25 % |
| Texture sonore | Cosinus : 80 % embedding, 20 % MFCC, contraste, brillance et rythme | 25 % |
| Affinités | Tags TF-IDF, co-écoutes et playlists | 15 % |

`score = Σ(poids × confiance × score) / Σ(poids × confiance)`, réduit jusqu'à 40 % quand des critères manquent : un titre jugé sur un seul critère ne peut pas finir premier par hasard.

## Sources

| Source | Usage | Clé |
|---|---|---|
| Deezer | Recherche, extraits, playlists, artistes proches | non |
| ReccoBeats | BPM, tonalité, ambiance | non |
| ListenBrainz Labs | Co-écoutes, tags, identifiants | non |
| MusicBrainz, iTunes | Secours (identification, extraits) | non |
| YouTube, Spotify | Nom du titre d'un lien collé | non |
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
- `backend/app/audio/` : analyse des extraits et calibration
- `backend/app/sources/` : une source externe par fichier
- `backend/app/user_api.py` : connexion, sélection synchronisée et export (`accounts.py`, `oauth.py`, `exports.py`)
- `data/cache.sqlite` : cache local, supprimable sans risque

Recalibrer le score de texture sur un nouvel échantillon :

```bash
.venv/bin/python -m backend.scripts.collect_calibration && .venv/bin/python -m backend.scripts.fit_calibration
```

## Limites

- Usage personnel et non commercial : le modèle Discogs-EffNet (MTG, Universitat Pompeu Fabra) est sous licence CC BY-NC-SA 4.0.
- La tonalité estimée localement est exacte dans 42 % des cas et compatible dans 73 % (160 titres comparés à ReccoBeats). C'est pourquoi elle pèse peu.
- Les titres très peu écoutés ont peu de candidats.
