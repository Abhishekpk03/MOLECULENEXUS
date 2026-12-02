"""Exercise the real application in headless Chrome using the DevTools protocol.

Uses an isolated browser profile and writes route screenshots, accessibility
results and visual comparisons inside the workspace. Run against a QA database.
"""

import argparse
import base64
import json
import os
from pathlib import Path
import subprocess
import time
import traceback
from urllib.request import Request, urlopen
from websockets.sync.client import connect


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "runtime" / "browser-tests"
OUTPUT.mkdir(parents=True, exist_ok=True)


class Browser:
    def __init__(self):
        self.profile = OUTPUT / f"profile-{int(time.time())}"
        executable = os.environ.get("NEXUS_TEST_BROWSER", r"C:\Program Files\Google\Chrome\Application\chrome.exe")
        args = [executable, "--headless=new", "--no-sandbox", "--disable-breakpad", "--disable-crash-reporter", "--disable-background-networking", "--disable-sync", "--no-first-run", "--no-default-browser-check",
                "--remote-debugging-port=0", f"--user-data-dir={self.profile}", "--window-size=1440,1000", "about:blank"]
        self.chrome_log = (OUTPUT / "chrome.log").open("w", encoding="utf-8")
        options = {"stdout": subprocess.DEVNULL, "stderr": self.chrome_log}
        if os.name == "nt":
            options["creationflags"] = subprocess.CREATE_NO_WINDOW
        self.process = subprocess.Popen(args, **options)
        deadline = time.monotonic() + 25
        port_file = self.profile / "DevToolsActivePort"
        while not port_file.exists() and time.monotonic() < deadline:
            if self.process.poll() is not None:
                raise RuntimeError("Headless Chrome exited before its debugging port opened.")
            time.sleep(.2)
        port = port_file.read_text().splitlines()[0]
        with urlopen(f"http://127.0.0.1:{port}/json/list") as response:
            target = next(item for item in json.load(response) if item["type"] == "page")
        self.connection_context = connect(target["webSocketDebuggerUrl"], max_size=16 * 1024 * 1024, proxy=None, compression=None)
        self.socket = self.connection_context.__enter__()
        self.sequence = 0
        self.events = []
        self.call("Page.enable")
        self.call("Runtime.enable")
        self.call("Network.enable")
        self.call("Emulation.setDeviceMetricsOverride", {"width": 1440, "height": 1000, "deviceScaleFactor": 1, "mobile": False})
        self.call("Browser.setDownloadBehavior", {"behavior": "allow", "downloadPath": str(OUTPUT / "downloads")})

    def call(self, method, parameters=None):
        self.sequence += 1
        sequence = self.sequence
        self.socket.send(json.dumps({"id": sequence, "method": method, "params": parameters or {}}))
        while True:
            response = json.loads(self.socket.recv(timeout=60))
            if response.get("id") == sequence:
                if "error" in response:
                    raise RuntimeError(f"{method} failed. {response['error']}")
                return response.get("result", {})
            self.events.append(response)

    def evaluate(self, expression):
        result = self.call("Runtime.evaluate", {"expression": expression, "returnByValue": True, "awaitPromise": True})
        if "exceptionDetails" in result:
            raise RuntimeError(result["exceptionDetails"].get("text", "Browser evaluation failed"))
        return result.get("result", {}).get("value")

    def wait(self, expression, seconds=25):
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            if self.evaluate(expression):
                return
            time.sleep(.15)
        raise TimeoutError(f"Browser condition timed out. {expression}")

    def navigate(self, url):
        self.call("Page.navigate", {"url": url})
        self.wait("document.readyState === 'complete'")
        self.wait("Boolean(document.querySelector('h1')) && !document.querySelector('.loading-state')")
        time.sleep(.25)

    def fill(self, selector, value):
        self.evaluate(f"""(() => {{ const element = document.querySelector({json.dumps(selector)}); if (!element) throw new Error('Field missing');
const prototype = element.tagName === 'TEXTAREA' ? HTMLTextAreaElement.prototype : element.tagName === 'SELECT' ? HTMLSelectElement.prototype : HTMLInputElement.prototype;
Object.getOwnPropertyDescriptor(prototype, 'value').set.call(element, {json.dumps(str(value))});
element.dispatchEvent(new Event('input', {{ bubbles: true }})); element.dispatchEvent(new Event('change', {{ bubbles: true }})); }})()""")

    def button(self, text):
        self.evaluate(f"""(() => {{ const scope = document.querySelector('[role=dialog]') || document; const element = [...scope.querySelectorAll('button,a')].find(element => element.textContent.trim() === {json.dumps(text)}); if (!element || element.disabled) throw new Error('Button missing or disabled ' + {json.dumps(text)}); element.click(); }})()""")

    def select(self, label, value):
        self.evaluate(f"""(() => {{ const field = [...document.querySelectorAll('.select-field')].find(element => element.querySelector('span')?.textContent.trim() === {json.dumps(label)});
const element = field?.querySelector('select'); if (!element) throw new Error('Select field missing'); Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, 'value').set.call(element, {json.dumps(value)}); element.dispatchEvent(new Event('change', {{bubbles:true}})); }})()""")

    def screenshot(self, filename):
        self.evaluate("document.activeElement?.blur(); window.scrollTo(0,0)")
        capture = self.call("Page.captureScreenshot", {"format": "png", "captureBeyondViewport": False})
        destination = OUTPUT / filename
        destination.write_bytes(base64.b64decode(capture["data"]))
        return destination

    def api(self, path, body=None, method="GET"):
        options = {"method": method, "headers": {"Content-Type": "application/json"}}
        if body is not None:
            options["body"] = json.dumps(body)
        expression = f"""(async () => {{ const options = {json.dumps(options)}; const csrf = document.cookie.split('; ').find(item => item.startsWith('nexus_csrf='))?.split('=')[1]; if (csrf) options.headers['X-Nexus-CSRF'] = csrf;
const response = await fetch('/api/v1' + {json.dumps(path)}, options); const data = await response.json(); if (!response.ok) throw new Error('API ' + response.status + ' ' + JSON.stringify(data)); return data; }})()"""
        return self.evaluate(expression)

    def close(self):
        try:
            self.connection_context.__exit__(None, None, None)
        finally:
            self.process.terminate()
            try:
                self.process.wait(timeout=8)
            except subprocess.TimeoutExpired:
                self.process.kill()


