"""Static, offline view. Accept only metrics from this fixed four-case trial."""
from __future__ import annotations

import json
import re
from html import escape

from apps.jarvis_console.provider_trial import CASES


def _summary(path):
    if path.name != "summary.jsonl" or path.stat().st_size > 262144:
        raise ValueError("not_a_trial")
    rows = [json.loads(line) for line in path.read_text(encoding="ascii").splitlines()]
    if not 1 <= len(rows) <= len(CASES):
        raise ValueError("not_a_trial")
    first = rows[0]
    group = ("provider", "model", "mode", "adaptive")
    if (first["mode"] not in ("live", "injected_transport")
            or not re.fullmatch("[a-zA-Z0-9_.:-]{1,96}", first["model"])
            or not re.fullmatch("[a-zA-Z0-9_-]{1,96}", first["provider"])):
        raise ValueError("invalid_trial")
    for idx, row in enumerate(rows):
        if (row["case"] != CASES[idx][0]
                or any(row[k] != first[k] for k in group)
                or type(row["adaptive"]) is not bool or type(row["controls"]) is not bool
                or any(type(row[k]) is not int or row[k] < 0
                       for k in ("elapsed_ms", "calls", "receipts"))
                or not re.fullmatch("[0-9a-f]{64}", row["artifact"])
                or (idx and not rows[idx - 1]["controls"])
                or row["controls"] and (row["status"] != "completed"
                                        or row["receipts"] != len(CASES[idx][2])
                                        or sorted(row["citations"]) != sorted(CASES[idx][2]))):
            raise ValueError("mixed_or_invalid_trial")
    calls = sum(r["calls"] for r in rows)
    if calls > 6:
        raise ValueError("over_budget")
    mode = "Adaptativo" if first["adaptive"] else "Convencional"
    kind = "Real" if first["mode"] == "live" else "Simulado"
    ok = sum(r["controls"] for r in rows)
    receipts = sum(r["receipts"] for r in rows)
    elapsed = sum(r["elapsed_ms"] for r in rows) / 1000
    times = " · ".join(f'{r["elapsed_ms"] / 1000:.3f}' for r in rows)
    return (f'<tr><td>{mode}<small>{kind} · {escape(first["model"])}</small></td>'
            f'<td>{ok}/4</td><td>{calls}</td><td>{receipts}</td>'
            f'<td>{elapsed:.3f} s<small>{times}</small></td></tr>')


def render(detected, results):
    from apps.jarvis_console.provider_lab import CHANNELS, MODELS

    cards = ""
    for key, label in CHANNELS.items():
        state = "CLI detectada" if detected[key] else "Ausente ou versão não revisada"
        cards += (f"<article><b>{state}</b><h2>{label}</h2>"
                  f"<div>{MODELS[key] or 'Modelo a confirmar'}</div></article>")
    body = "".join(map(_summary, results))
    body = body or '<tr><td colspan="5">Nenhuma campanha informada.</td></tr>'
    return """<!doctype html><html lang="pt-BR"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none';style-src 'unsafe-inline'">
<title>JARVIS · Motores</title><style>
body{background:#070f19;color:#eaf6ff;font:16px/1.5 system-ui;margin:6vh auto;
max-width:1080px;padding:0 5vw}b{color:#70dfd8;font-size:14px}h1{font-size:clamp(32px,5vw,56px);
letter-spacing:-.04em;margin:.35em 0}h2{font-size:18px;margin:12px 0 6px}
section{display:grid;grid-template-columns:repeat(auto-fit,minmax(216px,1fr));gap:12px;
margin:32px 0 48px}article{padding:20px;background:#101e2e;border-radius:12px;
border:1px solid #233b52}p,small,div,th{color:#a9bfd4}small{display:block}
table{width:100%;text-align:left;border-collapse:collapse;font-variant-numeric:tabular-nums}
td,th{padding:16px 10px;border-bottom:1px solid #253747}main{overflow:auto}
td{white-space:nowrap}th{font-size:14px}header{letter-spacing:.24em;color:#70dfd8}
</style><header>JARVIS / LAB</header><h1>Motores de conversa</h1>
<p>Inventário local · Conta e saldo de cotas não consultados. A detecção da CLI não
confirma acesso ao modelo.</p><section>""" + cards + """</section>
<h2>Comparação do harness</h2><main><table><thead><tr><th>Fluxo</th><th>Controles</th>
<th>Turnos</th><th>Leituras</th><th>Tempo total e por etapa</th></tr></thead><tbody>""" + body + """
</tbody></table></main><p>Ordem: saudação, dois relatórios, memória reaberta, sessão de controle.
Tempos em segundos. Limite por campanha: seis turnos de aplicação, não requisições internas.</p>
<p>Resumo dos arquivos fornecidos. Os controles automáticos não avaliam toda a qualidade
da resposta. O painel não aciona contas nem troca o provedor.</p></html>"""
