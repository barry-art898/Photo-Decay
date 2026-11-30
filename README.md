# Photo Decay — Atelier de dégradation d’image

Photo Decay transforme une image en photographie abîmée, en papier qui se déchire ou en pellicule rayée. La simulation, l’affichage et les exports se font entièrement sur votre ordinateur, sans compte, connexion réseau ni télémétrie.

## À propos du projet

Photo Decay a été réalisé par des étudiants du **Master 1 Création numérique à Rennes**, dans le cadre d’un workshop sur l’IA et la découverte des outils. L’application a été développée avec **Codex**, l’assistant de programmation d’OpenAI.

Le code de Photo Decay est distribué sous licence GNU GPL version 3 ; son texte figure dans `LICENSE`. Les dépendances conservent leurs propres licences, jointes dans les paquets autonomes. Les sources correspondantes accompagnent les constructions. Les photographies chargées et les images exportées restent celles de leurs utilisateurs.

## Lancement de la version Windows 1.0.1

Double-cliquez sur `Photo-Decay-1.0.1-Windows-x64.exe`. Le programme contient Python et ses bibliothèques. Vous pouvez déplacer ce fichier seul. Au démarrage, il extrait ses ressources dans un dossier temporaire, ce qui peut prendre quelques secondes. L’archive `Photo-Decay-1.0.1-Sources.zip` fournit le code correspondant, les tests, les instructions et les avis de licence.

## Lancement de la version macOS 1.0.1

Deux éditions natives sont disponibles : `Photo-Decay-1.0.1-macOS-arm64.zip` pour Apple Silicon (M1 et suivants), et `Photo-Decay-1.0.1-macOS-x86_64.zip` pour Intel. Décompressez l’archive adaptée, puis ouvrez `Photo Decay.app`. Python n’est pas nécessaire. Ces paquets visent macOS 15 et les versions ultérieures.

Les deux constructions ont réussi sur les serveurs macOS de GitHub : 33 tests de régression, contrôle de l’architecture, vérification de la signature locale et parcours automatisé de chargement, simulation, arrêt, export PNG et fermeture du programme empaqueté. Le parcours Qt utilise le mode hors écran ; une vérification visuelle sur le Mac du destinataire reste utile. Les contrôles SHA-256 et les permissions du programme ont aussi été vérifiés après téléchargement.

