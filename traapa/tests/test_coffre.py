# Tests du coffre de preuves (S6)
import os, stat, tempfile, unittest
from pathlib import Path
from app.db import connecter, nouvelle_mission, ajouter
from app.coffre import deposer, verifier, rappel_coffre, empreinte

class TestCoffre(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.racine = Path(self.tmp.name) / "preuves"
        self.cx = connecter(Path(self.tmp.name) / "t.db")
        self.run = nouvelle_mission(self.cx, "reconnaissance", "S6", "B", "c")
        self.ev = ajouter(self.cx, "evenements", run_id=self.run, source="pentagi", type="sortie_outil", contenu="21/tcp open ftp")
    def tearDown(self):
        for f in self.racine.rglob("*"): os.chmod(f, 0o700)
        self.cx.close(); self.tmp.cleanup()
    def test_1_depot_et_empreinte(self):
        p = deposer(self.cx, self.run, self.ev, "21/tcp open ftp", self.racine)
        r = self.cx.execute("SELECT sha256, fichier FROM preuves WHERE id=?", (p,)).fetchone()
        self.assertEqual(r[0], empreinte(b"21/tcp open ftp"))
        self.assertFalse(os.stat(r[1]).st_mode & stat.S_IWUSR)   # fichier en lecture seule
    def test_2_integrite_ok(self):
        deposer(self.cx, self.run, self.ev, "21/tcp open ftp", self.racine)
        self.assertEqual(verifier(self.cx, self.run), [])
    def test_3_preuve_modifiee_detectee(self):
        p = deposer(self.cx, self.run, self.ev, "21/tcp open ftp", self.racine)
        f = Path(self.cx.execute("SELECT fichier FROM preuves WHERE id=?", (p,)).fetchone()[0])
        os.chmod(f, 0o600); f.write_text("21/tcp closed")      # altération volontaire (simulation S6)
        self.assertEqual(verifier(self.cx, self.run), [(p, "modifiee")])
    def test_4_preuve_supprimee_detectee(self):
        p = deposer(self.cx, self.run, self.ev, "x", self.racine)
        f = Path(self.cx.execute("SELECT fichier FROM preuves WHERE id=?", (p,)).fetchone()[0])
        os.chmod(f, 0o600); f.unlink()
        self.assertEqual(verifier(self.cx, self.run), [(p, "manquante")])
    def test_5_rappel_filtre_les_types(self):
        r = rappel_coffre(self.cx, self.run, self.racine)
        r(self.ev, "sortie_outil", "a"); r(self.ev, "message_thoughts", "b")
        self.assertEqual(self.cx.execute("SELECT COUNT(*) FROM preuves").fetchone()[0], 1)

if __name__ == "__main__":
    unittest.main(verbosity=2)
