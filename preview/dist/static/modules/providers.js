import { api, apiUpload } from "./api.js";

const el = (id) => document.getElementById(id);
const base = "/api/provider-tasks";
const post = (path, body) => api(path, { method: "POST", body: JSON.stringify(body) });
const notice = el("webNotice");
const element = (tag, text) => {
  const node = document.createElement(tag);
  node.textContent = text;
  return node;
};

async function upload(file) {
  const data = new FormData();
  data.append("files", file);
  return (await apiUpload("/api/uploads", data)).upload_id;
}

function link(label, url) {
  const a = element("a", label);
  a.href = url;
  a.target = "_blank";
  a.rel = "noopener noreferrer";
  a.className = "btn";
  return a;
}
let busy = false;
async function run(action) {
  if (busy) return;
  busy = true;
  notice.textContent = "Working…";
  try {
    const result = await action();
    notice.textContent = result || "";
  } catch (error) {
    notice.textContent = error.message || "Refresh before trying again.";
  } finally {
    busy = false;
    if (resumeId && studio.open) loadStudio();
  }
}

function button(label, fn) {
  const b = element("button", label);
  b.className = "btn";
  b.type = "button";
  b.onclick = () => run(fn);
  return b;
}

function card(t, sites) {
  const path = base + "/" + t.id;
  const block = element("details", "");
  block.append(element("summary", [t.provider, t.language.toUpperCase(), t.aspect_ratio,
    t.status, t.n > 1 ? "#" + t.batch_id.slice(0, 8) + " · " + t.image_index + "/" + t.n : t.id.slice(0, 8)].join(" · ")));
  const brief = "Create one " + t.aspect_ratio + " image. Language for any lettering: " +
    (t.language === "fa" ? "Persian" : "English") + ".\n" + t.prompt +
    (t.n > 1 ? "\nVariation " + t.image_index + ". Return one image only." : "");
  const text = element("p", brief);
  text.dir = "auto";
  block.append(text);
  if (t.reference) block.append(link("View reference", path + "/reference"));
  if (t.status === "waiting") {
    block.append(button("Copy brief", async () => {
      await navigator.clipboard.writeText(brief);
      return "Copied. Attach the reference on the provider site if applicable.";
    }));
    if (t.provider === "qwen") {
      const open = link("Local Qwen chat ↗", "https://chat.qwen.ai/");
      const guide = element("p", "Paste the brief in Qwen, attach any reference and save the original. Return here to import it. This link opens only this task and requires Hub sign-in.");
      guide.className = "qwen-guide";
      const resume = element("a", "Return to this task · " + t.id.slice(0, 8));
      resume.href = location.origin + "/#qwen-return=" + t.id;
      resume.className = "qwen-return";
      block.append(open, guide, resume, button("Copy return link", async () => {
        try {
          await navigator.clipboard.writeText(resume.href);
          return "Task link copied. No sign-in data included.";
        } catch {
          resume.textContent = resume.href;
          resume.focus();
          return "Copy the task link above manually.";
        }
      }));
    } else {
      block.append(link("Open " + t.provider, sites[t.provider]));
    }
    const input = element("input", "");
    input.type = "file";
    input.accept = "image/png,image/jpeg,image/webp";
    input.setAttribute("aria-label", "Completed image");
    block.append(input, button("Import original", async () => {
      if (!input.files.length) throw Error("Select the completed file first.");
      const upload_id = await upload(input.files[0]);
      await post(path + "/import", { upload_id });
      await refresh(t.id);
      return "Check language, wording, layout and reference before accepting.";
    }), button("Cancel task", async () => {
      await post(path + "/cancel", {});
      await refresh();
    }));
  }
  if (t.sha256) {
    block.append(element("p", t.width + " × " + t.height + " · SHA256 " + t.sha256.slice(0,16)));
    const a = link("Open original", path + "/image");
    a.download = t.id;
    block.append(a);
  }
  if (t.status === "review") {
    const img = document.createElement("img");
    img.loading = "lazy";
    img.src = path + "/image";
    img.width = 220;
    img.alt = "Review the imported result";
    block.append(img);
    for (const decision of ["accept", "reject"]) {
      block.append(button(decision === "accept" ? "Verified · accept" : "Reject", async () => {
        await post(path + "/review", { decision, sha256: t.sha256 });
        await refresh(t.id);
      }));
    }
  }
  if (["accepted", "cancelled", "rejected"].includes(t.status)) {
    block.append(button("Retire", async () => {
      if (!confirm("Remove retained files and brief? Save any needed originals first.")) return;
      await api(path, { method: "DELETE" });
      await refresh();
    }));
  }
  return block;
}

