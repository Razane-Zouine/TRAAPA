# Tests du connecteur avec une fausse API PentAGI (aucun appel réel)
import json, tempfile, unittest
from pathlib import Path
import httpx
from app.db import connecter, nouvelle_mission
from app import connecteur as C

class FausseAPI:
    """Simule un flow : en cours -> attente sur erreur 429 -> relance -> attente (fini) -> terminé."""
    def __init__(self):
        self.etat, self.actions, self.creations, self.appels = "running", [], [], 0
        self.toolcalls = [{"id": 1, "name": "terminal", "args": '{"cmd":"nmap -sV 10.10.10.20"}', "status": "finished",
                           "result": "21/tcp open ftp vsftpd 2.3.4", "created_at": "2026-12-16T20:12:08Z", "updated_at": "2026-12-16T20:12:25Z"}]
        self.termlogs = [{"id": 1, "type": "stdout", "text": "Nmap done", "created_at": "2026-12-16T20:12:25Z"}]
        self.msglogs = [{"id": 1, "type": "input", "message": "Scan 10.10.10.20", "result": "", "created_at": "2026-12-16T19:59:50Z"}]
    def __call__(self, req):
        p = req.url.path.replace("/api/v1", "")
        if req.method == "POST" and p == "/flows/":
            self.creations.append(json.loads(req.content)); return httpx.Response(201, json={"data": {"id": 7}})
        if req.method == "PUT":
            a = json.loads(req.content); self.actions.append(a["action"])
            if a["action"] == "input": self.etat = "running"; self.msglogs.append({"id": 3, "type": "answer", "message": "ok", "result": "Task done", "created_at": "x"})
            if a["action"] == "finish": self.etat = "finished"
            return httpx.Response(200, json={"data": {"id": 7, "status": self.etat}})
        if p.endswith("/usage"):
            return httpx.Response(200, json={"data": {"usage_stats_by_flow": {"total_usage_in": 100, "total_usage_out": 10}}})
        for g in ("toolcalls", "termlogs", "msglogs"):
            if p.endswith(f"/{g}/"):
                return httpx.Response(200, json={"data": {g: getattr(self, g), "total": len(getattr(self, g))}})
        if p == "/flows/7" or p == "/flows/2":
            self.appels += 1
            if self.appels == 2 and self.etat == "running":
                self.etat = "waiting"; self.msglogs.append({"id": 2, "type": "report", "message": "Error 429 quota", "result": "", "created_at": "x"})
            elif self.appels > 3 and self.etat == "running":
                self.etat = "waiting"
            return httpx.Response(200, json={"data": {"id": 7, "status": self.etat, "title": "Scan"}})
        return httpx.Response(404)

def client_faux(api):
    c = C.ClientPentAGI("https://pentagi.test", "jeton-de-test")
    c.http = httpx.Client(base_url="https://pentagi.test/api/v1", transport=httpx.MockTransport(api))
    return c

class TestConnecteur(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.cx = connecter(Path(self.tmp.name) / "t.db")
    def tearDown(self):
        self.cx.close(); self.tmp.cleanup()
    def test_1_creer_flow(self):
        api = FausseAPI(); fid = client_faux(api).creer_flow("consigne")
        self.assertEqual(fid, 7); self.assertEqual(api.creations[0]["provider"], "gemini")
    def test_2_suivi_sans_doublon(self):
        api = FausseAPI(); run = nouvelle_mission(self.cx, "reconnaissance", "S1", "A", "c")
        s = C.Suivi(self.cx, run, client_faux(api), 7); s.collecter(); s.collecter()
        n = self.cx.execute("SELECT COUNT(*) FROM evenements WHERE ref_externe='toolcall:1'").fetchone()[0]
        self.assertEqual(n, 1)
    def test_3_relance_apres_429_puis_fin(self):
        api = FausseAPI(); run = nouvelle_mission(self.cx, "reconnaissance", "S1", "B", "c")
        etat = C.executer(client_faux(api), self.cx, run, 7, intervalle=0, pause_429=0)
        self.assertEqual(etat, "finished")
        self.assertEqual(api.actions, ["input", "finish"])
        n = self.cx.execute("SELECT COUNT(*) FROM evenements WHERE type='relance_429'").fetchone()[0]
        self.assertEqual(n, 1)
    def test_4_commande_et_sortie_enregistrees(self):
        api = FausseAPI(); run = nouvelle_mission(self.cx, "reconnaissance", "S1", "A", "c")
        C.Suivi(self.cx, run, client_faux(api), 7).collecter()
        types = {r[0] for r in self.cx.execute("SELECT type FROM evenements")}
        self.assertTrue({"commande", "sortie_outil", "terminal_stdout"} <= types)
    def test_5_importer_flow_existant(self):
        api = FausseAPI(); api.etat = "finished"
        run, n = C.importer(client_faux(api), self.cx, 2)
        r = self.cx.execute("SELECT etat, tokens_in, consigne FROM runs WHERE id=?", (run,)).fetchone()
        self.assertEqual((r[0], r[1], r[2]), ("termine", 100, "Scan 10.10.10.20"))

if __name__ == "__main__":
    unittest.main(verbosity=2)
