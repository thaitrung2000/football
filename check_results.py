import sqlite3

from football_predictor.config import DATABASE_PATH

conn = sqlite3.connect(DATABASE_PATH)
cursor = conn.cursor()

cursor.execute("""
    SELECT status, COUNT(*)
    FROM api_ninjas_fixtures
    GROUP BY status
    ORDER BY status
""")

print("\nTHONG KE TRANG THAI TRAN DAU")
print("-" * 40)

for status, count in cursor.fetchall():
    print(f"{status}: {count} tran")

cursor.execute("""
    SELECT COUNT(*)
    FROM api_ninjas_fixtures
    WHERE home_score IS NOT NULL
      AND away_score IS NOT NULL
""")

print("-" * 40)
print("So tran co ty so:", cursor.fetchone()[0])

conn.close()