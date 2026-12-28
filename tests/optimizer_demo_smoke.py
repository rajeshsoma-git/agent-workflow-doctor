"""Browser/Python parity tests for the fixed two-task synthetic demo."""
import json
import os
import random
import tempfile
from pathlib import Path
from playwright.sync_api import sync_playwright
from agent_workflow_doctor import optimize_scenarios

ROOT = Path(__file__).resolve().parents[1]
URL = (ROOT / "docs/optimizer-demo.html").as_uri()
def parity(page):
    inputs=page.evaluate("formInputs()")
    expected=optimize_scenarios(inputs["baseline"],inputs["manifest"],inputs["policy"])
    actual=page.evaluate("evaluate(formInputs())")
    assert len(actual)==len(expected["inputs"])==7
    table=page.locator("#rows tr").evaluate_all("(rows)=>rows.map(r=>({id:r.id.slice(4),status:r.dataset.status,cells:[...r.cells].map(c=>c.textContent)}))")
    for a,e,t in zip(actual,expected["inputs"],table):
        assert (a["id"],a["duration"],a["cost"],a["status"],a["dominated_by"])==(e["id"],e["makespan_ms"],e["total_cost_microusd"],e["status"],e["dominated_by"]), (inputs,a,e)
        assert a["checks"]=={c["name"]:c["status"] for c in e["checks"]},(inputs,a,e)
        assert (t["id"],t["status"],t["cells"][1],t["cells"][2])==(e["id"],e["status"],str(e["makespan_ms"])+" ms","Unknown" if e["total_cost_microusd"] is None else str(e["total_cost_microusd"]))
    assert page.locator("#frontierCount").inner_text()==str(len(expected["pareto_ids"]))
    assert page.locator("#blockedCount").inner_text()==str(len(expected["blocked_ids"])+len(expected["infeasible_ids"]))
    assert page.locator("#unknownCount").inner_text()==str(len(expected["incomparable_ids"]))
    assert page.locator("#plot circle").count() == len(set((x["duration"],x["cost"]) for x in actual if x["cost"] is not None))
    return inputs

with sync_playwright() as p:
    kwargs={"headless":True}
    if os.getenv("CHROMIUM_EXECUTABLE"):kwargs["executable_path"]=os.environ["CHROMIUM_EXECUTABLE"]
    browser=p.chromium.launch(**kwargs)
    page=browser.new_page(viewport={"width":1360,"height":1050},accept_downloads=True)
    errors=[];network=[]
    page.on("pageerror",lambda exc:errors.append(str(exc)))
    page.on("request",lambda req:network.append(req.url) if req.url.startswith(("https:","http:")) else None)
    page.goto(URL); parity(page)
    out=Path(os.environ.get("DEMO_SCREENSHOTS",tempfile.gettempdir()));out.mkdir(exist_ok=True)
    page.screenshot(path=out/"optimizer-desktop.png",full_page=True)
    for mode in ["tight","cheap","both","parallel","reset"]:
        page.locator("#"+mode).click();parity(page)
    rng=random.Random(20261228)
    for i in range(180):
        vals={"latency":rng.randrange(141),"cost":rng.randrange(81),"customDuration":rng.randrange(101),"customCost":rng.randrange(61)}
        checks={k:bool(rng.randrange(2)) for k in ["costEnabled","topology","unknown"]}
        page.evaluate("""({vals,checks})=>{for(const [k,v] of Object.entries(vals))document.getElementById(k).value=String(v);for(const [k,v] of Object.entries(checks))document.getElementById(k).checked=v;document.getElementById("latency").dispatchEvent(new Event("input",{bubbles:true}))}""",{"vals":vals,"checks":checks})
        parity(page)
    page.locator("#reset").click()
    inputs=parity(page)
    with tempfile.TemporaryDirectory() as tmp:
        for button,key in [("downloadBaseline","baseline"),("downloadManifest","manifest"),("downloadPolicy","policy")]:
            with page.expect_download() as info:page.locator("#"+button).click()
            path=Path(tmp)/info.value.suggested_filename;info.value.save_as(path)
            assert json.loads(path.read_text())==inputs[key]
    page.set_viewport_size({"width":390,"height":844});page.screenshot(path=out/"optimizer-mobile.png",full_page=True)
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    page.locator("#tight").focus();page.keyboard.press("Enter");assert page.locator("#latencyValue").inner_text()=="30 ms";parity(page)
    assert not errors,errors
    assert not network,network
    print("188 UI states match Python optimizer; download replay, keyboard, mobile width and zero network verified.")
    browser.close()
