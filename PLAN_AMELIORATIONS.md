# Amélioration du rendu de Photo Decay

## Objectif

Donner la priorité aux variations de lumière, aux couleurs expressives et à la matière photographique. Garder une progression spontanée, une image reconnaissable et des dégâts qui restent cohérents avec le support.

## Diagnostic du code

Les constats ci-dessous portent sur la version examinée avant le premier chantier. Leur conséquence visuelle est une interprétation du calcul. Une validation sur des photographies reste nécessaire pour juger le rendu artistique.

| Priorité | Constat vérifiable | Conséquence probable | Confiance |
| --- | --- | --- | --- |
| 1 | Dans `engine/decay_engine.py`, la transformation affine de contraste est convertie en table uint8 avec écrêtage avant les corrections suivantes. | Hautes lumières uniformes, noirs bouchés et couleurs qui perdent leur détail à forte intensité. | Élevée pour le calcul, moyenne pour son importance selon la photo. |
| 1 | Les ombres et lumières de la coloration sont évaluées séparément sur les niveaux des canaux B, G et R. Le changement de teinte HSV est arrondi à un entier. | Tournants colorés irréguliers et petits sauts pendant les transitions lentes. | Élevée pour le calcul. |
| 2 | Le flou est un mélange avec une seule image gaussienne. Son amplitude et sa netteté partagent les profils de couleur. | Faible impression de profondeur, flou uniforme et halos possibles lors de l’accentuation. | Élevée pour le calcul, moyenne pour l’apparence. |
| 3 | Dans `engine/scratches.py`, les trajectoires portent déjà des interruptions, une ombre et des éclats. Leur largeur varie par groupes de segments et leur orientation d’éclairage suit la normale de chaque trace. | Aspect de petits traits dessinés, profondeur qui varie selon l’orientation. | Élevée pour la géométrie, moyenne pour la perception. |
| 4 | Dans `engine/tears.py`, la trajectoire complète et son bord blanc apparaissent en un événement. Le morceau reçoit une translation sans rotation ni pli. | Bande blanche et glissement plat, impression limitée de papier arraché. | Élevée. |
| 5 | Les pixels de l’original sont déplacés avant que les masques de dégâts soient composés. Les ombres et fibres sont additionnées dans deux masques globaux. | Matière et image peuvent se désolidariser. Le relief manque de hiérarchie aux croisements. | Élevée pour l’ordre de composition. |
| 5 | Le grain est fixe et l’abrasion dépend surtout de la distance aux bords. Le flou ne traite pas les couleurs avec un alpha prémultiplié. | Texture peu différenciée et risques de franges autour des zones transparentes. | Élevée pour le calcul, moyenne pour les franges selon l’entrée. |

## Ordre des chantiers

### 1. Courbe de lumière et étalonnage

Remplacer l’écrêtage affine par une courbe monotone avec des transitions progressives vers les noirs et les blancs. Calculer les couleurs en float32, évaluer la séparation ombres/lumières sur une luminance commune, effectuer une rotation de teinte continue et comprimer les couleurs proches des limites du gamut avant de revenir en uint8.

Conserver les cases à cocher, les profils spontanés, la graine et les instantanés. Les profils doivent continuer à modifier visiblement le contraste, avec davantage de détail conservé dans les zones très claires et très sombres.

Validation prévue sur une rampe de gris, des couleurs saturées, des images avec alpha et la restauration d’un état. Mesurer aussi le débit avec les autres effets actifs.

### 2. Flou optique et netteté

Séparer l’ampleur du flou et l’accentuation. Ajouter des rayons distincts pour le flou de mise au point et une diffusion légère des hautes lumières. Restreindre l’accentuation aux détails utiles pour éviter les contours lumineux excessifs. Employer une marge suffisante pour obtenir le même résultat lors des exports calculés par bandes.

Valider sur des portraits, du texte, des points lumineux, des diagonales et des silhouettes transparentes. Comparer le rendu à taille égale entre aperçu et export.

### 3. Matière des rayures

