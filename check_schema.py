import os
import sqlite3

path = r"c:\Users\subba\OneDrive\Desktop\uday\uh billing system billing\uh billing system pos"
os.chdir(path)

import main

conn = sqlite3.connect('snack_city.db')
print(conn.execute('PRAGMA table_info(users)').fetchall())
conn.close()