Les fichiers de construction sont disponibles dans les artefacts de [cette exécution GitHub Actions](https://github.com/asgator-coder/Gator/actions/runs/45060780478), avec une conservation de 14 jours. Chaque artefact contient le ZIP de l’application, les sources correspondantes et le fichier SHA-256. Le ZIP de l’application contient également ses sources et licences.

Pour reconstruire l’application sur un Mac, utilisez Python 3.10 ou plus récent et un environnement virtuel :

```console
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt "pyinstaller>=6.12"
python build_macos.py
```

Le script produit dans `dist` une archive `Photo-Decay-1.0.1-macOS-arm64.zip` ou `Photo-Decay-1.0.1-macOS-x86_64.zip`, selon le Mac utilisé. Après décompression, l’utilisateur ouvre `Photo Decay.app` sans installer Python. Le paquet vise macOS 15 et les versions ultérieures lorsqu’il est construit par le workflow fourni. Les fichiers SHA-256 et les sources correspondantes accompagnent chaque construction.

Le script vérifie l’architecture du binaire, sa signature locale et son démarrage : chargement d’une image temporaire, simulation, arrêt, export PNG et fermeture du thread. Il utilise `ditto` pour préserver les permissions et les liens symboliques de l’application dans le ZIP.

Pour construire sans posséder de Mac, placez ces sources dans un dépôt GitHub, puis ouvrez **Actions → Construire Photo Decay pour macOS → Run workflow**. Les deux tâches exécutent les tests et produisent les archives téléchargeables dans les résultats de cette exécution. Le workflow ne publie pas automatiquement de version publique.

Les paquets de test utilisent une signature locale automatique. Une distribution publique sans avertissement de Gatekeeper nécessite une signature Developer ID et une notarisation Apple, qui ne sont pas configurées ici. Sur son propre Mac, l’utilisateur peut autoriser une application de confiance depuis les réglages de confidentialité et sécurité ; ne désactivez pas les protections du système.

Les raccourcis macOS utilisent ⌘S pour enregistrer, ⌘Z pour annuler, ⇧⌘Z pour rétablir et ⌘Q pour quitter avec vérification des modifications non enregistrées. Le choix **Quitter** du menu de l’application suit également cette fermeture contrôlée.

## Installation depuis le code source

Installez Python 3.10 ou plus récent. Depuis le dossier contenant `main.py` :

```console
python -m venv .venv
```

Activez l’environnement : `.\.venv\Scripts\Activate.ps1` sous PowerShell, ou `source .venv/bin/activate` sous macOS et Linux. Puis lancez :

```console
python -m pip install -r requirements.txt
python main.py
```

L’installation des dépendances peut nécessiter une connexion. Pour une installation hors ligne, préparez au préalable les paquets compatibles avec votre système et sa version de Python, puis utilisez `python -m pip install --no-index --find-links DOSSIER_DES_PAQUETS -r requirements.txt`. Sous Linux, utilisez une session graphique avec les bibliothèques système requises par Qt ; sous Windows, si la commande `python` est indisponible, vérifiez qu’elle désigne bien l’interpréteur installé.

## Utilisation

1. Cliquez sur **Charger une image** ou déposez un fichier dans la fenêtre. Formats acceptés : PNG, JPEG, BMP, WebP et TIFF. La limite est de 64 millions de pixels et de 32 766 pixels par côté.
2. Choisissez l’intensité et les effets, puis cliquez sur **Lancer la dégradation**. Modifiez les réglages à tout moment. Décocher un effet fige ses marques ; tout décocher suspend le temps de simulation.
3. Cliquez sur **Arrêter** pour figer le résultat. Relancez pour continuer avec les mêmes couches, dérives, trajectoires et état aléatoire. **Revenir à l’original** efface les dégâts et l’historique.
4. Enregistrez en PNG pour conserver la transparence. Le JPEG remplace les parties transparentes par un fond sombre. Au-delà de 2 048 px sur le grand côté, la simulation travaille sur une copie réduite. Cochez **Exporter en pleine résolution** pour recomposer l’image avec l’original et les couches remises à l’échelle.
5. **Annuler** et **Rétablir** parcourent les instantanés complets. L’historique contient jusqu’à 20 instantanés, dont l’original ; les plus anciens états intermédiaires sont évincés si nécessaire. Il enregistre un instantané à l’arrêt et à intervalles réglables (5 s par défaut). Relancer depuis une ancienne étape supprime les étapes suivantes. L’historique reste disponible jusqu’à la fermeture de l’application ; le PNG ou le JPEG exporté est une image, pas un fichier de projet.
6. **Exporter les étapes intermédiaires…** sélectionne de 2 à 20 instantanés de la branche courante, jusqu’à l’étape sélectionnée. Ils sont choisis au plus près d’une répartition régulière sur le temps simulé. Resserrez l’intervalle des instantanés pour mieux couvrir une session courte. L’aperçu animé utilise une résolution d’affichage réduite pour rester fluide ; à l’arrêt, il retrouve la résolution de simulation. L’enregistrement et l’export arrêtent la simulation pour figer l’état choisi. Tous les fichiers d’un export sont préparés avant de remplacer les éventuelles versions existantes.

Saisissez la **Graine** pour retrouver la même évolution à graine, image, réglages et temps de simulation identiques. Le moteur avance par pas de 1/60 s indépendamment de la fréquence d’aperçu. La lumière et le contraste changent à intervalles irréguliers. Les couleurs passent par plusieurs tonalités, avec des teintes distinctes dans les ombres et les hautes lumières. Les rayures présentent des interruptions, des ombres et des éclats d’émulsion. Les fissures se ramifient, les déchirures révèlent les fibres du papier et les fragments tombés laissent des trous transparents. Les déplacements et déchirures progressent plus discrètement.

| Geste ou raccourci | Action |
| --- | --- |
| Espace | Lancer ou arrêter |
| Ctrl+S | Enregistrer l’état actuel |
| Ctrl+Z / Ctrl+Y | Annuler / rétablir |
| Molette | Zoomer autour du pointeur |
| Glissement du bouton gauche | Déplacer l’image |
| Double-clic | Afficher la photo entière |

Au chargement, la photo remplit la zone d’aperçu en gardant ses proportions. Lorsque le cadrage masque les bords de la photo, déplacez-la à la souris ou double-cliquez pour voir l’image entière. Le cadrage de l’aperçu est indépendant de l’image exportée.

L’étalonnage utilise une courbe de contraste progressive, une teinte continue et une compression des couleurs proches des limites du gamut. Le plan de travail et les validations sont décrits dans [PLAN_AMELIORATIONS.md](PLAN_AMELIORATIONS.md).

La case **Variations de saturation et de couleur** pilote aussi le flou de mise au point, la diffusion des hautes lumières et la netteté. Ces propriétés évoluent à leur propre rythme. La diffusion lumineuse travaille en lumière linéaire, tandis que la netteté respecte les limites locales des détails. Les marques de matière restent lisibles au-dessus de la photographie. **Usure et éraflures** ajoute des rayures fines de pellicule, des abrasions fibreuses et des poussières. Leurs traces se révèlent progressivement sous une direction d’éclairage commune.

Les déchirures grandissent depuis les bords. Une fois découpé, un fragment peut se soulever, tourner légèrement, projeter une ombre ou disparaître progressivement. Les couleurs, les marques et l’alpha se déplacent avec le papier. Les bords des trous suivent leur silhouette actuelle. Le chargement respecte l’orientation EXIF des photographies et les réductions d’image utilisent un alpha prémultiplié.

Selon le temps de calcul, le grand côté de l’aperçu animé s’adapte entre 560 et 880 px. À l’arrêt, la vue retrouve la définition de simulation, jusqu’à 2048 px. L’export pleine résolution utilise la définition originale.

Pour exécuter les tests de régression de l’étalonnage, de l’optique et des rayures depuis le dossier du projet, lancez `python -m unittest discover -s tests -v`.

## Construire une version portable Windows

Dans l’environnement Python utilisé pour lancer le programme, installez l’outil de construction puis créez le dossier portable.

```powershell
python -m pip install pyinstaller
python build_windows.py
```

Le dossier `dist` contient l’exécutable autonome et l’archive des sources avec les licences des dépendances. Le script évite les DLL homonymes d’autres logiciels lors de la construction. Il doit être exécuté sous Windows. Pour une publication, distribuez les avis de licence applicables et le code source correspondant. Les versions macOS et Linux doivent être construites et vérifiées sur leurs systèmes respectifs.
