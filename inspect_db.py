from config.database import engine
from sqlalchemy import inspect, text

insp = inspect(engine)
print("engine url:", engine.url)
print()
with engine.connect() as c:
    for t in sorted(insp.get_table_names()):
        try:
            n = c.execute(text(f'SELECT COUNT(*) FROM "{t}"')).scalar()
            print(f"{t:30} {n:>6} rows")
        except Exception as e:
            print(f"{t:30} ERR {e}")
