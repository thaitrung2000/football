import sqlite3

from football_predictor.config import DATABASE_PATH

conn = sqlite3.connect(DATABASE_PATH)
cursor = conn.cursor()

cursor.execute("""
    SELECT league, COUNT(*)
    FROM api_ninjas_fixtures
    GROUP BY league
    ORDER BY league
""")

print("\nTHONG KE DU LIEU CAC GIAI")
print("-" * 40)

total = 0

for league, count in cursor.fetchall():
    print(f"{league}: {count} tran")
    total += count

print("-" * 40)
print("TONG SO TRAN:", total)

conn.close()