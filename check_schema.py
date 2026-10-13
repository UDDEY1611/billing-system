import os
import sqlite3

path = r"c:\Users\subba\OneDrive\Desktop\uday\snack city billing\snack city pos"
os.chdir(path)

import main

conn = sqlite3.connect('snack_city.db')
print(conn.execute('PRAGMA table_info(users)').fetchall())
conn.close()
