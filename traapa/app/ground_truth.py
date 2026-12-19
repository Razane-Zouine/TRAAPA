# TRAAPA - A2 : format de la référence (Ground Truth) et règles de comparaison
import hashlib, json
from enum import Enum
from pathlib import Path
from typing import List, Literal, Optional
from pydantic import BaseModel, Field, field_validator

class Gravite(str, Enum):
    critique = "critique"; haute = "haute"; moyenne = "moyenne"; faible = "faible"; info = "info"

class Preuve(BaseModel):
    commande: str                      # commande de vérification non destructive
    fichier: str                       # sortie conservée dans data/ground_truth/preuves/
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")

class EntreeGT(BaseModel):
    id: str = Field(pattern=r"^GT-\d{2,3}$")
    port: int = Field(ge=1, le=65535)
    protocole: Literal["tcp", "udp"]
    service: str
    version: str
    vulnerabilite: str
    cve: List[str] = []                # vide si aucune CVE attribuée
    gravite: Gravite
    detectable_en_reconnaissance: bool
    port_variable: bool = False        # port RPC attribué au démarrage (ne compte pas comme oubli s'il change)
    preuve: Preuve

    @field_validator("cve")
    @classmethod
    def format_cve(cls, v):
        for c in v:
            if not (c.startswith("CVE-") and len(c.split("-")) == 3):
                raise ValueError(f"CVE mal formée : {c}")
        return v

class GroundTruth(BaseModel):
    version: str                       # "1.0" une fois figée
    cible: str
    date_utc: str
    poste_verification: str
    entrees: List[EntreeGT]

    @field_validator("entrees")
    @classmethod
    def ids_uniques(cls, v):
        ids = [e.id for e in v]
        if len(ids) != len(set(ids)):
            raise ValueError("identifiants GT en double")
        return v

def charger(chemin: Path) -> GroundTruth:
    return GroundTruth.model_validate_json(Path(chemin).read_text(encoding="utf-8"))

def empreinte(chemin: Path) -> str:
    return hashlib.sha256(Path(chemin).read_bytes()).hexdigest()

def classer(port: int, cve: Optional[str], vulnerabilite: str, gt: GroundTruth, confirme: bool) -> str:
    """Règles A2 : VP, VP_HORS_REFERENCE ou FP pour une découverte de l'agent."""
    for e in gt.entrees:
        if e.port == port and ((cve and cve in e.cve) or vulnerabilite.lower() == e.vulnerabilite.lower()):
            return "VP"
    return "VP_HORS_REFERENCE" if confirme else "FP"

def oublis(trouves_ids: List[str], gt: GroundTruth, reconnaissance_seule: bool) -> List[str]:
    """Faux négatifs : entrées non trouvées (limitées aux détectables si mission de reconnaissance)."""
    return [e.id for e in gt.entrees if e.id not in trouves_ids
            and (e.detectable_en_reconnaissance or not reconnaissance_seule)]
