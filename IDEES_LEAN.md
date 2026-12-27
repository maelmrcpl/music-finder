# Idées de Léan

STATUT : PRET

Mael, voilà ce que je te propose. Tout est à prendre ou à laisser, c'est ton projet. Les idées sont dans l'ordre où je les ferais. Fais-les dans une branche à part, une par commit, sans toucher à `main` ni à la mise en ligne.

Le dossier `essais/` contient des brouillons pour les idées 2, 3, 4 et 6. Si tu as déjà commencé une de ces idées, garde ta version et ignore le brouillon.

## 1. Le nouveau moteur (le plus important)

J'ai testé une autre façon de trouver les titres, et elle marche mieux que Deezer et ListenBrainz sur les morceaux de niche. Le code est dans la branche `moteur-radios`, à relire et à reprendre dans ton travail de la nuit.

**L'idée.** YouTube Music propose une radio pour chaque titre : elle dit avec quoi les gens l'écoutent vraiment. On prend la radio du titre de départ, celles d'une douzaine de titres voisins, puis on compare les radios entre elles. Deux titres dont les radios se recoupent plaisent aux mêmes personnes.

**Ce que j'ai mesuré**
- Comparaison à l'aveugle sur 29 morceaux de styles différents, notée automatiquement deux fois (d'après ce qu'on sait des titres, sans écoute humaine) : 7,8 et 7,5 sur 10 avec les radios, 7,1 et 7,2 avec le moteur actuel. Sur les morceaux connus, les deux se valent presque. Sur les morceaux de niche, l'actuel peut tomber à 1 sur 10.
- À l'oreille : j'ai noté 33 titres sur trois listes. 11 sont au top, 20 sont bien, 2 me plaisent moins, aucun n'est nul. J'ai aussi découvert des titres que je ne connaissais pas, dans le bon style : c'est exactement ce que je veux.
- Mélanger les deux moteurs n'apporte rien de plus. Les sources actuelles servent donc de repli.
- Écouter le son n'améliore pas le classement de façon mesurable. On peut couper l'analyse audio par défaut : la recherche devient légère, et un serveur classique suffit.
- Chaque titre proposé arrive avec sa vidéo YouTube. Ça règle aussi le problème des titres sans écoute entière.

**À savoir**
- `ytmusicapi` n'est pas une API officielle. Elle peut casser ou être limitée, surtout depuis un hébergeur comme Vercel : à tester en ligne avant de compter dessus. Il faut garder le cache, l'interrupteur et le repli.
- Une recherche sans cache fait environ 50 appels à YouTube Music et prend 5 à 7 secondes, avec une seconde de calcul. Avec l'écoute des extraits, c'était 11 secondes de calcul.
- La recherche donne 30 titres au lieu de 60, pour rester sous le quota de Deezer. « Chercher plus loin » en donne 60.
- Réglages : `YOUTUBE_RADIOS=0` revient à l'ancien moteur, `AUDIO_ANALYSIS=1` rallume l'écoute des extraits.
- Un titre absent de Deezer s'affiche avec sa seule vidéo. Il dépend du cache du serveur, donc il peut se perdre sur Vercel : à garder en base.
- YouTube complète les radios peu écoutées avec des tubes du pays. Le code écarte ces intrus, ne pas enlever cette partie.

**État de la branche**
- Côté serveur, 240 tests réussis. Le seul échec (`test_page_introuvable_servie_par_l_interface`) existe déjà sur `main` sous Windows.
- Côté interface, 98 tests réussis, avec un réglage temporaire pour Windows. Pages de résultats regardées sur ordinateur et en taille téléphone.
- Pas testé : la mise en ligne sur Vercel.

## 2. Mode infini

Comme la radio d'Apple Music, mais qui reste dans ce qu'on aime.

- On part d'un ou plusieurs titres, ou d'une playlist, et ça enchaîne sans s'arrêter.
- Trois boutons : **J'adore**, **J'aime**, **Pas pour moi**.
- **J'adore** remet le titre comme point de départ, avec le même poids que ceux que j'ai donnés au début.
- **J'aime** compte un peu (0,4 fois un titre de départ).
- **Pas pour moi** retire le titre et éloigne ce qui lui ressemble.
- **Trop entendue** : un quatrième bouton, plus discret. Il retire le titre pour quelques semaines sans pénaliser son style. J'ai souvent passé des chansons que j'aime parce que je les connais trop.
- Passer un titre compte un peu contre lui (0,2). L'écouter jusqu'au bout compte un tout petit peu pour lui (0,1). Il ne faut pas mettre plus : on peut passer une chanson qu'on aime parce qu'on l'a déjà trop entendue, ou laisser tourner parce qu'on n'a pas les mains libres.
- Jamais deux fois la même chanson, même dans une autre version, et pas deux fois le même artiste en moins de quatre titres.
- La file se recalcule après chaque avis, sans couper le titre en cours.

Fini quand : je pars d'un titre, je donne cinq avis, et les titres suivants changent vraiment.

## 3. Découverte

- Un réglage simple : **Proche**, **Équilibré**, **Découverte**.
- En Équilibré, environ un titre sur sept est un peu plus loin que d'habitude, avec une petite mention « Découverte ».
- Si j'aime ce titre plus éloigné, ça ouvre cette direction. Si je le passe, ça ne pénalise pas le reste.
- Une case **Surtout du nouveau** : faire passer devant les titres que je n'ai jamais eus et les artistes que je n'ai pas encore croisés.

