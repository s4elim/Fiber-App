import os
import sqlite3

base = os.environ.get("COMPANY_DIR", os.path.dirname(os.path.abspath(__file__)))
con = sqlite3.connect(os.path.join(base, "fiber.db"))

for sql in [
    "CREATE INDEX IF NOT EXISTS ix_node_geo ON node(lat, lng)",
    "CREATE INDEX IF NOT EXISTS ix_link_from ON fiber_link(from_node)",
    "CREATE INDEX IF NOT EXISTS ix_link_to ON fiber_link(to_node)",
    "CREATE INDEX IF NOT EXISTS ix_core_link ON core_allocation(link_id)",
    "CREATE INDEX IF NOT EXISTS ix_splice_node ON splice(node_id)",
    "CREATE INDEX IF NOT EXISTS ix_splice_cust ON splice(customer_id)",
    "CREATE INDEX IF NOT EXISTS ix_splitter_node ON splitter(node_id)",
    "CREATE INDEX IF NOT EXISTS ix_sport_spl ON splitter_port(splitter_id)",
    "CREATE INDEX IF NOT EXISTS ix_sport_cust ON splitter_port(customer_id)",
    "CREATE INDEX IF NOT EXISTS ix_log_time ON activity_log(created_at)",
]:
    con.execute(sql)
con.commit()
con.close()
print("ইনডেক্স তৈরি হয়েছে")