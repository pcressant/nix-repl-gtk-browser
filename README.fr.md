# nix-repl-browser

*[English](README.md)*

Navigateur GTK 4 pour `nix repl`, pensé d'abord pour **Orca** et le **clavier**.

À gauche, l'arbre de tout ce qui est dans le scope du REPL, qu'on déplie
niveau par niveau. À droite, les détails du nœud sélectionné (type, valeur,
version et description d'un paquet, fichier source, documentation d'une
fonction). En bas, **le vrai `nix repl`** : ce que vous y tapez (`pkgs = import
<nixpkgs> {}`, `:lf .`, `:l`, `:a`…) apparaît dans l'arbre.

## Lancer

```sh
nix run .                                    # scope vide, tapez vos commandes en bas
nix run . -- --file '<nixpkgs>'              # tout nixpkgs à la racine du scope
nix run . -- nixpkgs                         # un flake
nix run . -- --expr 'import ./default.nix {}'
nix run . -- --timeout 20 .#nixosConfigurations.ma-machine
```

Tout argument que le navigateur ne connaît pas est passé à `nix repl`.
Options propres : `--timeout S` (délai max d'une évaluation de l'arbre, 10 s
par défaut), `--favorites FICHIER`, `--nix BINAIRE`.

Sans flakes : `nix-build` puis `./result/bin/nix-repl-browser`.

Elle s'utilise aussi bien à la souris et sans lecteur d'écran : tout ce
qu'Orca annonce s'affiche aussi dans la barre d'état, et la taille de la
fenêtre et la position de ses séparateurs sont gardées d'une session à
l'autre (`~/.config/nix-repl-browser/window.json`).

## Langue

L'interface est en anglais à la base, traduite en français. La langue suit
l'environnement, comme tout programme gettext (`LANGUAGE`, `LC_ALL`,
`LC_MESSAGES`, `LANG`) : avec `LANG=fr_FR.UTF-8`, tout est en français. Pour
forcer l'anglais : `LANGUAGE=en nix-repl-browser`.

Les traductions sont dans `po/` :

- `po/nix-repl-browser.pot` : modèle, extrait des sources ;
- `po/fr.po` : français ;
- `po/update.sh` : réextrait les textes et met à jour chaque `.po` ;
- `po/compile.sh` : compile les `.po` dans `nixreplbrowser/locale/`
  (fait par la construction Nix et par `nix develop`).

Pour ajouter une langue : `msginit -i po/nix-repl-browser.pot -o po/xx.po -l xx`,
traduire, puis `po/compile.sh`. Gardez les champs entre accolades (`{n}`,
`{path}`…) tels quels.

## Clavier

| Touche | Action |
|---|---|
| Haut / Bas | nœud précédent / suivant |
| Droite | déplier ; si déjà déplié, aller au premier enfant |
| Gauche | replier ; si déjà replié, aller au parent |
| + / - | déplier / replier |
| Entrée | déplier ou replier ; sur une feuille, aller aux détails |
| lettres | aller au prochain frère dont le nom commence ainsi (`python3`…) |
| F6 / Maj+F6 | zone suivante / précédente (arbre, détails, commande, sortie) |
| Ctrl+1 … Ctrl+4 | arbre, détails, commande, sortie du REPL |
| Ctrl+L | aller à un chemin : `pkgs.python3Packages.requests`, `a."b.c"[0]` |
| Alt+Gauche / Alt+Droite | historique des sauts |
| Ctrl+F | rechercher un nom (profondeur bornée, Échap pour arrêter) |
| Ctrl+D / Ctrl+B | ajouter aux favoris / liste des favoris (Suppr retire) |
| Ctrl+P | afficher la valeur, forcée jusqu'à la profondeur choisie |
| Ctrl+I | insérer le chemin du nœud dans la commande |
| Ctrl+Maj+C | copier le chemin |
| F5 | relire le nœud depuis le REPL |
| Échap | annuler l'évaluation en cours |
| F1 | aide |

Dans la commande, Haut / Bas rappellent les commandes précédentes.

## Ce qu'entend un utilisateur d'Orca

Vérifié avec Orca 51 (voir *Tests*). En descendant dans `pkgs` :

> pkgs, ensemble, 28870 attributs, replié — niveau 1, 1 sur 2
> *(Droite)* 28870 enfants — *(Droite)* AAAAAASomeThingsFailToEvaluate, erreur : … — niveau 2, 1 sur 28870
> *(tape « python3 »)* python3, paquet python3-3.14.10, replié — 20559 sur 28870

