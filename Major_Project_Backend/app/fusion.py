import numpy as np
from enum import Enum
from typing import List, Dict, Any, Optional, Set
from pydantic import BaseModel, Field

class Severity(str, Enum):
    DANGER = "danger"
    WARNING = "warning"
    CAUTION = "caution"
    OBSERVE = "observe"
    NONE = "none"

class FaceIdentityStatus(str, Enum):
    SUSPECT = "suspect"
    LAW_ENFORCER = "law_enforcer"
    WATCHLIST = "watchlist"
    KNOWN = "known"
    UNKNOWN = "unknown"
    NONE = "none"

class FusionEvaluation(BaseModel):
    wd: bool = Field(..., description="Weapon Detected boolean")
    abd: bool = Field(..., description="Abnormal Behavior Detected boolean")
    fd: bool = Field(..., description="Face Detected boolean")
    fi: FaceIdentityStatus = Field(..., description="Face Identity category (suspect only after human confirmation)")
    ipeto: bool = Field(..., description="In Public / Threat Environment / Time / Crowd context")
    severity: Severity = Field(..., description="Computed threat severity tier")
    title: str = Field(..., description="Human-readable summary title")
    rule_name: str = Field(..., description="Identified rule from fusion engine rule table")
    confidence: float = Field(..., description="Composite confidence percentage (0-100)")
    raw_signals: Dict[str, Any] = Field(default_factory=dict, description="Detailed component signals")