async function refresh(focus, returning = false) {
  const data = await api(base);
  if (el("app").hidden) return;
  const items = data.tasks.map(t => {
    const node = card(t, data.sites);
    node.open = t.id === focus && (!returning || t.provider === "qwen");
    return node;
  });
  el("webTasks").replaceChildren(...items);
  if (returning) {
    const active = items.find(node => node.open);
    if (!active) throw Error("Qwen task unavailable. Check the task list or the link.");
    active.querySelector("summary").focus();
    active.scrollIntoView({ block: "center" });
  }
  const m = await api("/api/queue-performance");
  el("webMetrics").textContent = "ChatGPT · " + m.completed.samples +
    " timed completions · p95 queue " + (m.completed.queue_p95_s ?? "—") +
    " s · sampled RSS " + Math.round(m.sampled_rss_mb) + " MB";
}

let pending;
const count = el("webCount");
function syncCount() {
  count.disabled = !["gemini", "qwen"].includes(el("webProvider").value);
  if (count.disabled) count.value = "1";
}
el("webProvider").addEventListener("change", syncCount);
syncCount();
el("webForm").addEventListener("input", () => { pending = null; });
el("webForm").onsubmit = (e) => {
  e.preventDefault();
  run(async () => {
    const file = el("webReference").files[0];
    const request = pending ||= {
      n: count.disabled ? 1 : Number(count.value), provider: el("webProvider").value, language: el("webLanguage").value,
      prompt: el("webPrompt").value.trim(), aspect_ratio: el("webRatio").value,
      idempotency_key: crypto.randomUUID(),
    };
    if (file && !request.upload_id) request.upload_id = await upload(file);
    const task = await post(base, request);
    await refresh(task.id);
    return task.n + " image request(s) ready. No prompt sent yet. Review each result separately.";
  });
};
el("webRefresh").onclick = () => run(refresh);
const studio = el("webStudio");
let resumeId;
function loadStudio() {
  if (!studio.open || busy) return;
  run(async () => {
    const id = resumeId;
    resumeId = undefined;
    await refresh(id, Boolean(id));
  });
}
studio.ontoggle = loadStudio;

