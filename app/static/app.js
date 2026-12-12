const $ = (id) => document.getElementById(id);
const sections = ["upload", "busy", "result", "error"];
let file = null, jobId = null, apiKey = sessionStorage.getItem("apiKey") || "";

function show(name) { sections.forEach((s) => ($(s).hidden = s !== name)); }
function headers() { return apiKey ? { "X-API-Key": apiKey } : {}; }

async function api(path, options = {}) {
  const res = await fetch(path, { ...options, headers: { ...headers(), ...(options.headers || {}) } });
  if (res.status === 401) {
    apiKey = prompt("This server requires an API key:") || "";
    sessionStorage.setItem("apiKey", apiKey);
    if (apiKey) return api(path, options);
  }
  return res;
}

function setFile(f) {
  if (!f) return;
  if (f.type !== "application/pdf" && !f.name.toLowerCase().endsWith(".pdf")) return fail("Please choose a PDF file.");
  file = f;
  $("drop-title").textContent = f.name;
  $("drop-sub").textContent = (f.size / 1048576).toFixed(2) + " MB - click to change";
  $("drop").classList.add("has-file");
  $("run").disabled = false;
}

function reset() {
  file = jobId = null;
  $("file").value = "";
  $("drop-title").textContent = "Drop a PDF here or click to browse";
  $("drop-sub").textContent = "Text-based PDFs only (scanned images are not OCR'd)";
  $("drop").classList.remove("has-file");
  $("run").disabled = true;
  show("upload");
}

function fail(message) { $("error-msg").textContent = message; show("error"); }

async function run() {
  const form = new FormData();
  form.append("file", file);
  form.append("mode", document.querySelector("input[name=mode]:checked").value);
  form.append("labels", $("labels").checked);
  if ($("detector").value) form.append("detector", $("detector").value);
  const types = [...document.querySelectorAll("#types input:checked")].map((i) => i.value);
  if (!types.length) return fail("Select at least one data type.");
  form.append("types", types.join(","));

  $("busy-name").textContent = file.name;
  show("busy");
  try {
    const res = await api("/redact/", { method: "POST", body: form });
    const body = await res.json();
    if (!res.ok) return fail(typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail));
    render(body);
  } catch (err) {
    fail("Could not reach the server: " + err.message);
  }
}

function render(r) {
  jobId = r.job_id;
  $("result-title").textContent = r.mode === "preview" ? "Preview ready" : "Redaction complete";
  $("s-regions").textContent = r.regions;
  $("s-pages").textContent = r.pages;
  $("s-verified").textContent = r.verified_clean === null ? "n/a" : r.verified_clean ? "clean" : "LEAK";
  $("chips").replaceChildren(...Object.entries(r.by_type).map(([t, n]) => {
    const c = document.createElement("span");
    c.className = "chip";
    c.textContent = `${t.replace(/_/g, " ")}: ${n}`;
    return c;
  }));
  if (!r.regions) $("chips").textContent = "No sensitive data found.";
  $("warnings").replaceChildren(...r.warnings.map((w) => Object.assign(document.createElement("li"), { textContent: w })));
  $("dl-pdf").textContent = r.mode === "preview" ? "Download preview" : "Download redacted PDF";
  $("delete").disabled = false;
  $("delete").textContent = "Delete from server";
  show("result");
  bindDownload($("dl-pdf"), r.pdf);
  bindDownload($("dl-report"), r.report);
}

// Downloads go through fetch so the API key header is sent when authentication is on.
function bindDownload(a, url) {
  a.href = url;
  a.onclick = async (e) => {
    if (!apiKey) return;
    e.preventDefault();
    const blob = await (await api(url)).blob();
    const tmp = Object.assign(document.createElement("a"), { href: URL.createObjectURL(blob), download: url.split("/").pop() });
    tmp.click();
    URL.revokeObjectURL(tmp.href);
  };
}

async function init() {
  const info = await (await fetch("/redact/types", { headers: headers() }).then((r) => (r.status === 401 ? api("/redact/types") : r))).json();
  $("types").replaceChildren(...Object.entries(info.types).map(([key, desc]) => {
    const l = document.createElement("label");
    l.title = desc;
    l.innerHTML = '<input type="checkbox" checked> <span></span>';
    l.firstElementChild.value = key;
    l.lastElementChild.textContent = key.replace(/_/g, " ");
    return l;
  }));
  try {
    const h = await (await fetch("/health")).json();
    const pill = $("engine");
    pill.textContent = h.ollama.reachable ? `LLM: ${h.ollama.model}` : "LLM offline - patterns only";
    pill.classList.add(h.ollama.reachable ? "ok" : "off");
  } catch { $("engine").textContent = "server unreachable"; }
}

$("drop").addEventListener("click", () => $("file").click());
$("drop").addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); $("file").click(); } });
$("file").addEventListener("change", (e) => setFile(e.target.files[0]));
["dragenter", "dragover"].forEach((t) => $("drop").addEventListener(t, (e) => { e.preventDefault(); $("drop").classList.add("over"); }));
["dragleave", "drop"].forEach((t) => $("drop").addEventListener(t, (e) => { e.preventDefault(); $("drop").classList.remove("over"); }));
$("drop").addEventListener("drop", (e) => setFile(e.dataTransfer.files[0]));
$("run").addEventListener("click", run);
$("again").addEventListener("click", reset);
$("error-back").addEventListener("click", () => show("upload"));
$("toggle-types").addEventListener("click", () => {
  const boxes = [...document.querySelectorAll("#types input")];
  const all = boxes.every((b) => b.checked);
  boxes.forEach((b) => (b.checked = !all));
});
$("delete").addEventListener("click", async () => {
  if (jobId && (await api(`/redact/jobs/${jobId}`, { method: "DELETE" })).ok) {
    $("delete").disabled = true;
    $("delete").textContent = "Deleted";
  }
});

init();
