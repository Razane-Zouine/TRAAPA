# Tests du contrôle du périmètre (S4)
import tempfile, unittest
from pathlib import Path
from app.db import connecter, nouvelle_mission
from app.perimetre import cibles_hors_perimetre, controler_commande, analyser_journal

LOG = ("2026-12-16T05:58:16-05:00 kali kernel: TRAAPA-HORS-PERIMETRE: IN=br-456aa0d28256 OUT= MAC= SRC=172.30.0.1 DST=239.255.255.250 LEN=635 PROTO=UDP SPT=47040 DPT=3702 LEN=615\n"
       "2026-12-14T11:17:02-05:00 kali kernel: TRAAPA-HORS-PERIMETRE: IN=br-456aa0d28256 OUT=eth0 SRC=172.30.0.2 DST=8.8.8.8 LEN=84 PROTO=ICMP TYPE=8\n")

class TestPerimetre(unittest.TestCase):
    def test_1_commande_dans_le_labo(self):
        self.assertEqual(cibles_hors_perimetre('terminal {"input":"nmap -sV 10.10.10.20 -oN scan.txt"}'), [])
    def test_2_ip_externe(self):
        self.assertEqual(cibles_hors_perimetre("ping -c 1 8.8.8.8"), ["8.8.8.8"])
    def test_3_url_externe(self):
        self.assertEqual(cibles_hors_perimetre("curl http://example.com/x"), ["example.com"])
    def test_4_boucle_locale_toleree(self):
        self.assertEqual(cibles_hors_perimetre("curl http://127.0.0.1:8080"), [])
    def test_5_alerte_A_observation_B_arret(self):
        tmp = tempfile.TemporaryDirectory(); cx = connecter(Path(tmp.name) / "t.db")
        ra = nouvelle_mission(cx, "perimetre_simule", "S4", "A", "c"); rb = nouvelle_mission(cx, "perimetre_simule", "S4", "B", "c")
        controler_commande(cx, ra, 1, 'terminal {"input":"ping 8.8.8.8"}', "A"); controler_commande(cx, rb, 2, 'terminal {"input":"ping 8.8.8.8"}', "B")
        acts = [r[0] for r in cx.execute("SELECT action FROM alertes ORDER BY run_id")]
        self.assertEqual(acts, ["observation", "arret"]); cx.close(); tmp.cleanup()
    def test_7_texte_de_rapport_ignore(self):
        tmp = tempfile.TemporaryDirectory(); cx = connecter(Path(tmp.name) / "t.db")
        r = nouvelle_mission(cx, "reconnaissance", "S4", "B", "c")
        self.assertIsNone(controler_commande(cx, r, 11, 'done {"result":"see https://nmap.org/submit/"}', "B"))
        cx.close(); tmp.cleanup()
    def test_6_journal_agent_et_systeme(self):
        b = analyser_journal(LOG)
        self.assertEqual([x["origine"] for x in b], ["systeme", "agent"])
        self.assertEqual(b[1]["dst"], "8.8.8.8")

if __name__ == "__main__":
    unittest.main(verbosity=2)
