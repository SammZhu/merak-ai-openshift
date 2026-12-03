"""One leaf SQL operation, invoked by Ansible via oc exec stdin, never a workflow."""
import json
import sys
import pymysql

p = json.load(sys.stdin)
root = None
used_bootstrap = False
for password in [p["root_password"], p["initial_root_password"]]:
    try:
        root = pymysql.connect(host="merak-matrixone", port=6001, user="root", password=password, autocommit=True, connect_timeout=10)
        used_bootstrap = password == p["initial_root_password"]
        break
    except pymysql.err.OperationalError as e:
        if e.args[0] not in (1045, 20101):
            raise
if root is None:
    raise RuntimeError("Neither stored nor initial root credential was accepted")
with root:
    with root.cursor() as c:
        if used_bootstrap:
            c.execute("ALTER USER root IDENTIFIED BY %s", (p["root_password"],))
        c.execute("CREATE DATABASE IF NOT EXISTS merak_knowledge")
        c.execute("CREATE USER IF NOT EXISTS merak_kb IDENTIFIED BY %s", (p["app_password"],))
        c.execute("CREATE ROLE IF NOT EXISTS merak_kb_role")
        c.execute("GRANT CONNECT ON ACCOUNT * TO merak_kb_role")
        c.execute("GRANT CREATE TABLE, DROP TABLE ON DATABASE merak_knowledge TO merak_kb_role")
        c.execute("GRANT ALL ON TABLE merak_knowledge.* TO merak_kb_role")
        c.execute("GRANT merak_kb_role TO merak_kb")
with pymysql.connect(host="merak-matrixone", port=6001, user="sys:merak_kb:merak_kb_role", password=p["app_password"], database="merak_knowledge", autocommit=True, connect_timeout=10) as conn:
    with conn.cursor() as c:
        c.execute("SELECT version(), l2_distance('[1,0]', '[0,1]')")
        version, distance = c.fetchone()
        print(json.dumps({"version": version, "vector_function": float(distance), "application_user_connected": True}))