- Chaque ligne a un libellé complet : nom, type, aperçu, replié ou déplié.
- Le niveau n'est dit que lorsqu'il change, comme dans un arbre natif.
- Ce qui arrive en différé est annoncé : nombre d'enfants après un dépliage,
  résultat d'une commande, erreurs, fin de recherche.
- Rien n'est annoncé en double. Le contenu visuel des lignes est caché à
  Orca, sinon il relit le triangle (« réduit bouton ») et chaque colonne.

## Comment ça marche

- **Un seul `nix repl`, qui reste en vie.** L'arbre, les détails et la
  console lui parlent. Ce qui a déjà été évalué reste en mémoire, comme dans
  le REPL.
- **Paresseux.** Déplier un nœud ne lit que ses noms (`attrNames`). L'aperçu
  (le type) n'est calculé que pour les lignes visibles, par lots. Rien n'est
  forcé en profondeur, sauf « Afficher la valeur », qui est borné en profondeur
  et en largeur. Les dérivations y restent des feuilles.
- **Erreurs isolées.** Un enfant qui fait `abort`, un attribut manquant ou un
  stack overflow échappent à `tryEval` et feraient échouer tout le lot. Le lot
  est alors coupé en deux jusqu'à isoler le fautif, et ses voisins s'affichent
  normalement.
- **Délai et annulation.** `nix repl` ne sait pas interrompre une évaluation
  sans quitter (SIGINT le termine). Au délai dépassé ou sur Échap, on tue donc
  le processus, on le relance et on **rejoue le journal de session**
  (affectations, `:l`, `:lf`, `:a`). Vos variables sont conservées.
- **Commandes vérifiées avant envoi.** Une erreur de syntaxe est signalée
  tout de suite, au lieu de laisser le REPL attendre une suite. `:e`, `:sh`,
  `:u`, `:i` et `:q` sont refusées, car elles ouvriraient un éditeur ou un
  shell invisibles.

## Tests

```sh
nix develop
python3 -m unittest discover -s tests          # unitaires + vrai nix repl
tests/gui/run.sh                                # interface sans écran, ~2 min
SCENARIO=tests/gui/scenario_nixpkgs.py APP_ARGS="--timeout 10" tests/gui/run.sh
ORCA_LOG=/tmp/orca.log tests/gui/run.sh         # + un Orca isolé ; lire « SPEECH OUTPUT »
```

Les scénarios d'interface vérifient les textes anglais : `run.sh` lance
l'application avec `LANGUAGE=en` (`APP_LANGUAGE=fr` pour la voir en
français ; les vérifications, elles, attendent l'anglais). Les tests unitaires forcent aussi l'anglais,
et `tests/test_i18n.py` vérifie que chaque catalogue est complet et garde ses
champs.

`tests/gui/run.sh` lance l'application dans Xvfb, avec un bus d'accessibilité
privé. Il la pilote au clavier avec `xdotool` et vérifie, via AT-SPI, ce
qu'Orca reçoit : nom et description de l'élément focalisé, et annonces. Il ne
touche jamais à votre écran (X11 forcé) ni à votre Orca. Avec `ORCA_LOG`,
l'Orca de test tourne dans un espace de processus séparé, avec un `HOME`
jetable : il ne remplace pas le vôtre et ne parle pas, il écrit seulement ce
qu'il dirait.

## Limites connues

- **On ne s'attache pas à un `nix repl` déjà ouvert dans un terminal.** La
  console du navigateur *est* le REPL.
- **Une évaluation à la fois.** Une commande longue (`:b` d'un gros paquet)
  bloque l'arbre jusqu'à la fin ou jusqu'à Échap.
- **Le scope suit ce que le navigateur sait** : vos affectations, et ce que
  `:ll` liste après `:l`, `:lf` et `:a`. Un nom ajouté qui n'est pas un
  identifiant (`"x y"`) est affiché mais n'est pas consultable.
- **La recherche ne descend pas dans les dérivations**, ni au-delà de
  50 éléments d'une liste. Sur la racine de nixpkgs à profondeur 2, elle
  évalue chaque paquet (environ 15 s, annulable).
- **Sous Wayland, le niveau et la position que GTK expose pour un arbre
  aplati sont faux.** Ils sont donc fournis par l'application dans la
  description de la ligne.
- Orca lit « [ 1 2 3 ] » pour une liste : c'est la sortie brute du REPL.

## Licence

MIT, voir [LICENSE](LICENSE).
