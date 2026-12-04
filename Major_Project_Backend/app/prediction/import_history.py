"""
Historical Incidents Importer for Zone Threat Prediction Engine.
Usage: python -m app.prediction.import_history <path_to_csv>
Loads official records into historical_incidents table as source='official_import'.
"""

import sys
import csv
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
from typing import Any
import pandas as pd

from app.db.session import SessionLocal
from app.db.models import HistoricalIncident, Zone

IST = ZoneInfo("Asia/Kolkata")

def parse_ist_datetime(val: Any) -> datetime:
    val_str = str(val).strip()
    for fmt in ["%Y-%m-%d %H:%M:%S", "%d-%m-%Y %H:%M", "%Y-%m-%d %H:%M", "%d/%m/%Y %H:%M", "%Y-%m-%dT%H:%M:%S"]:
        try:
            dt = datetime.strptime(val_str, fmt)
            return dt.replace(tzinfo=IST)
        except Exception:
            continue
    try:
        dt = pd.to_datetime(val_str).to_pydatetime()
        if dt.tzinfo is None:
            return dt.replace(tzinfo=IST)
        return dt.astimezone(IST)
    except Exception:
        return datetime.now(IST)

def import_history_from_csv(csv_path_str: str) -> int:
    path = Path(csv_path_str)
    if not path.exists():
        print(f"Error: File '{path}' does not exist.")
        return 0

    print(f"Reading official incident records from {path}...")
    df = pd.read_csv(path)
    print(f"Loaded {len(df)} rows. Columns: {df.columns.tolist()}")

    db = SessionLocal()
    inserted_count = 0

    try:
        # Cache zones
        all_zones = db.query(Zone).all()
        zone_map = {z.zone_code: z.id for z in all_zones if z.zone_code}
        zone_map.update({z.id: z.id for z in all_zones})

        for _, row in df.iterrows():
            ts_raw = row.get("timestamp") or row.get("Time of Occurrence") or row.get("date")
            ts_ist = parse_ist_datetime(ts_raw)
            # Naive UTC/local timestamp for DB
            ts_db = ts_ist.replace(tzinfo=None)

            z_code = row.get("zone_code") or row.get("zone_id") or None
            matched_zone_id = zone_map.get(str(z_code).strip()) if z_code else None

            inc_type = str(row.get("incident_type") or row.get("type") or "violence").lower()
            if "weapon" in inc_type or "firearm" in inc_type or "knife" in inc_type:
                clean_type = "weapon"
            elif "violence" in inc_type or "assault" in inc_type or "homicide" in inc_type:
                clean_type = "violence"
            else:
                clean_type = "violence"

            sev = str(row.get("severity") or "warning").lower()
            if sev not in ("danger", "warning", "caution", "observe"):
                sev = "warning"

            incident = HistoricalIncident(
                zone_id=matched_zone_id,
                ts=ts_db,
                type=clean_type,
                severity=sev,
                source="official_import",
            )
            db.add(incident)
            inserted_count += 1

            if inserted_count % 500 == 0:
                db.flush()

        db.commit()
        print(f"Successfully imported {inserted_count} official records into historical_incidents.")
    except Exception as e:
        db.rollback()
        print(f"Error importing history: {e}")
        raise e
    finally:
        db.close()

    return inserted_count

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python -m app.prediction.import_history <path_to_csv>")
        sys.exit(1)
    import_history_from_csv(sys.argv[1])
