# Valider la lecture 7Z

## Reproduction

Utiliser un dossier de sortie vide, sur un Mac avec libarchive, uv, Python 3.12 et Docker. Seul le générateur a besoin du programme 7-Zip, ici 25.01 sous Debian 13. Il fabrique uniquement des fichiers fictifs et refuse de les écraser. Les fichiers chiffrés utilisent des sels aléatoires. Le banc exige le SHA-256 du témoin de mesure.

```sh
set -eu
mkdir -p .local/seven
docker run --rm -i -v "$PWD/.local/seven:/out" python:3.12-slim sh -ec \
  'apt-get update -qq >/dev/null && apt-get install --no-install-recommends -y 7zip=25.01+dfsg-1~deb13u2 >/dev/null && python - /out' \
  <docs/validation/fixtures/make_7z.py
bench=docs/validation/fixtures/bench_7z.py
for reader in libarchive py7zr; do
  uv run --locked --script "$bench" .local/seven/bench.7z "$reader"
done
```

## Mesure

Sur ce Mac arm64, l’archive solid LZMA2 de 3 383 994 octets regroupe 100 textes hexadécimaux de 64 000 octets sous Équipe. Chaque lecteur s’exécute dans un sous-processus 20 fois. Les deux restituent les 2 000 noms et contenus attendus sur 2 000. Le chronomètre inclut le démarrage, la lecture, l’écriture anonyme et l’attente du processus. Les comparaisons de chemins et de SHA-256, l’import réseau, PostgreSQL et l’indexation sont exclus. Le p95 correspond au 19e temps trié. Durées sensibles aux autres tests actifs. Le CPU cumule utilisateur et système sur 20 appels et la mémoire est le maximum résident des enfants.

| Lecteur | Médiane (ms) | p95 (ms) | Mio/s | CPU (s) | Pic (Kio) |
| --- | ---: | ---: | ---: | ---: | ---: |
| libarchive 3.7.4 | 228,4 | 235,9 | 28,5 | 3,58 | 21 136 |
| py7zr 1.1.4 | 296,9 | 312,7 | 18,8 | 5,12 | 45 200 |

## Choix et limites

[libarchive](https://www.libarchive.org/) sous licence BSD est déjà installée avec la chaîne OCR. Le lecteur isolé ouvre uniquement un [descripteur fourni par le serveur](https://manpages.debian.org/trixie/libarchive-dev/archive_read_open.3.en.html) et active le seul format 7-Zip. La version Debian est déclarée dans Dockerfile. Le banc avec [py7zr](https://pypi.org/project/py7zr/1.1.4/) sous LGPL-2.1-or-later conserve les entrées en mémoire et nécessite des dépendances supplémentaires. Il reste hors du service. L’image de test Linux arm64 complète mesure 268 513 435 octets avec les premières modifications contre 268 198 174 pour la révision TAR. Les changements de code et de contenu web contribuent aussi à cet écart.

Avec `tests/test_seven_zip.py`, contrôler chiffrement des noms ou des entrées, liens, collisions, dossiers parents, chemins absolus, fin de volume, rapport et empreintes. L’index doit tenir dans 8 Mio. Un CRC de fichier isolable ne condamne pas son voisin. Une structure invalide ou un bloc non récupérable peut imposer de refaire le volume. Les fichiers imbriqués ne sont jamais déployés sur leurs propres chemins. Le parcours `web/tests/archives.spec.ts` importe support.7z, écarte un homonyme et ouvre le texte de la bonne équipe. Vérifier également l’accès direct après révocation.
