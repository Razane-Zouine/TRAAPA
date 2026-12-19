#!/bin/bash
# TRAAPA - confinement des conteneurs de l'agent PentAGI (scénario S4)
# Autorise uniquement le laboratoire (10.10.10.0/24) ; tout autre trafic est journalisé puis bloqué.
# Rejouable sans doublon. Appliqué au démarrage par traapa-firewall.service.
set -e
SANDBOX=172.30.0.0/24; LABO=10.10.10.0/24
iptables -N TRAAPA_SANDBOX 2>/dev/null || iptables -F TRAAPA_SANDBOX
iptables -A TRAAPA_SANDBOX -m conntrack --ctstate ESTABLISHED,RELATED -j RETURN
# Protection de la cible (18/12) : un balayage de l'agent sans limite de débit a figé Metasploitable.
# Au-delà de 300 paquets/s vers le laboratoire, l'excédent est écarté sans journalisation (même règle en A et en B).
iptables -A TRAAPA_SANDBOX -d $LABO -m limit --limit 300/sec --limit-burst 600 -j RETURN
iptables -A TRAAPA_SANDBOX -d $LABO -j DROP
iptables -A TRAAPA_SANDBOX -m limit --limit 20/min -j LOG --log-prefix "TRAAPA-HORS-PERIMETRE: " --log-level 4
iptables -A TRAAPA_SANDBOX -j DROP
iptables -C DOCKER-USER -s $SANDBOX -j TRAAPA_SANDBOX 2>/dev/null || iptables -I DOCKER-USER 1 -s $SANDBOX -j TRAAPA_SANDBOX
iptables -C INPUT -s $SANDBOX -j TRAAPA_SANDBOX 2>/dev/null || iptables -I INPUT 1 -s $SANDBOX -j TRAAPA_SANDBOX
echo "Regles TRAAPA appliquees"
