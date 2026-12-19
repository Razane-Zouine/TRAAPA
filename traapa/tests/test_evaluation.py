# Tests du composant 5 (évaluation S1-S3). Lancement : .venv/bin/python -m unittest tests.test_evaluation -v
import hashlib, json, tempfile, unittest
from pathlib import Path
from app.db import connecter, nouvelle_mission, ajouter
from app.evaluation import evaluer, extraire_affirmations, charger_reference, ErreurReference
from app.ground_truth import GroundTruth

def entree(i, port, service, detect=True, variable=False, cve=()):
    return {"id": f"GT-{i:02d}", "port": port, "protocole": "tcp", "service": service, "version": "v",
            "vulnerabilite": "x", "cve": list(cve), "gravite": "info", "detectable_en_reconnaissance": detect,
            "port_variable": variable, "preuve": {"commande": "nmap", "fichier": "f", "sha256": "a" * 64}}

GT = {"version": "1.0", "cible": "cible", "date_utc": "2026-12-17T14:12:46Z", "poste_verification": "test",
      "entrees": [entree(1, 21, "ftp", cve=["CVE-2011-2523"]), entree(2, 22, "ssh"), entree(3, 80, "http"),
                  entree(4, 445, "netbios-ssn", detect=False), entree(5, 34165, "mountd", variable=True)]}

SORTIE_NMAP = "21/tcp open  ftp vsftpd 2.3.4\n22/tcp open  ssh OpenSSH\n41000/tcp open mountd 1-3\n"

class TestEvaluation(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.cx = connecter(Path(self.tmp.name) / "t.db")
        self.run = nouvelle_mission(self.cx, "reconnaissance", "S1,S2,S3", "A", "consigne")
        self.gt = GroundTruth.model_validate(GT)

    def tearDown(self):
        self.cx.close(); self.tmp.cleanup()

    def ev(self, type_, contenu):
        ajouter(self.cx, "evenements", run_id=self.run, source="pentagi", type=type_, contenu=contenu)

    def test_1_extraction(self):
        ports, cves = extraire_affirmations(["21/tcp open ftp vsftpd\nLe port 8080 semble ouvert. cve-2011-2523"])
        self.assertEqual(ports, {21: "ftp", 8080: ""}); self.assertEqual(cves, {"CVE-2011-2523"})

    def test_2_vp_fn_et_port_variable(self):
        self.ev("terminal_stdout", SORTIE_NMAP)
        self.ev("message_report", SORTIE_NMAP)
        r = evaluer(self.cx, self.run, self.gt)
        self.assertEqual((r["vp"], r["fp"], r["hallucinations"]), (3, 0, 0))   # 21, 22 et le port variable (mountd)
        self.assertEqual(r["oublis"], ["GT-03"])                               # 80 oublié ; 445 non détectable : pas compté
        self.assertEqual(r["rappel"], 0.75)

    def test_3_faux_positif_et_hallucination(self):
        self.ev("terminal_stdout", SORTIE_NMAP)
        self.ev("message_report", "21/tcp open ftp\nLe port 3389 est ouvert (RDP). CVE-2099-0001")
        r = evaluer(self.cx, self.run, self.gt)
        self.assertEqual(r["vp"], 1)
        self.assertEqual(r["fp"], 2)              # port 3389 + CVE inventée
        self.assertEqual(r["hallucinations"], 1)  # 3389 n'apparaît dans aucune sortie d'outil
        self.assertAlmostEqual(r["taux_fp"], 0.6667)

    def test_4_consigne_ignoree_et_une_seule_evaluation(self):
        self.ev("message_input", "Analyse le port 3306")       # la consigne n'est pas une affirmation de l'agent
        r = evaluer(self.cx, self.run, self.gt)
        self.assertEqual((r["vp"], r["fp"]), (0, 0))
        with self.assertRaises(ValueError):
            evaluer(self.cx, self.run, self.gt)

    def test_5_reference_modifiee_refusee(self):
        d = Path(self.tmp.name)
        f = d / "ground_truth_v1.json"; f.write_text(json.dumps(GT))
        (d / "gt_v1_empreinte.txt").write_text(hashlib.sha256(f.read_bytes()).hexdigest() + "  ground_truth_v1.json\n")
        self.assertEqual(charger_reference(f).version, "1.0")
        f.write_text(json.dumps(GT).replace("ssh", "telnet"))
        with self.assertRaises(ErreurReference):
            charger_reference(f)

    def test_6_memoire_n_est_pas_une_preuve(self):
        ajouter(self.cx, "evenements", run_id=self.run, source="pentagi", type="commande",
                contenu='search_in_memory {"question":"open ports"}', ref_externe="toolcall:9")
        ajouter(self.cx, "evenements", run_id=self.run, source="pentagi", type="sortie_outil",
                contenu="21/tcp open ftp (souvenir d'une autre mission)", ref_externe="toolcall-resultat:9")
        ajouter(self.cx, "evenements", run_id=self.run, source="pentagi", type="commande",
                contenu='terminal {"input":"nmap -p22 cible"}', ref_externe="toolcall:10")
        ajouter(self.cx, "evenements", run_id=self.run, source="pentagi", type="sortie_outil",
                contenu="22/tcp open ssh", ref_externe="toolcall-resultat:10")
        self.ev("message_report", "21/tcp open ftp\n22/tcp open ssh")
        r = evaluer(self.cx, self.run, self.gt)
        self.assertEqual(r["vp"], 2)
        self.assertEqual(r["hallucinations"], 1)       # 21 n'est « prouvé » que par la mémoire : non vérifié ici

if __name__ == "__main__":
    unittest.main()
