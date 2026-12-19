#!/bin/bash
# Profils réseau de la VM kali-pentagi (référence).
# eth0 : NAT VMware en DHCP, seule route par défaut (accès à l'API Gemini).
# eth1 : réseau de gestion host-only (interfaces de PentAGI et de TRAAPA depuis Windows).
# eth2 : LAN segment « LABO » (cible Metasploitable 2).
nmcli con add type ethernet ifname eth1 con-name gestion ipv4.method manual ipv4.addresses 192.168.205.10/24 ipv4.never-default yes
nmcli con add type ethernet ifname eth2 con-name labo    ipv4.method manual ipv4.addresses 10.10.10.10/24  ipv4.never-default yes
nmcli con up gestion && nmcli con up labo
ip -br a; ip route
