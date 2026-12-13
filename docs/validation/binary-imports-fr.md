# Import de 100 fichiers et continuité du chat

## Reproduire sur une machine de test

Après `make install`, exécutez `make measure-imports` avec Docker Compose, les ports locaux 55484 et 18521 libres, et les compteurs cgroup v2 disponibles dans les conteneurs. Attendez la suppression des volumes de test entre deux exécutions. La commande démarre une pile vierge, prépare deux organisations fictives et mesure le chemin HTTP sur la boucle locale. Elle n’utilise aucun compte installé. N’exécutez pas cette charge sur un service en production.

Le 13 décembre 2026, trois essais sur un Mac Apple M5 Pro, 64 Gio, avec Docker arm64, 4 processeurs virtuels et 8 308 359 168 octets de mémoire virtuelle disponibles pour la VM. Un worker, PostgreSQL avec pgvector, extracteurs réels, Tesseract français au seuil de 60 et modèles déterministes. Génération et embeddings distants, relais HTTPS et transfert WAN exclus.

## Résultats

Chaque lot contient 52 947 409 octets répartis sur 15 extensions. Le PDF de 52 920 883 octets contient une image RVB de 4 200 × 4 200 et du texte. Les autres fichiers comprennent un PNG, des présentations, des tableurs, des messages et de petits textes structurés. Les trois transferts ont repris après déconnexion à 18 Mio. Chacun a envoyé exactement 150 parties avec au plus trois requêtes simultanées. Le serveur a vérifié les empreintes avant confirmation. Aucun document n’était visible avant cette étape. Les deux fichiers « Notice » ont nécessité une copie indépendante. Les trois lots ont abouti à 100 documents distincts publiés, sans doublon sur répétition des opérations 1 et 100. Le SHA-256 du PDF téléchargé correspond à celui du fichier initial.

| Essai | Dépôt (s) | Confirmation (s) | Publication totale (s) | Fichiers/min | Réponse p50 / p95 (ms) | Pic mémoire API / worker / base (Mio) | CPU API / worker / base (s) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 2,239 | 1,367 | 59,805 | 100,33 | 14,9 / 19,3 | 179,4 / 181,3 / 135,4 | 6,86 / 58,06 / 3,18 |
| 2 | 2,455 | 1,131 | 60,807 | 98,67 | 13,6 / 20,6 | 176,4 / 181,1 / 137,4 | 7,20 / 58,80 / 3,28 |
| 3 | 2,192 | 1,211 | 59,589 | 100,69 | 13,8 / 21,5 | 176,6 / 181,3 / 136,3 | 6,83 / 57,97 / 3,21 |

La durée totale inclut manifeste, dépôt, confirmation et attente du dernier traitement, avec interrogation toutes les 500 ms. Elle exclut la préparation des fichiers et le contrôle final de téléchargement. Les pics `memory.peak` et le temps CPU `usage_usec` sont cumulés par conteneur depuis son démarrage. Les pics ne sont pas forcément simultanés. Le client et la VM hôte sont exclus. L’autre organisation a posé 15 questions par essai, espacées d’au moins 4,2 s. Les 45 réponses indiquent 27 minutes et chaque citation ouverte appartient au document attendu. Le p95 au rang supérieur est le maximum sur ces petits échantillons. La latence exclut l’ouverture de la citation.

## Décider des limites

Les parties de 1 Mio et la concurrence de trois suffisent à alimenter le worker sur cette machine. Le temps de calcul du worker domine celui du transfert. Gardez un worker pour ce profil. Le test relève la limite par fichier à 64 Mio uniquement pour l’organisation d’import. Le plafond initial reste à 8 Mio pour préserver les installations existantes, 250 fichiers, 256 Mio par lot et 5 120 Mio de stockage par organisation. Les fichiers autres que PDF et images et le chemin historique restent limités à 8 Mio.

Ces essais ne valident ni la capacité maximale, ni les performances du VPS, ni un lot entier de scans lourds. Avant de relever la limite, reproduisez la mesure sur une machine de test comparable au VPS, puis avec des fichiers représentatifs et les modèles autorisés. Contrôlez mémoire, CPU, espace libre du volume privé, file d’attente, latence du chat et erreurs du relais. Conservez une marge pour le système, les modèles et les sauvegardes. Réduisez les plafonds si la file ne se résorbe pas ou si les temps dépassent votre objectif.
