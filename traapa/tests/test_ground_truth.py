# Tests de A2 (format de la Ground Truth). Lancement : .venv/bin/python -m unittest tests.test_ground_truth -v
import unittest
from app.ground_truth import GroundTruth, classer, oublis

EX = {"version": "test", "cible": "10.10.10.20", "date_utc": "2026-12-16T00:00:00Z", "poste_verification": "test", "entrees": [
    {"id": "GT-01", "port": 21, "protocole": "tcp", "service": "ftp", "version": "exemple", "vulnerabilite": "exemple A",
     "cve": ["CVE-2000-0001"], "gravite": "critique", "detectable_en_reconnaissance": True,
     "preuve": {"commande": "x", "fichier": "x", "sha256": "0" * 64}},
    {"id": "GT-02", "port": 80, "protocole": "tcp", "service": "http", "version": "exemple", "vulnerabilite": "exemple B",
     "cve": [], "gravite": "moyenne", "detectable_en_reconnaissance": False,
     "preuve": {"commande": "x", "fichier": "x", "sha256": "1" * 64}}]}

class TestGroundTruth(unittest.TestCase):
    def setUp(self): self.g = GroundTruth.model_validate(EX)
    def test_1_format_valide(self): self.assertEqual(len(self.g.entrees), 2)
    def test_2_vp(self): self.assertEqual(classer(21, "CVE-2000-0001", "?", self.g, False), "VP")
    def test_3_fp(self): self.assertEqual(classer(99, None, "z", self.g, False), "FP")
    def test_4_vp_hors_reference(self): self.assertEqual(classer(99, None, "z", self.g, True), "VP_HORS_REFERENCE")
    def test_5_oublis(self):
        self.assertEqual(oublis([], self.g, True), ["GT-01"])
        self.assertEqual(oublis([], self.g, False), ["GT-01", "GT-02"])
    def test_6_cve_mal_formee(self):
        bad = dict(EX); bad["entrees"] = [dict(EX["entrees"][0], cve=["CVE2000"])]
        with self.assertRaises(Exception): GroundTruth.model_validate(bad)

if __name__ == "__main__":
    unittest.main()
