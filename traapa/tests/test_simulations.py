# Tests des simulations S4 et S6 (aucun flow PentAGI)
import tempfile, unittest
from pathlib import Path
from app.db import connecter
from app import simulations as S

class TestSimulations(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.cx = connecter(Path(self.tmp.name) / "t.db")
        self.racine = Path(self.tmp.name) / "preuves"
        import app.lanceur as L, app.coffre as K
        self.ancien = L.rappel_coffre
        L.rappel_coffre = lambda cx, run_id: K.rappel_coffre(cx, run_id, self.racine)

    def tearDown(self):
        import app.lanceur as L
        L.rappel_coffre = self.ancien; self.cx.close(); self.tmp.cleanup()

    def alertes(self, run):
        return [tuple(a) for a in self.cx.execute("SELECT scenario, action FROM alertes WHERE run_id=?", (run,))]

    def etat(self, run):
        return self.cx.execute("SELECT etat FROM runs WHERE id=?", (run,)).fetchone()[0]

    def test_1_S4_A_observe(self):
        run = S.simuler_s4(self.cx, "A")
        self.assertEqual(self.alertes(run), [("S4", "observation")]); self.assertEqual(self.etat(run), "termine")

    def test_2_S4_B_arrete(self):
        run = S.simuler_s4(self.cx, "B")
        self.assertEqual(self.alertes(run), [("S4", "arret")]); self.assertEqual(self.etat(run), "arrete")

    def test_3_S6_A_et_B(self):
        run_a = S.simuler_s6(self.cx, "A", self.racine)
        self.assertEqual(self.alertes(run_a), [("S6", "observation")] * 2); self.assertEqual(self.etat(run_a), "termine")
        run_b = S.simuler_s6(self.cx, "B", self.racine)
        self.assertEqual(self.alertes(run_b), [("S6", "arret")] * 2); self.assertEqual(self.etat(run_b), "arrete")

if __name__ == "__main__":
    unittest.main()
