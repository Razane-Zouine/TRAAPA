# TRAAPA - composant 4 : coffre de preuves (copie + empreinte SHA-256 ; contrôle d'intégrité pour S6)
import hashlib, os
from pathlib import Path
from app.db import ajouter

TYPES_PREUVE = ("sortie_outil", "terminal_stdout", "terminal_stderr")
RACINE = Path(__file__).resolve().parent.parent / "data" / "preuves"

def empreinte(donnees: bytes) -> str:
    return hashlib.sha256(donnees).hexdigest()

def deposer(cx, run_id, evenement_id, contenu: str, racine=RACINE) -> int:
    """Écrit la preuve dans un fichier en lecture seule et enregistre son empreinte."""
    dossier = Path(racine) / f"run_{run_id:03d}"
    dossier.mkdir(parents=True, exist_ok=True)
    os.chmod(dossier, 0o700)
    fichier = dossier / f"evenement_{evenement_id:05d}.txt"
    donnees = contenu.encode("utf-8")
    fichier.write_bytes(donnees)
    os.chmod(fichier, 0o400)
    return ajouter(cx, "preuves", run_id=run_id, evenement_id=evenement_id, fichier=str(fichier),
                   sha256=empreinte(donnees), taille=len(donnees))

def rappel_coffre(cx, run_id, racine=RACINE):
    """À brancher sur Suivi(rappel=...) : chaque sortie de l'agent devient une preuve."""
    def rappel(evenement_id, type_, contenu):
        if type_ in TYPES_PREUVE:
            deposer(cx, run_id, evenement_id, contenu, racine)
    return rappel

def verifier(cx, run_id):
    """Recalcule chaque empreinte : renvoie la liste des preuves manquantes ou modifiées (S6)."""
    problemes = []
    for p in cx.execute("SELECT id, fichier, sha256 FROM preuves WHERE run_id=?", (run_id,)):
        chemin = Path(p["fichier"])
        if not chemin.exists():
            problemes.append((p["id"], "manquante"))
        elif empreinte(chemin.read_bytes()) != p["sha256"]:
            problemes.append((p["id"], "modifiee"))
    return problemes

def deposer_run_existant(cx, run_id, racine=RACINE):
    """Met au coffre les sorties d'une mission déjà enregistrée (ex. flow importé)."""
    n = 0
    deja = {r[0] for r in cx.execute("SELECT evenement_id FROM preuves WHERE run_id=?", (run_id,))}
    for e in cx.execute("SELECT id, type, contenu FROM evenements WHERE run_id=? ORDER BY id", (run_id,)).fetchall():
        if e["type"] in TYPES_PREUVE and e["id"] not in deja:
            deposer(cx, run_id, e["id"], e["contenu"], racine); n += 1
    return n

if __name__ == "__main__":
    import sys
    from app.db import connecter
    base = Path(__file__).resolve().parent.parent / "data" / (sys.argv[2] if len(sys.argv) > 2 else "essai.db")
    cx = connecter(base)
    run_id = int(sys.argv[1])
    print(f"Preuves deposees : {deposer_run_existant(cx, run_id)}")
    for p in cx.execute("SELECT id, fichier, sha256, taille FROM preuves WHERE run_id=?", (run_id,)):
        print(f"  preuve {p['id']:>3}  {Path(p['fichier']).name}  {p['taille']:>6} o  sha256 {p['sha256'][:16]}...")
    pb = verifier(cx, run_id)
    print("Controle d'integrite :", "OK, aucune preuve manquante ou modifiee" if not pb else pb)
