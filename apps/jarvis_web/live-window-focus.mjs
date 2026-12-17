// Local visual cue, never evidence of a successful action. No frame serialization.
const width = 48, height = 27;
const zones = ["superior esquerda", "superior central", "superior direita",
  "central esquerda", "central", "central direita",
  "inferior esquerda", "inferior central", "inferior direita"];

export function changedRegions(before, after) {
  const counts = new Array(9).fill(0);
  for (let i = 0; i < width * height; i++) {
    const p = 4 * i;
    const delta = Math.abs(before[p] - after[p]) + Math.abs(before[p + 1] - after[p + 1])
      + Math.abs(before[p + 2] - after[p + 2]);
    if (delta >= 96) counts[Math.floor(i / (9 * width)) * 3 + Math.floor(i % width / 16)]++;
  }
  return counts.map((n, index) => n >= 12 ? index : -1).filter(index => index >= 0);
}

export function createWindowFocus(video, host, clock = globalThis) {
  if (!host) return { start() {}, reset() {} };
  const doc = host.ownerDocument;
  const select = doc.createElement("select");
  select.setAttribute("aria-label", "Observar mudanças na região");
  for (const [index, zone] of ["toda a janela", ...zones].entries()) {
    const option = doc.createElement("option");
    option.value = String(index - 1);
    option.textContent = "Foco: " + zone;
    select.append(option);
  }
  const status = doc.createElement("output");
  status.setAttribute("aria-live", "off");
  const canvas = doc.createElement("canvas");
  const ctx = canvas.getContext("2d", { willReadFrequently: true });
  host.replaceChildren(select, status);
  let timer, previous, generation = 0, size;
  function clear() {
    previous?.fill(0);
    previous = null;
    canvas.width = 0;
    size = null;
    status.textContent = "";
  }
  function reset() {
    generation++;
    clock.clearInterval(timer);
    clear();
    select.value = "-1";
    host.hidden = true;
  }
  select.addEventListener("change", clear);
  function start() {
    reset();
    if (!ctx) return;
    const current = generation;
    const stream = video.srcObject;
    host.hidden = false;
    status.textContent = "Aguardando imagem local…";
    timer = clock.setInterval(() => {
      if (current !== generation) return;
      try {
        if (!stream || stream !== video.srcObject || !stream.active) return reset();
        if (video.readyState < 2 || video.paused || doc.hidden) return clear();
        const dimensions = video.videoWidth + ":" + video.videoHeight;
        if (size !== dimensions) {
          clear();
          size = dimensions;
          canvas.width = width;
          canvas.height = height;
        }
        ctx.drawImage(video, 0, 0, width, height);
        const frame = ctx.getImageData(0, 0, width, height).data;
        ctx.clearRect(0, 0, width, height);
        if (previous) {
          const focus = Number(select.value);
          const changes = changedRegions(previous, frame).filter(i => focus === -1 || focus === i);
          status.textContent = !changes.length ? "Sem mudança visual significativa."
            : changes.length > 3 ? "Mudança em várias regiões."
            : "Mudança visual: " + changes.map(i => zones[i]).join(", ") + ".";
          previous.fill(0);
        }
        previous = frame;
      } catch {
        reset();
      }
    }, 750);
  }
  reset();
  return { start, reset };
}
