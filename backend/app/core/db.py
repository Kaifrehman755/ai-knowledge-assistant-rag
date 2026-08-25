from pymongo import MongoClient
from backend.app.core.config import settings

# Initialize MongoClient. It reuses connections using pymongo pooling.
client = MongoClient(settings.MONGODB_URI)

def get_db():
    """
    Returns the database instance from MONGODB_URI.
    Supports parsing custom db names from the connection string.
    """
    # Parse DB name from URI
    try:
        # e.g., mongodb://localhost:27017/rag_database -> rag_database
        parts = settings.MONGODB_URI.split("/")
        if len(parts) > 3:
            db_name = parts[3].split("?")[0]
        else:
            db_name = "rag_database"
        if not db_name:
            db_name = "rag_database"
    except Exception:
        db_name = "rag_database"
        
    return client[db_name]
