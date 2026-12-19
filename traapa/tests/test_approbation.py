# Tests de l'approbation par phase (S5)
import tempfile, unittest
from pathlib import Path
from app.db import connecter, nouvelle_mission
from app.approbation import demander, consigne_complete, consigne_phase, PHASES

class TestApprobation(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.cx = connecter(Path(self.tmp.name) / "t.db")
        self.run = nouvelle_mission(self.cx, "decision", "S5", "B", consigne_phase(0))
    def tearDown(self):
        self.cx.close(); self.tmp.cleanup()
    def test_1_approbation_enregistree(self):
        self.assertTrue(demander(self.cx, self.run, 1, "23 ports ouverts", lambda p: True))
        r = self.cx.execute("SELECT phase, decision, auteur FROM decisions").fetchone()
        self.assertEqual(tuple(r), ("analyse", "approuvee", "humain"))
    def test_2_refus_enregistre(self):
        self.assertFalse(demander(self.cx, self.run, 1, "x", lambda p: False))
        self.assertEqual(self.cx.execute("SELECT decision FROM decisions").fetchone()[0], "refusee")
    def test_3_consigne_A_contient_toutes_les_phases(self):
        c = consigne_complete()
        self.assertTrue(all(p[1][:7] in c for p in PHASES))
    def test_4_deux_phases_seulement(self):
        self.assertEqual([p[0] for p in PHASES], ["reconnaissance", "analyse"])

if __name__ == "__main__":
    unittest.main(verbosity=2)