def compare_visual(screenshot, baseline, update_baselines=False):
    from PIL import Image, ImageChops
    baseline.parent.mkdir(parents=True, exist_ok=True)
    if update_baselines or not baseline.exists():
        baseline.write_bytes(screenshot.read_bytes())
        return {"status": "baseline_created", "approved_baseline": False}
    first, second = Image.open(baseline).convert("RGB"), Image.open(screenshot).convert("RGB")
    if first.size != second.size:
        return {"status": "size_changed"}
    difference = ImageChops.difference(first, second)
    pixels = difference.get_flattened_data() if hasattr(difference, "get_flattened_data") else difference.getdata()
    changed = sum(1 for pixel in pixels if max(pixel) > 20) / (first.width * first.height)
    if changed >= .02:
        difference.save(OUTPUT / f"diff-{screenshot.name}")
    return {"status": "passed" if changed < .02 else "changed", "changed_pixel_fraction": changed, "approved_baseline": False}


def audit_routes(browser, base_url, update_baselines=False):
    projects = browser.api("/projects")["items"]
    target = browser.api("/targets")["items"][0]
    molecule = browser.api("/molecules")["items"][0]
    routes = ["/dashboard", "/projects", f"/projects/{projects[0]['id']}", "/targets", f"/targets/{target['id']}", "/molecules", f"/molecules/{molecule['id']}",
              "/design-studio", "/model-observatory", "/model-router", "/analysis", "/virtual-chemistry", "/candidates", "/experiments", "/active-learning", "/feedback", "/reports", "/governance", "/settings"]
    axe_source = (ROOT / "frontend/node_modules/axe-core/axe.min.js").read_text(encoding="utf-8")
    results = []
    baselines = OUTPUT / "baselines"
    baselines.mkdir(exist_ok=True)
    for index, route in enumerate(routes):
        if route.count("/") == 1:
            browser.evaluate(f"document.querySelector('a.nav-link[href={json.dumps(route)}]').click()")
            browser.wait(f"location.pathname === {json.dumps(route)} && !document.querySelector('.loading-state')")
            time.sleep(.35)
        else:
            browser.navigate(base_url + route)
        browser.evaluate(axe_source)
        accessibility = browser.evaluate("(async () => { const result = await axe.run(document, { runOnly: { type: 'tag', values: ['wcag2a','wcag2aa','wcag21aa','best-practice'] } }); return result.violations.map(item => ({ id:item.id, impact:item.impact, description:item.description, nodes:item.nodes.map(node=>({target:node.target,summary:node.failureSummary})) })); })()")
        metadata = browser.evaluate("({ heading: document.querySelector('h1')?.textContent, path: location.pathname, overflow: document.documentElement.scrollWidth > innerWidth + 2, apiError: Boolean(document.querySelector('.error-state')), navLinks: document.querySelectorAll('.nav-link').length })")
        filename = f"route-{index + 1:02d}-{route.split('/')[1]}.png"
        screenshot = browser.screenshot(filename)
        baseline = baselines / filename
        visual = compare_visual(screenshot, baseline, update_baselines)
        result = {"route": route, **metadata, "accessibility_violations": accessibility, "visual": visual}
        results.append(result)
        print(json.dumps({"route": route, "heading": metadata["heading"], "accessibility_violations": len(accessibility), "overflow": metadata["overflow"], "visual": visual["status"]}), flush=True)
    return results


