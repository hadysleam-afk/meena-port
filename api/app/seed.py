import random, secrets
from datetime import datetime, timedelta
from . import db, iso6346, compliance
from .security import hash_password

PORTS = [("EGALY","Alexandria","الإسكندرية","Mediterranean",31.2,29.88,46,1500000),("EGPSD","Port Said East","شرق بورسعيد","Mediterranean",31.26,32.3,24,3000000),
 ("EGDAM","Damietta","دمياط","Mediterranean",31.47,31.76,18,1500000),("EGSOK","Ain Sokhna","العين السخنة","Red Sea",29.6,32.35,22,2400000),
 ("EGDEK","El Dekheila","الدخيلة","Mediterranean",31.14,29.81,16,1000000),("EGSFG","Safaga","سفاجا","Red Sea",26.74,33.94,10,200000)]
VESSELS = [("Nile Meridian","Egypt","container",180000),("Delta Horizon","Panama","container",150000),("Sinai Voyager","Liberia","container",95000),("Cairo Star","Marshall Islands","container",120000),
 ("Red Sea Pioneer","Malta","container",60000),("Suez Courier","Egypt","feeder",24000),("Alexandria Wave","Cyprus","feeder",18000),("Pharos Trader","Egypt","general cargo",9000)]
# every name is invented for the demo
GOODS = ["Cotton fabric rolls","Ceramic tiles","Kitchen appliances","Auto spare parts (new)","Frozen beef","Olive oil, bottled","Plastic granules","Steel pipes","LED lighting","Mobile phone accessories","Wheat flour","Furniture parts","Cooking oil","Packaging film","Bicycle tires"]
FLAGGED = ["Consumer drones with cameras","Quadcopter drone spare batteries","Live falcons for breeding","Frozen chicken parts","Asbestos brake pads","Used laptops (7 years old)","Agricultural insecticide concentrate"]
ORIG = ["China","Turkey","Italy","Brazil","India","Germany","Spain","UAE"]

def seed(force=False):
    if db.one("SELECT 1 x FROM users") and not force: return
    rnd = random.Random(42)
    ids = {}
    for u, n, r in [("admin","Demo Admin","admin"),("officer","Demo Customs Officer","officer"),("agent","Demo Shipping Agent","agent"),("agent2","Demo Shipping Agent 2","agent")]:
        ids[u] = db.run("INSERT INTO users(username,name,role,pw) VALUES(?,?,?,?)", (u, n, r, hash_password(secrets.token_urlsafe(24))))
    for p in PORTS:
        db.run("INSERT INTO ports(code,name,name_ar,sea,lat,lon,berths,capacity_teu) VALUES(?,?,?,?,?,?,?,?)", p)
    now = datetime.utcnow().replace(microsecond=0)
    for i, (n, fl, k, cap) in enumerate(VESSELS):
        st = ["arrived","berthed","berthed","scheduled","scheduled","departed","scheduled","arrived"][i]
        eta = (now + timedelta(hours=rnd.randint(-60, 120))).isoformat(sep=" ")
        db.run("INSERT INTO vessels(name,imo,flag,kind,port_id,status,eta,berth,teu_capacity) VALUES(?,?,?,?,?,?,?,?,?)",
               (n, f"IMO{9000000+i*137}", fl, k, i % 6 + 1, st, eta, f"B{rnd.randint(1,12)}", cap // 14))
    types = ["20GP","40GP","40HC","20RF","40RF"]
    serial = 100
    for v in range(1, len(VESSELS) + 1):
        vp = db.one("SELECT port_id,status FROM vessels WHERE id=?", (v,))
        for _ in range(rnd.randint(7, 11)):
            serial += rnd.randint(3, 40)
            num = iso6346.make(rnd.choice(["MSC","CMA","MAE","HLC","EGM"]), serial)
            st = {"scheduled":"on_vessel","arrived":"discharged","berthed":rnd.choice(["discharged","in_yard","customs_hold"]),"departed":"gated_out"}[vp["status"]]
            cid = db.run("INSERT INTO containers(number,ctype,seal,vessel_id,port_id,status,location,weight_kg,owner_id) VALUES(?,?,?,?,?,?,?,?,?)",
                (num, rnd.choice(types), f"SL{rnd.randint(100000,999999)}", v, vp["port_id"], st, f"Yard {rnd.choice('ABCD')}-{rnd.randint(1,40)}" if st in("in_yard","customs_hold","discharged") else None, rnd.randint(4000, 26000), ids['agent'] if rnd.random() < 0.67 else ids['agent2']))
            db.run("INSERT INTO events(container_id,text,actor) VALUES(?,?,?)", (cid, "Container registered (sample data)", "system"))
            flagged = rnd.random() < 0.22
            for d in ([rnd.choice(FLAGGED)] if flagged else []) + [rnd.choice(GOODS) for _ in range(rnd.randint(1, 2))]:
                res = compliance.check(d)
                import json
                db.run("INSERT INTO items(container_id,description,hs_code,qty,origin,compliance,matches) VALUES(?,?,?,?,?,?,?)",
                       (cid, d, f"{rnd.randint(10,98)}{rnd.randint(10,99)}.{rnd.randint(10,99)}", rnd.randint(1, 800), rnd.choice(ORIG), res["status"], json.dumps(res["matches"])))
                if res["status"] != "clear" and st != "on_vessel":
                    db.run("UPDATE containers SET status='customs_hold' WHERE id=?", (cid,))
