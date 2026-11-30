# Publier Photo Decay sur GitHub

## Les trois choix demandés

| Élément | Choix pour Photo Decay |
| --- | --- |
| Modèle de `.gitignore` | **Python** : le programme utilise Python, PyQt6, OpenCV, NumPy et Pillow. Les modèles Ada, Java ou C++ ne correspondent pas à ce projet. |
| Licence | **GNU General Public License v3.0**, déjà présente dans le fichier `LICENSE`. Conserver cette licence. |
| README | **Oui** : conserver `README.md`, qui présente l’application, son installation, son utilisation et ses limites. |

La licence officielle est fournie en anglais, sans modification de son texte. Les instructions du projet sont en français.

## Le dépôt existe déjà

Adresse : https://github.com/asgator-coder/Gator

Il contient déjà les sources, le README, la licence et la procédure de construction macOS. Il n’est donc pas nécessaire de créer un second dépôt pour rendre ces sources publiques.

L’archive de publication fournit une copie complète du projet. Son fichier `.gitignore` complète les exclusions des caches, environnements, anciennes archives et réglages personnels. Ce fichier ne change pas le fonctionnement de l’application.

## Conserver l’application existante

Ne pas modifier `main.py`, le dossier `photo_decay/`, `requirements.txt` ou les scripts de construction pour cette publication. Ne pas reconstruire les exécutables : les fichiers Windows et macOS existants sont ceux à distribuer.

Le code de l’application et les trois fichiers de distribution ont été contrôlés par empreintes SHA-256 avant et après la préparation. Le fichier `VERIFICATION_SHA256.json` permet de retrouver ces empreintes. Les chemins des fichiers de distribution qui y figurent désignent les fichiers à joindre séparément ; leurs octets ne sont pas inclus dans l’archive des sources.

## Contenu à conserver dans le dépôt

- `main.py`, `requirements.txt` et le dossier `photo_decay/`.
- `.gitignore`, `README.md` et `LICENSE`.
- `build_windows.py`, `build_macos.py` et `.github/workflows/macos.yml`.
- Le dossier `tests/` et `PLAN_AMELIORATIONS.md`, fournis pour la vérification et la maintenance.

Ne pas importer le dossier `.git` d’un autre ordinateur, les environnements Python, les caches, les photographies personnelles, les réglages contenant des secrets ou les anciennes versions de travail. Le fichier `.gitignore` n’efface pas les fichiers déjà suivis par Git.

## Distribuer les programmes prêts à ouvrir

Les sources et les programmes téléchargeables ont deux emplacements distincts : le code reste dans le dépôt ; les exécutables et les ZIP macOS se joignent à une **GitHub Release**.

Depuis le dépôt, ouvrir **Releases**, puis **Draft a new release**. Choisir une étiquette encore disponible, par exemple `v1.0.1`, vérifier les pièces jointes, puis publier la version lorsque tout est prêt.

Joindre les fichiers existants suivants, sans les modifier :

| Fichier | Destinataire |
| --- | --- |
| `Photo-Decay-1.0.1-Windows-x64.exe` | Windows 64 bits |
| `Photo-Decay-1.0.1-macOS-arm64.zip` | Mac Apple Silicon, M1 et suivants |
| `Photo-Decay-1.0.1-macOS-x86_64.zip` | Mac Intel |

Joindre aussi les archives de sources correspondantes, les fichiers `.sha256` macOS et le fichier `LICENSE`. Les sources Windows et macOS sont conservées séparément pour correspondre aux paquets déjà construits. Les paquets contiennent les avis de licence de leurs dépendances.

Les fichiers prêts à lancer ne nécessitent pas l’installation de Python. Les versions macOS visent macOS 15 et les versions suivantes. Elles ont une signature locale, mais pas de notarisation Apple : un avertissement peut apparaître au premier lancement.

Les artefacts GitHub Actions ont une durée de conservation limitée. Pour une distribution durable, joindre les fichiers téléchargés à la Release plutôt que de compter uniquement sur ces artefacts.

## Vérification finale

Vérifier que le README s’affiche sur la page du dépôt, que `LICENSE` et `.gitignore` sont présents et que les trois fichiers de distribution peuvent être téléchargés depuis la Release. Pour macOS, conserver les ZIP tels quels : les décompresser puis les recompresser sous Windows risquerait de perdre les permissions et les liens symboliques nécessaires.

Cette préparation ne publie pas de nouvelle Release et ne modifie pas l’application déjà installée.
