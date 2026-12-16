"use strict";

const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];
const ORDER = ["keys", "signin", "playlist", "run"];

let status = null;
let step = null;       // the step on screen
let playlists = null;  // loaded once per visit
let polling = false;

async function api(path, body) {
  const res = await fetch("/api/setup/" + path, body === undefined ? {} : {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!res.ok) throw new Error(`Request failed (${res.status}). Look at the Start window for the reason.`);
  return res.json();
}

function note(el, message, kind = "") {
  el.textContent = message || "";
  el.className = "note " + kind;
}

/** Run an action with its button disabled, showing any failure next to it. */
async function busy(button, noteEl, working, action) {
  button.disabled = true;
  note(noteEl, working);
  try {
    const result = await action();
    note(noteEl, result.message, result.ok === false ? "bad" : "good");
    return result.ok !== false;
  } catch (err) {
    note(noteEl, err.message, "bad");
    return false;
  } finally {
    button.disabled = false;
  }
}

const firstUnfinished = () => ORDER.find((s) => s !== "run" && !status.done[s]) || "run";
const reachable = (s) => ORDER.slice(0, ORDER.indexOf(s)).every((prior) => status.done[prior]);

function show(next) {
  step = reachable(next) ? next : firstUnfinished();
  $$("[data-panel]").forEach((p) => { p.hidden = p.dataset.panel !== step; });
  if (step === "playlist") loadPlaylists();
  render();
}

function render() {
  $$("#steps button").forEach((b) => {
    const name = b.dataset.step;
    b.disabled = !reachable(name);
    b.classList.toggle("done", !!status.done[name]);
    if (name === step) b.setAttribute("aria-current", "step");
    else b.removeAttribute("aria-current");
  });
  $("#redirect").textContent = status.redirect_uri;
  $$('[data-mirror="redirect"]').forEach((el) => { el.textContent = status.redirect_uri; });
  const id = $('[name="client_id"]');
  if (!id.value && document.activeElement !== id) id.value = status.client_id;
  if (status.has_secret) $('[name="client_secret"]').placeholder = "Saved. Paste again only to change it";

  $("#signed-in").hidden = !status.done.signin;
  $("#signin-button").textContent = status.done.signin ? "Sign in again" : "Sign in with Spotify";
  if (status.signin_error) note($("#signin-note"), status.signin_error, "bad");

  const cloud = status.runtime === "modal";
  $$("[data-mode]").forEach((b) => b.setAttribute("aria-checked", String(b.dataset.mode === status.runtime)));
  $("#cloud-box").hidden = !cloud;
  $("#ui-box").hidden = status.ui_built;
  if (!status.node) {
    $("#ui-text").innerHTML = 'The 3D galaxy needs <a href="https://nodejs.org" target="_blank" rel="noopener">Node.js</a>. Install it and restart, or skip it: listening works without it.';
  }
  $('[data-job="ui"]').disabled = !status.node || polling;
  $("#finish").hidden = cloud;  // in the cloud, a successful deploy finishes setup
  $("#galaxy-link").hidden = !(status.ready && status.ui_built);
  $$("[data-flag]").forEach((t) => { t.hidden = !status[t.dataset.flag]; });
}

async function refresh() {
  status = await api("status");
  if (step) render();
}

// ---- playlists

function card(p) {
  const b = document.createElement("button");
  b.type = "button";
  b.setAttribute("role", "option");
  b.setAttribute("aria-selected", String(p.id === status.playlist_id));
  const art = document.createElement(p.image ? "img" : "span");
  if (p.image) { art.src = p.image; art.alt = ""; art.loading = "lazy"; }
  else art.className = "blank";
  const name = document.createElement("b");
  name.textContent = p.name;
  const count = document.createElement("small");
  count.textContent = p.count == null ? "" : `${p.count} songs`;
  b.append(art, name, count);
  b.addEventListener("click", async () => {
    if (await busy(b, $("#playlist-note"), "Saving…", () => api("playlist", { value: p.id }))) {
      await refresh();
      show("run");
    }
  });
  return b;
}

function likedCard() {
  const b = document.createElement("button");
  b.type = "button";
  b.className = "liked";
  b.setAttribute("role", "option");
  b.setAttribute("aria-selected", "false");
  const art = document.createElement("span");
  art.className = "blank star";
  art.textContent = "★";
  const name = document.createElement("b");
  name.textContent = "Build a seed from Liked Songs";
  const hint = document.createElement("small");
  hint.textContent = "Creates a private playlist for you";
  b.append(art, name, hint);
  b.addEventListener("click", async () => {
    if (await busy(b, $("#playlist-note"), "Building your seed playlist…", () => api("playlist/from-liked", {}))) {
      await refresh();
      show("run");
    }
  });
  return b;
}

function drawPlaylists() {
  const wanted = $("#filter").value.trim().toLowerCase();
  const found = (playlists || []).filter((p) => p.name.toLowerCase().includes(wanted));
  const showLiked = !wanted || "build a seed from liked songs".includes(wanted);
  const cards = [...(showLiked ? [likedCard()] : []), ...found.map(card)];
  $("#playlists").replaceChildren(...cards);
  if (playlists && !found.length && !showLiked) note($("#playlist-note"), "No playlist with that name.");
  else note($("#playlist-note"), playlists && !playlists.length && !wanted ? "No playlists found. Paste a link below, or build a seed from Liked Songs." : "");
}

async function loadPlaylists() {
  if (playlists) return drawPlaylists();
  note($("#playlist-note"), "Loading your playlists…");
  try {
    const res = await api("playlists");
    if (!res.ok) return note($("#playlist-note"), res.message, "bad");
    playlists = res.items;
    drawPlaylists();
  } catch (err) {
    note($("#playlist-note"), err.message, "bad");
  }
}

// ---- background jobs (cloud deploy, galaxy build)

async function followJob() {
  if (polling) return;
  polling = true;
  let watched = false;  // only act on a job we saw running, not one from before a reload
  try {
    for (;;) {
      const job = await api("job");
      if (!job.kind) break;
      $("#job").hidden = false;
      note($("#job-step"), job.running ? `${job.step}…` : job.ok ? (job.kind === "cloud" ? "Deployed to the cloud." : "The galaxy is built.") : job.step,
        job.running ? "" : job.ok ? "good" : "bad");
      $("#job-log").textContent = job.log.join("\n");
      $$("[data-job]").forEach((b) => { b.disabled = job.running; });
      if (!job.running) {
        if (watched && job.ok && job.kind === "cloud") await finish($("#finish-note"));
        break;
      }
      watched = true;
      await new Promise((r) => setTimeout(r, 1000));
    }
  } finally {
    polling = false;
    await refresh();
  }
}

// ---- wiring

$$("#steps button").forEach((b) => b.addEventListener("click", () => show(b.dataset.step)));

$$("[data-copy]").forEach((b) => b.addEventListener("click", async () => {
  await navigator.clipboard.writeText($("#" + b.dataset.copy).textContent);
  b.textContent = "Copied";
  setTimeout(() => { b.textContent = "Copy"; }, 1500);
}));

function onSubmit(formId, path, working, after) {
  const form = $(formId);
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const data = Object.fromEntries(new FormData(form));
    if (await busy($("button", form), $(".note", form), working, () => api(path, data))) {
      await refresh();
      if (after) after(form);
    }
  });
}

