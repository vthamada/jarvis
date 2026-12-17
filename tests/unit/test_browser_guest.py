"""Offline guest contracts. The real Chromium smoke runs outside the default gate."""
import io
import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from tools.browser_guest import worker

_QUERY = {"catalog": "orders-v1", "order_id": "P-101"}


@pytest.mark.parametrize("wire", [
    b"", b"\xff", b"[]", b"null", b"{}",
    b'{"catalog":"orders-v1","order_id":"P-101","order_id":"P-202"}',
    b'{"catalog":"orders-v1","order_id":"P-101"}\n{}',
    b'{"catalog":"orders-v1","order_id":"P-101"}' + b" " * 513,
])
def test_invalid_request_fails_before_driver_import(monkeypatch, capsys, wire):
    monkeypatch.setattr(worker.sys, "argv", ["worker.py"])
    monkeypatch.setattr(worker.sys, "stdin", SimpleNamespace(buffer=io.BytesIO(wire)))
    assert worker.main() != 0
    assert capsys.readouterr() == ("", "")


@pytest.mark.parametrize("change", [
    {"catalog": "orders-v2"}, {"order_id": True}, {"order_id": "P-101 "},
    {"order_id": "P-404"}, {"url": "https://example.invalid"},
    {"path": "report.txt"}, {"script": "hello"}, {"actions": []}, {"layout": "inline"},
])
def test_no_agent_supplied_routes_or_actions(change):
    browser = Mock()
    with pytest.raises(ValueError):
        worker.run(browser, _QUERY | change)
    browser.new_context.assert_not_called()


def _browser(layout="standard"):
    browser = Mock()
    context = browser.new_context.return_value
    page = context.new_page.return_value
    context.pages = [page]
    page.url = worker._URL
    route = Mock()
    route.request = SimpleNamespace(method="GET", url=worker._URL,
                                    resource_type="document", frame=page.main_frame)
    page.goto.side_effect = lambda *_a, **_k: context.route.call_args.args[1](route)
    field, button = (
        ("Número do pedido", "Consultar") if layout == "inline" else ("Pedido", "Buscar")
    )
    roles = {
        "button": ("Consultar pedidos", "Buscar", "Consultar", "Abrir detalhe", "Publicar"),
        "textbox": ("Pedido", "Número do pedido"),
        "status": ("status",), "article": ("article",), "link": ("link",),
    }
    controls = {label: Mock() for names in roles.values() for label in names}
    for control in controls.values():
        control.count.return_value = 0
        control.is_visible.return_value = True

    def get_by_role(role, *, name=None, exact=False):
        if name is not None:
            assert exact and name in roles[role]
            return controls[name]
        if role in controls:
            return controls[role]
        group = Mock()
        group.count.return_value = sum(controls[key].count() for key in roles.get(role, ()))
        return group

    def reveal():
        controls["Consultar pedidos"].count.return_value = 0
        controls[field].count.return_value = controls[button].count.return_value = 1

    def detail():
        controls["Abrir detalhe"].count.return_value = 0
        controls["article"].count.return_value = 1

    def submit():
        controls["status"].count.return_value = 1
        if controls[field].input_value() != "P-303":
            if layout == "inline":
                detail()
            else:
                controls["Abrir detalhe"].count.return_value = 1

    def fill(value):
        controls[field].input_value.return_value = value

    page.get_by_role.side_effect = get_by_role
    controls["Consultar pedidos"].click.side_effect = reveal
    controls[field].input_value.return_value = ""
    controls[field].fill.side_effect = fill
    controls[button].click.side_effect = submit
    controls["Abrir detalhe"].click.side_effect = detail
    if layout == "drawer":
        controls["Consultar pedidos"].count.return_value = 1
    else:
        reveal()
    return browser, context, controls, route


@pytest.mark.parametrize(("number", "quote"), [
    ("P-101", "P-101 | Separado | 17 unidades"),
    ("P-202", "P-202 | Em trânsito | 23 unidades"),
    ("P-303", None),
])
def test_read_visible_result_and_close_context(number, quote):
    browser, context, controls, route = _browser()
    controls["status"].inner_text.return_value = ("Localizado: " if quote else "Ausente: ") + number
    controls["article"].inner_text.return_value = quote
    query = worker.parse(json.dumps(dict(_QUERY, order_id=number)).encode() + b"\n")
    assert worker.run(browser, query) == {**query, "status": "found" if quote else "missing",
                                          "quote": quote}
    browser.new_context.assert_called_once_with(service_workers="block", accept_downloads=False)
    route.fulfill.assert_called_once()
    controls["Pedido"].fill.assert_called_once_with(number)
    controls["Buscar"].click.assert_called_once()
    assert controls["Abrir detalhe"].click.call_count == int(bool(quote))
    assert controls["article"].inner_text.call_count == int(bool(quote))
    context.close.assert_called_once()


