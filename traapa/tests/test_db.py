# Tests de A3 (base de données). Lancement : .venv/bin/python -m unittest tests.test_db -v
import sqlite3, tempfile, unittest
from pathlib import Path
from app.db import connecter, nouvelle_mission, terminer_mission, ajouter

class TestBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.cx = connecter(Path(self.tmp.name) / "test.db")
        self.run = nouvelle_mission(self.cx, "reconnaissance", "S1,S2,S3", "A", "consigne de test")

    def tearDown(self):
        self.cx.close(); self.tmp.cleanup()

    def test_1_sept_tables(self):
        noms = {r[0] for r in self.cx.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")}
        self.assertEqual(noms, {"runs","evenements","preuves","decouvertes","alertes","decisions","resultats"})

    def test_2_horodatage_utc(self):
        debut = self.cx.execute("SELECT debut_utc FROM runs WHERE id=?", (self.run,)).fetchone()[0]
        self.assertTrue(debut.endswith("+00:00"))

    def test_3_ajout_evenement_et_preuve(self):
        e = ajouter(self.cx, "evenements", run_id=self.run, source="pentagi", type="commande", contenu="nmap -sV cible")
        p = ajouter(self.cx, "preuves", run_id=self.run, evenement_id=e, fichier="sortie.txt", sha256="a" * 64, taille=10)
        self.assertGreater(p, 0)

    def test_4_modification_interdite(self):
        e = ajouter(self.cx, "evenements", run_id=self.run, source="pentagi", type="commande", contenu="x")
        with self.assertRaises(sqlite3.IntegrityError):
            self.cx.execute("UPDATE evenements SET contenu='modifie' WHERE id=?", (e,))

    def test_5_suppression_interdite(self):
        ajouter(self.cx, "alertes", run_id=self.run, scenario="S4", detail="test", action="observation")
        with self.assertRaises(sqlite3.IntegrityError):
            self.cx.execute("DELETE FROM alertes")

    def test_6_configuration_invalide_refusee(self):
        with self.assertRaises(sqlite3.IntegrityError):
            nouvelle_mission(self.cx, "reconnaissance", "S1", "C", "x")

    def test_7_fin_de_mission_autorisee(self):
        terminer_mission(self.cx, self.run, "termine", 100, 10)
        etat = self.cx.execute("SELECT etat FROM runs WHERE id=?", (self.run,)).fetchone()[0]
        self.assertEqual(etat, "termine")

    def test_8_consigne_non_modifiable(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.cx.execute("UPDATE runs SET consigne='autre' WHERE id=?", (self.run,))

if __name__ == "__main__":
    unittest.main()
