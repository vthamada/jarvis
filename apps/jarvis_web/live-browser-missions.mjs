// A host-selected snapshot, separate from chat and from the read-only job ledger.
// The only mutation available here is cancellation of an existing mission.
const labels = {
  queued: "Na fila", started: "Leitura iniciada", observed: "Leitura registrada · aguardando revisão",
  completed: "Concluída", partial: "Parcial", cancelled: "Cancelada", expired: "Prazo encerrado",
  uncertain: "Estado incerto · confira no host antes de continuar",
  failed: "Falha na leitura", blocked: "Revisão bloqueada",
};
const active = ["queued", "started", "observed"];
const fields = ["mission_id", "order_id", "status", "dispatches", "cancel_requested", "receipt", "artifact", "gap"];
const matches = (value, pattern) => typeof value === "string" && pattern.test(value);

function valid(row) {
  if (!row || typeof row !== "object" || Object.keys(row).length !== fields.length ||
    !fields.every(key => Object.hasOwn(row, key)) ||
    !matches(row.mission_id, /^browser-[a-f0-9]{32}$/) || !["P-101", "P-202", "P-303"].includes(row.order_id) ||
    typeof row.status !== "string" || !Object.hasOwn(labels, row.status) ||
    ![0, 1].includes(row.dispatches) || typeof row.cancel_requested !== "boolean") return false;
  if (row.status === "queued" ? row.dispatches !== 0 :
    !["cancelled", "expired"].includes(row.status) && row.dispatches !== 1) return false;
  if (row.cancel_requested && !["started", "cancelled", "uncertain"].includes(row.status)) return false;
  if (!["completed", "partial"].includes(row.status))
    return row.artifact === null && row.gap === null && row.receipt === null;
  if (!matches(row.receipt, /^[0-9a-f]{64}$/)) return false;
  if (row.status === "partial") return row.artifact === null && row.gap === "order_not_found";
  // Validate the shape and order binding; never fill in a missing catalog answer.
  return row.gap === null && matches(row.artifact, /^P-\d{3} \| [\p{L} ]{1,50} \| \d{1,8} unidades$/u) &&
    row.artifact.startsWith(row.order_id + " | ");
}

export function createBrowserMissionsPanel({ document, read, cancel }) {
  const panel = document.getElementById("live-browser-missions");
  const refresh = document.getElementById("live-browser-refresh");
  const status = document.getElementById("live-browser-status");
  const list = document.getElementById("live-browser-list");
  let session = null, operation = null;
  function setSession(next) {
    if (session === next) return;
    session = next;
    operation?.abort();
    operation = null;
    panel.hidden = !session;
    panel.open = false;
    refresh.disabled = !session;
    status.textContent = session ? "Atualize para consultar. Nenhuma missão será iniciada." : "";
    list.replaceChildren();
  }
  function item(row, index) {
    const section = document.createElement("section");
    const title = document.createElement("h3");
    const ref = (index + 1) + " · " + row.order_id;
    const state = row.status === "started" && row.cancel_requested ? "Cancelamento solicitado" : labels[row.status];
    title.textContent = ref + " · " + state;
    section.append(title);
    if (row.receipt) {
      const result = document.createElement("p");
      result.textContent = row.artifact ?? "Lacuna: pedido não encontrado no catálogo.";
      const receipt = document.createElement("p");
      receipt.className = "ticket";
      receipt.textContent = "Recibo da revisão · " + row.receipt;
      section.append(result, receipt);
    }
    if (active.includes(row.status) && !row.cancel_requested) {
      const stop = document.createElement("button");
      stop.type = "button";
      stop.className = "secondary";
      stop.textContent = "Cancelar missão " + ref;
      stop.addEventListener("click", () => {
        // Detached controls must not submit a stale action, even after re-pairing.
        if (list.contains(stop)) return update(row.mission_id);
      });
      section.append(stop);
    }
    return section;
  }
  async function update(id = null) {
    if (!session || operation) return;
    const request = operation = new AbortController();
    const { signal } = request;
    const timer = setTimeout(() => request.abort(), 10000);
    refresh.disabled = true;
    list.replaceChildren();
    status.textContent = id ? "Solicitando cancelamento…" : "Consultando missões…";
    try {
      const value = await (id ? cancel(id, { signal }) : read({ signal }));
      if (operation !== request) return;
      const rows = value.missions;
      if (signal.aborted || value.session_ref !== session || !Array.isArray(rows) || rows.length > 20 ||
        !rows.every(valid) || new Set(rows.map(row => row.mission_id)).size !== rows.length ||
        (id && !rows.some(row => row.mission_id === id &&
          (row.cancel_requested || !active.includes(row.status))))) throw new Error("invalid_response");
      list.replaceChildren(...rows.map(item));
      status.textContent = rows.length ? "Última consulta · missões: " + rows.length : "Nenhuma missão selecionada.";
    } catch {
      if (operation === request) status.textContent = id ?
        "Cancelamento não confirmado. Atualize para conferir o estado antes de continuar." :
        "Não foi possível consultar as missões. Atualize para tentar novamente.";
    } finally {
      clearTimeout(timer);
      if (operation === request) {
        operation = null;
        refresh.disabled = false;
        if (id && panel.open && document.activeElement === document.body) refresh.focus();
      }
    }
  }
  refresh.addEventListener("click", () => update());
  return Object.freeze({ setSession });
}
