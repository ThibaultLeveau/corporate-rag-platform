# Lecture TAR et Gzip

## Méthode

Depuis la racine, sur une machine isolée, comparer les lecteurs sur la même entrée fictive. Le script fabrique 100 fichiers texte de 64 000 octets en PAX sous Équipe. TAR.GZ et TGZ désignent le même flux. Le GZ individuel regroupe les 6 400 000 octets dans un seul texte. La référence lit uniquement ces données de confiance avec tarfile ou gzip. Le lecteur isolé vérifie en outre les bornes, chemins, fins de flux et types. Chaque appel transmet les données par fichier temporaire anonyme. Contrôler tous les noms et SHA-256 hors chronomètre.

```sh
set -eu
image=corporate-rag-archive-bench:local
docker build --tag "$image" .
for kind in tar tar.gz tgz gz; do
  for reader in baseline binary; do
    docker run --rm -i --network none --memory 384m "$image" python - "$kind" "$reader" <docs/validation/fixtures/bench_tar.py
  done
done
```

## Mesures

Sur Mac avec conteneur Linux arm64 limité à 384 Mio sans réseau, chaque ligne représente 20 sous-processus. Temps muraux mesurés côté parent incluant démarrage, lecture, écriture et attente de fin de processus avec délai maximal. Le p95 est le 19e temps trié. Le débit utilise toutes les durées. Le maximum résident du processus enfant peut inclure la mémoire héritée du banc. D’autres tests isolés tournaient sur le Mac. Les chiffres excluent réseau, base et indexation.

| Format | Lecteur | Octets reçus | Médiane (ms) | p95 (ms) | Mio/s | Pic (Kio) |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| TAR | Standard | 6563840 | 49,0 | 66,1 | 124,5 | 34964 |
| TAR | Isolé | 6563840 | 115,9 | 118,3 | 53,6 | 35016 |
| TAR.GZ | Standard | 3668746 | 65,9 | 114,7 | 86,2 | 41832 |
| TAR.GZ | Isolé | 3668746 | 116,1 | 119,2 | 51,4 | 41708 |
| TGZ | Standard | 3668746 | 65,6 | 67,7 | 92,9 | 41932 |
| TGZ | Isolé | 3668746 | 115,6 | 120,9 | 51,4 | 41928 |
| GZ | Standard | 3644945 | 65,7 | 69,8 | 92,2 | 39888 |
| GZ | Isolé | 3644945 | 115,8 | 117,2 | 52,7 | 39896 |

## Décision

Les deux lecteurs restituent chacun 6 020 entrées sur 6 020. L’isolation et les contrôles ont un coût visible. La lecture standard sans limites est réservée au témoin. Le service utilise tarfile et zlib déjà fournis par Python 3.12. Aucune nouvelle bibliothèque ni couche système. Le nom d’un GZ seul vient du nom du dépôt sans .gz. Le serveur refuse liens, fichiers creux, troncature, flux concaténés et ambiguïtés de chemin. Les erreurs de signature d’un document sont isolées. Une erreur de conteneur ou de CRC Gzip rend l’ensemble inutilisable. Le TAR brut ne fournit pas de somme de contrôle du contenu de ses fichiers. Vérifier l’empreinte au transfert et consulter les diagnostics par entrée.

Les tests `tests/test_tar_gzip.py` contrôlent les refus, la reprise, le contenu avant et après publication, le téléchargement et la révocation. `web/tests/archives.spec.ts` vérifie le dépôt et la source en français et anglais sur les deux tailles d’écran.