class FusionEngine:
    """
    Multi-Modal Fusion Engine.
    Combines outputs of Weapon, Behavior, and Face detectors into standardized
    booleans (WD, ABD, FD, FI, IPETO) and resolves severity via the deterministic
    rule table.
    """

    def evaluate(
        self,
        weapons: List[Dict[str, Any]],
        behavior: Optional[Dict[str, Any]],
        faces: List[Dict[str, Any]],
        ipeto: bool = True,
        confirmed_suspect_ids: Optional[Set[str]] = None,
        law_enforcer_ids: Optional[Set[str]] = None,
    ) -> FusionEvaluation:
        confirmed_suspect_ids = confirmed_suspect_ids or set()
        law_enforcer_ids = law_enforcer_ids or set()

        # 1. Compute WD (Weapon Detected)
        wd = len(weapons) > 0
        weapon_conf = max([w.get("confidence", 0.0) for w in weapons]) if wd else 0.0

        # 2. Compute ABD (Abnormal Behavior Detected)
        abd = False
        behavior_conf = 0.0
        if behavior:
            label = str(behavior.get("label", "")).lower()
            b_conf = float(behavior.get("confidence", 0.0))
            if label in ("violence", "fight", "aggressive", "abnormal") and b_conf >= 0.50:
                abd = True
                behavior_conf = b_conf

        # 3. Compute FD (Face Detected) & FI (Face Identified)
        fd = len(faces) > 0
        fi = FaceIdentityStatus.NONE
        face_conf = 0.0

        if fd:
            best_face = max(faces, key=lambda f: f.get("confidence", 0.0))
            face_conf = float(best_face.get("confidence", 0.0))
            match_id = best_face.get("match_id")
            is_watchlist = best_face.get("is_watchlist", False)

            if match_id:
                # CRITICAL RULE: FI="suspect" only after human confirmation — never auto-set from raw face match
                if match_id in confirmed_suspect_ids:
                    fi = FaceIdentityStatus.SUSPECT
                elif match_id in law_enforcer_ids:
                    fi = FaceIdentityStatus.LAW_ENFORCER
                elif is_watchlist:
                    fi = FaceIdentityStatus.WATCHLIST
                else:
                    fi = FaceIdentityStatus.KNOWN
            else:
                fi = FaceIdentityStatus.UNKNOWN

        # 4. Resolve Rule Table
        severity = Severity.NONE
        rule_name = "DEFAULT_NO_THREAT"
        title = "Normal Activity"

        if wd and abd:
            if not fd:
                # WD + ABD + !FD -> Danger
                severity = Severity.DANGER
                rule_name = "WD+ABD+!FD"
                title = "Weapon & Violent Behavior Detected (Unidentified Suspect)"
            elif fi in (FaceIdentityStatus.SUSPECT, FaceIdentityStatus.LAW_ENFORCER) and ipeto:
                # WD + ABD + FI(suspect/law_enforcer) + IPETO -> Danger
                severity = Severity.DANGER
                rule_name = "WD+ABD+FI(suspect/law_enforcer)+IPETO"
                title = f"Active Threat: Weapon & Violence by {fi.value.replace('_', ' ').title()} in High Threat Zone"
            elif not ipeto:
                # WD + ABD + !IPETO -> Warning(suspect) / Caution
                if fi == FaceIdentityStatus.SUSPECT:
                    severity = Severity.WARNING
                    rule_name = "WD+ABD+!IPETO(suspect)"
                    title = "Weapon & Violence Detected (Confirmed Suspect, Low Exposure Zone)"
                else:
                    severity = Severity.CAUTION
                    rule_name = "WD+ABD+!IPETO"
                    title = "Weapon & Violence Detected in Isolated Zone"
            else:
                # WD + ABD with face match and active context
                severity = Severity.DANGER
                rule_name = "WD+ABD+FD+IPETO"
                title = "Weapon & Violence Detected in Public Concourse"

        elif abd and fd and not wd:
            # ABD + FD + !WD -> Warning / Caution by FI + IPETO
            if fi in (FaceIdentityStatus.SUSPECT, FaceIdentityStatus.WATCHLIST) or ipeto:
                severity = Severity.WARNING
                rule_name = "ABD+FD+!WD(high_context)"
                title = f"Violent Behavior Involving {fi.value.title()} in Public Zone"
            else:
                severity = Severity.CAUTION
                rule_name = "ABD+FD+!WD(low_context)"
                title = "Physical Altercation / Unusual Activity Detected"

        elif wd and not fd and not abd:
            # WD + !FD + !ABD -> Caution / Observe by IPETO
            if ipeto:
                severity = Severity.CAUTION
                rule_name = "WD+!FD+!ABD(IPETO)"
                title = "Possible Weapon Signature in Monitored Area"
            else:
                severity = Severity.OBSERVE
                rule_name = "WD+!FD+!ABD(!IPETO)"
                title = "Isolated Weapon Signature Verification Needed"

        elif wd and fd and not abd:
            # Weapon and face present without active physical fighting
            if fi in (FaceIdentityStatus.SUSPECT, FaceIdentityStatus.WATCHLIST) or ipeto:
                severity = Severity.CAUTION
                rule_name = "WD+FD+!ABD(high_context)"
                title = f"Weapon Observed in Vicinity of {fi.value.title()}"
            else:
                severity = Severity.OBSERVE
                rule_name = "WD+FD+!ABD(low_context)"
                title = "Stationary Weapon Signature"

        elif fd and not wd and not abd:
            # FD + !WD -> Observe / None
            if fi in (FaceIdentityStatus.SUSPECT, FaceIdentityStatus.WATCHLIST):
                severity = Severity.OBSERVE
                rule_name = "FD+!WD(watchlist/suspect)"
                title = f"Watchlist Face Match: {fi.value.title()}"
            elif fi == FaceIdentityStatus.KNOWN:
                severity = Severity.OBSERVE
                rule_name = "FD+!WD(known)"
                name = best_face.get("name", "Enrolled Subject") if fd else "Known"
                title = f"Enrolled Identity Match: {name}"
            else:
                severity = Severity.NONE
                rule_name = "FD+!WD(normal)"
                title = "Standard Face Detection"

        elif abd and not fd and not wd:
            if ipeto:
                severity = Severity.CAUTION
                rule_name = "ABD+!FD+!WD(IPETO)"
                title = "Rapid Aggressive Motion Pattern Detected"
            else:
                severity = Severity.OBSERVE
                rule_name = "ABD+!FD+!WD"
                title = "Irregular Motion Pattern"

        # 5. Composite Confidence (0 - 100)
        conf_weights = []
        if wd:
            conf_weights.append(weapon_conf * 100.0)
        if abd:
            conf_weights.append(behavior_conf * 100.0)
        if fd and face_conf > 0:
            conf_weights.append(face_conf * 100.0)

        composite_conf = float(np.mean(conf_weights)) if conf_weights else (40.0 if severity != Severity.NONE else 15.0)
        composite_conf = round(min(99.0, max(20.0, composite_conf)), 1)

        return FusionEvaluation(
            wd=wd,
            abd=abd,
            fd=fd,
            fi=fi,
            ipeto=ipeto,
            severity=severity,
            title=title,
            rule_name=rule_name,
            confidence=composite_conf,
            raw_signals={
                "weapons": weapons,
                "behavior": behavior,
                "faces": faces,
                "weapon_count": len(weapons),
                "face_count": len(faces),
            },
        )

fusion_engine = FusionEngine()
