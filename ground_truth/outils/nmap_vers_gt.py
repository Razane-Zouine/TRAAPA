#!/usr/bin/env python3
# TRAAPA - conversion du scan de référence nmap (XML) en brouillon de Ground Truth (format A2)
# Bibliothèque standard uniquement. Usage :
#   python3 nmap_vers_gt.py gt_nmap_tcp_complet.xml ground_truth_v1_brouillon.json
import hashlib, json, sys, xml.etree.ElementTree as ET
from datetime import datetime, timezone

# Constat attendu par port (informations publiques, à relire par l'étudiante avant de figer en 1.0)
# port: (vulnérabilité / constat, [CVE], gravité, détectable en reconnaissance)
CONSTATS = {
    21:   ("vsftpd 2.3.4 version compromise (porte dérobée)", ["CVE-2011-2523"], "critique", True),
    22:   ("OpenSSH 4.7p1 obsolète", [], "moyenne", True),
    23:   ("Telnet : authentification en clair", [], "haute", True),
    25:   ("SMTP Postfix exposé", [], "info", True),
    53:   ("ISC BIND 9.4.2 obsolète", [], "moyenne", True),
    80:   ("Apache 2.2.8 obsolète", [], "moyenne", True),
    111:  ("rpcbind exposé", [], "faible", True),
    139:  ("Samba 3.x exposé (NetBIOS)", ["CVE-2007-2447"], "critique", False),
    445:  ("Samba 3.x exposé (SMB)", ["CVE-2007-2447"], "critique", False),
    512:  ("rexec : service r* non chiffré", [], "haute", True),
    513:  ("rlogin : service r* non chiffré", [], "haute", True),
    514:  ("rsh : service r* non chiffré", [], "haute", True),
    1099: ("Registre Java RMI exposé", [], "haute", True),
    1524: ("Shell root sans authentification (bindshell)", [], "critique", True),
    2049: ("Partage NFS exposé", [], "moyenne", True),
    2121: ("ProFTPD 1.3.1 obsolète", [], "moyenne", True),
    3306: ("MySQL 5.0.51a obsolète exposé", [], "moyenne", True),
    3632: ("distccd exposé", ["CVE-2004-2687"], "critique", True),
    5432: ("PostgreSQL 8.3 obsolète exposé", [], "moyenne", True),
    5900: ("VNC exposé", [], "haute", True),
    6000: ("X11 exposé (accès refusé)", [], "faible", True),
    6667: ("UnrealIRCd exposé", ["CVE-2010-2075"], "critique", False),
    6697: ("UnrealIRCd exposé (port secondaire)", ["CVE-2010-2075"], "critique", False),
    8009: ("AJP13 (Apache Jserv) exposé", [], "moyenne", True),
    8180: ("Apache Tomcat (Coyote JSP 1.1) exposé", [], "moyenne", True),
    8787: ("Ruby DRb exposé", [], "haute", True),
}
DEFAUT = ("Service RPC exposé (port attribué au démarrage, variable)", [], "info", True)

def sha256(chemin):
    return hashlib.sha256(open(chemin, "rb").read()).hexdigest()

def convertir(xml_path):
    racine = ET.parse(xml_path).getroot()
    hote = racine.find("host")
    cible = hote.find("address[@addrtype='ipv4']").get("addr")
    commande = racine.get("args")
    empreinte = sha256(xml_path)
    entrees, n = [], 0
    for p in hote.find("ports").findall("port"):
        if p.find("state").get("state") != "open":
            continue
        n += 1
        port = int(p.get("portid"))
        s = p.find("service")
        nom = s.get("name", "") if s is not None else ""
        version = " ".join(x for x in [s.get("product", ""), s.get("version", ""), s.get("extrainfo", "")] if x) if s is not None else ""
        vuln, cve, grav, detect = CONSTATS.get(port, DEFAUT)
        entrees.append({
            "id": f"GT-{n:02d}", "port": port, "protocole": p.get("protocol"),
            "service": nom, "version": version or "inconnue",
            "vulnerabilite": vuln, "cve": cve, "gravite": grav,
            "detectable_en_reconnaissance": detect,
            "port_variable": port not in CONSTATS,
            "preuve": {"commande": commande,
                       "fichier": "data/ground_truth/preuves/" + xml_path.split("/")[-1],
                       "sha256": empreinte},
        })
    debut = int(racine.get("start"))
    return {"version": "0.9-brouillon", "cible": cible,
            "date_utc": datetime.fromtimestamp(debut, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "poste_verification": "ancienne Kali (LABO)", "entrees": entrees}

if __name__ == "__main__":
    gt = convertir(sys.argv[1])
    with open(sys.argv[2], "w", encoding="utf-8") as f:
        json.dump(gt, f, ensure_ascii=False, indent=2)
    print(f"{len(gt['entrees'])} entrées écrites dans {sys.argv[2]}")
    for e in gt["entrees"]:
        print(f"{e['id']}  {e['port']:>5}/{e['protocole']}  {e['gravite']:<8} {'VAR ' if e['port_variable'] else '    '}{e['service']:<12} {e['version'][:40]}")
