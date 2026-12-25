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
- Sélection conservée dans le navigateur, exportable en texte ou en CSV pour créer une playlist.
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

## Mettre en ligne sur Vercel

```bash
npx vercel@latest login
```
```bash
npx vercel@latest deploy --prod
```

`vercel.json` règle tout : l'interface est servie en fichiers statiques, l'API par une fonction Python à Paris (`api/index.py`), et le modèle audio est téléchargé pendant la construction. À savoir :

- L'adresse est publique, et chaque nouvelle recherche consomme du calcul. L'offre gratuite inclut 4 h de processeur par mois.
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
- `data/cache.sqlite` : cache local, supprimable sans risque

Recalibrer le score de texture sur un nouvel échantillon :

```bash
.venv/bin/python -m backend.scripts.collect_calibration && .venv/bin/python -m backend.scripts.fit_calibration
```

## Limites

- Usage personnel et non commercial : le modèle Discogs-EffNet (MTG, Universitat Pompeu Fabra) est sous licence CC BY-NC-SA 4.0.
- La tonalité estimée localement est exacte dans 42 % des cas et compatible dans 73 % (160 titres comparés à ReccoBeats). C'est pourquoi elle pèse peu.
- Les titres très peu écoutés ont peu de candidats.
