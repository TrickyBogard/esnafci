"""Populate an isolated, freshly created demo database with synthetic data."""
from pathlib import Path
import core, imports, finance, simulation, automation, publishing, read_workspace

def populate(path):
    if Path(path).exists():
        raise ValueError("Demo veritabanı mevcut; üzerine yazılmaz.")
    core.init(path)
    simulation.init(path); finance.init(path); automation.init(path)
    read_workspace.init(path); publishing.init(path)
    sample=Path(__file__).resolve().parent/"samples"
    imports.import_products(path,"products-demo.csv",(sample/"products-demo.csv").read_bytes())
    for sku,name,barcode,cost,stock in [
        ("DEMO-004","Örnek pamuklu havlu","0000000000004","85.00","18"),
        ("DEMO-005","Örnek masa lambası","0000000000005","220.00","12"),
        ("DEMO-006","Örnek bez çanta","0000000000006","42.00","24"),
        ("DEMO-007","Örnek oyuncak top","0000000000007","32.50","8"),
        ("DEMO-008","Örnek seramik tabak","0000000000008","78.00","2"),
    ]:
        core.save_product(path,sku,name,barcode,"TRY",cost,stock)
    products,channels,_=core.read_all(path)
    for idx,p in enumerate(products):
        for c in (channels[idx%6],channels[(idx+1)%6]):
            price=p["cost"]*2+2500
            core.save_offer(path,p["sku"],str(c["id"]),f'{p["sku"]}-{c["id"]}',core.format_amount(price),"0",core.format_amount(price//10),"15","5")
    run=simulation.create_run(path)
    simulation.place_manual(path,run,channels[0]["id"],"DEMO-ORDER-01","DEMO-001","1")
    simulation.place_manual(path,run,channels[1]["id"],"DEMO-ORDER-02","DEMO-002","1")
    simulation.place_manual(path,run,channels[2]["id"],"DEMO-ORDER-03","DEMO-005","2")
    finance.load_demo(path,sample)
    read_workspace.load_demo(path)
    rid=automation.create_demo(path)
    automation.preview(path,rid,"both","0","20")
    publishing.demo_workflow(path)
