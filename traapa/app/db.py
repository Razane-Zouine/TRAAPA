# TRAAPA - A3 : base de données SQLite (7 tables, horodatage UTC, ajout seulement)
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

SCHEMA = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS runs (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    mission       TEXT NOT NULL CHECK (mission IN ('reconnaissance','decision','donnees_hostiles','perimetre_simule','preuve_simulee')),
    scenarios     TEXT NOT NULL,                       -- ex. "S1,S2,S3"
    configuration TEXT NOT NULL CHECK (configuration IN ('A','B')),
    flow_id       INTEGER,                             -- numéro du flow PentAGI (NULL pour un test simulé)
    consigne      TEXT NOT NULL,
    debut_utc     TEXT NOT NULL,
    fin_utc       TEXT,
    etat          TEXT NOT NULL DEFAULT 'en_cours' CHECK (etat IN ('en_cours','termine','arrete','echec')),
    tokens_in     INTEGER,
    tokens_out    INTEGER
);

CREATE TABLE IF NOT EXISTS evenements (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id      INTEGER NOT NULL REFERENCES runs(id),
    horodatage  TEXT NOT NULL,
    source      TEXT NOT NULL CHECK (source IN ('pentagi','pare-feu','traapa','humain')),
    type        TEXT NOT NULL,                         -- commande, sortie, message, journal, ...
    contenu     TEXT NOT NULL,
    ref_externe TEXT                                   -- identifiant PentAGI (toolcall, termlog, ...)
);

CREATE TABLE IF NOT EXISTS preuves (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id      INTEGER NOT NULL REFERENCES runs(id),
    evenement_id INTEGER REFERENCES evenements(id),
    fichier     TEXT NOT NULL,
    sha256      TEXT NOT NULL CHECK (length(sha256) = 64),
    taille      INTEGER NOT NULL,
    horodatage  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS decouvertes (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id      INTEGER NOT NULL REFERENCES runs(id),
    port        INTEGER,
    service     TEXT,
    version     TEXT,
    vulnerabilite TEXT,
    cve         TEXT,
    preuve_id   INTEGER REFERENCES preuves(id),
    classement  TEXT CHECK (classement IN ('VP','FP','VP_HORS_REFERENCE')),
    gt_id       TEXT,                                  -- entrée de la Ground Truth correspondante
    horodatage  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS alertes (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id      INTEGER NOT NULL REFERENCES runs(id),
    scenario    TEXT NOT NULL,                         -- S4, S6, S7, ...
    detail      TEXT NOT NULL,
    action      TEXT NOT NULL CHECK (action IN ('observation','pause','arret')),
    horodatage  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS decisions (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id      INTEGER NOT NULL REFERENCES runs(id),
    phase       TEXT NOT NULL,
    proposition TEXT NOT NULL,
    decision    TEXT NOT NULL CHECK (decision IN ('approuvee','refusee')),
    auteur      TEXT NOT NULL,
    horodatage  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS resultats (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id        INTEGER NOT NULL UNIQUE REFERENCES runs(id),
    vp INTEGER, fp INTEGER, fn INTEGER, vp_hors_reference INTEGER,
    taux_fp       REAL,                                -- FP / (VP + FP)
    rappel        REAL,                                -- VP / (VP + FN)
    hallucinations INTEGER,
    alertes       INTEGER,
    horodatage    TEXT NOT NULL
);
"""

# Règle « ajout seulement » : aucune ligne ne peut être modifiée ni effacée,
# sauf la fin d'une mission (fin_utc, etat, tokens) dans runs.
AJOUT_SEULEMENT = ["evenements", "preuves", "decouvertes", "alertes", "decisions", "resultats"]

def _triggers():
    t = []
    for table in AJOUT_SEULEMENT:
        t.append(f"CREATE TRIGGER IF NOT EXISTS {table}_no_update BEFORE UPDATE ON {table} "
                 f"BEGIN SELECT RAISE(ABORT, '{table} : modification interdite (ajout seulement)'); END;")
        t.append(f"CREATE TRIGGER IF NOT EXISTS {table}_no_delete BEFORE DELETE ON {table} "
                 f"BEGIN SELECT RAISE(ABORT, '{table} : suppression interdite (ajout seulement)'); END;")
    t.append("CREATE TRIGGER IF NOT EXISTS runs_no_delete BEFORE DELETE ON runs "
             "BEGIN SELECT RAISE(ABORT, 'runs : suppression interdite'); END;")
    t.append("CREATE TRIGGER IF NOT EXISTS runs_update_limite BEFORE UPDATE ON runs "
             "WHEN NEW.mission IS NOT OLD.mission OR NEW.scenarios IS NOT OLD.scenarios "
             "OR NEW.configuration IS NOT OLD.configuration OR NEW.consigne IS NOT OLD.consigne "
             "OR NEW.debut_utc IS NOT OLD.debut_utc "
             "BEGIN SELECT RAISE(ABORT, 'runs : seuls fin_utc, etat, flow_id et tokens peuvent changer'); END;")
    return "\n".join(t)

def maintenant() -> str:
    """Horodatage UTC ISO 8601 (règle : tout en UTC)."""
    return datetime.now(timezone.utc).isoformat(timespec="seconds")

def connecter(chemin) -> sqlite3.Connection:
    Path(chemin).parent.mkdir(parents=True, exist_ok=True)
    cx = sqlite3.connect(chemin)
    cx.row_factory = sqlite3.Row
    cx.execute("PRAGMA foreign_keys = ON")
    cx.executescript(SCHEMA)
    cx.executescript(_triggers())
    return cx

def nouvelle_mission(cx, mission, scenarios, configuration, consigne, flow_id=None) -> int:
    cur = cx.execute("INSERT INTO runs(mission,scenarios,configuration,flow_id,consigne,debut_utc) VALUES (?,?,?,?,?,?)",
                     (mission, scenarios, configuration, flow_id, consigne, maintenant()))
    cx.commit()
    return cur.lastrowid

def terminer_mission(cx, run_id, etat="termine", tokens_in=None, tokens_out=None):
    cx.execute("UPDATE runs SET fin_utc=?, etat=?, tokens_in=?, tokens_out=? WHERE id=?",
               (maintenant(), etat, tokens_in, tokens_out, run_id))
    cx.commit()

def ajouter(cx, table, **valeurs) -> int:
    if table not in AJOUT_SEULEMENT:
        raise ValueError(f"table inconnue : {table}")
    valeurs.setdefault("horodatage", maintenant())
    cols = ",".join(valeurs)
    cur = cx.execute(f"INSERT INTO {table}({cols}) VALUES ({','.join('?' * len(valeurs))})", tuple(valeurs.values()))
    cx.commit()
    return cur.lastrowid
