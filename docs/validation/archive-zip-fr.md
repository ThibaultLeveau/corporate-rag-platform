# Reprendre et contrôler un ZIP

## Témoin et méthode

Depuis la racine du dépôt, construire l’image de test sur une machine isolée et exécuter les deux lectures séparément. Le script crée un ZIP local déterministe de 3 707 208 octets. Ses 100 fichiers texte de 64 000 octets représentent 6 400 000 octets dans le dossier Équipe. Dans chacune des 20 répétitions par lecteur, le script démarre le sous-processus du service et contrôle ensuite les 100 noms et empreintes SHA-256. Le chronomètre inclut le démarrage et l’écriture temporaire. Il exclut la fabrication et la comparaison, le réseau, la base et l’indexation.

```sh
set -eu
image=corporate-rag-archive-bench:local
docker build --tag "$image" .
for reader in legacy binary; do
  docker run --rm -i --network none --memory 384m "$image" python - "$reader" <docs/validation/fixtures/bench_archives.py
done
```

## Mesures

Dans le conteneur Linux arm64 du Mac, mémoire limitée à 384 Mio, sans réseau. Le p95 correspond à la 19e mesure triée. La mémoire est le maximum résident des processus enfants en Kio. Les autres contrôles isolés en cours peuvent influencer les durées.

| Lecteur | Médiane | p95 | Fichiers/s | Mémoire |
| --- | ---: | ---: | ---: | ---: |
| ZIP historique | 114,5 ms | 116,5 ms | 1 045,4 | 27 400 |
| ZIP binaire | 116,2 ms | 119,1 ms | 843,4 | 27 396 |

Chaque lecteur restitue 2 000 noms et contenus sur 2 000. Le débit utilise toutes les durées. Le lecteur binaire conserve les contrôles d’intégrité et permet la reprise du transfert. Il n’accélère pas ce témoin. Le coût total dépend aussi du stockage privé, des quotas et des traitements de chaque format.

## Vérification fonctionnelle

Exécuter `make check`. Avant ce changement, le manifeste d’archive binaire donne 405. Dans `tests/test_zip_binary.py`, reprendre les parties dans le désordre sur deux sessions, vérifier deux expansions simultanées et le retour à l’entrée Équipe/Délai.txt pour RELAY17. Aucun appel de génération ni d’embedding avant confirmation. Vérifier le refus après révocation et la récupération après une panne d’écriture. L’image PNG valide de plus de 8 Mio reste disponible malgré une première entrée de CRC incorrect. Les fichiers cachés restent écartés. Le ZIP imbriqué ne devient pas un lot. Le scénario navigateur couvre aussi l’échec temporaire après vérification, les doublons, les versions et la navigation dans les renvois DITA. Les fichiers de mesure sont fictifs.
