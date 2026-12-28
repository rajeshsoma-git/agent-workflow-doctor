"""Optional local browser checks: python tests/browser_smoke.py (Playwright + Chromium)."""
import os
from pathlib import Path
import tempfile
import json
from playwright.sync_api import sync_playwright
from agent_workflow_doctor import render_report

ROOT = Path(__file__).resolve().parents[1]
def load(name): return json.loads((ROOT/"examples"/name).read_text())
def main():
    b=load("regression-baseline.json");c=load("regression-candidate.json");p=load("regression-policy.json")
    with tempfile.TemporaryDirectory() as tmp, sync_playwright() as pw:
        f=Path(tmp)/"report.html";f.write_text(render_report(b,c,p))
        browser=pw.chromium.launch(**({"executable_path":os.environ["CHROMIUM_PATH"]} if os.getenv("CHROMIUM_PATH") else {}))
        for width,height in [(1280,900),(390,844)]:
            page=browser.new_page(viewport={"width":width,"height":height})
            errors=[];requests=[]
            page.on("pageerror",lambda error:errors.append(str(error)))
            page.on("request",lambda request:requests.append(request.url))
            page.goto(f.as_uri());page.wait_for_function("document.querySelector('#gateStatus').textContent==='FAIL'")
            assert page.locator("#time").inner_text()=="7.9 s"
            assert page.locator("#cost").inner_text()=="$0.02"
            assert page.locator("#budgetRows tr").count()==5
            assert page.locator("#timeline .task").count()==5
            page.get_by_role("button",name="Baseline",exact=True).click()
            assert page.locator("#time").inner_text()=="5.7 s"
            page.get_by_role("button",name="Candidate",exact=True).click()
            page.get_by_role("checkbox",name="Critical only").check()
            assert page.locator("#timeline .task").count()==4
            page.get_by_role("button",name="Reset filters").click()
            page.get_by_role("searchbox").fill("policy")
            assert page.locator("#timeline .task").count()==1
            assert page.locator("#detail h3").inner_text()=="policy"
            page.locator("#detail").get_by_role("button",name="generate",exact=True).click()
            assert page.locator("#detail h3").inner_text()=="generate"
            assert page.locator("#timeline .task").count()==5
            page.get_by_role("searchbox").fill("does-not-exist")
            assert page.locator("#timeline .task").count()==0
            assert page.locator("#detail").inner_text()=="No task selected."
            page.get_by_role("button",name="Reset filters").click()
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
            assert not errors,errors
            assert all(url.startswith("file:") for url in requests),requests
            if os.environ.get("WORKFLOW_SCREENSHOT"):
                page.screenshot(path=os.environ["WORKFLOW_SCREENSHOT"]+str(width)+".png",full_page=True)
            print(f"{width}x{height}: desktop/mobile interaction checks passed; no page errors or external requests")
            page.close()
        single=Path(tmp)/"single.html";single.write_text(render_report({"tasks":[{"id":"zero","duration_ms":0}]}))
        page=browser.new_page();page.goto(single.as_uri());assert page.locator("#time").inner_text()=="0 ms"
        assert page.locator("#tabs").is_hidden();assert page.locator("#budget-panel").is_hidden()
        assert page.locator("#cost").inner_text()=="Unknown";assert page.locator("#timeline .task").count()==1
        print("single zero-duration graph: 5 assertions passed")
        browser.close()
if __name__=="__main__":main()
