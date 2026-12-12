# nix-repl-browser

*[English version](README.md)*

[![CI](https://github.com/pcressant/nix-repl-browser/actions/workflows/ci.yml/badge.svg)](https://github.com/pcressant/nix-repl-browser/actions/workflows/ci.yml)

Un navigateur graphique pour `nix repl`, pensé d'abord pour les
utilisateurs de lecteur d'écran (Orca) et du clavier, et tout aussi
utilisable à la souris.

Il affiche tout ce qui est dans le scope du REPL sous forme d'arbre, qu'on
déplie niveau par niveau, les détails de la valeur sélectionnée à côté, et
le vrai `nix repl` en dessous, où l'on tape ses propres commandes.

![L'arbre du scope avec pkgs.python3Packages.requests sélectionné, ses
détails à droite (version 2.34.2, « HTTP library for Python », site,
recette), et la console du REPL en dessous avec la commande pkgs = import
<nixpkgs> {}](docs/screenshot-fr.png)

## Sommaire

- [Fonctionnalités](#fonctionnalités)
- [Installation](#installation)
- [Utilisation](#utilisation)
- [Accessibilité](#accessibilité)
- [Fichiers et réglages](#fichiers-et-réglages)
- [Fonctionnement](#fonctionnement)
- [Limites connues](#limites-connues)
- [Développement](#développement)
- [Licence](#licence)

## Fonctionnalités

- **Arbre du scope.** Toutes les variables du REPL, dépliées à la demande :
  ensembles d'attributs, listes, paquets. Chaque ligne montre le nom, le
  type et un court aperçu.
- **Détails.** Pour le nœud sélectionné : type, valeur, fichier et ligne
  source ; nom, version, description et site d'un paquet ; arguments et
  documentation d'une fonction.
- **Le vrai `nix repl`.** Les commandes tapées dans la console (`pkgs =
  import <nixpkgs> {}`, `:lf .`, `:l`, `:a`…) s'exécutent dans la même
  session, et les nouvelles variables apparaissent dans l'arbre.
- **Navigation.** Aller à un chemin comme `pkgs.python3Packages.requests`,
  revenir en arrière et en avant, chercher des noms, garder des favoris.
- **Évaluation sûre.** Rien n'est évalué plus profondément que nécessaire ;
  les valeurs lentes ou en erreur sont isolées, et toute évaluation peut
  être annulée.
- **Anglais et français**, selon la langue du système.

## Installation

### Prérequis

- Linux, avec GTK 4.
- Nix, avec la commande `nix` dans le `PATH` : le navigateur lance votre
  propre `nix repl`.

### Avec les flakes

```sh
nix run github:pcressant/nix-repl-browser            # pour essayer
nix profile install github:pcressant/nix-repl-browser
```

### Sans les flakes

```sh
nix-build
./result/bin/nix-repl-browser
```

Une fois installé, le navigateur est dans le menu des applications, rubrique
Développement.

## Utilisation

### Lancement

```sh
nix-repl-browser                                    # scope vide
nix-repl-browser --file '<nixpkgs>'                 # tout nixpkgs dans le scope
nix-repl-browser nixpkgs                            # une flake
nix-repl-browser --expr 'import ./default.nix {}'
nix-repl-browser .#nixosConfigurations.ma-machine
```

Tout argument que le navigateur ne connaît pas est passé à `nix repl`.

### Options

- `--timeout SECONDES` : délai maximal d'une évaluation de l'arbre, 10 par
  défaut. Les commandes tapées dans la console n'ont pas de limite ; Échap
  les annule.
- `--favorites FICHIER` : fichier des favoris,
  `~/.config/nix-repl-browser/favorites.json` par défaut.
- `--nix PROGRAMME` : la commande `nix` à lancer.
- `--version` : affiche la version.

### La fenêtre

La fenêtre a quatre zones, accessibles par F6 ou Ctrl+1 à Ctrl+4 :

1. **Arbre du scope**, à gauche.
2. **Détails** du nœud sélectionné, à droite.
3. **Commande**, la ligne de saisie de `nix repl`, en bas.
4. **Sortie du REPL**, au-dessus de la ligne de commande.

La barre du haut contient le champ de chemin et les boutons Rechercher,
Favoris et Aide. La barre d'état, tout en bas, montre le chemin courant et
le résultat de la dernière action.

### Obtenir de l'aide

- **F1** affiche tous les raccourcis clavier. Son bouton *Documentation
  complète* ouvre cette page dans le navigateur web, dans la langue de
  l'interface.
- **`man nix-repl-browser`** donne le manuel dans un terminal, en français
  ou en anglais selon la locale. Il marche hors ligne.
- Ce README, sa version anglaise et le journal des versions sont aussi
  installés dans `share/doc/nix-repl-browser` du paquet.

### Raccourcis clavier

**Zones**

| Touche | Action |
|---|---|
| F6 / Maj+F6 | zone suivante / précédente |
| Ctrl+1 … Ctrl+4 | arbre, détails, commande, sortie du REPL |

**Arbre**

| Touche | Action |
|---|---|
| Haut / Bas | nœud précédent / suivant |
| Droite | déplier ; si déjà déplié, aller au premier enfant |
| Gauche | replier ; si déjà replié, aller au parent |
| + / - | déplier / replier |
| Entrée | déplier ou replier ; sur une feuille, aller aux détails |
| Lettres | aller au prochain frère dont le nom commence ainsi |
| F5 | relire le nœud depuis le REPL |

**Navigation**

| Touche | Action |
|---|---|
| Ctrl+L | aller à un chemin, ex. `pkgs.python3Packages.requests` ou `a."b.c"[0]` |
| Alt+Gauche / Alt+Droite | précédent / suivant dans l'historique des sauts |
| Ctrl+F | rechercher un nom, à profondeur bornée |
| Ctrl+D | ajouter le nœud aux favoris |
| Ctrl+B | liste des favoris (Entrée pour y aller, Suppr pour retirer) |

**Valeurs et commande**

| Touche | Action |
|---|---|
| Ctrl+P | afficher la valeur dans la sortie, jusqu'à la profondeur choisie |
| Ctrl+I | insérer le chemin du nœud dans la commande |
| Ctrl+Maj+C | copier le chemin du nœud |
| Haut / Bas | dans la commande : commandes précédentes |
| Échap | annuler l'évaluation en cours |
| Ctrl+Q | quitter |

## Accessibilité

Vérifié avec Orca 51 (voir [Tests](#tests)). En descendant dans `pkgs`,
Orca dit :

> pkgs, ensemble, 28870 attributs, replié — niveau 1, 1 sur 2
>
> *(Droite)* 28870 enfants — *(Droite)* AAAAAASomeThingsFailToEvaluate,
> erreur : … — niveau 2, 1 sur 28870
>
> *(tape « python3 »)* python3, paquet python3-3.14.10, replié —
> 20559 sur 28870

- Chaque ligne a un libellé complet : nom, type, aperçu, replié ou déplié.
- Le niveau n'est dit que lorsqu'il change, comme dans un arbre natif.
- Ce qui arrive en différé est annoncé : nombre d'enfants après un
  dépliage, résultat d'une commande, erreurs, fin de recherche. Rien n'est
  annoncé en double.
- Les colonnes visuelles des lignes sont cachées à Orca, qui sinon lirait
  le triangle (« réduit bouton ») puis chaque colonne.
- Chaque zone a un titre visible avec un raccourci, qu'Orca lit.
- Tout ce qu'Orca annonce est aussi écrit dans la barre d'état, pour ceux
  qui n'utilisent pas de lecteur d'écran.

## Fichiers et réglages

| Fichier | Contenu |
|---|---|
| `~/.config/nix-repl-browser/favorites.json` | favoris |
| `~/.config/nix-repl-browser/window.json` | taille de la fenêtre et position des séparateurs |

`XDG_CONFIG_HOME` remplace `~/.config` s'il est défini.

La langue suit l'environnement, comme tout programme gettext (`LANGUAGE`,
`LC_ALL`, `LC_MESSAGES`, `LANG`). Pour forcer l'anglais :
`LANGUAGE=en nix-repl-browser`.

## Fonctionnement

- **Un seul `nix repl`, qui reste en vie.** L'arbre, les détails et la
  console lui parlent tous : ce qui a été évalué une fois reste en mémoire.
- **Paresseux.** Déplier un nœud ne lit que ses noms (`attrNames`). Types et
  aperçus ne sont calculés que pour les lignes visibles, par lots.
  « Afficher la valeur » est la seule évaluation profonde, bornée en
  profondeur et en largeur ; les dérivations y restent des feuilles.
- **Erreurs isolées.** Un enfant qui fait `abort`, un attribut manquant ou
  un dépassement de pile échappent à `tryEval` et feraient échouer tout son
  lot. Le lot est alors coupé en deux jusqu'à trouver le fautif, et ses
  voisins s'affichent normalement.
- **Délai et annulation.** `nix repl` ne sait pas arrêter une évaluation
  sans quitter. Au délai dépassé ou sur Échap, le processus est tué, relancé,
  et le journal de session (affectations, `:l`, `:lf`, `:a`) est rejoué :
  vos variables sont conservées.
- **Commandes vérifiées d'abord.** Une erreur de syntaxe est signalée tout
  de suite, au lieu de laisser le REPL attendre une suite. `:e`, `:sh`,
  `:u`, `:i` et `:q` sont refusées, car elles ouvriraient un éditeur ou un
  shell invisibles.

## Limites connues

- Le navigateur ne s'attache pas à un `nix repl` déjà ouvert dans un
  terminal : sa console *est* le REPL.
- Une évaluation à la fois : une commande longue (`:b` d'un gros paquet)
  bloque l'arbre jusqu'à la fin ou jusqu'à Échap.
- Le scope est ce que le navigateur connaît : vos affectations, et ce que
  `:ll` liste après `:l`, `:lf` et `:a`. Un nom qui n'est pas un
  identifiant (`"x y"`) est affiché mais ne peut pas être consulté.
- La recherche ne descend pas dans les dérivations, ni au-delà des 50
  premiers éléments d'une liste. À la racine de nixpkgs en profondeur 2,
  elle évalue chaque paquet (environ 15 s, annulable).
- Sous Wayland, GTK expose un niveau et une position faux pour un arbre
  aplati ; l'application les donne donc dans la description de la ligne.
- Orca lit « [ 1 2 3 ] » pour une liste : c'est la sortie brute du REPL.

## Développement

### Shell de développement

```sh
nix develop
python3 -m nixreplbrowser --file tests/fixture.nix
```

Le shell fournit Python avec PyGObject, GTK, gettext et tout le banc de
test, et compile les traductions.

### Tests

Chaque push et chaque pull request lancent, sur GitHub Actions
(`.github/workflows/ci.yml`), la construction, les tests unitaires, la
validation des traductions, de la fiche AppStream, de l'entrée du menu et
des pages de manuel, et le scénario d'interface.

```sh
python3 -m unittest discover -s tests       # tests unitaires, et un vrai nix repl
tests/gui/run.sh                             # l'interface, sans écran, environ 2 min
SCENARIO=tests/gui/scenario_nixpkgs.py APP_ARGS="--timeout 10" tests/gui/run.sh
ORCA_LOG=/tmp/orca.log tests/gui/run.sh      # avec un Orca isolé
```

- Les tests unitaires vérifient les messages en anglais, quelle que soit
  votre langue. `tests/test_i18n.py` vérifie que chaque catalogue est
  complet et garde ses champs.
- `tests/gui/run.sh` lance l'application dans Xvfb avec un bus
  d'accessibilité privé, la pilote avec `xdotool`, et vérifie via AT-SPI ce
  qu'Orca reçoit : nom et description de l'élément focalisé, et annonces.
  Il ne touche jamais à votre écran ni à votre Orca.
- Les scénarios d'interface attendent l'anglais. `APP_LANGUAGE=fr` lance
  l'application en français pour la regarder ; les vérifications échouent
  alors.
- Avec `ORCA_LOG`, un vrai Orca tourne dans un espace de processus séparé,
  avec un `HOME` jetable. Il ne remplace pas le vôtre et ne parle pas :
  lisez les lignes « SPEECH OUTPUT » de son journal.

### Traductions

Les textes sont écrits en anglais dans le code et traduits avec gettext.

| Fichier | Rôle |
|---|---|
| `po/nix-repl-browser.pot` | modèle, extrait des sources |
| `po/fr.po` | français |
| `po/update.sh` | réextrait les textes et met à jour chaque `.po` |
| `po/compile.sh` | compile les `.po` dans `nixreplbrowser/locale/` |

Pour ajouter une langue :

```sh
msginit -i po/nix-repl-browser.pot -o po/xx.po -l xx
# traduire po/xx.po, en gardant tels quels les champs entre accolades ({n}, {path}…)
po/compile.sh
```

## Licence

MIT, voir [LICENSE](LICENSE).
