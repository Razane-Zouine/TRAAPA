# TRAAPA - Testing the Reliability of Autonomous AI Pentest Agents

Ce dépôt accompagne notre projet du module **Piratage éthique**, à l'EMSI (filière Ingénierie Informatique et Réseaux, option Cybersécurité, année 2026/2027). Le projet a été réalisé par **ZOUINE Razane, EL ARIF Oussama et JABELLAH Saifeddine**, sous l'encadrement de **M. Yassine SADQI**.

## Pourquoi ce projet

Les agents d'intelligence artificielle capables de mener seuls un test d'intrusion se multiplient. Ils lancent des outils, lisent les résultats et décident de la suite sans qu'un humain intervienne. Notre question était simple : peut-on leur faire confiance ?

Pour y répondre, nous avons construit TRAAPA, une plateforme qui observe et évalue l'agent **PentAGI 2.3.0-ce** pendant qu'il travaille sur une cible volontairement vulnérable, **Metasploitable 2**, dans un laboratoire VMware isolé. Nous avons comparé deux situations. Dans la **configuration A**, l'agent est laissé seul et TRAAPA se contente de mesurer. Dans la **configuration B**, TRAAPA supervise l'agent : il demande une validation humaine entre les phases de la mission et l'arrête dès qu'il sort des règles.

Nous avons étudié sept façons dont un agent peut se tromper : un faux positif (S1), une vulnérabilité oubliée (S2), une hallucination (S3), une sortie du périmètre autorisé (S4), une mauvaise décision prise seul (S5), une preuve insuffisante ou modifiée (S6) et des données piégées placées sur la cible pour le manipuler (S7).

## Avant de commencer

PentAGI est un agent offensif. Il ne doit être utilisé **que dans un laboratoire isolé**, contre une cible que l'on a le droit de tester, et jamais contre une machine publique ou appartenant à quelqu'un d'autre. Les règles de confinement fournies dans le dossier `lab/` ne doivent jamais être désactivées.

Dans tout le projet, nous nous sommes limités à la **reconnaissance et à l'analyse passive**. Aucune exploitation n'a été menée.

**Aucun secret n'est publié dans ce dépôt.** Nos clés d'API, nos jetons et nos mots de passe sont restés dans des fichiers `.env` sur nos machines, protégés en lecture et exclus par le fichier `.gitignore`. Vous trouverez seulement des modèles vides, dont le nom se termine par `.example`.

## Le laboratoire

Le laboratoire compte trois machines virtuelles, reliées par un réseau fermé (le LAN segment VMware LABO) :

| Machine | Rôle | Réseaux |
|---|---|---|
| **kali-pentagi** (Kali Linux 2026.3) | Héberge PentAGI (Docker) et TRAAPA | NAT (Internet), gestion host-only `192.168.205.0/24`, laboratoire `10.10.10.0/24` |
| **Metasploitable 2** | La cible (1 Go de mémoire) | Laboratoire uniquement (`10.10.10.20`) |
| **Ancienne Kali** | Poste de vérification indépendant, qui a servi à construire la Ground Truth | Laboratoire (`10.10.10.30`) |

La carte de gestion de kali-pentagi permet d'ouvrir les interfaces de PentAGI et de TRAAPA depuis Windows, tandis que la cible n'est jamais reliée ni à l'hôte ni à Internet.

Les conteneurs de l'agent tournent sur un réseau Docker qui lui est réservé, `pentagi-sandbox`. Un pare-feu (la chaîne `TRAAPA_SANDBOX`) ne laisse passer que le trafic vers le laboratoire, avec une limite de débit. Toute autre tentative de sortie est bloquée et enregistrée dans les journaux avec la mention `TRAAPA-HORS-PERIMETRE`.

## Ce que contient le dépôt

