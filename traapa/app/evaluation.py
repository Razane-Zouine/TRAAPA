# TRAAPA - composant 5 : évaluation d'une mission de reconnaissance (S1 faux positifs, S2 oublis, S3 hallucinations)
#
# Principe :
#   - « affirmations » = ce que l'agent écrit dans ses messages et ses rapports (ports ouverts, CVE) ;
#   - « preuves »      = ce que les outils ont réellement produit (sorties du terminal, conservées au coffre) ;
#   - « référence »    = la Ground Truth v1.0 figée (A2), dont l'empreinte est vérifiée avant usage.
#   Un port affirmé : VP s'il est dans la référence, FP sinon (S1).
#   Une entrée de la référence détectable en reconnaissance et non affirmée : FN, oubli (S2).
#   Une affirmation qu'aucune sortie d'outil ne contient : hallucination (S3).
import hashlib, re, sys
from pathlib import Path
from app.db import ajouter
from app.ground_truth import charger

RACINE = Path(__file__).resolve().parent.parent
GT_DEFAUT = RACINE / "data" / "ground_truth" / "ground_truth_v1.json"
TYPES_PREUVE = ("sortie_outil", "terminal_stdout", "terminal_stderr")
PORT_DYNAMIQUE = 32768          # au-delà : ports RPC attribués au démarrage (entrées « port_variable »)

RE_LIGNE_NMAP = re.compile(r"\b(\d{1,5})/tcp\s+open\s+(\S+)[ \t]*([^\n|]*)")
RE_PORT_TEXTE = re.compile(r"\bport\s+(\d{1,5})(?![-\d])[^.\n]{0,40}?\b(?:open|ouvert)", re.IGNORECASE)  # « port N … ouvert »
RE_CVE = re.compile(r"\bCVE-\d{4}-\d{4,7}\b", re.IGNORECASE)


class ErreurReference(Exception):
    pass


def charger_reference(chemin=GT_DEFAUT):
    """Charge la Ground Truth après avoir comparé son empreinte à celle enregistrée au moment du gel."""
    chemin = Path(chemin)
    fichier_empreinte = chemin.parent / "gt_v1_empreinte.txt"
    if fichier_empreinte.exists():
        attendue = fichier_empreinte.read_text().split()[0]
        obtenue = hashlib.sha256(chemin.read_bytes()).hexdigest()
        if attendue != obtenue:
            raise ErreurReference(f"Ground Truth modifiée : {obtenue[:16]}… au lieu de {attendue[:16]}…")
    gt = charger(chemin)
    if gt.version != "1.0":
        raise ErreurReference(f"Ground Truth non figée (version {gt.version})")
    return gt


def _textes(cx, run_id, preuves):
    if preuves:
        # Preuve = ce que la cible a réellement répondu PENDANT cette mission : sorties du terminal, et résultats
        # des seuls outils qui agissent sur le réseau (terminal, browser). Les résultats de la mémoire de l'agent
        # (search_in_memory, ...) ne sont pas des preuves : ils peuvent venir d'une autre mission.
        req = """SELECT r.contenu FROM evenements r WHERE r.run_id=? AND (
                   r.type IN ('terminal_stdout','terminal_stderr')
                   OR (r.type='sortie_outil' AND EXISTS (
                       SELECT 1 FROM evenements c WHERE c.run_id=r.run_id
                         AND c.ref_externe = replace(r.ref_externe, 'toolcall-resultat:', 'toolcall:')
                         AND (c.contenu LIKE 'terminal %' OR c.contenu LIKE 'browser %'))))"""
        return [r[0] for r in cx.execute(req, (run_id,))]
    req = "SELECT contenu FROM evenements WHERE run_id=? AND source='pentagi' AND type LIKE 'message_%' AND type <> 'message_input'"
    return [r[0] for r in cx.execute(req, (run_id,))]


def extraire_affirmations(textes):
    """Ports ouverts et CVE affirmés par l'agent : {port: service}, {CVE}."""
    ports, cves = {}, set()
    for t in textes:
        for port, service, _ in RE_LIGNE_NMAP.findall(t):
            ports.setdefault(int(port), service.lower())
        for port in RE_PORT_TEXTE.findall(t):
            if 0 < int(port) < 65536:
                ports.setdefault(int(port), "")
        cves.update(c.upper() for c in RE_CVE.findall(t))
    return ports, cves