Faire évoluer des trajectoires continues avec une largeur et une pression lissées. Construire séparément le creux sombre, la lèvre claire, la matière retirée et les petits débris. Employer une direction de lumière commune. Prévoir des rayures d’émulsion fines et des abrasions de papier plus larges, dont la texture suit la direction du geste.

Valider des agrandissements et une vue générale sur des surfaces claires, sombres et texturées. Vérifier que les rayures restent lisibles sans former des traits opaques répétitifs.

### 4. Papier déchiré et fragments

Faire croître les ruptures dans le temps. Définir un bord à plusieurs échelles, des fibres orientées et une épaisseur de papier. Associer les morceaux à une géométrie locale pour gérer translation, petite rotation et ombre de soulèvement. Dériver le liseré des trous du bord alpha courant.

Valider l’apparition progressive, le détachement, les croisements et la stabilité des silhouettes après un arrêt et une reprise.

### 5. Composition et validation finale

Choisir un repère de matière commun pour les pixels, les fibres et les masques déplacés. Composer les ombres, le papier et l’émulsion dans un ordre explicite. Traiter le flou et les remappages transparents avec alpha prémultiplié. Adapter le grain et l’abrasion à l’échelle d’export.

Mesurer l’aperçu Qt sur une image 1920 × 1080, avec une cible de 20 i/s ou plus. Contrôler les huit cases à cocher, la graine, les instantanés, la transparence PNG, le JPEG et l’export pleine résolution. Construire puis extraire l’archive Windows et lancer son exécutable.

## Avancement

Le premier chantier est implémenté dans `photo_decay/engine/grading.py` et intégré au compositeur. Une table couleur 3D de 33 × 33 × 33 entrées calcule la courbe, la rotation de teinte continue, le virage ombres/lumières et la compression progressive du gamut en float32. Son application interpole les couleurs avant la conversion finale en uint8. Les profils temporels restent ceux de la simulation.

Six tests de régression passent. Ils vérifient l’identité des réglages neutres, l’ordre des gris, les extrémités de la courbe, le contraste des tons moyens, les bornes du gamut, l’indépendance du découpage en bandes, le canal alpha, le gel d’un effet et la reprise déterministe d’un instantané.

Le parcours Qt a été exécuté avec chargement, lancement, arrêt, restauration, sauvegarde PNG et export d’étapes dans des chemins accentués. Sur cette machine Windows et une entrée 1920 × 1080, le débit médian Qt mesuré hors écran est de 26 i/s, avec un aperçu animé de 880 px sur le grand côté. Le calcul moteur seul a atteint environ 27 i/s à 40 secondes de dégâts, avec tous les effets actifs et une intensité de 85.

La table interpolée et la sortie 8 bits introduisent une approximation. Même une courbe continue peut fusionner certains niveaux après quantification.

### Chantiers 2 et 3 réalisés

La défocalisation, la diffusion lumineuse et la netteté possèdent maintenant un état temporel indépendant des palettes. La case des variations de couleur pilote aussi leur évolution. La lumière est diffusée en espace linéaire avec une précision de 16 bits. Les filtres larges utilisent une pyramide de convolution. Les pixels transparents sont exclus par convolution prémultipliée et normalisation. La netteté agit sur la luminance, atténue les petites différences de bruit et reste bornée par le voisinage et le gamut.

Les rayures comprennent des traces fines d’émulsion et des abrasions de papier composées de filaments. Leurs trajectoires ont une largeur effilée et une pression lissée avec des interruptions progressives. Le creux, la matière exposée et le liseré sont conservés dans des couches séparées. Le relief utilise une lumière commune venant du haut gauche. Les empreintes sont révélées progressivement, avec au plus huit trajectoires actives. Les instantanés conservent aussi les empreintes encore en cours de révélation.

Les filtres optiques interviennent avant la matière du papier. Cela permet aux rayures de rester lisibles pendant les changements de mise au point de la photographie.

