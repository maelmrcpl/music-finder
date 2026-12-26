# Rapport de réveil

Music Finder fait maintenant écouter les titres en entier sur le site, et sa recherche est plus rapide et plus juste. Le projet se construit sans erreur, 206 tests côté serveur et 95 côté interface passent, et la dernière vérification indépendante ne relève aucun défaut critique ou majeur.

Tout est sur la branche `overnight-ecoute-integrale`. `main` n'a pas bougé et rien n'a été mis en ligne.

## Lancer et tester

```bash
git switch overnight-ecoute-integrale && ./run.sh
```
```bash
.venv/bin/python -m pytest -q
```
```bash
cd frontend && npm test
```

À essayer : « Teardrop », puis « Tout écouter ».

## Fonction principale

| | Avant | Maintenant |
|---|---|---|
| Premiers titres à écouter | 4,3 à 5,3 s | 1,4 à 3,2 s |
| Recherche neuve terminée | 10,2 à 12,2 s | 7,6 à 10 s |
| Poids par défaut | choisis à l'intuition | fondés sur 565 titres et 12 recherches |
| Titres de départ | un seul | un à trois |
| Nombre de résultats | 60 | 60, puis « Chercher plus loin » |

Durées mesurées sur trois mêmes titres, caches vides. Les tout premiers titres n'ont pas encore de score.

Le tempo, la tonalité et l'ambiance pesaient 60 % du score. Pris seuls, ils ne reconnaissent pas mieux que le hasard les titres que les gens écoutent ensemble (0,50). La texture (0,61) et les affinités (0,69) y arrivent : elles pèsent maintenant 70 %. Le score global passe de 0,554 à 0,605 : le gain est modeste, mais présent sur 11 recherches sur 12. « Formidable » de Stromae reste mal servi.

## Écoute entière sur le site

Le serveur ne copie et ne relaie aucun titre entier. Il donne un identifiant, et le lecteur officiel du service joue dans la page : YouTube d'abord, puis Spotify, puis Deezer. La vidéo vient de Wikidata, de MusicBrainz, puis de l'API YouTube si une clé existe. L'utilisateur peut aussi coller le bon lien.

- **Écoute continue :** les titres s'enchaînent, même en changeant de page. Ceux qui n'ont pas de vidéo entière sont passés.
- **Reprise :** l'accueil propose de reprendre à la bonne seconde, avec la liste d'origine.
- **Article de l'artiste :** le texte de Wikipédia se lit à côté de la vidéo, sans ses tableaux, listes et notes.
- **Échecs gérés :** vidéo supprimée ou refusée, service bloqué, liste sans vidéo, serveur en panne.

**Limite principale :** sans clé YouTube, environ 30 % des titres ont une vidéo (238 sur 791). Pour les autres, Spotify et Deezer ne jouent que 30 secondes à qui n'est pas connecté chez eux.

## Audits

Trois sous-agents indépendants ont testé et relu le projet, en deux ou trois passes chacun. Certaines corrections ont créé de nouveaux défauts, trouvés à la passe suivante puis corrigés à leur tour. Les derniers majeurs ont été confirmés corrigés sur la version finale.

**Risque accepté :** le script de Spotify exige `eval`. Il vit dans une page à part, mais de même origine que le site : il faut lui faire la même confiance qu'à celui de YouTube. L'isoler vraiment demande un second domaine.

## Décisions prises sans toi

- **Lecteurs officiels** plutôt qu'aspirer YouTube, ce que ses règles interdisent.
- **Paroles de chansons écartées :** elles sont protégées. Je n'ai pas cherché de fournisseur sous licence.
- **Accord demandé** avant de charger YouTube, Spotify ou Deezer, à cause de leurs cookies.
- **Limites par visiteur**, pour protéger tes quotas : 20 recherches par minute, 25 recherches YouTube par jour.

## Ce qui dépend de toi

1. **Clé YouTube :** à créer dans ton projet Google, puis `YOUTUBE_API_KEY` dans `.env` et sur Vercel. C'est ce qui changera le plus l'écoute. Elle permet 100 nouveaux titres par jour.
2. **Adresse de contact :** `VITE_CONTACT`, pour les pages légales. YouTube l'exige pour la création de playlists.
3. **Avant toute publicité ou offre payante :** remplacer le modèle audio ou obtenir sa licence commerciale, obtenir l'accord de Deezer, passer aux offres payantes de Vercel et MetaBrainz, publier ton identité d'éditeur. YouTube interdit de faire payer l'accès à son lecteur.

## Ressources externes

| Ressource | Licence |
|---|---|
| Wikidata, MusicBrainz (liens vidéo) | CC0 |
| Articles de Wikipédia | CC BY-SA 4.0 |
| Modèle Discogs-EffNet, déjà présent | CC BY-NC-SA 4.0, non commercial |
| Police Archivo, déjà présente | SIL OFL 1.1 |

L'image de partage et les nouvelles icônes ont été dessinées pour le projet.

## Non testé

Comptes Spotify et Deezer connectés, vraie clé YouTube, fin naturelle d'une vraie vidéo, Vercel, Safari, Firefox, lecteur d'écran.