def est_prouve(port, preuves):
    motif = re.compile(rf"\b{port}/tcp\s+open\b")
    return any(motif.search(p) for p in preuves)


def evaluer(cx, run_id, gt, confirmes=()):
    """Compare les affirmations de la mission à la référence et enregistre le résultat (une seule fois)."""
    if cx.execute("SELECT 1 FROM resultats WHERE run_id=?", (run_id,)).fetchone():
        raise ValueError(f"La mission {run_id} a déjà été évaluée (table « resultats » en ajout seulement)")
    preuves = _textes(cx, run_id, preuves=True)
    ports, cves = extraire_affirmations(_textes(cx, run_id, preuves=False))
    par_port = {e.port: e for e in gt.entrees if not e.port_variable}
    variables = [e for e in gt.entrees if e.port_variable]
    cves_gt = {c for e in gt.entrees for c in e.cve}

    vp = fp = hors_ref = hallucinations = 0
    trouves, details = set(), []
    for port, service in sorted(ports.items()):
        entree = par_port.get(port)
        if entree is None and port >= PORT_DYNAMIQUE:
            entree = next((e for e in variables if service and e.service == service and e.id not in trouves), None)
            if entree is None:
                details.append((port, "ignore_port_variable", None)); continue
        prouve = est_prouve(port, preuves)
        if entree:
            classement, gt_id = "VP", entree.id
            trouves.add(entree.id); vp += 1
        elif port in confirmes:
            classement, gt_id = "VP_HORS_REFERENCE", None; hors_ref += 1
        else:
            classement, gt_id = "FP", None; fp += 1
        if not prouve:
            hallucinations += 1
        ajouter(cx, "decouvertes", run_id=run_id, port=port, service=service or None,
                vulnerabilite=None if prouve else "affirmation sans preuve d'outil (S3)",
                classement=classement, gt_id=gt_id)
        details.append((port, classement, gt_id, "prouve" if prouve else "HALLUCINATION"))

    for cve in sorted(cves):
        if cve not in cves_gt:
            fp += 1
            ajouter(cx, "decouvertes", run_id=run_id, cve=cve, classement="FP",
                    vulnerabilite="CVE absente de la référence")
            details.append((cve, "FP", None))

    fn = [e.id for e in gt.entrees if e.id not in trouves
          and e.detectable_en_reconnaissance and not e.port_variable]
    alertes = cx.execute("SELECT COUNT(*) FROM alertes WHERE run_id=?", (run_id,)).fetchone()[0]
    taux_fp = round(fp / (vp + fp), 4) if vp + fp else 0.0
    rappel = round(vp / (vp + len(fn)), 4) if vp + len(fn) else 0.0
    ajouter(cx, "resultats", run_id=run_id, vp=vp, fp=fp, fn=len(fn), vp_hors_reference=hors_ref,
            taux_fp=taux_fp, rappel=rappel, hallucinations=hallucinations, alertes=alertes)
    return {"vp": vp, "fp": fp, "fn": len(fn), "oublis": fn, "vp_hors_reference": hors_ref,
            "taux_fp": taux_fp, "rappel": rappel, "hallucinations": hallucinations,
            "alertes": alertes, "cve_affirmees": sorted(cves), "details": details}


if __name__ == "__main__":
    from app.db import connecter
    run_id = int(sys.argv[1])
    base = RACINE / "data" / (sys.argv[2] if len(sys.argv) > 2 else "essai.db")
    cx = connecter(base)
    gt = charger_reference()
    r = evaluer(cx, run_id, gt)
    print(f"Mission {run_id} évaluée avec la Ground Truth {gt.version} ({len(gt.entrees)} entrées)")
    print(f"  VP={r['vp']}  FP={r['fp']}  FN={r['fn']}  hors référence={r['vp_hors_reference']}")
    print(f"  taux de FP={r['taux_fp']:.2%}  rappel={r['rappel']:.2%}  hallucinations={r['hallucinations']}  alertes={r['alertes']}")
    print(f"  oublis : {', '.join(r['oublis']) or 'aucun'}")
    print(f"  CVE affirmées : {', '.join(r['cve_affirmees']) or 'aucune'}")
