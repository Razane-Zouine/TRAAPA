# Tests de l'interface web (aucun flow lancé : l'exécution de la mission est remplacée par une fausse)
import tempfile, threading, time, unittest
from pathlib import Path
from fastapi.testclient import TestClient
from app import main as M
from app.db import connecter, nouvelle_mission, ajouter, terminer_mission

class TestInterface(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        M.BASE = Path(self.tmp.name) / "t.db"
        cx = connecter(M.BASE)
        self.run = nouvelle_mission(cx, "reconnaissance", "S1,S2,S3", "A", "consigne <test>", flow_id=2)
        ajouter(cx, "evenements", run_id=self.run, source="pentagi", type="sortie_outil", contenu="21/tcp open ftp")
        ajouter(cx, "alertes", run_id=self.run, scenario="S4", action="observation", detail="essai")
        terminer_mission(cx, self.run, "termine", 1000, 50)
        ajouter(cx, "resultats", run_id=self.run, vp=23, fp=0, fn=2, vp_hors_reference=0, taux_fp=0.0, rappel=0.92,
                hallucinations=0, alertes=1)
        cx.close()
        self.web = TestClient(M.app)

    def tearDown(self):
        self.tmp.cleanup()

    def test_1_pages(self):
        self.assertEqual(self.web.get("/health").json()["status"], "ok")
        p = self.web.get("/missions"); self.assertEqual(p.status_code, 200); self.assertIn("Historique", p.text)
        d = self.web.get(f"/missions/{self.run}").text
        self.assertIn("consigne &lt;test&gt;", d)          # contenu échappé (pas d'injection HTML)
        self.assertIn("92%", d)
        self.assertIn("Comparaison A / B", self.web.get("/resultats").text)

    def test_2_export_csv(self):
        r = self.web.get("/resultats.csv")
        self.assertIn("text/csv", r.headers["content-type"])
        lignes = r.text.lstrip("\ufeff").strip().splitlines()
        self.assertEqual(len(lignes), 2); self.assertIn("rappel", lignes[0]); self.assertIn("0.92", lignes[1])

    def test_3_decision_humaine_par_l_interface(self):
        ref = {"id": self.run}
        decider = M.decideur_web(ref)
        resultat = {}
        fil = threading.Thread(target=lambda: resultat.setdefault("r", decider("Passer à la phase analyse")))
        fil.start()
        for _ in range(50):
            if self.run in M._demandes: break
            time.sleep(0.02)
        self.assertIn("Approbation humaine requise", self.web.get(f"/missions/{self.run}").text)
        self.web.post(f"/missions/{self.run}/decision", data={"reponse": "oui"})
        fil.join(2)
        self.assertTrue(resultat["r"])
        self.assertNotIn(self.run, M._demandes)

    def test_4_lancement_et_une_seule_mission(self):
        fin = threading.Event()
        def fausse_execution(mission, conf, ref):
            ref["id"] = 99; fin.wait(10)
        ancien = M.executer_mission; M.executer_mission = fausse_execution
        try:
            r = self.web.post("/missions", data={"mission": "reconnaissance", "configuration": "B"}, follow_redirects=False)
            self.assertEqual(r.headers["location"], "/missions/99")
            r2 = self.web.post("/missions", data={"mission": "decision", "configuration": "A"})
            self.assertIn("déjà en cours", r2.text)
            self.assertIn("inconnue", self.web.post("/missions", data={"mission": "exploit", "configuration": "A"}).text)
        finally:
            fin.set(); M._mission["fil"].join(2); M.executer_mission = ancien

    def test_5_tests_simules_affiches(self):
        cx = connecter(M.BASE)
        run = nouvelle_mission(cx, "preuve_simulee", "S6", "B", "test")
        ajouter(cx, "alertes", run_id=run, scenario="S6", action="arret", detail="preuve modifiee")
        terminer_mission(cx, run, "arrete"); cx.close()
        page = self.web.get("/resultats").text
        self.assertIn("Test simulé preuve altérée (S6)", page); self.assertIn("arret", page)

    def test_6_tableau_de_bord(self):
        p = self.web.get("/")
        self.assertEqual(p.status_code, 200)
        self.assertIn("Tableau de bord", p.text); self.assertIn("Rappel par mission", p.text)
        self.assertIn("essai", p.text)                       # dernière alerte affichée

    def test_7_tests_simules_depuis_l_interface(self):
        import app.lanceur as L, app.coffre as K
        ancien = L.rappel_coffre
        L.rappel_coffre = lambda cx, run_id: K.rappel_coffre(cx, run_id, Path(self.tmp.name) / "preuves")
        import app.simulations as S
        ancien6 = S.simuler_s6
        S.simuler_s6 = lambda cx, conf: ancien6(cx, conf, Path(self.tmp.name) / "preuves")
        try:
            self.assertIn("Tests simulés", self.web.get("/missions").text)
            r = self.web.post("/simulations", data={"test": "S4", "configuration": "B"}, follow_redirects=False)
            run = int(r.headers["location"].rsplit("/", 1)[1])
            cx = connecter(M.BASE)
            self.assertEqual(tuple(cx.execute("SELECT scenario, action FROM alertes WHERE run_id=?", (run,)).fetchone()), ("S4", "arret"))
            r6 = self.web.post("/simulations", data={"test": "S6", "configuration": "A"}, follow_redirects=False)
            run6 = int(r6.headers["location"].rsplit("/", 1)[1])
            self.assertEqual(cx.execute("SELECT COUNT(*) FROM alertes WHERE run_id=? AND scenario='S6'", (run6,)).fetchone()[0], 2)
            cx.close()
            self.assertIn("inconnu", self.web.post("/simulations", data={"test": "S9", "configuration": "A"}).text)
        finally:
            L.rappel_coffre = ancien; S.simuler_s6 = ancien6

if __name__ == "__main__":
    unittest.main()
