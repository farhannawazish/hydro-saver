import sys

from database import get_database
from pymongo.errors import (
    OperationFailure,
    PyMongoError,
    ServerSelectionTimeoutError,
)

try:
    database = get_database()
    database.command("ping")
    print(f"MongoDB connection successful! Database: {database.name}")
except OperationFailure as error:
    code_name = (error.details or {}).get("codeName", "unknown")
    sys.exit(
        "MongoDB rejected authentication or permissions "
        f"(code {error.code}, {code_name}). Verify the Atlas database user, "
        "password, and authSource."
    )
except ServerSelectionTimeoutError:
    sys.exit(
        "Could not reach MongoDB. Check the cluster address, network access, "
        "and Atlas IP access list."
    )
except RuntimeError as error:
    sys.exit(str(error))
except PyMongoError as error:
    sys.exit(f"MongoDB connection failed ({type(error).__name__}).")