function showQwen(id) {
  if (studio.closest("[data-page]")?.hidden) {
    document.addEventListener("ninja:view", event => {
      if (event.detail.view === "studio") showQwen(id);
    }, { once: true });
    document.querySelector('[data-view="studio"]').click();
    return;
  }
  const provider = el("webProvider");
  if (!el("webPrompt").value && !el("webReference").files.length && provider.value !== "qwen") {
    provider.value = "qwen";
    pending = null;
    syncCount();
  }
  resumeId = id;
  if (studio.open) loadStudio();
  else studio.open = true;
  studio.scrollIntoView({ block: "start" });
}
function onReturn() {
  if (el("app").hidden) return;
  if (location.hash === "#qwen") {
    const focusLogin = () => {
      const button = document.querySelector(".qwen-access [data-qwen-login]");
      button.scrollIntoView({ block: "center" });
      button.focus({ preventScroll: true });
    };
    history.replaceState(history.state, "", location.pathname + location.search);
    if (document.querySelector('.qwen-access').closest('[data-page]')?.hidden) {
      document.addEventListener("ninja:view", e => {
        if (e.detail.view === "accounts") focusLogin();
      }, { once: true });
      document.querySelector('[data-view="accounts"]').click();
    } else focusLogin();
    return;
  }
  if (!location.hash.startsWith("#qwen-return=")) return;
  const match = /^#qwen-return=([a-f0-9]{8}-[a-f0-9]{4}-4[a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12})$/.exec(location.hash);
  history.replaceState(history.state, "", location.pathname + location.search);
  if (match) showQwen(match[1]);
}
document.addEventListener("ninja:session-ready", onReturn);
window.addEventListener("hashchange", onReturn);
onReturn();
document.addEventListener("ninja:session-lost", () => {
  resumeId = undefined;
  studio.open = false;
  el("webTasks").replaceChildren();
  el("webForm").reset();
  pending = null;
  syncCount();
  notice.textContent = "";
});
document.querySelector("[data-qwen-studio]").onclick = () => showQwen();

// Only a deliberate click may start a desktop. The fragment never reaches access logs.
const qwenButtons = document.querySelectorAll("[data-qwen-login]");
const qwenStatus = (text) => {
  for (const label of document.querySelectorAll("[data-qwen-status]")) label.textContent = text;
};
let openingDesktop = false;
async function openQwenLogin() {
  if (openingDesktop || el("app").hidden) return;
  if (busy) return qwenStatus("Wait for the current task to finish, then sign in.");
  if ((el("webPrompt").value || el("webReference").files.length ||
       Array.from(document.querySelectorAll("#webTasks input[type=file]")).some(field => field.files.length)) &&
      !confirm("Opening the server browser leaves this page. Unsubmitted text or files may be lost. Continue?")) return;
  openingDesktop = true;
  for (const button of qwenButtons) button.disabled = true;
  qwenStatus("Starting the server browser in this tab…");
  try {
    const data = await api("/api/providers/qwen/login", {
      method: "POST", signal: AbortSignal.timeout(42000),
    });
    if (el("app").hidden) return;
    if (typeof data.ticket !== "string" || !/^[a-f0-9]{48}$/.test(data.ticket)) {
      throw Error("Invalid desktop link. Please reopen Accounts.");
    }
    location.assign(location.origin + "/provider-desktop#panel." + data.ticket);
    return;
  } catch (error) {
    qwenStatus(error.name === "TimeoutError" ? "The server browser timed out. Wait one minute before retrying." :
      error.message || "Could not open the server browser. Try Qwen-Login.cmd.");
  }
  openingDesktop = false;
  for (const button of qwenButtons) button.disabled = false;
}
function resetDesktop() {
  openingDesktop = false;
  for (const button of qwenButtons) button.disabled = false;
  qwenStatus("");
}
window.addEventListener("pageshow", event => { if (event.persisted) resetDesktop(); });
document.addEventListener("ninja:session-lost", resetDesktop);
for (const button of qwenButtons) button.onclick = openQwenLogin;

let checkingProfile = false;
document.addEventListener("click", async event => {
  const button = event.target.closest?.("[data-qwen-action]");
  if (!button || el("app").hidden) return;
  const action = button.dataset.qwenAction;
  if (action === "open") return openQwenLogin();
  if (action === "tasks") return showQwen();
  if (action !== "check" || checkingProfile || openingDesktop) return;
  checkingProfile = true;
  button.disabled = true;
  qwenStatus("");
  try {
    await api("/api/providers/qwen/check", { method: "POST" });
    el("accountsRefresh").click();
  } catch (error) {
    qwenStatus(error.message || "Could not check the Qwen profile.");
    const warning = element("p", error.message || "Check unavailable");
    warning.setAttribute("role", "alert");
    button.closest("[data-web-account]")?.append(warning);
  } finally {
    checkingProfile = false;
    button.disabled = false;
  }
});
