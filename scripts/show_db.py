"""Show what the demo must show: schema rule, SQL query, one Mongo document, human-case query."""
import json

import _path  # noqa: F401

from app import config, db_mongo, db_pg


def print_schedule(rows):
    last = None
    for r in rows:
        if r["technician"] != last:
            last = r["technician"]
            print(f"\n{last}")
        print(f"  {config.SLOTS[r['slot']]:14} {r['customer']:16} {r['appliance']:16} {r['status']}")


if __name__ == "__main__":
    print("SQL query: tomorrow's schedule by technician")
    print(db_pg.SCHEDULE_SQL)
    print_schedule(db_pg.tomorrows_schedule())

    print("\nDouble-booking test: book technician T1 twice in the same slot")
    row = db_pg.query("SELECT * FROM schedule WHERE technician_id='T1' AND status<>'cancelled' LIMIT 1")[0]
    try:
        db_pg.query("INSERT INTO schedule (visit_id,technician_id,visit_date,slot,status) "
                    "VALUES ('V03','T1',%s,%s,'booked')", row["visit_date"], row["slot"])
        print("  ERROR: double booking was allowed")
    except Exception as exc:
        print("  Blocked by PostgreSQL:", str(exc).splitlines()[0])

    print("\nMongoDB: one saved document (extractions)")
    doc = db_mongo.db().extractions.find_one({"customer_id": "C01"}, {"_id": 0})
    print(json.dumps(doc, indent=2, default=str, ensure_ascii=False))

    print("\nMongoDB query: db.decision_logs.find({sent_to_human: true})")
    for c in db_mongo.human_cases():
        print(f"  {c['customer_id']}  {c.get('priority','normal'):6}  {c['reason']}")
