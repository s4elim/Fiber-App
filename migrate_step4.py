import os
import sqlite3

path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fiber.db")
con = sqlite3.connect(path)
cols = [r[1] for r in con.execute("PRAGMA table_info(splice)")]
if "splitter_out" not in cols:
    con.execute("ALTER TABLE splice ADD COLUMN splitter_out INTEGER")
    con.commit()
    print("splitter_out কলাম যোগ হয়েছে")
else:
    print("কলাম আগে থেকেই আছে")
con.close()