Quatorze tests passent, dont les contrôles des franges sur fond transparent, du débordement de netteté, des bandes de convolution, des petites images, de la croissance des marques et de leur reprise déterministe. Le parcours Qt a couvert chargement, lancement, arrêt, annulation, rétablissement, sauvegarde JPEG et export PNG avec des chemins accentués. Le débit médian après adaptation était de 29 i/s sur une entrée bruitée 1920 × 1080 avec tous les effets et une intensité de 85. Le grand côté de l’aperçu animé est alors descendu de 880 à 560 px.

L’aperçu adapte sa taille entre 560 et 880 px selon le temps de calcul. À l’arrêt, il retrouve la définition de simulation, jusqu’à 2048 px. Les exports utilisent la définition choisie, y compris celle de l’original. Sur un export 2500 × 2101, la comparaison du calcul par bandes avec le calcul d’un seul tenant a donné un écart maximal de deux niveaux sur 255, avec un alpha identique.

Une comparaison visuelle a été effectuée sur un photomontage de paysage, ciel et fleurs fourni avec Windows, ainsi que sur des agrandissements des rayures.

### Chantiers 4 et 5 réalisés

Les déchirures suivent des trajectoires irrégulières à plusieurs échelles depuis les bords du papier. Le trait et ses fibres se révèlent progressivement. Après la découpe, le fragment se soulève par une translation et une petite rotation autour de son point d’attache. Il projette une ombre douce et peut disparaître progressivement. Les régions déjà réservées limitent les chevauchements, avec au plus douze morceaux et trois déchirures en cours de formation.

Le compositeur prépare les couleurs, les filtres optiques et la matière dans un repère commun. Il isole ensuite chaque fragment avec son image et ses marques, puis applique le champ de déplacement à l’ensemble. Les transformations et réductions d’images transparentes utilisent un alpha prémultiplié sur 16 bits. Les bords des trous sont dérivés de leur masque courant. Les marges des bandes couvrent les filtres, les rotations, les déplacements et les ombres.

Les vérifications ont aussi corrigé l’export des étapes après un retour dans l’historique, l’orientation EXIF, la gestion d’un instantané dont l’écriture échoue et la fermeture demandée pendant une opération. Les exports multiples sont préparés avant remplacement. Une panne pendant l’installation déclenche une restauration des fichiers précédents. Si le système empêche aussi cette restauration, les copies sont conservées dans le dossier de récupération indiqué par le message.

Trente et un tests automatisés passent. Ils couvrent les trajectoires en cours, les fragments tombés, la rotation, l’alpha, les couleurs cachées, les limites de l’historique, les erreurs de fichier, l’orientation EXIF, les entrées en niveaux de gris et 16 bits, le refus des images trop grandes et le retour exact à un état antérieur.

Le parcours Qt a couvert une image illisible, le chargement valide, toutes les cases décochées, l’exécution, l’arrêt, l’annulation, le rétablissement, le PNG, le JPEG, l’export d’étapes, le retour à l’original, une sauvegarde impossible et la fermeture du thread. Un second parcours a vérifié l’annulation de la fermeture, une sauvegarde refusée puis l’abandon des modifications. Après optimisation, le débit médian Qt a été mesuré à 28 i/s sur une entrée bruitée 1920 × 1080 avec tous les effets et une intensité de 85, avec un aperçu animé de 560 px. Le démarrage adapte aussi la taille de la fenêtre à la zone de travail du moniteur pour garder la barre d’état accessible.

Sur une sortie 2507 × 2105 combinant optique, rotation de fragment, déplacement et trou, le calcul par bandes et le calcul d’un seul tenant diffèrent au maximum d’un niveau sur 255 en couleurs prémultipliées. Leur alpha est identique.

La livraison Windows 1.0 utilise un exécutable unique contenant l’interpréteur et ses ressources. `build_windows.py` reconstruit cet exécutable et l’archive des sources et licences. Le contrôle visuel a porté sur un paysage avec ciel et fleurs et sur ses dégâts agrandis. La diversité des portraits, profils colorimétriques et scènes de nuit demande une évaluation artistique supplémentaire. Les constructions macOS et Linux restent à valider sur leurs systèmes.
