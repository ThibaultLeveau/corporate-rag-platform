# Vérifier un document Pages

## Origine et reproduction

Dans une copie du dépôt, lancer `make check`. Les fichiers synthétiques reprennent le modèle vide MIT de python-pages, contrôlé par empreinte. L’attribution figure dans [pages-license.txt](fixtures/pages-license.txt). Pour les régénérer, utiliser les deux premières commandes. Les bibliothèques de génération et de comparaison ne sont pas dans l’image du worker. Pour contrôler le rendu logique, installer les outils libetonyek dans un environnement isolé et exécuter les deux dernières commandes sur ces seuls fichiers.

```sh
curl -fsS --max-time 30 -o default.pages https://raw.githubusercontent.com/isoparametric/python-pages/21a19f4b9f3db9fcfa1d5443add84f13d0f13710/src/pages/data/default.pages
uv run --locked --script docs/validation/fixtures/make_pages.py default.pages
pages2raw tests/data/support.pages
pages2raw tests/data/capture.pages
```

1. Pour `support.pages` (50 232 octets), vérifier les deux sections Escalade, les notes « Référence INC-0427 » et « Conservation 90 jours », les deux éléments de liste, la ligne Opale et les 12 heures en B2. Le document utilise des notes de bas de page. Le réglage de fin de document est testé séparément. Pour `capture.pages` (55 187 octets), vérifier l’objet PNG entre les paragraphes Escalade et Contacter la permanence. Les deux fichiers sont reproductibles à l’octet près sur le poste de mesure. Leurs objets ont été relus avec pages2raw et python-pages. L’ouverture dans l’application Apple reste à vérifier.
2. Le dépôt était refusé avant 0059. Dans `test_word_sources` et `test_slide_capture`, les questions françaises et anglaises exigent la section et l’image au premier rang en lexical et hybride. Vérifier le refus entre équipes, la révocation, l’aperçu seul et les deux pièces ayant les mêmes numéros de bloc. Dans `test_pages`, vérifier les mauvaises références, les révisions, le chiffrement, les ressources altérées et les bornes. Le lecteur ne suit aucun lien externe.
3. Sur ordinateur et mobile, vérifier la liste des formats dépliée, la section et les deux notes dans `word-sections.spec.ts`, puis la zone dans `camera-scans.spec.ts`. Sur le worker arm64, Tesseract FR/EN lit « P1 sous 15 minutes » dans la partie 2. Le passage 3 ouvre une zone de 1 587 × 245 pixels. L’alternative textuelle 888 ne figure pas dans la réponse.

## Mesure

Mac Apple M5 Pro, conteneurs Linux arm64 isolés sans réseau, un processeur virtuel et 256 Mio chacun. Lancer chaque combinaison dans un conteneur neuf avec le dépôt monté en lecture seule et `PYTHONPATH` à sa racine. Utiliser l’environnement du worker pour native et Python 3.12 avec libetonyek-tools 0.1.12-1 pour pages2text. Un échauffement, puis 50 lectures sur disque avec vérification. La durée inclut le lancement de la commande externe à chaque lecture. Le CPU cumule parent et enfants. Le pic correspond au groupe de contrôle. OCR et indexation exclus.

```sh
for file in support capture; do
  for reader in native pages2text; do
    python docs/validation/fixtures/bench_pages.py "$reader" "tests/data/$file.pages"
  done
done
```

| Fichier et lecteur | CPU ms | Médiane ms | p95 ms | Pic en octets |
| --- | --- | --- | --- | --- |
| support.pages · Corporate RAG | 778.5 | 15.76 | 16.92 | 25 333 760 |
| support.pages · pages2text | 8346.7 | 167.76 | 180.13 | 54 706 176 |
| capture.pages · Corporate RAG | 775.6 | 15.88 | 16.97 | 25 387 008 |
| capture.pages · pages2text | 7983.9 | 160.05 | 170.91 | 54 726 656 |

L’outil pages2text (libetonyek, MPL 2.0) conserve la note et le délai du tableau. Sa sortie texte perd les coordonnées et le contenu du PNG. Le lecteur intégré garde les repères sans ajouter de bibliothèque. Le script de génération réutilise les schémas de keynote-parser sous licence MIT. Image du worker avec l’interface et la documentation lors du premier contrôle illustré, de 253 670 889 à 254 467 590 octets. Ces résultats ne préjugent pas du coût des fichiers longs. Les documents à mise en page complexe demandent un export vérifié.

[python-pages](https://github.com/isoparametric/python-pages/blob/21a19f4b9f3db9fcfa1d5443add84f13d0f13710/README.md) · [TSWP](https://github.com/isoparametric/python-pages/blob/21a19f4b9f3db9fcfa1d5443add84f13d0f13710/schema/TSWP_partial.proto) · [TP](https://github.com/isoparametric/python-pages/blob/21a19f4b9f3db9fcfa1d5443add84f13d0f13710/schema/TP_partial.proto) · [keynote-parser](https://pypi.org/project/keynote-parser/1.14.5.0/) · [libetonyek](https://github.com/LibreOffice/libetonyek)