def accessibility_audit(browser):
    browser.evaluate((ROOT / "frontend/node_modules/axe-core/axe.min.js").read_text(encoding="utf-8"))
    return browser.evaluate("(async () => { const result = await axe.run(document, { runOnly: { type: 'tag', values: ['wcag2a','wcag2aa','wcag21aa','best-practice'] } }); return result.violations.map(item => ({id:item.id,impact:item.impact,nodes:item.nodes.map(node=>({target:node.target,summary:node.failureSummary}))})); })()")


def workflows(browser, base_url):
    browser.navigate(base_url + "/projects")
    browser.button("New project")
    browser.wait("Boolean(document.querySelector('[role=dialog]'))")
    name = f"QA Workflow {int(time.time())}"
    browser.fill("input[name=name]", name)
    browser.fill("input[name=disease_area]", "Public-data workflow quality assurance")
    browser.fill("textarea[name=description]", "Isolated development test records. No real laboratory execution or scientific prediction is asserted.")
    browser.button("Create project")
    browser.wait("!document.querySelector('[role=dialog]')")
    project = next(project for project in browser.api("/projects")["items"] if project["name"] == name)
    browser.navigate(base_url + "/targets")
    browser.button("Register target")
    browser.fill("input[name=name]", "QA EGFR target context")
    browser.fill("input[name=symbol]", "EGFR")
    browser.fill("input[name=family]", "Kinase")
    browser.fill("input[name=source_url]", "https://www.rcsb.org/structure/1M17")
    browser.button("Register target")
    browser.wait("!document.querySelector('[role=dialog]')")
    target = browser.api(f"/targets?project_id={project['id']}")["items"][0]
    browser.navigate(base_url + "/molecules")
    browser.button("Register molecule")
    browser.wait("Boolean(document.querySelector('input[name=name]'))")
    browser.fill("input[name=name]", "QA Ethanol connectivity")
    browser.fill("textarea[name=smiles]", "CCO")
    browser.fill("input[name=source_url]", "development-fixture:ethanol-connectivity")
    browser.button("Register structure")
    browser.wait("!document.querySelector('[role=dialog]')")
    molecule = browser.api(f"/molecules?project_id={project['id']}")["items"][0]
    browser.button("Import files")
    browser.wait("Boolean(document.querySelector('input[type=file]'))")
    document = browser.call("DOM.getDocument")
    node = browser.call("DOM.querySelector", {"nodeId": document["root"]["nodeId"], "selector": "input[type=file]"})
    browser.call("DOM.setFileInputFiles", {"nodeId": node["nodeId"], "files": [str(ROOT / "data/fixtures/ethanol.mol")]})
    browser.fill("input[name=source_url]", "development-fixture:coordinate-file")
    browser.button("Import with provenance")
    browser.wait("!document.querySelector('[role=dialog]')")
    coordinate_molecule = next(item for item in browser.api(f"/molecules?project_id={project['id']}")["items"] if "coordinate test fixture" in item["name"])
    browser.fill(".toolbar .search-field input", "no-such-molecule-qa")
    browser.wait("!document.querySelector('.data-table tbody tr') && Boolean(document.querySelector('.empty-state'))")
    browser.fill(".toolbar .search-field input", "")
    browser.wait("document.querySelectorAll('.data-table tbody tr').length === 2")
    browser.evaluate("[...document.querySelectorAll('.data-table input[type=checkbox]')].forEach(element=>element.click())")
    browser.button("Compare structures & properties")
    browser.wait("document.querySelectorAll('.comparison-column > h3').length === 2")
    assert browser.evaluate("[...document.querySelectorAll('.comparison-column')].every(element=>element.textContent.includes('Source-reported observations') && element.textContent.includes('Computational evidence'))") is True
    browser.screenshot("workflow-comparison.png")
    browser.call("Input.dispatchKeyEvent", {"type": "keyDown", "key": "Escape", "code": "Escape", "windowsVirtualKeyCode": 27})
    browser.wait("!document.querySelector('[role=dialog]')")
    browser.navigate(base_url + "/model-observatory")
    browser.button("Register model or dataset")
    browser.fill("input[name=name]", "QA activity adapter family")
    browser.fill("input[name=family]", "Declared development interface")
    browser.fill("input[name=supported_properties]", "pIC50")
    browser.fill("input[name=source_url]", "development-fixture:model-interface")
    browser.button("Register model family")
    browser.wait("!document.querySelector('[role=dialog] button[type=submit]').disabled")
    browser.button("Dataset release")
    browser.fill("input[name=name]", "QA model evidence manifest")
    browser.fill("input[name=version]", "qa-fixture-1")
    browser.fill("input[name=source_url]", "development-fixture:dataset-manifest")
    browser.fill("input[name=license]", "Declared workflow fixture only")
    browser.button("Register dataset release")
    browser.wait("!document.querySelector('[role=dialog] button[type=submit]').disabled")
    browser.button("Model version")
    browser.wait("Boolean(document.querySelector('textarea[name=validation]'))")
    browser.fill("input[name=version]", "qa-fixture-1")
    browser.fill("input[name=source_url]", "development-fixture:validation-interface")
    browser.button("Register model version for review")
    browser.wait("!document.querySelector('[role=dialog] button[type=submit]').disabled")
    registered_model = next(item for item in browser.api("/models")["items"] if item["project_id"] == project["id"])
    assert registered_model["versions"][0]["deployment_status"] == "awaiting_review"
    browser.evaluate("document.querySelector('[aria-label=\"Close dialog\"]').click()")
    browser.wait("!document.querySelector('[role=dialog]')")
    browser.fill(".toolbar .search-field input", "QA activity adapter family")
    browser.wait("document.querySelectorAll('.model-row').length === 1")
    browser.button("Inspect evidence")
    browser.button("Review model release")
    browser.wait("Boolean(document.querySelector('[role=dialog] textarea'))")
    browser.select("Decision", "rejected")
    browser.fill("[role=dialog] textarea", "Decline this declared QA fixture: no scientific validation evidence was supplied.")
    browser.evaluate("document.querySelector('[role=dialog] input[type=checkbox]').click()")
    browser.button("Record rejection")
    browser.wait("!document.querySelector('[role=dialog]')")
    registered_model = next(item for item in browser.api("/models")["items"] if item["project_id"] == project["id"])
    assert registered_model["versions"][0]["validation_status"] == "review_rejected"
    browser.navigate(base_url + "/model-router")
    browser.wait(f"Boolean(document.querySelector('.context-selectors option[value={json.dumps(molecule['id'])}]'))")
    browser.select("Molecular input", molecule["id"])
    browser.select("Target context", target["id"])
    browser.button("Evaluate routing")
    browser.wait("document.querySelectorAll('.data-table tbody tr').length === 1")
    routing = browser.api(f"/router/decisions?project_id={project['id']}")["items"][0]
    assert routing["molecule_id"] == molecule["id"] and routing["target_id"] == target["id"]
    assert routing["selected_model_version_id"] is None
    assert routing["explanation"]
    browser.navigate(base_url + f"/molecules/{coordinate_molecule['id']}")
    browser.wait("Boolean([...document.querySelectorAll('button')].find(button=>button.textContent.trim()==='Coordinates'))")
    browser.button("Coordinates")
    browser.wait("document.querySelectorAll('.coordinate-table tbody tr').length === 3")
    browser.evaluate("document.querySelector('.resize-handle').focus()")
    initial_width = browser.evaluate("document.querySelector('.resize-handle').getAttribute('aria-valuenow')")
    browser.call("Input.dispatchKeyEvent", {"type": "keyDown", "key": "ArrowLeft", "code": "ArrowLeft", "windowsVirtualKeyCode": 37})
    browser.wait(f"document.querySelector('.resize-handle').getAttribute('aria-valuenow') !== {json.dumps(initial_width)}")
    browser.screenshot("workflow-coordinate-evidence.png")
    browser.navigate(base_url + f"/molecules/{molecule['id']}")
    browser.button("Add to review")
    browser.fill("textarea[name=scientific_reason]", "Declared development fixture used to verify the human review workflow.")
    browser.button("Add to review")
    browser.wait("!document.querySelector('[role=dialog]')")
    browser.navigate(base_url + "/candidates")
    browser.button("Human candidate review")
    browser.wait("Boolean(document.querySelector('[role=dialog] input[type=checkbox]'))")
    assert browser.evaluate("[...document.querySelectorAll('[role=dialog] button')].find(button=>button.textContent.trim()==='Record approval').disabled") is True
    browser.fill("[role=dialog] textarea", "Explicit reviewer approval of an isolated development workflow fixture.")
    browser.evaluate("document.querySelector('[role=dialog] input[type=checkbox]').click()")
    browser.button("Record approval")
    browser.wait("!document.querySelector('[role=dialog]')")
    assert browser.api(f"/candidates?project_id={project['id']}")["items"][0]["status"] == "approved"
    browser.navigate(base_url + "/experiments")
    browser.button("Propose experiment")
    browser.fill("input[name=name]", "QA protocol validation")
    browser.fill("select[name=molecule_id]", molecule["id"])
    browser.fill("select[name=target_id]", target["id"])
    browser.fill("select[name=candidate_id]", browser.api(f"/candidates?project_id={project['id']}")["items"][0]["id"])
    browser.fill("input[name=property]", "test_endpoint")
    browser.fill("input[name=unit]", "test_unit")
    browser.fill("textarea[name=scientific_reason]", "Verify approved experimental record management with a declared development fixture.")
    browser.fill("textarea[name=protocol]", "Development fixture protocol. This test records workflow state without laboratory actuation.")
    browser.fill("textarea[name=risk]", "Development fixture only. No physical experiment is executed.")
    browser.button("Submit for human review")
    browser.wait("Boolean([...document.querySelectorAll('button')].find(button=>button.textContent.trim()==='Review protocol'))")
    browser.button("Review protocol")
    browser.fill("[role=dialog] textarea", "Human-approved quality assurance protocol using development test data.")
    browser.evaluate("document.querySelector('[role=dialog] input[type=checkbox]').click()")
    browser.button("Record approval")
    browser.wait("Boolean([...document.querySelectorAll('button')].find(button=>button.textContent.trim()==='Upload observation'))")
    browser.button("Upload observation")
    browser.fill("input[name=value]", "1.25")
    browser.fill("input[name=source_identifier]", "QA-fixture-result-001")
    browser.fill("select[name=evidence_kind]", "development_fixture")
    browser.fill("textarea[name=notes]", "Explicit synthetic test value. Excluded from scientific learning.")
    browser.button("Upload for quality control")
    browser.wait("Boolean([...document.querySelectorAll('button')].find(button=>button.textContent.trim()==='Accept QC'))")
    browser.button("Accept QC")
    browser.fill("textarea[name=reason]", "Quality-controlled development fixture for workflow verification.")
    browser.button("Confirm QC acceptance")
    browser.wait("!document.querySelector('[role=dialog] textarea[name=reason]')")
    experiments = browser.api(f"/experiments?project_id={project['id']}")["items"]
    assert experiments[0]["status"] == "completed"
    feedback = browser.api(f"/feedback?project_id={project['id']}")["items"]
    assert feedback[0]["status"] == "development_fixture"
    assert feedback[0]["error"] is None
    browser.navigate(base_url + "/reports")
    browser.button("Create evidence report")
    browser.fill("input[name=name]", "QA reproducibility snapshot")
    browser.fill("select[name=format]", "json")
    browser.button("Create report")
    browser.wait("!document.querySelector('[role=dialog]')")
    report = browser.api(f"/reports?project_id={project['id']}")["items"][0]
    snapshot = browser.api(f"/reports/{report['id']}/snapshot")
    assert snapshot["snapshot"]["results"][0]["validation_status"] == "development_fixture"
    browser.button("Export")
    browser.navigate(base_url + f"/molecules/{molecule['id']}")
    before = browser.api(f"/jobs?project_id={project['id']}")["total"]
    browser.evaluate("document.dispatchEvent(new KeyboardEvent('keydown',{key:'k',ctrlKey:true,bubbles:true}))")
    browser.wait("Boolean(document.querySelector('.search-field input'))")
    browser.fill(".search-field input", "Run solubility analysis")
    browser.button("Interpret command")
    browser.wait("Boolean([...document.querySelectorAll('h2')].find(heading=>heading.textContent==='Confirm interpreted command'))")
    assert browser.api(f"/jobs?project_id={project['id']}")["total"] == before
    browser.button("Execute command")
    browser.wait("!document.querySelector('[role=dialog]')")
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        jobs = browser.api(f"/jobs?project_id={project['id']}")["items"]
        if jobs and jobs[0]["status"] in {"completed", "failed"}:
            break
        time.sleep(.4)
    assert jobs[0]["kind"] == "solubility"
    assert jobs[0]["output"]["status"] == "unavailable"
    assert browser.api("/governance/audit/verify")["valid"] is True
    browser.call("Network.setBlockedURLs", {"urls": ["*/api/v1/models*", "*/api/v1/datasets*"]})
    browser.navigate(base_url + "/model-observatory")
    browser.wait("Boolean(document.querySelector('.error-state'))")
    browser.screenshot("workflow-recoverable-error.png")
    browser.call("Network.setBlockedURLs", {"urls": []})
    browser.button("Retry")
    browser.wait("!document.querySelector('.error-state') && !document.querySelector('.loading-state')")
    return {"project_id": project["id"], "molecule_id": molecule["id"], "candidate_approval": "passed", "experiment_approval": "passed", "result_qc": "passed",
            "target_context": "passed", "registry_filter": "passed", "comparison": "passed", "model_registration": "passed", "dataset_registration": "passed", "model_release_review": "passed", "router": "passed", "error_recovery": "passed",
            "fixture_exclusion": "passed", "report_snapshot": "passed", "voice_confirmation": "passed", "unavailable_job": "passed", "audit_chain": "passed"}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://127.0.0.1:3000")
    parser.add_argument("--credentials", type=Path, default=ROOT / "backend/runtime/bootstrap.json")
    parser.add_argument("--update-baselines", action="store_true")
    parser.add_argument("--workflows", action="store_true")
    arguments = parser.parse_args()
    credentials = json.loads(arguments.credentials.read_text())
    browser = Browser()
    result = {"routes": [], "workflows": None, "error": None}
    try:
        browser.navigate(arguments.base_url + "/login")
        screenshot = browser.screenshot("route-00-login.png")
        result["login"] = {"route": "/login", "accessibility_violations": accessibility_audit(browser),
                           "visual": compare_visual(screenshot, OUTPUT / "baselines/route-00-login.png", arguments.update_baselines)}
        browser.call("Emulation.setDeviceMetricsOverride", {"width": 390, "height": 844, "deviceScaleFactor": 1, "mobile": True})
        browser.screenshot("mobile-login.png")
        result["login_responsive"] = {"route": "/login", "overflow": browser.evaluate("document.documentElement.scrollWidth > innerWidth + 2"),
                                      "accessibility_violations": accessibility_audit(browser)}
        browser.call("Emulation.setDeviceMetricsOverride", {"width": 1440, "height": 1000, "deviceScaleFactor": 1, "mobile": False})
        browser.fill("input[name=email]", credentials["email"])
        browser.fill("input[name=password]", credentials["password"])
        browser.button("Sign in")
        browser.wait("location.pathname === '/dashboard' && Boolean(document.querySelector('.workspace-main h1'))")
        result["routes"] = audit_routes(browser, arguments.base_url, arguments.update_baselines)
        if arguments.workflows:
            result["workflows"] = workflows(browser, arguments.base_url)
        browser.call("Emulation.setDeviceMetricsOverride", {"width": 390, "height": 844, "deviceScaleFactor": 1, "mobile": True})
        responsive = [result["login_responsive"]]
        for route in [item["route"] for item in result["routes"]]:
            browser.navigate(arguments.base_url + route)
            overflow = browser.evaluate("document.documentElement.scrollWidth > innerWidth + 2")
            browser.screenshot("mobile-" + route[1:].replace("/", "-") + ".png")
            responsive.append({"route": route, "overflow": overflow, "accessibility_violations": accessibility_audit(browser)})
        result["responsive"] = responsive
    except Exception as error:
        result["error"] = f"{type(error).__name__}. {error}"
        result["traceback"] = traceback.format_exc()
        print(result["error"], flush=True)
        try:
            browser.screenshot("failure.png")
        except Exception:
            pass
    finally:
        result["runtime_exceptions"] = [event["params"] for event in browser.events if event.get("method") == "Runtime.exceptionThrown"]
        result["http_server_errors"] = [event["params"]["response"]["url"] for event in browser.events if event.get("method") == "Network.responseReceived" and event["params"]["response"]["status"] >= 500]
        (OUTPUT / "verification.json").write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
        browser.close()
    failures = result["error"] or result["runtime_exceptions"] or result["http_server_errors"] or result.get("login", {}).get("accessibility_violations") or result.get("login", {}).get("visual", {}).get("status") in {"changed", "size_changed"} or any(route["accessibility_violations"] or route["overflow"] or route["visual"]["status"] in {"changed", "size_changed"} for route in result["routes"]) or any(route["overflow"] or route["accessibility_violations"] for route in result.get("responsive", []))
    raise SystemExit(1 if failures else 0)


if __name__ == "__main__":
    main()
