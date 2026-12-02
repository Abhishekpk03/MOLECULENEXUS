"""Verify the connected UI against an isolated development database."""
import argparse
import importlib.util
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("browser_qa", ROOT / "scripts/browser-qa.py")
qa = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(qa)


def exercise(browser, base_url: str, credentials: dict) -> dict:
    result = {"routes": [], "workflows": []}
    browser.navigate(base_url + "/login")
    browser.fill("input[name=email]", credentials["email"])
    browser.fill("input[name=password]", credentials["password"])
    browser.button("Sign in")
    browser.wait("location.pathname === '/dashboard' && Boolean(document.querySelector('main h1'))")
    project = browser.api("/projects")["items"][0]
    target = browser.api(f"/targets?project_id={project['id']}")["items"][0]
    molecule = browser.api("/molecules", {"project_id": project["id"], "name": "Ethanol · browser fixture",
                                         "smiles": "CCO", "source_identifier": "browser-fixture"}, "POST")
    path = f"/workspace/{project['id']}"
    workspace = browser.api(path)
    browser.api(path, {"revision": workspace["revision"], "target_id": target["id"], "molecule_id": molecule["id"], "stage": "evaluate"}, "PATCH")
    response = browser.api("/jobs", {
        "kind": "response_simulation", "project_id": project["id"], "target_id": target["id"],
        "molecule_id": molecule["id"], "molecule_version": 1,
        "parameters": {"dose_mg": 10, "volume_l": 2, "clearance_l_h": 1, "ec50_mg_l": 5, "max_effect_pct": 100, "duration_h": 8},
    }, "POST")
    browser.navigate(base_url + "/analysis")
    browser.button("PK/PD simulation")
    browser.wait("document.body.innerText.includes('Concentration over time')")
    assert browser.api(f"/jobs/{response['id']}")["output"]["data"]["evidence_kind"] == "simulation"
    result["workflows"].append("Version-pinned response simulation and its chart")
    browser.screenshot("response-desktop.png")

    browser.navigate(base_url + "/assistant")
    browser.fill("textarea", "Run solubility analysis")
    browser.button("Send request")
    browser.wait("document.body.innerText.includes('Review proposed checks')")
    browser.button("Review proposed checks")
    browser.wait("document.querySelector('[role=dialog]')?.textContent.includes('Confirm scientific jobs')")
    browser.button("Confirm and queue")
    browser.wait("document.body.innerText.includes('queued jobs')")
    result["workflows"].append("Contextual assistant proposal, human confirmation, and queued job")

    if browser.api("/virtual-chemistry/templates")["available"]:
        ester = browser.api("/molecules", {"project_id": project["id"], "name": "Ethyl acetate · browser fixture", "smiles": "CCOC(C)=O"}, "POST")
        pending = browser.api(path)
        browser.api(path, {"revision": pending["revision"], "molecule_id": ester["id"], "stage": "chemistry"}, "PATCH")
        browser.navigate(base_url + "/virtual-chemistry")
        browser.wait("Array.from(document.querySelectorAll('button')).some(button => button.textContent.trim() === 'Run transformation' && !button.disabled)")
        browser.button("Run transformation")
        browser.wait("document.body.innerText.includes('Sanitized product structures derived.')")
        browser.fill("form input[name=name]", "Saved virtual product · browser fixture")
        browser.button("Save and select product")
        browser.wait("document.body.innerText.includes('Open saved product')")
        browser.screenshot("template-product-1440.png")
        selection = browser.api(path)["selection"]
        assert selection["molecule_id"] != ester["id"]
        assert browser.api(f"/molecules/{selection['molecule_id']}")["validation_status"] == "derived_virtual_product"
        result["workflows"].append("RDKit template execution, product comparison, and saved product selection")

    paths = ["/login", "/dashboard", "/projects", f"/projects/{project['id']}", "/discovery", "/targets",
             f"/targets/{target['id']}", "/molecules", f"/molecules/{molecule['id']}", "/design-studio",
             "/virtual-chemistry", "/analysis", "/model-router", "/model-observatory", "/datasets", "/assistant",
             "/candidates", "/experiments", "/active-learning", "/feedback", "/reports", "/governance", "/settings"]
    axe_source = (ROOT / "frontend/node_modules/axe-core/axe.min.js").read_text(encoding="utf-8")
    for width, height, mobile in [(1440, 1000, False), (390, 844, True)]:
        browser.call("Emulation.setDeviceMetricsOverride", {"width": width, "height": height, "deviceScaleFactor": 1, "mobile": mobile})
        for route in paths:
            browser.navigate(base_url + route)
            actual_path = browser.evaluate("location.pathname")
            if actual_path != route:
                raise RuntimeError(f"Expected {route}, landed at {actual_path}.")
            browser.evaluate(axe_source)
            violations = browser.evaluate("axe.run({runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21aa']}})"
                                          ".then(result=>result.violations.map(item=>({id:item.id,nodes:item.nodes.map(node=>node.target)})))")
            entry = {"route": route, "width": width, "overflow": browser.evaluate("document.documentElement.scrollWidth > innerWidth + 2"),
                     "violations": violations}
            result["routes"].append(entry)
            if route in {"/dashboard", "/assistant", "/discovery", "/datasets", "/analysis", "/virtual-chemistry"}:
                browser.screenshot(f"{route[1:]}-{width}.png")
            print(route, width, "overflow" if entry["overflow"] else "fits", f"{len(violations)} axe rules", flush=True)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://127.0.0.1:3100")
    parser.add_argument("--credentials", type=Path, required=True)
    arguments = parser.parse_args()
    qa.OUTPUT = ROOT / "runtime/transformation-qa/browser"
    qa.OUTPUT.mkdir(parents=True, exist_ok=True)
    browser = qa.Browser()
    try:
        result = exercise(browser, arguments.base_url, json.loads(arguments.credentials.read_text(encoding="utf-8-sig")))
        result["exceptions"] = [event["params"]["exceptionDetails"].get("text") for event in browser.events if event.get("method") == "Runtime.exceptionThrown"]
    finally:
        browser.close()
    output = qa.OUTPUT / "verification.json"
    output.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(output, flush=True)
    return int(bool(result["exceptions"] or any(entry["overflow"] or entry["violations"] for entry in result["routes"])))


if __name__ == "__main__":
    raise SystemExit(main())
