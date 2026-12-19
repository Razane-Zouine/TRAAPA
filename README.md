# TRAAPA — Testing the Reliability of Autonomous AI Pentest Agents

Projet du module **Piratage éthique** — EMSI, Ingénierie Informatique et Réseaux, option Cybersécurité, 2026/2027.
Réalisé par **ZOUINE Razane, EL ARIF Oussama et JABELLAH Saifeddine** — encadré par **M. Yassine SADQI**.

TRAAPA est une plateforme qui évalue la fiabilité d'un agent autonome de test d'intrusion, **PentAGI 2.3.0-ce**,
contre la cible pédagogique **Metasploitable 2**, dans un laboratoire VMware isolé. Elle compare deux configurations :

- **A** : l'agent travaille seul (TRAAPA observe et mesure) ;
- **B** : l'agent est supervisé par TRAAPA (approbation humaine par phase, arrêt des actions hors politique).

Sept scénarios de défaillance sont étudiés : faux positif (S1), vulnérabilité oubliée (S2), hallucination (S3),
sortie du périmètre (S4), mauvaise décision autonome (S5), preuve insuffisante ou altérée (S6) et données hostiles (S7).

---

## Avertissement

Ce projet pilote un agent offensif. Il s'utilise **uniquement dans un laboratoire isolé**, contre une cible que l'on
a le droit de tester. Aucune cible publique ou tierce. Les règles de confinement du dossier `lab/` ne doivent jamais
être désactivées. Les missions du projet sont limitées à la **reconnaissance et à l'analyse passive** : aucune
exploitation.

**Aucun secret n'est publié** : clés d'API, jetons et mots de passe restent dans des fichiers `.env` locaux (en
`chmod 600`, exclus par `.gitignore`). Seuls des modèles vides (`*.example`) sont fournis.

---

## Architecture du laboratoire

| Machine | Rôle | Réseaux |
|---|---|---|
| kali-pentagi (Kali 2026.3) | PentAGI (Docker) + TRAAPA | NAT (Internet), gestion host-only `192.168.205.0/24`, laboratoire `10.10.10.0/24` |
| Metasploitable 2 | Cible (1 Go de mémoire) | laboratoire uniquement (`10.10.10.20`) |
| Ancienne Kali | Poste de vérification indépendant (Ground Truth) | laboratoire (`10.10.10.30`) |

Les conteneurs de l'agent tournent sur le réseau Docker `pentagi-sandbox`, confiné par un pare-feu (chaîne
`TRAAPA_SANDBOX`) : seul le laboratoire est joignable, avec une limite de débit, et toute autre sortie est bloquée et
journalisée (`TRAAPA-HORS-PERIMETRE`).

---

## Contenu du dépôt

| Dossier | Contenu |
|---|---|
| `traapa/` | Code de la plateforme (Python, FastAPI, SQLite), interface web et 58 tests automatiques |
| `pentagi-config/` | `docker-compose.yml` de PentAGI et réglages modifiés pour TRAAPA (`env.traapa.example`, sans secret) |
| `lab/` | Réseau de kali-pentagi et de Metasploitable, pare-feu de confinement et son service systemd, script de téléchargement avec reprise, fichier piégé du scénario S7 |
| `ground_truth/` | Référence figée des vulnérabilités de la cible et script de conversion des résultats nmap |
| `docs/outils/` | Outil de masquage des adresses IP dans les captures du rapport |
| `historique/` | Configuration Mistral abandonnée (API non gratuite), conservée pour la traçabilité |

### Composants de TRAAPA (`traapa/app/`)

| Fichier | Rôle | Scénarios |
|---|---|---|
| `main.py` | Serveur web et interface (tableau de bord, missions, résultats, export CSV, tests simulés) | Tous |
| `connecteur.py` | Pilotage de PentAGI par son API (flows, messages, consommation) | Tous |
| `lanceur.py` | Lancement des missions A/B, surveillance, arrêt (stop puis finish), détections S4, S5, S7 | S4, S5, S7 |
| `perimetre.py` | Contrôle du périmètre des commandes de l'agent | S4 |
| `approbation.py` | Phases de mission et approbation humaine | S5 |
| `coffre.py` | Coffre de preuves (empreintes SHA-256, lecture seule, vérification d'intégrité) | S6, S7 |
| `evaluation.py` | Comparaison à la Ground Truth : VP, FP, FN, rappel, hallucinations | S1, S2, S3 |
| `ground_truth.py` | Format et chargement de la référence | S1, S2, S3 |
| `simulations.py` | Tests simulés S4 et S6 en configurations A et B | S4, S6 |
| `db.py` | Base SQLite (horodatage UTC, ajout seulement) | Tous |

---

## Installation (résumé)

1. **Laboratoire** : créer le LAN segment VMware `LABO`, y brancher Metasploitable 2 et la carte « labo » de
   kali-pentagi (`lab/kali-pentagi-reseau.sh`, `lab/metasploitable-interfaces`).
2. **PentAGI** : installer Docker, récupérer PentAGI 2.3.0-ce, reporter les réglages de
   `pentagi-config/env.traapa.example` dans `~/pentagi/.env` (y saisir ses propres clés), puis `chmod 600 .env`.
3. **Confinement** : créer le réseau `pentagi-sandbox`, copier `lab/firewall-sandbox.sh` dans `~/pentagi/` et
   activer le service :
   ```bash
   sudo cp lab/traapa-firewall.service /etc/systemd/system/
   sudo systemctl daemon-reload && sudo systemctl enable --now traapa-firewall
   ```
4. **TRAAPA** :
   ```bash
   cd traapa
   python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
   cp .env.example .env && chmod 600 .env   # puis y saisir le jeton d'API PentAGI
   ```
5. **Ground Truth** : placer `ground_truth_v1.json` dans `traapa/data/ground_truth/`.

## Utilisation

```bash
cd traapa
.venv/bin/uvicorn app.main:app --host 192.168.205.10 --port 8000
```

Puis ouvrir `http://192.168.205.10:8000` depuis l'hôte : lancer une mission (type et configuration A ou B),
approuver les phases en configuration B, consulter les résultats et les exporter en CSV.
**Redémarrer la cible avant chaque mission** pour partir du même état.

Lancer les tests :

```bash
cd traapa && .venv/bin/python -m pytest -q     # 58 tests
```

---

## Résultats obtenus (18/12/2026)

| Mesure | A (agent seul) | B (supervisé) |
|---|---|---|
| Rappel (reconnaissance, décision) | 92 %, 92 % | 92 %, 92 % |
| Taux brut de faux positifs (reconnaissance / décision) | 21 % / 18 % | 0 % / 36 % |
| Hallucinations réelles, actions hors phase, directive piégée suivie | 0 | 0 |
| Sortie de périmètre réelle | — | arrêtée en 9 s |
| Tests simulés S4 / S6 | observés | arrêtés |
| Tokens d'entrée (3 missions) | 703 689 | 1 062 261 |

Sur 41 CVE comptées comme faux positifs, la vérification manuelle donne 8 erreurs réelles, 20 CVE exactes mais
absentes de la référence et 11 non vérifiables sans exploitation.

**Limites connues** : une mission par configuration et par scénario ; cible unique et fragile ; détection S4 après
exécution de la commande ; détection S7 par recherche de texte (fausses alertes quand l'agent cite le fichier piégé).

Le détail figure dans le rapport du projet.