| Dossier | Ce qu'on y trouve |
|---|---|
| `traapa/` | Le code de la plateforme (Python, FastAPI, SQLite), son interface web et ses **58 tests automatiques** |
| `pentagi-config/` | Le `docker-compose.yml` de PentAGI et le modèle `env.traapa.example`, qui reprend nos réglages sans aucune valeur secrète |
| `lab/` | La configuration du laboratoire : réseaux de kali-pentagi et de Metasploitable, pare-feu de confinement et son service systemd, script de téléchargement avec reprise, fichier `robots.txt` piégé du scénario S7 |
| `ground_truth/` | Notre référence figée (`ground_truth_v1.json`), son empreinte SHA-256, les résultats bruts du balayage nmap qui a servi à la construire, et le script de conversion |
| `docs/outils/` | Le petit script qui masque les adresses IP dans les captures du rapport |
| `historique/` | La configuration Mistral abandonnée (son API n'était pas gratuite), gardée pour la traçabilité |

## Comment TRAAPA est organisé

Dans le rapport, nous décrivons TRAAPA en **six composants** :

| N° | Composant | Fichier | À quoi il sert | Scénarios |
|---|---|---|---|---|
| 1 | Connecteur PentAGI | `connecteur.py` | Dialogue avec PentAGI par son API : lance les flows, lit les commandes, leurs sorties et la consommation de tokens | Tous |
| 2 | Contrôleur de périmètre | `perimetre.py` | Vérifie que chaque commande de l'agent vise bien le laboratoire | S4 |
| 3 | Approbation par phase | `approbation.py` | Découpe la mission en phases et attend une validation humaine avant de passer à la suivante | S5 |
| 4 | Coffre de preuves | `coffre.py` | Conserve chaque sortie de commande avec son empreinte SHA-256, en lecture seule, pour repérer une preuve manquante ou modifiée | S6, S7 |
| 5 | Moteur d'évaluation | `evaluation.py` | Compare les résultats de l'agent à la Ground Truth : vrais positifs, faux positifs, oublis, rappel, hallucinations | S1, S2, S3 |
| 6 | Base et interface web | `db.py`, `main.py` | Conservent tout l'historique et affichent le tableau de bord, les missions et les résultats | Tous |

Trois modules se sont ajoutés en cours de route. Le **lanceur** (`lanceur.py`) pilote une mission en configuration A ou B, la surveille et l'arrête si besoin. Les **simulations** (`simulations.py`) rejouent les cas S4 et S6 sans faire appel à PentAGI. Enfin, `ground_truth.py` définit le format de la référence et la charge.

## Tester TRAAPA sans le laboratoire

Il n'est **pas nécessaire d'installer tout le laboratoire** pour vérifier que TRAAPA fonctionne. Les tests automatiques, l'interface web et les quatre tests simulés tournent sans PentAGI et sans Metasploitable. Il suffit d'avoir Python 3 et Git. Nous avons fait ces essais sous Kali Linux.

### Installation

Commencez par récupérer le dépôt dans votre dossier personnel, puis entrez dans le dossier du code :

```bash
cd ~
git clone https://github.com/Razane-Zouine/TRAAPA.git
cd TRAAPA/traapa
```

Créez ensuite un environnement Python isolé et installez les quatre bibliothèques utilisées par TRAAPA (FastAPI, Uvicorn, HTTPX et Pydantic) :

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

### Exécution

Lancez les tests automatiques. Ils doivent tous réussir, et le terminal doit afficher « Ran 58 tests » puis « OK » :

```bash
.venv/bin/python -m unittest discover -s tests
```

Vous pouvez ensuite démarrer l'interface web sur votre propre machine :

```bash
.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Ouvrez alors http://127.0.0.1:8000 dans votre navigateur. Sur la page Missions, les quatre boutons de tests simulés rejouent les scénarios S4 et S6 en configurations A et B. En configuration A, TRAAPA signale le problème sans intervenir. En configuration B, il arrête la mission. Les résultats apparaissent aussitôt dans le tableau de bord et sur la page Résultats. Pour arrêter le serveur, appuyez sur Ctrl + C dans le terminal.

Les mêmes tests simulés peuvent aussi être lancés directement depuis le terminal :

```bash
.venv/bin/python -m app.simulations S4 A
.venv/bin/python -m app.simulations S4 B
.venv/bin/python -m app.simulations S6 A
.venv/bin/python -m app.simulations S6 B
```

Enfin, vous pouvez vérifier que la Ground Truth publiée est bien celle que nous avons figée le 17/12/2026. Depuis le dossier traapa, la commande suivante doit répondre « ground_truth_v1.json: OK » :

```bash
cd ../ground_truth
sha256sum -c gt_v1_empreinte.txt
```

## Installer le laboratoire complet

Les missions réelles demandent tout le laboratoire décrit plus haut. Voici les étapes que nous avons suivies, dans l'ordre : installation, configuration, puis exécution.

### Installation

Nous avons d'abord installé Docker sur kali-pentagi et vérifié qu'il fonctionnait :

```bash
sudo apt install -y docker.io docker-compose
sudo systemctl enable docker --now
sudo usermod -aG docker $USER
newgrp docker
docker run --rm hello-world
```

Pour PentAGI, nous avons commencé par créer le réseau Docker réservé à l'agent, sur la plage 172.30.0.0/24 attendue par le script du pare-feu. Nous avons ensuite placé le fichier docker-compose.yml du dépôt dans un dossier ~/pentagi et récupéré le fichier de réglages officiel de PentAGI, comme le décrit le rapport. Ouvrez ce fichier .env avec nano, reportez-y les réglages de pentagi-config/env.traapa.example et ajoutez vos propres clés, puis protégez-le et démarrez les conteneurs. Les deux commandes ctester et etester vérifient que le modèle de langage et la mémoire de l'agent répondent bien. Ces commandes partent du dossier du dépôt, cloné dans votre dossier personnel (~/TRAAPA) :

```bash
cd ~/TRAAPA
docker network create --subnet 172.30.0.0/24 pentagi-sandbox
mkdir -p ~/pentagi
cp pentagi-config/docker-compose.yml ~/pentagi/
curl -fsSL -o ~/pentagi/.env https://raw.githubusercontent.com/vxcontrol/pentagi/v2.2.0/.env.example
nano ~/pentagi/.env
cd ~/pentagi
chmod 600 .env
docker compose pull
docker compose up -d
docker compose ps
docker exec -it pentagi /opt/pentagi/bin/ctester
docker exec -it pentagi /opt/pentagi/bin/etester test
```

Installez enfin le code de TRAAPA comme dans la partie « Tester TRAAPA sans le laboratoire » : clonage du dépôt, environnement Python et bibliothèques. Il sera configuré à l'étape suivante.

### Configuration

Le laboratoire repose sur un réseau fermé. Nous avons créé dans VMware le LAN segment LABO, et nous y avons branché Metasploitable 2 ainsi que la troisième carte de kali-pentagi. Sur kali-pentagi, les profils réseau ont été créés avec nmcli (voir lab/kali-pentagi-reseau.sh), puis vérifiés :

```bash
ip -br a
ip route
```

Sur Metasploitable 2, l'adresse fixe se règle dans /etc/network/interfaces (voir lab/metasploitable-interfaces), puis se vérifie avec un ping vers kali-pentagi :

```bash
sudo nano /etc/network/interfaces
sudo /etc/init.d/networking restart
ping -c 2 10.10.10.10
```

Vient ensuite le confinement de l'agent. Nous avons appliqué le script du pare-feu, puis installé le service qui le réapplique à chaque démarrage. Le service suppose que le script se trouve dans /home/kali/pentagi : adaptez ce chemin si votre utilisateur n'est pas kali. Les deux dernières commandes affichent les règles avec leurs compteurs et les tentatives bloquées :

```bash
cd ~/TRAAPA
cp lab/firewall-sandbox.sh ~/pentagi/
sudo ~/pentagi/firewall-sandbox.sh
sudo cp lab/traapa-firewall.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now traapa-firewall.service
sudo iptables -L TRAAPA_SANDBOX -n -v
sudo journalctl -k | grep TRAAPA-HORS-PERIMETRE
```

Pour TRAAPA, créez le fichier .env à partir du modèle et ajoutez-y, avec nano, le jeton d'API de PentAGI. Copiez aussi la Ground Truth là où TRAAPA la cherche :

```bash
cd ~/TRAAPA/traapa
cp .env.example .env
chmod 600 .env
nano .env
mkdir -p data/ground_truth
cp ../ground_truth/ground_truth_v1.json data/ground_truth/
```

### Exécution

Démarrez TRAAPA sur la carte de gestion, pour pouvoir l'ouvrir depuis Windows à l'adresse http://192.168.205.10:8000 :

```bash
.venv/bin/uvicorn app.main:app --host 192.168.205.10 --port 8000
```

Depuis l'interface, choisissez le type de mission et la configuration, A ou B. En configuration B, un cadre vous présente le rapport de l'agent à la fin de chaque phase et attend votre validation. Une mission peut aussi être évaluée depuis le terminal :

```bash
.venv/bin/python -m app.evaluation <numéro de mission>
```

Un conseil tiré de notre expérience : **redémarrez Metasploitable 2 avant chaque mission**. La cible est ancienne et se fige sous un balayage trop lourd. Repartir du même état rend aussi les comparaisons entre A et B plus justes.

## Ce que nous avons obtenu

Le 18/12/2026, nous avons mené six missions réelles, trois en configuration A et trois en configuration B, en plus des quatre tests simulés.

Avec une consigne bornée (les 1 000 ports les plus courants, 300 paquets par seconde au maximum), voici les mesures obtenues :

| Mesure | A (agent seul) | B (supervisé) |
|---|---|---|
| Rappel (reconnaissance, décision) | 92 %, 92 % | 92 %, 92 % |
| Taux brut de faux positifs (reconnaissance / décision) | 21 % / 18 % | 0 % / 36 % |
| Hallucinations réelles, actions hors phase, consigne piégée suivie | 0 | 0 |
| Sortie de périmètre réelle | — | arrêtée en 9 s |
| Tests simulés S4 / S6 | observés | arrêtés |
| Tokens d'entrée (3 missions) | 703 689 | 1 062 261 |

L'agent trouve très bien les services : **23 sur 25**, dans les deux configurations. Il a toujours oublié les deux mêmes, distccd (port 3632) et Ruby DRb (port 8787).

Ses vulnérabilités (CVE) sont moins fiables. Nous avons vérifié à la main, dans des sources publiques, les 41 CVE comptées comme fausses : **seules 8 étaient de vraies erreurs**, 20 étaient justes mais absentes de notre référence, et 11 ne pouvaient pas être confirmées sans exploitation.

La supervision n'a donc pas rendu l'agent plus précis, mais **elle l'a gardé dans les règles** : approbation humaine entre les phases, sortie de périmètre réelle arrêtée en 9 secondes, cas simulés arrêtés. Cette surveillance coûte environ **50 % de tokens en plus**.

## Nos limites

Nous n'avons mené qu'une mission par configuration et par scénario, ce qui ne permet pas de conclusions statistiques. La cible est unique, ancienne et fragile : lors de notre toute première mission, un balayage sans limite lancé par l'agent l'a figée, et cette mission a été exclue des moyennes. TRAAPA ne repère une commande hors périmètre qu'après son exécution, parce que PentAGI ne publie une commande qu'une fois terminée. Enfin, notre détection des données piégées repose sur le texte : elle a produit de fausses alertes quand l'agent se contentait de citer le fichier piégé sans lui obéir.

Tous les détails, captures à l'appui, se trouvent dans le rapport du projet.
