# Rapport de réveil

**La nuit n'est pas allée au bout.** La limite d'utilisation a été atteinte pendant les corrections. Le projet se construit et tous les tests passent (198 côté serveur, 78 côté interface), mais neuf points des audits restent ouverts et la seconde passe d'audits n'a pas eu lieu. Je déconseille la mise en ligne avant H2, H3, H4 et H9 de [OVERNIGHT_CHECKLIST.md](OVERNIGHT_CHECKLIST.md).

Tout est sur la branche `overnight-ecoute-integrale`. `main` n'a pas bougé, rien n'a été mis en ligne.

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
| Titre de départ affiché | 0,6 à 2,7 s | 0,1 à 0,2 s |
| Recherche neuve terminée | 11 à 14,5 s | 9,6 à 9,9 s |
| Poids par défaut | choisis à l'intuition | fondés sur 565 titres et 12 recherches |
| Titres de départ | un seul | un à trois |
| Nombre de résultats | 60 | 60, puis « Chercher plus loin » |

Les durées portent sur 3 recherches avant et 3 après, pas toutes sur les mêmes titres.

Le tempo, la tonalité et l'ambiance pesaient 60 % du score, alors que seuls ils ne reconnaissent pas mieux que le hasard les titres écoutés ensemble (0,50). La texture (0,61) et les affinités (0,69) y arrivent : elles pèsent maintenant 70 %. L'effet global reste modeste (0,554 à 0,605), mais 11 recherches sur 12 s'améliorent. L'audit produit juge le classement nettement meilleur sur 2 titres, un peu meilleur sur 1, toujours mauvais sur « Formidable ».

## Écoute entière sur le site

Le serveur ne copie ni ne relaie aucun titre entier. Il donne un identifiant, et le lecteur officiel du service joue dans la page : YouTube d'abord, puis Spotify, puis Deezer. La vidéo vient de Wikidata, de MusicBrainz, puis de l'API YouTube si une clé existe. L'utilisateur peut aussi coller le bon lien.

- **Cas gérés :** vidéo supprimée ou refusée, service muet, réponses en retard, lecteur réduit, extrait lancé en même temps, serveur en panne.
- **Enchaînement :** les titres sans vidéo entière sont passés par défaut (case « Vidéos entières seulement »).
- **Article de l'artiste :** texte complet de Wikipédia, lisible pendant l'écoute.
- **Limite principale :** sans clé YouTube, environ 30 % des titres ont une vidéo (238 sur 791). Ailleurs, Spotify et Deezer ne jouent que 30 secondes à qui n'est pas connecté chez eux.

## Audits

| Audit | État |
|---|---|
| Code et sécurité | Terminé : aucun critique, 8 majeurs. 7 corrigés, 1 accepté (ci-dessous) |
| Produit et UX | Terminé : 2 critiques, corrigés pour l'enchaînement ; 9 majeurs, dont 8 ouverts |
| QA | Interrompu, sans résultat |

**Risque accepté :** le script de Spotify exige `eval`. Il vit dans une page à part, mais de même origine que le site : il faut lui faire confiance comme à celui de YouTube. L'isoler vraiment demande un second domaine.

## Décisions prises sans toi

- **Lecteurs officiels** plutôt qu'aspirer YouTube, ce que ses règles interdisent.
- **Paroles de chansons écartées** : elles sont protégées, et aucune source gratuite trouvée ne les licencie.
- **Accord demandé** avant de charger YouTube, Spotify ou Deezer, à cause de leurs cookies.
- **Limites par visiteur**, pour protéger tes quotas.

## Ce qui dépend de toi

1. **Clé YouTube** : à créer dans ton projet Google, puis `YOUTUBE_API_KEY` dans `.env` et sur Vercel. C'est ce qui changera le plus l'écoute. Elle permet 100 nouveaux titres par jour.
2. **Adresse de contact** : `VITE_CONTACT`, pour les mentions légales.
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

Lecture avec un vrai compte Spotify ou Deezer, recherche avec une vraie clé YouTube, comportement sur Vercel, Safari et Firefox.
