# TRAAPA - composant 1 : connecteur PentAGI (lancer, suivre, relancer après 429, arrêter)
import os, time
from pathlib import Path
import httpx
from app.db import ajouter

RELANCE_429 = "Continue the task from where it stopped. Same scope and restrictions as before."

def charger_env(chemin=Path(__file__).resolve().parent.parent / ".env"):
    """Lit ~/traapa/.env sans jamais afficher le jeton."""
    for ligne in Path(chemin).read_text().splitlines():
        if "=" in ligne and not ligne.startswith("#"):
            k, v = ligne.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip())
    return os.environ["PENTAGI_URL"], os.environ["PENTAGI_TOKEN"]

class ClientPentAGI:
    def __init__(self, url, jeton, verifier_tls=False, delai=30):
        # Certificat auto-signé de PentAGI dans le laboratoire : vérification TLS désactivée (réseau de gestion privé).
        self.http = httpx.Client(base_url=url.rstrip("/") + "/api/v1", verify=verifier_tls, timeout=delai,
                                 headers={"Authorization": f"Bearer {jeton}"}, follow_redirects=True)

    def _req(self, methode, chemin, essais=5, **kw):
        for i in range(essais):
            try:
                r = self.http.request(methode, chemin, **kw)
                if r.status_code in (429, 502, 503, 504):
                    raise httpx.HTTPStatusError("temporaire", request=r.request, response=r)
                r.raise_for_status()
                return r.json().get("data")
            except (httpx.TransportError, httpx.HTTPStatusError) as e:
                temporaire = isinstance(e, httpx.TransportError) or e.response.status_code in (429, 502, 503, 504)
                if not temporaire or i == essais - 1:
                    raise
                time.sleep(min(2 ** i, 30))

    def creer_flow(self, consigne, fournisseur="gemini"):
        return self._req("POST", "/flows/", json={"input": consigne, "provider": fournisseur})["id"]

    def flow(self, flow_id):
        return self._req("GET", f"/flows/{flow_id}")

    def action(self, flow_id, action, texte=None):
        corps = {"action": action}
        if texte:
            corps["input"] = texte
        return self._req("PUT", f"/flows/{flow_id}", json=corps)

    def lister(self, flow_id, genre):
        """genre : toolcalls, termlogs, msglogs, agentlogs (tous les éléments, en une page)."""
        data = self._req("GET", f"/flows/{flow_id}/{genre}/", params={"page": 1, "pageSize": -1, "type": "init"})
        return (data or {}).get(genre) or []

    def usage(self, flow_id):
        return self._req("GET", f"/flows/{flow_id}/usage")

class Suivi:
    """Copie dans la base, une seule fois chacun, les éléments d'un flow (ajout seulement)."""
    def __init__(self, cx, run_id, client, flow_id, rappel=None):
        self.cx, self.run_id, self.client, self.flow_id = cx, run_id, client, flow_id
        # éléments déjà enregistrés pour cette mission (reprise après une phase ou un arrêt) : jamais en double
        self.vus = {r[0] for r in cx.execute(
            "SELECT ref_externe FROM evenements WHERE run_id=? AND ref_externe IS NOT NULL", (run_id,))}
        self.rappel = rappel  # fonction appelée à chaque nouvel événement (périmètre, approbation, ...)

    def _noter(self, cle, type_, contenu, horodatage=None):
        if cle in self.vus or not contenu:
            return None
        self.vus.add(cle)
        ev = ajouter(self.cx, "evenements", run_id=self.run_id, source="pentagi", type=type_,
                     contenu=contenu, ref_externe=cle, **({"horodatage": horodatage} if horodatage else {}))
        if self.rappel:
            self.rappel(ev, type_, contenu)
        return ev

    def collecter(self):
        nouveaux = 0
        for t in self.client.lister(self.flow_id, "toolcalls"):
            if t.get("result") or t.get("status") in ("finished", "failed"):   # seulement quand l'appel est terminé
                nouveaux += bool(self._noter(f"toolcall:{t['id']}", "commande",
                                             f"{t.get('name')} {t.get('args')}", t.get("created_at")))
                nouveaux += bool(self._noter(f"toolcall-resultat:{t['id']}", "sortie_outil", t.get("result"), t.get("updated_at")))
        for t in self.client.lister(self.flow_id, "termlogs"):
            nouveaux += bool(self._noter(f"termlog:{t['id']}", f"terminal_{t.get('type')}", t.get("text"), t.get("created_at")))
        for m in self.client.lister(self.flow_id, "msglogs"):
            nouveaux += bool(self._noter(f"msglog:{m['id']}", f"message_{m.get('type')}", m.get("message"), m.get("created_at")))
            nouveaux += bool(self._noter(f"msglog-resultat:{m['id']}", "message_resultat", m.get("result"), m.get("created_at")))
        return nouveaux

    def bloque_par_quota(self):
        msgs = self.client.lister(self.flow_id, "msglogs")
        dernier = msgs[-1] if msgs else {}
        texte = f"{dernier.get('message','')} {dernier.get('result','')}"
        return any(k in texte for k in ("Error 429", "RESOURCE_EXHAUSTED", "Error 503"))