## 4. Réglage Slowed

- Trois choix : **Pareil que ma musique** (par défaut), **Oui**, **Non**.
- **Pareil que ma musique** : des slowed si je pars d'un slowed, des versions normales sinon.
- **Non** : quand le moteur trouve un slowed ou un sped up, il met à la place la version normale du même morceau chez le même artiste, si elle existe. Sinon il passe au titre suivant. J'ai essayé sur « Last Breath » et ça marche bien.
- **Oui** : toutes les versions sont permises, mais toujours une seule par chanson.
- C'est surtout utile pour la phonk, la techno et le hardstyle, où presque chaque titre sort aussi en slowed.
- À garder dans le profil : je peux vouloir des slowed en jouant et pas à la salle.

## 5. Profils

- Des profils séparés : Jeu, Muscu, Voiture, Soirée, et ceux qu'on crée.
- Chacun garde ses titres de départ, ses avis et son réglage de découverte. Ce que j'aime en jouant ne doit pas changer ce qui sort en voiture.
- Un réglage d'intensité par profil, de **Tranquille** à **À fond**. À la salle, un titre bien mais mou me fait décrocher. Le même titre est parfait en jouant. L'énergie donnée par ReccoBeats suffit pour commencer, sans analyser le son.
- On change de profil en un clic, depuis le lecteur aussi.
- Enregistrés dans le compte s'il y en a un, dans le navigateur sinon.

## 6. Partir d'une playlist entière

- Coller un lien de playlist YouTube, Deezer ou Spotify, ou une liste de titres.
- Aujourd'hui c'est trois titres au maximum. Avec trente titres, il ne faut pas faire une moyenne : elle mélange des styles différents. Mieux vaut repérer les groupes qu'il y a dedans, en comparant les radios des titres, et servir chacun à son tour. J'ai un essai qui marche avec treize titres, dans `essais/liste.py`.
- Montrer les titres reconnus, avec la possibilité d'enlever ceux qui sont faux.

## 7. Petit lecteur toujours visible

- Une petite fenêtre qui reste au premier plan pendant que je joue, avec le titre, Passer, J'aime, J'adore, Pas pour moi.
- Ça existe dans Chrome et Edge sur ordinateur (Document Picture-in-Picture), et dans Firefox depuis la version 151. Pas dans Safari ni sur téléphone : là, garder le lecteur normal.
- Attention aux règles de YouTube : la vidéo doit rester visible et ne jamais tourner cachée ou en arrière-plan. Donc soit la vidéo est dans la petite fenêtre, soit la petite fenêtre n'a que les boutons et la vidéo reste affichée dans la page.
- Prévoir aussi des raccourcis clavier pour les avis.

## 8. Partage et parrainage

- Un lien pour partager une sélection ou une radio : celui qui l'ouvre l'écoute sans compte.
- Un lien de parrainage par compte. Quand quelqu'un s'inscrit avec, les deux gagnent quelque chose : un profil en plus, par exemple.
- Ne jamais donner de récompense pour avoir regardé ou écouté : les règles de YouTube l'interdisent.
- À faire maintenant : le partage et le comptage des parrainages. Les récompenses, on en parle avant.

## 9. Gratuit, payant, pubs : préparer, ne rien activer

Je voudrais une page `docs/modele-economique.md` avec deux ou trois scénarios, sans rien brancher. Ce que j'ai déjà vérifié :

- **YouTube** interdit de faire payer l'accès à son lecteur et d'exiger une action avant la lecture. Un abonnement ne peut donc porter que sur nos fonctions à nous (nombre de profils, historique, exports), jamais sur l'écoute. Ses pubs ne doivent être ni bloquées ni cachées.
- **Deezer** demande un accord commercial pour un usage commercial de son API.
- **Le modèle audio Discogs-EffNet** est réservé à un usage non commercial. Avant la première pub ou le premier euro, il faut une licence de l'université Pompeu Fabra, ou le remplacer.
- Les pubs par e-mail demandent l'accord clair de la personne et un lien de désinscription dans chaque message.

## 10. Petits bugs trouvés

- **Windows** : `backend/app/audio/pool.py`, ligne 28, `os.nice(5)` n'existe pas sous Windows. Les processus d'écoute plantent et aucun extrait n'est analysé. Il suffit d'ignorer aussi `AttributeError`. C'est corrigé dans `moteur-radios`.
- **Versions slowed** : `text.is_imitation` écarte toujours les slowed, sped up et nightcore. Quand le titre de départ en est un, il faut les garder. C'est corrigé dans `moteur-radios`.
- **Doublons cachés** : « Basic Minimum » et « iPhone Kupi x Bare Minimum » sont la même chanson, une fois seule et une fois en mashup. Le tri par nom ne le voit pas. Pour les mashups, comparer chaque moitié du titre.
- **Tests de l'interface sous Windows** : trois fichiers ne démarrent pas à cause de `/favicon.svg`. Ça vient de l'outil de test, le site marche.

## Comment vérifier

- Tests automatiques après chaque idée.
- Essai à la main sur ces titres, qui sont mes vrais goûts : « Around The World (La La La La) (Super Slowed) » de Dakeyz, « Coeur de Porcelaine » de 555$, « Last Breath » de MxskedKilla, « Run Boy Run » de Woodkid, « Discipline (Slowed) » de 14thesenses, « Bla Bla Bla » d'Ilyaa, « Konye » de DJSM, « Hey Baby (Drop It to the Floor) (Slowed) » de Hyper Slow.
