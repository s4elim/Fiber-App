import os
import sqlite3

path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fiber.db")
con = sqlite3.connect(path)

cols = [r[1] for r in con.execute("PRAGMA table_info(splice)")]
if "splitter_id" not in cols:
    con.execute("ALTER TABLE splice ADD COLUMN splitter_id INTEGER")


def first_splitter(node_id):
    r = con.execute("SELECT id FROM splitter WHERE node_id=? ORDER BY id LIMIT 1",
                    (node_id,)).fetchone()
    return r[0] if r else None


# 1) Move previous TJ splitter values into the Splitter table
for nid, ratio in con.execute(
        "SELECT id, splitter FROM node WHERE type='tj' AND splitter IS NOT NULL "
        "AND splitter != 'none'").fetchall():
    if not first_splitter(nid):
        con.execute("INSERT INTO splitter(node_id, ratio, label) VALUES (?,?,'S1')",
                    (nid, ratio))

# 2) Add splitter_id to splitter input splices
for sid, nid in con.execute(
        "SELECT id, node_id FROM splice WHERE to_splitter=1 AND splitter_id IS NULL").fetchall():
    sp = first_splitter(nid)
    if sp:
        con.execute("UPDATE splice SET splitter_id=? WHERE id=?", (sp, sid))

# 3) Move step 4 splitter-port customers to splitter_port and free the cores
for (rid, nid, cust, onu, patch, port, by) in con.execute(
        "SELECT id,node_id,customer_id,onu_id,patch_cord,splitter_out,created_by "
        "FROM splice WHERE customer_id IS NOT NULL AND splitter_out IS NOT NULL").fetchall():
    sp = first_splitter(nid)
    if sp:
        con.execute("INSERT INTO splitter_port(splitter_id,port_no,customer_id,onu_id,"
                    "patch_cord,created_by) VALUES (?,?,?,?,?,?)",
                    (sp, port, cust, onu, patch, by))
        con.execute("DELETE FROM splice WHERE id=?", (rid,))

con.commit()
con.close()
print("maigreshn End")