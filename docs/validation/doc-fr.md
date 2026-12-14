# Contrôler un document Word binaire

## Origine et reproduction

Dans une copie du dépôt avec l’environnement Python activé, lancer `make check`. Les fichiers synthétiques de `tests/data` ne nécessitent aucune suite bureautique pendant les tests. La première commande ci-dessous sert uniquement à les reconstruire à partir de deux documents FODT et d’un RTF fictifs. LibreOfficeDev 26.8 alpha convertit les trois sources dans un profil temporaire. SHEETJS désigne le fichier autonome xlsx.full.min.js de SheetJS CE 0.20.3 (Apache 2.0) dont le script vérifie l’empreinte. Il enlève les propriétés et la miniature, puis compare les flux WordDocument, 1Table et Data octet par octet. Avec LibreOffice, ouvrir uniquement les fichiers synthétiques dans un environnement isolé et vérifier les rendus PDF avant et après nettoyage.

```sh
python -m docs.validation.fixtures.make_doc "$SHEETJS"
for file in support capture; do
  for reader in native textutil; do
    python -m docs.validation.fixtures.bench_doc "$reader" "$file"
  done
done
```

## Preuves

1. Dans `support.doc` (11 776 octets), vérifier 14 passages comprenant deux délais régionaux, l’appel INC-0427, la note de fin et quatre cellules dont B2 à 12 heures. Le texte masqué et les octets hors du texte actif restent absents. Dans `capture.doc` (20 480 octets), l’image est portée par un champ SHAPE et un enregistrement de placement. Dans `inline.doc` (18 944 octets) elle est incorporée directement. Le rendu de référence conserve « P1 sous 15 minutes » et exclut le haut et la marge droite. Sur le premier des deux fichiers illustrés, Tesseract FR/EN sur le worker arm64 a retrouvé ce texte exact dans le passage 3, partie 2. La zone ouverte mesure 1 587 × 245 pixels.
2. Avant 0058, l’envoi échouait. Après indexation, les questions de section et d’image des tests `test_word_sources` et `test_slide_capture` exigent la preuve au premier rang en français et anglais dans les modes lexical et hybride. Une autre équipe publie un délai trompeur. Vérifier son absence dans le contexte, puis les refus après révocation. Dans `word-sections.spec.ts`, vérifier les deux notes et le retour au passage. Dans `camera-scans.spec.ts`, vérifier la zone de l’image avant et après publication.
3. Dans `test_binary_word.py`, déplacer un repère de mise en forme d’un octet, altérer l’instruction de dessin ou remplacer un identifiant. Chaque anomalie doit produire `invalid_file`. Vérifier séparément le chiffrement, le dépassement de capacité et la lecture incomplète d’une pièce jointe.

## Comparaison

Mac Apple M5 Pro, macOS 27.2.1, Python 3.12. Un échauffement puis 50 lectures du même tampon avec résultat constant, hors OCR et réseau. Le lecteur natif s’exécute dans le processus Python et utilise olefile 0.47 (BSD), déjà installé. L’outil système propriétaire textutil est lancé à chaque lecture. Le temps écoulé inclut son démarrage et le CPU inclut ses processus enfants. Le pic résident concerne Python pour le premier et les enfants pour le second. Ces mesures décrivent deux modes d’utilisation distincts.

| Fichier et lecteur | CPU ms | Médiane ms | p95 ms | Pic en octets |
| --- | --- | --- | --- | --- |
| support.doc · native | 25.88 | 0.505 | 0.572 | 39 944 192 |
| support.doc · textutil | 787.34 | 48.280 | 50.607 | 7 798 784 |
| capture.doc · native | 14.68 | 0.284 | 0.345 | 39 698 432 |
| capture.doc · textutil | 776.54 | 48.215 | 49.733 | 7 831 552 |

Les deux lecteurs écartent la mention masquée et retrouvent la note. Le texte brut de textutil ne garde ni le numéro de cellule ni la zone à reconnaître. Ce programme macOS ne fait pas partie de l’application Linux. Sur arm64, l’image locale du worker avec l’interface et la documentation passe de 252 868 750 à 253 670 889 octets lors du premier contrôle illustré. Pour les fichiers complexes ou hérités, demander un export vérifié en DOCX ou PDF.

[Word (.doc) Binary File Format](https://learn.microsoft.com/openspecs/office_file_formats/ms-doc/ccd7b486-7881-484c-a137-51170af7cc22) · [Retrieving Text](https://learn.microsoft.com/en-us/openspecs/office_file_formats/ms-doc/01d5d8c4-cf9c-4ef9-80fd-439e763cfe01) · [Character Properties](https://learn.microsoft.com/en-us/openspecs/office_file_formats/ms-doc/7022285b-9621-42e9-ad4d-4e02c115ef18) · [PICFAndOfficeArtData](https://learn.microsoft.com/en-us/openspecs/office_file_formats/ms-doc/dedb7505-8cc4-4053-aa2d-431b18d4bd97) · [PlcfSpa](https://learn.microsoft.com/en-us/openspecs/office_file_formats/ms-doc/e98fe93c-d57f-4d9b-a519-30e6acbdd414) · [olefile 0.47](https://pypi.org/project/olefile/0.47/)
