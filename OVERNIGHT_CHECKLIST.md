# Checklist de nuit : écoute intégrale

**Nature du projet :** application web de découverte musicale. On donne un titre, elle trouve les plus proches et explique pourquoi. Le « contenu » du site, c'est la musique : « tout consommer sans quitter le site » veut dire **écouter les titres en entier ici**, et non des extraits de 30 secondes avant d'être envoyé sur Deezer.

**Ce qui sépare un prototype d'un produit commercial ici**

- Les concurrents directs ([cosine.club](https://ra.co/news/80607), [Chosic](https://alternativeto.net/software/chosic), [Maroofy](https://similarlabs.com/p/maroofy)) cherchent par ressemblance sonore. Le reproche récurrent est de proposer des titres sans rapport à l'oreille ([Hacker News](https://hn.svelte.dev/item/34635352)) : la pertinence passe avant tout.
- Écoute entière et légale : lecteurs officiels intégrés. YouTube exige un lecteur visible d'au moins 200 × 200 px, jamais recouvert, un seul à la fois, avec un référent transmis ([règles](https://developers.google.com/youtube/terms/required-minimum-functionality)) et accepte les sites avec publicités ([règles, III.G](https://developers.google.com/youtube/terms/developer-policies)). Spotify accepte son widget sur un site avec publicités ([conditions, IV](https://developer.spotify.com/documentation/embeds/terms)).
- Trouver la bonne vidéo sans aspirer YouTube : données libres de Wikidata (CC0) et de MusicBrainz, puis l'API officielle (100 recherches par jour).
- Traceurs : rien ne se charge chez un tiers avant une action claire ([CNIL](https://cnil.fr/sites/default/files/2026-01/recommandation_cookies_consolidee.pdf)).

Un point est coché seulement après vérification en conditions réelles. La preuve est en italique. La checklist de la première nuit est dans l'historique Git.

## P0-A. Fonction principale : trouver les titres proches

- [ ] A1 Premiers résultats nettement plus tôt (départ : 5 à 8 s, fin en 11 à 15 s)
- [ ] A2 Poids par défaut fondés sur une mesure, pas sur une intuition : chaque critère évalué face aux écoutes réelles
- [ ] A3 Plusieurs titres de départ, pour chercher ce qui les relie
- [ ] A4 Aller au-delà des 60 premiers titres sans recommencer la recherche
- [ ] A5 Titres peu connus : assez de candidats, ou une explication utile

## P0-B. Écoute intégrale sur le site

- [ ] B1 Chaque titre s'écoute en entier depuis les résultats, la sélection et l'accueil
- [ ] B2 Vidéo trouvée par des voies autorisées, vérifiée (bon titre, bon artiste, intégration permise), gardée en cache
- [ ] B3 Relais automatique quand une vidéo manque ou est bloquée : YouTube, Spotify, Deezer
- [ ] B4 Écoute continue : le titre suivant s'enchaîne, la file survit au changement de page
- [ ] B5 Lecteur conforme : visible, assez grand, jamais recouvert, un seul son à la fois
- [ ] B6 Reprise de l'écoute et historique à l'accueil
- [ ] B7 Mauvaise vidéo : l'utilisateur colle le bon lien, retenu ensuite
- [ ] B8 Lire l'histoire de l'artiste sur place, texte complet, source et licence citées

## C. Parcours

- [ ] C1 Un nouveau venu comprend extrait et titre entier sans mode d'emploi
- [ ] C2 Erreurs, états vides et sources bloquées expliqués, avec une issue
- [ ] C3 Clavier, lecteur d'écran, mobile et tablette pour tout ce qui est ajouté

## D. Visuel

- [ ] D1 Lecteur entier dans l'identité du site, deux thèmes, sans rien poser sur la vidéo

## E. Prêt pour la production

- [ ] E1 Politique de sécurité ouverte au strict nécessaire pour les lecteurs
- [ ] E2 Pages « Confidentialité » et « Mentions légales » à jour avec les lecteurs tiers
- [ ] E3 SEO et partage : titres, descriptions, image de partage, robots, plan du site
- [ ] E4 README et variables d'environnement à jour

## F. Performance et stabilité

- [ ] F1 0 erreur en console, build propre, taille initiale stable
- [ ] F2 Tests automatiques : recherche, liens vidéo, lecteur entier, relais, file

## G. Audits indépendants

- [ ] G1 QA : plus aucun défaut critique ou majeur
- [ ] G2 Produit et UX : idem
- [ ] G3 Code et sécurité : idem
