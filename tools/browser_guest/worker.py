"""One offline DOM observation. The caller, not the browser, grants and records access."""
from __future__ import annotations

import json
import re
import sys

_URL = "https://orders.invalid/catalog"
_LIMIT = 512
_MAX_STEPS = 5
_HTML = """<!doctype html>
<html lang="pt-BR"><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy"
 content="default-src 'none'; script-src 'nonce-b3JkZXJz'; form-action 'none'; base-uri 'none'">
<title>Consulta de pedidos de teste</title>
<button id="reveal" hidden>Consultar pedidos</button>
<form>
  <label>Pedido <input required name="number"></label>
  <button type="submit">Buscar</button>
</form>
<p role="status" hidden></p>
<button id="open" hidden>Abrir detalhe</button>
<article hidden></article>
<script nonce="b3JkZXJz">
const orders = new Map([["P-101", ["Separado", 17]], ["P-202", ["Em trânsito", 23]]]);
const result = document.querySelector("[role=status]");
const button = document.querySelector("#open");
const article = document.querySelector("article");
const layout = "standard";
const form = document.querySelector("form");
if (layout === "drawer") {
  const reveal = document.querySelector("#reveal");
  form.hidden = true;
  reveal.hidden = false;
  reveal.onclick = () => { reveal.hidden = true; form.hidden = false; };
} else if (layout === "inline") {
  form.querySelector("input").setAttribute("aria-label", "Número do pedido");
  form.querySelector("button").textContent = "Consultar";
}
form.addEventListener("submit", event => {
  event.preventDefault();
  const number = new FormData(event.currentTarget).get("number");
  const order = orders.get(number);
  result.hidden = false;
  result.textContent = order ? "Localizado: " + number : "Ausente: " + number;
  button.hidden = !order;
  article.hidden = true;
  button.onclick = () => {
    article.textContent = [number, order[0], order[1] + " unidades"].join(" | ");
    article.hidden = false;
    button.hidden = true;
  };
  if (layout === "inline" && order) button.onclick();
});
</script></html>"""


def _unique(pairs):
    result = dict(pairs)
    if len(pairs) != len(result):
        raise ValueError
    return result


def _validate(data):
    if (type(data) is not dict or data.keys() != {"catalog", "order_id"}
            or type(data["catalog"]) is not str or data["catalog"] != "orders-v1"
            or type(data["order_id"]) is not str
            or data["order_id"] not in ("P-101", "P-202", "P-303")):
        raise ValueError
    return data.copy()


def parse(raw: bytes):
    if len(raw) > _LIMIT:
        raise ValueError
    return _validate(json.loads(raw.decode("utf-8"), object_pairs_hook=_unique))


def _controls(page):
    """Only a small accessible vocabulary, never selectors or instructions from the page."""
    controls = {}
    for role, labels in (
        ("button", {"Consultar pedidos": "reveal", "Buscar": "submit",
                    "Consultar": "submit", "Abrir detalhe": "detail"}),
        ("textbox", {"Pedido": "fill", "Número do pedido": "fill"}),
    ):
        count = page.get_by_role(role).count()
        if count > 2:
            raise ValueError
        for label, action in labels.items():
            control = page.get_by_role(role, name=label, exact=True)
            if control.count():
                if action in controls or control.count() != 1 or not control.is_visible():
                    raise ValueError
                controls[action] = control
                count -= 1
        if count:
            raise ValueError
    for role in ("status", "article"):
        control = page.get_by_role(role)
        if control.count():
            if control.count() != 1 or not control.is_visible():
                raise ValueError
            controls[role] = control
    if any(page.get_by_role(role).count() for role in ("link", "dialog", "alert")):
        raise ValueError
    return controls


def _next(controls, order_id, done):
    keys = controls.keys()
    if not done and keys == {"reveal"}:
        return "reveal"
    if not {"fill", "submit"} <= keys:
        raise ValueError
    value = controls["fill"].input_value()
    if "submit" not in done and keys == {"fill", "submit"}:
        if "fill" not in done and value == "":
            return "fill"
        if "fill" in done and value == order_id:
            return "submit"
    if "submit" not in done or value != order_id or "status" not in keys:
        raise ValueError
    result = controls["status"].inner_text()
    remaining = keys - {"fill", "submit", "status"}
    if result == "Ausente: " + order_id and not remaining and "detail" not in done:
        return "missing"
    if result == "Localizado: " + order_id:
        if remaining == {"article"}:
            return "article"
        if remaining == {"detail"}:
            return "detail"
    raise ValueError


def _observe(page, order_id, guard, choose):
    page.goto(_URL, wait_until="domcontentloaded")
    done = set()
    for _ in range(_MAX_STEPS):
        guard()
        controls = _controls(page)
        action = _next(controls, order_id, done)
        if action in done:
            raise ValueError
        if choose is not None:
            # A trusted local advisor can approve or stop, never expand the capability set.
            decision = choose((action, "stop"))
            if type(decision) is not str or decision != action:
                raise ValueError
            controls = _controls(page)
            if _next(controls, order_id, done) != action:
                raise ValueError
        guard()
        if action == "missing":
            return None
        if action == "article":
            quote = controls[action].inner_text()
            if not re.fullmatch(re.escape(order_id) + r" \| (?:Separado|Em trânsito) \| "
                                r"[1-9][0-9]{0,5} unidades", quote):
                raise ValueError
            return quote
        if action == "fill":
            controls[action].fill(order_id)
        else:
            controls[action].click()
        done.add(action)
    raise ValueError


def run(browser, request: dict, *, layout="standard", choose=None) -> dict:
    """Trusted caller may inject an isolated Playwright browser, never a user profile."""
    query = _validate(request)
    if type(layout) is not str or layout not in ("standard", "inline", "drawer"):
        raise ValueError
    html = _HTML.replace('const layout = "standard";', f'const layout = "{layout}";')
    context = browser.new_context(service_workers="block", accept_downloads=False)
    try:
        context.set_default_timeout(5000)
        page = context.new_page()
        blocked = False
        served = False

        def deny(event):
            nonlocal blocked
            blocked = True
            event.close()

        def intercept(route):
            nonlocal blocked, served
            req = route.request
            if (not served and req.method == "GET" and req.url == _URL
                    and req.resource_type == "document" and req.frame == page.main_frame):
                served = True
                route.fulfill(status=200, content_type="text/html; charset=utf-8", body=html)
            else:
                blocked = True
                route.abort()

        def guard():
            if not served or blocked or page.url != _URL or context.pages != [page]:
                raise ValueError

        context.on("page", deny)
        context.route_web_socket("**/*", deny)
        context.route("**/*", intercept)
        quote = _observe(page, query["order_id"], guard, choose)
        guard()
        return {**query, "status": "missing" if quote is None else "found", "quote": quote}
    finally:
        context.close()


def main():
    try:
        if len(sys.argv) != 1:
            raise ValueError
        request = parse(sys.stdin.buffer.read(_LIMIT + 1))
        from playwright.sync_api import sync_playwright

        with sync_playwright() as driver:
            browser = driver.chromium.launch(
                executable_path="/usr/bin/chromium-headless-shell", headless=True, timeout=15000,
            )
            try:
                response = run(browser, request)
            finally:
                browser.close()
        print(json.dumps(response, ensure_ascii=True, separators=(",", ":")))
        return 0
    except Exception:
        # Never forward page text, user input, environment or driver diagnostics on errors.
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