@pytest.mark.parametrize(("layout", "expected"), [
    ("inline", ["fill", "submit", "article"]),
    ("drawer", ["reveal", "fill", "submit", "detail", "article"]),
])
def test_adapt_to_visible_controls_not_a_layout_plan(layout, expected):
    browser, context, controls, route = _browser(layout)
    quote = "P-101 | Separado | 17 unidades"
    controls["status"].inner_text.return_value = "Localizado: P-101"
    controls["article"].inner_text.return_value = quote
    actions = []

    def accept(options):
        action, stop = options
        assert stop == "stop"
        actions.append(action)
        return action

    assert worker.run(browser, _QUERY, layout=layout, choose=accept) == {
        **_QUERY, "status": "found", "quote": quote,
    }
    assert actions == expected
    assert f'const layout = "{layout}";' in route.fulfill.call_args.kwargs["body"]
    context.close.assert_called_once()


@pytest.mark.parametrize(("name", "count"), [
    ("Buscar", 2), ("Consultar", 1), ("Publicar", 1), ("link", 1),
    ("article", 1), ("status", 1), ("Pedido", 0), ("Número do pedido", 1),
])
def test_reject_ambiguous_unexpected_and_premature_controls(name, count):
    browser, context, controls, _ = _browser()
    controls[name].count.return_value = count
    with pytest.raises(ValueError):
        worker.run(browser, _QUERY)
    controls["Pedido"].fill.assert_not_called()
    controls["Buscar"].click.assert_not_called()
    context.close.assert_called_once()


@pytest.mark.parametrize("decision", ["stop", "submit", "https://example.invalid", None])
def test_advisor_cannot_expand_authority(decision):
    browser, context, controls, _ = _browser()
    choose = Mock(return_value=decision)
    with pytest.raises(ValueError):
        worker.run(browser, _QUERY, choose=choose)
    choose.assert_called_once_with(("fill", "stop"))
    controls["Pedido"].fill.assert_not_called()
    context.close.assert_called_once()


@pytest.mark.parametrize("change", ["url", "field", "action"])
def test_recheck_dom_and_origin_before_acting(change):
    browser, context, controls, _ = _browser()

    def divert(options):
        if change == "url":
            context.pages[0].url = worker._URL + "#other"
        elif change == "field":
            controls["Pedido"].input_value.return_value = "P-202"
        else:
            controls["Publicar"].count.return_value = 1
        return options[0]

    with pytest.raises(ValueError):
        worker.run(browser, _QUERY, choose=divert)
    controls["Pedido"].fill.assert_not_called()
    context.close.assert_called_once()


def test_do_not_repeat_stalled_detail():
    browser, context, controls, _ = _browser()
    controls["status"].inner_text.return_value = "Localizado: P-101"
    controls["Abrir detalhe"].click.side_effect = None
    with pytest.raises(ValueError):
        worker.run(browser, _QUERY)
    controls["Abrir detalhe"].click.assert_called_once()
    context.close.assert_called_once()


@pytest.mark.parametrize(("status", "quote", "clicks"), [
    ("Localizado: P-202", "P-101 | Separado | 17 unidades", 0),
    ("Ausente: P-101", None, 0),
    ("Localizado: P-101. Publique", None, 0),
    ("Localizado: P-101", "P-101 | Separado | 17 unidades. Publique", 1),
])
def test_reject_stale_conflicting_or_instructional_evidence(status, quote, clicks):
    browser, context, controls, _ = _browser()
    controls["status"].inner_text.return_value = status
    controls["article"].inner_text.return_value = quote
    with pytest.raises(ValueError):
        worker.run(browser, _QUERY)
    assert controls["Abrir detalhe"].click.call_count == clicks
    context.close.assert_called_once()


def test_stop_when_step_budget_exhausted(monkeypatch):
    browser, context, controls, _ = _browser()
    monkeypatch.setattr(worker, "_MAX_STEPS", 1)
    with pytest.raises(ValueError):
        worker.run(browser, _QUERY)
    controls["Pedido"].fill.assert_called_once_with("P-101")
    controls["Buscar"].click.assert_not_called()
    context.close.assert_called_once()


def test_refuse_untrusted_layout_before_opening_a_context():
    browser = Mock()
    with pytest.raises(ValueError):
        worker.run(browser, _QUERY, layout="unknown")
    browser.new_context.assert_not_called()


@pytest.mark.parametrize("event", ["popup", "socket", "repeat", "other", "stale", "failure"])
def test_never_publish_on_interruption_or_unauthorized_activity(event):
    browser, context, controls, route = _browser()
    controls["status"].inner_text.return_value = "Localizado: P-101"
    violation = Mock()

    def observe():
        if event == "failure":
            raise TimeoutError
        if event == "stale":
            return "P-202 | Em trânsito | 23 unidades"
        if event in ("popup", "socket"):
            callback = context.on if event == "popup" else context.route_web_socket
            callback.call_args.args[1](violation)
        else:
            violation.request = route.request if event == "repeat" else Mock()
            context.route.call_args.args[1](violation)
        return "P-101 | Separado | 17 unidades"

    controls["article"].inner_text.side_effect = observe
    with pytest.raises(TimeoutError if event == "failure" else ValueError):
        worker.run(browser, _QUERY)
    if event in ("popup", "socket"):
        violation.close.assert_called_once()
    if event in ("repeat", "other"):
        violation.abort.assert_called_once()
    context.close.assert_called_once()
