"""
Clear previously detected live-feed alerts from the AlertView database.

Default is a DRY RUN that only prints what would be removed.

    python clear_live_feed_alerts.py
    python clear_live_feed_alerts.py --apply
    python clear_live_feed_alerts.py --apply --include-history --include-snapshots

The script always writes a timestamped SQLite backup before deleting anything.
Stop the backend first so no prediction cycle writes while it runs.
"""

import argparse
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "data" / "threat_system.db"
SNAPSHOT_DIR = BASE_DIR / "data" / "snapshots"


def parse_args():
    parser = argparse.ArgumentParser(description="Clear live-feed alerts (test data).")
    parser.add_argument("--apply", action="store_true", help="Actually delete. Without it the script is a dry run.")
    parser.add_argument("--camera", default="CAM-BANDSTAND-TEST", help="Camera id whose alerts should be cleared.")
    parser.add_argument("--zone", default=None, help="Optional zone id to narrow the deletion.")
    parser.add_argument("--include-history", action="store_true", help="Also clear zone_threat_history (24h chart).")
    parser.add_argument("--include-snapshots", action="store_true", help="Also delete snapshot image files.")
    return parser.parse_args()


def main():
    args = parse_args()
    if not DB_PATH.exists():
        sys.exit(f"Database not found: {DB_PATH}")

    where = "camera_id = ?"
    params = [args.camera]
    if args.zone:
        where += " AND zone_id = ?"
        params.append(args.zone)

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        alerts = conn.execute(
            f"SELECT id, zone_id, snapshot_path FROM alerts WHERE {where}", params
        ).fetchall()
        alert_ids = [row["id"] for row in alerts]
        zone_ids = sorted({row["zone_id"] for row in alerts})

        event_count = conn.execute(
            f"SELECT COUNT(*) FROM camera_events WHERE {where}", params
        ).fetchone()[0]

        broadcast_count = 0
        if alert_ids:
            placeholders = ",".join("?" for _ in alert_ids)
            broadcast_count = conn.execute(
                f"SELECT COUNT(*) FROM broadcasts WHERE alert_id IN ({placeholders})",
                alert_ids,
            ).fetchone()[0]

        history_count = 0
        if args.include_history and zone_ids:
            placeholders = ",".join("?" for _ in zone_ids)
            history_count = conn.execute(
                f"SELECT COUNT(*) FROM zone_threat_history WHERE zone_id IN ({placeholders})",
                zone_ids,
            ).fetchone()[0]

        snapshot_files = []
        if args.include_snapshots:
            for pattern in (f"alert_{args.camera}_*", f"alert_video_{args.camera}_*"):
                snapshot_files.extend(
                    path for path in SNAPSHOT_DIR.glob(pattern) if path.is_file()
                )

        print(f"Database: {DB_PATH}")
        print(f"Filter:   camera={args.camera}" + (f", zone={args.zone}" if args.zone else ""))
        print(f"Alerts to delete:         {len(alert_ids)}")
        print(f"Camera events to delete:  {event_count}")
        print(f"Broadcasts to delete:     {broadcast_count}")
        if args.include_history:
            print(f"History rows to delete:   {history_count}")
        if args.include_snapshots:
            print(f"Snapshot files to delete: {len(snapshot_files)}")
        if zone_ids:
            print(f"Affected zones:           {', '.join(zone_ids)}")

        if not args.apply:
            print("\nDRY RUN - nothing changed. Re-run with --apply to delete.")
            return

        backup_path = DB_PATH.with_name(
            f"{DB_PATH.name}.bak-clear-{datetime.now():%Y%m%d_%H%M%S}"
        )
        with sqlite3.connect(backup_path) as backup_conn:
            conn.backup(backup_conn)
        print(f"\nBackup written: {backup_path}")

        with conn:
            if alert_ids:
                placeholders = ",".join("?" for _ in alert_ids)
                conn.execute(
                    f"DELETE FROM broadcasts WHERE alert_id IN ({placeholders})", alert_ids
                )
                conn.execute(
                    f"DELETE FROM alerts WHERE id IN ({placeholders})", alert_ids
                )
            conn.execute(f"DELETE FROM camera_events WHERE {where}", params)
            if args.include_history and zone_ids:
                placeholders = ",".join("?" for _ in zone_ids)
                conn.execute(
                    f"DELETE FROM zone_threat_history WHERE zone_id IN ({placeholders})",
                    zone_ids,
                )

        removed_files = 0
        for path in snapshot_files:
            try:
                path.unlink()
                removed_files += 1
            except OSError as exc:
                print(f"  could not delete {path}: {exc}")

        print(f"Deleted alerts:          {len(alert_ids)}")
        print(f"Deleted camera events:   {event_count}")
        if args.include_history:
            print(f"Deleted history rows:    {history_count}")
        if args.include_snapshots:
            print(f"Deleted snapshot files:  {removed_files}")
        print("\nDone. Restart the backend; the next prediction cycle recomputes zone scores.")
    finally:
        conn.close()


if __name__ == "__main__":
    main()
