from backend.db import database_path, initialize, open_database


if __name__ == "__main__":
    path = database_path()
    engine = open_database(path)
    try:
        initialize(engine)
    finally:
        engine.dispose()
    print(f"Demo data ready in {path}")
