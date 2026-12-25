# Rapport de réveil

Music Finder est terminé et tourne. Tu donnes un titre ou un lien, il trouve des morceaux vraiment proches et explique chaque rapprochement.

## Lancer

```bash
./run.sh
```

Le navigateur s'ouvre sur <http://localhost:8000>. Installation complète depuis un clone neuf vérifiée cette nuit.

Tests :

```bash
.venv/bin/python -m pytest
```
```bash
cd frontend && npm test
```

Tout est sur la branche `overnight-polish`. `main` contient la version stable d'avant la nuit. Rien n'a été publié ni envoyé en ligne. Pour adopter le résultat :

```bash
git switch main && git merge overnight-polish
```

## Ce qui a été construit

**Le moteur.** Entre 200 et 400 candidats par recherche, 60 écoutés en détail, cinq critères notés : tempo, tonalité, ambiance, texture sonore, affinités. Sur une recherche neuve, les premiers résultats arrivent en 5 à 7 s et tout est fini en 13 à 20 s. Une recherche déjà faite s'affiche tout de suite.

**L'interface.** Curseurs et préréglages qui reclassent en direct, détail de chaque résultat (raisons, radar, formes d'onde), lecteur d'extraits, thèmes clair et sombre, mobile.

**Ajouté pendant la nuit :**

- Comparaison A/B : passer du titre trouvé au titre de départ au même instant, à volume égalisé.
- Sélection de titres gardée dans le navigateur, exportable en texte et en CSV pour en faire une playlist.
- Filtres : popularité, tempo assez proche pour mixer, tonalité compatible, titres par artiste.
- Écoute à la chaîne, raccourcis clavier, recherches récentes, page « Comment ça marche ».

## Ce que les audits ont trouvé

Trois sous-agents indépendants (QA, produit et design, code et sécurité) ont relu et testé le projet, en deux ou trois passes chacun. La dernière passe ne relève plus aucun défaut critique ou majeur. Les 22 défauts majeurs de la première passe et le seul de la deuxième sont corrigés. Les plus importants :

| Problème | Correction |
|---|---|
| Abandonner une recherche pouvait couper celle d'un autre titre | Chaque calcul partagé a sa propre tâche |
| Une panne partielle d'une source était gardée 7 jours sans avertissement | Avertissement conservé, bouton pour relancer, cache d'une heure |
| Des liens YouTube donnaient le mauvais titre | Le titre et l'artiste trouvés doivent figurer dans la vidéo |
| Versions traduites et reprises en tête des résultats | Repérées par leur durée, leur tempo et leur texture |
| La liste sautait à la fin de l'écoute | Un seul reclassement, la ligne suivie ne bouge pas |
| Vocabulaire de spécialiste (Camelot, half-time) | Textes réécrits, critères expliqués |

État final : 133 tests côté serveur et 36 côté interface, tous au vert. Aucune erreur en console en usage normal.

## Décisions prises sans toi

- **Git** : le dossier n'était pas un dépôt, je l'ai initialisé.
- **ListenBrainz Labs** au lieu de l'API principale, bloquée par une vérification anti-robot que je n'ai pas contournée. C'est un service expérimental : s'il ferme, l'outil continue avec moins de candidats et le signale.
- **Recommandations de ReccoBeats écartées** : elles étaient hors sujet.
- **Texture à 80 % par le modèle Discogs-EffNet** : sur 573 titres, il regroupe les styles bien mieux que les descripteurs classiques (AUC 0,90 contre 0,74).
- **Accueil** : le titre promettait des morceaux « qui sonnent vraiment pareil », c'était exagéré. Il promet maintenant « les plus proches ».
- **Pas d'appel venant d'un autre site** et écoute sur ta machine seulement, pour protéger tes quotas.

## Ressources externes

| Ressource | Licence | Usage |
|---|---|---|
| Modèle [Discogs-EffNet](https://essentia.upf.edu/models.html) (MTG, UPF) | CC BY-NC-SA 4.0 | Texture sonore |
| Police [Archivo](https://github.com/Omnibus-Type/Archivo) | SIL OFL 1.1 | Interface |

Icônes, logo, graphiques et formes d'onde sont dessinés pour le projet. Extraits et pochettes viennent de Deezer et ne sont jamais enregistrés.

## Ce qui dépend de toi

- **Clé Last.fm** (gratuite, facultative) : à mettre dans `.env`, modèle dans `.env.example`. Sans elle, cette partie n'est testée qu'avec des réponses simulées.
- **Usage commercial impossible en l'état** : la licence du modèle l'interdit. Les conditions de Deezer sont à vérifier avant toute mise en ligne publique.

## Limites connues

- Tonalité mesurée sur ta machine : exacte dans 42 % des cas, compatible dans 73 %. Elle ne sert que si ReccoBeats ne connaît pas le titre, et pèse alors moins.
- Un titre lent peut afficher un BPM doublé (160 au lieu de 80). Le score n'en souffre pas : les deux sont traités comme équivalents.
- Un titre très peu écouté a peu de candidats.
- Non testé : Safari, Firefox, un vrai lecteur d'écran, le jugement du son à l'oreille.
