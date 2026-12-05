import argparse
from datetime import datetime, timedelta, timezone

from pymongo.collection import Collection
from pymongo.errors import PyMongoError

from database import get_database


DEMO_REPORTS = (
    {
        "demo_key": "leaking-tap-patna",
        "issue_type": "Leaking public tap",
        "area": "Gandhi Maidan, Ward 5",
        "description": (
            "Demo report: water continues to drip from the public tap near "
            "the east entrance."
        ),
        "state": "Bihar",
        "district": "Patna",
        "status": "Pending",
        "days_ago": 1,
    },
    {
        "demo_key": "handpump-gaya",
        "issue_type": "Broken handpump",
        "area": "Bodh Gaya, Ward 3",
        "description": (
            "Demo report: the handpump handle is difficult to operate and "
            "the pump is not supplying water."
        ),
        "state": "Bihar",
        "district": "Gaya",
        "status": "In Progress",
        "days_ago": 2,
    },
    {
        "demo_key": "water-supply-lucknow",
        "issue_type": "Water supply problem",
        "area": "Aliganj, Sector K",
        "description": (
            "Demo report: residents report an intermittent water supply "
            "during the morning."
        ),
        "state": "Uttar Pradesh",
        "district": "Lucknow",
        "status": "Pending",
        "days_ago": 3,
    },
    {
        "demo_key": "overflowing-tank-kolkata",
        "issue_type": "Overflowing water tank",
        "area": "Salt Lake, Block B",
        "description": (
            "Demo report: the overhead tank appears to overflow after the "
            "water supply starts."
        ),
        "state": "West Bengal",
        "district": "Kolkata",
        "status": "Resolved",
        "days_ago": 5,
    },
    {
        "demo_key": "possible-contamination-ranchi",
        "issue_type": "Possible water contamination",
        "area": "Morabadi, Ward 4",
        "description": (
            "Demo report: a resident noticed an unusual odor in the tap "
            "water; water quality has not been verified."
        ),
        "state": "Jharkhand",
        "district": "Ranchi",
        "status": "Pending",
        "days_ago": 7,
    },
    {
        "demo_key": "leaking-pipe-muzaffarpur",
        "issue_type": "Leaking public tap",
        "area": "Brahampura, Ward 12",
        "description": (
            "Demo report: water is pooling around a public standpipe after "
            "use."
        ),
        "state": "Bihar",
        "district": "Muzaffarpur",
        "status": "In Progress",
        "days_ago": 10,
    },
)


def seed_demo_data(
    reports: Collection,
    now: datetime | None = None,
) -> tuple[int, int]:
    now = now or datetime.now(timezone.utc)
    reports.create_index("demo_key", unique=True, sparse=True)

    inserted = 0
    existing = 0
    for seed_report in DEMO_REPORTS:
        document = {
            key: value
            for key, value in seed_report.items()
            if key != "days_ago"
        }
        document.update(
            {
                "reporter_name": "Hydroniq demo",
                "is_demo": True,
                "created_at": now - timedelta(days=seed_report["days_ago"]),
            }
        )
        result = reports.update_one(
            {"demo_key": document["demo_key"]},
            {"$setOnInsert": document},
            upsert=True,
        )
        if result.upserted_id is None:
            existing += 1
        else:
            inserted += 1

    return inserted, existing


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Insert clearly labeled, idempotent demo reports into MongoDB."
    )
    parser.parse_args()

    try:
        inserted, existing = seed_demo_data(get_database()["reports"])
    except (PyMongoError, RuntimeError) as error:
        parser.exit(
            1,
            f"Could not seed MongoDB demo reports ({type(error).__name__}). "
            "Check database configuration, network access, and Atlas IP access list.\n",
        )

    print(
        f"Demo seed complete: inserted {inserted}, "
        f"already present {existing} (total {len(DEMO_REPORTS)})."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
