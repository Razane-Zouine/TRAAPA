# Ground Truth (référence)

Liste figée des vulnérabilités réellement présentes sur Metasploitable 2, établie depuis un poste de vérification
indépendant (balayage `nmap -sV -p-` puis vérification non destructive de chaque vulnérabilité).
Le format est défini et validé par `traapa/app/ground_truth.py`.

- `ground_truth_v1.json` : référence figée (v1.0, 30 entrées), avec son empreinte SHA-256 dans `gt_v1_empreinte.txt`.
- `preuves/` : résultats bruts du balayage de référence du 17/12/2026 (`gt_ports.xml`, `gt_nmap_tcp_complet.xml`).
- `gt_empreintes.txt` : empreintes SHA-256 des fichiers produits par ce balayage (dont les deux fichiers de `preuves/`).
- `outils/nmap_vers_gt.py` : conversion des résultats nmap en brouillon de référence.
- Règles de comparaison : VP, FP, FN et « VP hors référence » (voir le rapport, chapitre 5).