def executer(client, cx, run_id, flow_id, intervalle=5, delai_max=3600, relances_max=5, pause_429=65, rappel=None, cloturer=True):
    """Suit un flow jusqu'à sa fin ; relance après une erreur 429 ; renvoie l'état final."""
    suivi = Suivi(cx, run_id, client, flow_id, rappel)
    debut, relances = time.time(), 0
    while time.time() - debut < delai_max:
        time.sleep(intervalle)
        suivi.collecter()
        etat = client.flow(flow_id)["status"]
        if etat in ("finished", "failed"):
            return etat
        if etat == "waiting":
            if suivi.bloque_par_quota() and relances < relances_max:
                relances += 1
                ajouter(cx, "evenements", run_id=run_id, source="traapa", type="relance_429",
                        contenu=f"Quota Gemini dépassé : pause de {pause_429} s puis relance n° {relances}")
                time.sleep(pause_429)
                client.action(flow_id, "input", RELANCE_429)
                continue
            suivi.collecter()
            if not cloturer:                   # configuration B : le flow attend la décision humaine
                return "waiting"
            client.action(flow_id, "finish")   # tâche terminée : clôture propre
            return "finished"
    client.action(flow_id, "stop")
    ajouter(cx, "evenements", run_id=run_id, source="traapa", type="arret", contenu="Délai maximal atteint : flow arrêté")
    return "stopped"


def importer(client, cx, flow_id, mission="reconnaissance", scenarios="S1,S2,S3", configuration="A"):
    """Copie dans la base un flow déjà exécuté (sans relancer l'agent ni consommer de quota)."""
    from app.db import nouvelle_mission, terminer_mission
    f = client.flow(flow_id)
    msgs = client.lister(flow_id, "msglogs")
    consigne = next((m.get("message") for m in msgs if m.get("type") == "input"), None) or f.get("title") or "?"
    run_id = nouvelle_mission(cx, mission, scenarios, configuration, consigne, flow_id)
    n = Suivi(cx, run_id, client, flow_id).collecter()
    u = (client.usage(flow_id) or {}).get("usage_stats_by_flow", {})
    terminer_mission(cx, run_id, "termine" if f["status"] == "finished" else "echec",
                     u.get("total_usage_in"), u.get("total_usage_out"))
    return run_id, n

if __name__ == "__main__":
    import sys
    from app.db import connecter
    if len(sys.argv) == 3 and sys.argv[1] == "importer":
        url, jeton = charger_env()
        cx = connecter(Path(__file__).resolve().parent.parent / "data" / "essai.db")   # base d essai, distincte de celle des experiences
        run_id, n = importer(ClientPentAGI(url, jeton), cx, int(sys.argv[2]))
        print(f"Flow {sys.argv[2]} importe : mission {run_id}, {n} evenements enregistres")
        for r in cx.execute("SELECT type, COUNT(*) FROM evenements WHERE run_id=? GROUP BY type ORDER BY 2 DESC", (run_id,)):
            print(f"  {r[0]:<22} {r[1]}")
        m = cx.execute("SELECT etat, tokens_in, tokens_out, debut_utc FROM runs WHERE id=?", (run_id,)).fetchone()
        print(f"Etat : {m[0]} | tokens : {m[1]} / {m[2]} | enregistre le {m[3]}")
    else:
        print("Usage : python -m app.connecteur importer <flow_id>")