onSubmit("#keys-form", "keys", "Saving…", (form) => {
  form.elements.client_secret.value = "";
  playlists = null;
  show(firstUnfinished());
});
onSubmit("#link-form", "playlist", "Saving…", () => show("run"));
onSubmit("#discord-form", "discord", "Sending a test message…");
onSubmit("#lastfm-form", "lastfm", "Saving…");

$("#signin-button").addEventListener("click", async (event) => {
  const button = event.currentTarget;
  const noteEl = $("#signin-note");
  button.disabled = true;
  note(noteEl, "Opening Spotify…");
  try {
    const res = await api("signin", {});
    if (res.url) { window.location.assign(res.url); return; }
    note(noteEl, res.message, res.ok ? "" : "bad");
    if (res.ok) {
      do {
        await new Promise((r) => setTimeout(r, 1500));
        await refresh();
      } while (status.signin_waiting);
      if (status.done.signin) show(firstUnfinished());
    }
  } catch (err) {
    note(noteEl, err.message, "bad");
  }
  button.disabled = false;
});

$("#filter").addEventListener("input", drawPlaylists);

$$("[data-mode]").forEach((b) => b.addEventListener("click", async () => {
  await api("runtime", { mode: b.dataset.mode });
  $("#finished").hidden = true;
  await refresh();
}));

$$("[data-job]").forEach((b) => b.addEventListener("click", async () => {
  await api("job/" + b.dataset.job, {});
  followJob();
}));

async function finish(noteEl, button = $("#finish")) {
  if (!(await busy(button, noteEl, "Starting…", () => api("finish", {})))) return;
  await refresh();
  const cloud = status.runtime === "modal";
  $("#finished-text").textContent = cloud
    ? "It's running in the cloud. Play your playlist in Spotify on any device; your computer can be off."
    : "Play your playlist in Spotify on any device. Keep the Start window open.";
  $("#finished-galaxy").hidden = !status.ui_built;
  $("#finished").hidden = false;
}

$("#finish").addEventListener("click", () => finish($("#finish-note")));

setInterval(async () => {
  try {
    await refresh();
    $("#offline").hidden = true;
    if (!step) show(firstUnfinished());
  } catch {
    $("#offline").hidden = false;
  }
}, 5000);

refresh()
  .then(() => { show(firstUnfinished()); followJob(); })
  .catch(() => { $("#offline").hidden = false; });
