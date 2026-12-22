/* Leave Management frontend: plain JavaScript, talks to the REST API on the same domain. */
(function () {
  "use strict";

  var API = "/api";
  var state = { token: null, me: null, types: [], auditPrev: null, auditNext: null };

  function $(sel) { return document.querySelector(sel); }
  function $all(sel) { return Array.prototype.slice.call(document.querySelectorAll(sel)); }

  function esc(value) {
    return String(value === null || value === undefined ? "" : value).replace(
      /[&<>"']/g,
      function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]; }
    );
  }

  /* ---------- helpers ---------- */
  var toastTimer;
  function toast(msg, isError) {
    var el = $("#toast");
    el.textContent = msg;
    el.className = "toast" + (isError ? " bad" : "");
    el.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(function () { el.hidden = true; }, 3500);
  }

  function formatError(data) {
    if (!data) return "";
    if (typeof data === "string") return data;
    if (Array.isArray(data)) return data.join(" ");
    if (data.detail) return String(data.detail);
    return Object.keys(data).map(function (k) {
      var v = Array.isArray(data[k]) ? data[k].join(" ") : String(data[k]);
      return k === "non_field_errors" ? v : k + ": " + v;
    }).join(" | ");
  }

  async function api(path, opts) {
    opts = opts || {};
    var headers = { "Content-Type": "application/json" };
    if (state.token) headers.Authorization = "Bearer " + state.token;
    var res = await fetch(API + path, Object.assign({}, opts, { headers: headers }));
    var data = null;
    try { data = await res.json(); } catch (e) { /* empty body */ }
    if (res.status === 401 && state.token) {
      logout("Session expired. Please sign in again.");
      throw new Error("Unauthorized");
    }
    if (!res.ok) throw new Error(formatError(data) || "Request failed (" + res.status + ")");
    return data;
  }

  function toRelative(url) {
    var u = new URL(url, window.location.origin);
    return u.pathname.replace(/^\/api/, "") + u.search;
  }

  // Follow DRF pagination and return every row (max 10 pages).
  async function fetchAll(path) {
    var rows = [];
    var url = path;
    for (var i = 0; i < 10 && url; i++) {
      var d = await api(url);
      if (Array.isArray(d)) return d;
      rows = rows.concat(d.results);
      url = d.next ? toRelative(d.next) : null;
    }
    return rows;
  }

  function typeName(id) {
    var t = state.types.find(function (x) { return x.id === id; });
    return t ? t.name : "#" + id;
  }

  function statusChip(s) { return '<span class="status s-' + esc(s) + '">' + esc(s) + "</span>"; }
  function emptyRow(cols, text) { return '<tr><td class="empty" colspan="' + cols + '">' + text + "</td></tr>"; }

  /* ---------- auth ---------- */
  function showLogin(message) {
    $("#app-view").hidden = true;
    $("#login-view").hidden = false;
    var err = $("#login-error");
    err.hidden = !message;
    err.textContent = message || "";
  }

  function logout(message) {
    state.token = null;
    state.me = null;
    sessionStorage.removeItem("token");
    showLogin(message);
  }

  async function boot() {
    state.me = await api("/users/me/");
    state.types = await fetchAll("/leave-types/");

    var name = (state.me.first_name + " " + state.me.last_name).trim() || state.me.username;
    $("#who-name").textContent = name;
    $("#who-role").textContent = state.me.role;

    var isManager = state.me.role === "MANAGER" || state.me.role === "HR";
    $("#tab-team").hidden = !isManager;
    $("#tab-audit").hidden = state.me.role !== "HR";

    $("#apply-type").innerHTML = state.types.map(function (t) {
      return '<option value="' + t.id + '">' + esc(t.name) + "</option>";
    }).join("");

    $("#login-view").hidden = true;
    $("#app-view").hidden = false;
    switchTab("mine");
  }

  $("#login-form").addEventListener("submit", async function (e) {
    e.preventDefault();
    var btn = e.target.querySelector("button[type=submit]");
    btn.disabled = true;
    $("#login-error").hidden = true;
    try {
      state.token = null;
      var tok = await api("/auth/login/", {
        method: "POST",
        body: JSON.stringify({
          username: $("#login-username").value.trim(),
          password: $("#login-password").value,
        }),
      });
      state.token = tok.access;
      sessionStorage.setItem("token", tok.access);
      await boot();
    } catch (err) {
      state.token = null;
      showLogin(err.message);
    } finally {
      btn.disabled = false;
    }
  });

  $all("[data-demo]").forEach(function (b) {
    b.addEventListener("click", function () {
      $("#login-username").value = b.dataset.demo;
      $("#login-password").value = "Pass@1234";
    });
  });

  $("#logout-btn").addEventListener("click", function () { logout(); });

  /* ---------- tabs ---------- */
  function switchTab(name) {
    $all(".tab").forEach(function (t) { t.classList.toggle("active", t.dataset.tab === name); });
    $all(".panel").forEach(function (p) { p.hidden = p.id !== "panel-" + name; });
    if (name === "mine") loadMine();
    if (name === "team") loadTeam();
    if (name === "audit") loadAudit("/audit-logs/" + auditQuery());
  }
  $("#tabs").addEventListener("click", function (e) {
    var t = e.target.closest(".tab");
    if (t) switchTab(t.dataset.tab);
  });

  /* ---------- my leaves ---------- */
  async function loadBalances() {
    var rows = await fetchAll("/leave-balances/");
    var mine = rows.filter(function (b) { return b.user === state.me.id; });
    $("#balances").innerHTML = state.types.map(function (t) {
      var b = mine.find(function (x) { return x.leave_type === t.id; });
      var remaining = b ? parseFloat(b.remaining) : t.yearly_quota;
      var pct = t.yearly_quota ? Math.max(0, Math.min(100, (remaining / t.yearly_quota) * 100)) : 0;
      return '<div class="bal"><div class="name">' + esc(t.name) + "</div>" +
        '<div class="num">' + esc(remaining) + "</div>" +
        '<div class="of">of ' + esc(t.yearly_quota) + " days left</div>" +
        '<div class="bar"><span style="width:' + pct + '%"></span></div></div>';
    }).join("") || '<p class="muted">No leave types yet.</p>';
  }

  async function loadMyRequests() {
    var all = await fetchAll("/leaves/");
    var mine = all.filter(function (l) { return l.user === state.me.id; });
    $("#mine-body").innerHTML = mine.length ? mine.map(function (l) {
      var cancel = l.status === "PENDING"
        ? '<button class="btn bad" data-act="cancel" data-id="' + l.id + '">Cancel</button>' : "";
      return "<tr><td>" + esc(typeName(l.leave_type)) + "</td><td>" + esc(l.from_date) +
        "</td><td>" + esc(l.to_date) + "</td><td>" + esc(l.days) + "</td><td>" +
        statusChip(l.status) + "</td><td>" + cancel + "</td></tr>";
    }).join("") : emptyRow(6, "No leave requests yet.");
  }

  async function loadMine() {
    try { await Promise.all([loadBalances(), loadMyRequests()]); }
    catch (err) { if (err.message !== "Unauthorized") toast(err.message, true); }
  }

  $("#apply-form").addEventListener("submit", async function (e) {
    e.preventDefault();
    var btn = e.target.querySelector("button[type=submit]");
    var errEl = $("#apply-error");
    errEl.hidden = true;
    btn.disabled = true;
    try {
      await api("/leaves/", {
        method: "POST",
        body: JSON.stringify({
          leave_type: parseInt($("#apply-type").value, 10),
          from_date: $("#apply-from").value,
          to_date: $("#apply-to").value,
          reason: $("#apply-reason").value,
        }),
      });
      e.target.reset();
      toast("Leave request submitted.");
      loadMine();
    } catch (err) {
      if (err.message !== "Unauthorized") { errEl.textContent = err.message; errEl.hidden = false; }
    } finally {
      btn.disabled = false;
    }
  });

  $("#mine-body").addEventListener("click", async function (e) {
    var b = e.target.closest("[data-act=cancel]");
    if (!b) return;
    b.disabled = true;
    try {
      await api("/leaves/" + b.dataset.id + "/cancel/", { method: "POST" });
      toast("Request cancelled.");
      loadMine();
    } catch (err) {
      if (err.message !== "Unauthorized") toast(err.message, true);
      b.disabled = false;
    }
  });

  /* ---------- team requests ---------- */
  async function loadTeam() {
    try {
      var all = await fetchAll("/leaves/");
      var status = $("#team-status").value;
      var rows = all.filter(function (l) {
        return l.user !== state.me.id && (!status || l.status === status);
      });
      $("#team-body").innerHTML = rows.length ? rows.map(function (l) {
        var actions = l.status === "PENDING"
          ? '<button class="btn ok" data-act="approve" data-id="' + l.id + '">Approve</button>' +
            '<button class="btn bad" data-act="reject" data-id="' + l.id + '">Reject</button>' : "";
        return "<tr><td>" + esc(l.username) + "</td><td>" + esc(typeName(l.leave_type)) +
          "</td><td>" + esc(l.from_date) + "</td><td>" + esc(l.to_date) + "</td><td>" +
          esc(l.days) + "</td><td>" + esc(l.reason) + "</td><td>" + statusChip(l.status) +
          '</td><td class="actions">' + actions + "</td></tr>";
      }).join("") : emptyRow(8, "Nothing here.");
    } catch (err) {
      if (err.message !== "Unauthorized") toast(err.message, true);
    }
  }
  $("#team-status").addEventListener("change", loadTeam);

  $("#team-body").addEventListener("click", async function (e) {
    var b = e.target.closest("[data-act]");
    if (!b) return;
    var act = b.dataset.act;
    b.disabled = true;
    try {
      await api("/leaves/" + b.dataset.id + "/" + act + "/", { method: "POST" });
      toast(act === "approve" ? "Leave approved." : "Leave rejected.");
      loadTeam();
    } catch (err) {
      if (err.message !== "Unauthorized") toast(err.message, true);
      b.disabled = false;
    }
  });

  /* ---------- audit log (HR) ---------- */
  function auditQuery() {
    var p = [];
    if ($("#audit-action").value) p.push("action=" + encodeURIComponent($("#audit-action").value));
    if ($("#audit-model").value) p.push("model=" + encodeURIComponent($("#audit-model").value));
    return p.length ? "?" + p.join("&") : "";
  }

  async function loadAudit(path) {
    try {
      var d = await api(path);
      state.auditPrev = d.previous ? toRelative(d.previous) : null;
      state.auditNext = d.next ? toRelative(d.next) : null;
      $("#audit-prev").disabled = !state.auditPrev;
      $("#audit-next").disabled = !state.auditNext;
      $("#audit-count").textContent = d.count + " entries";
      $("#audit-body").innerHTML = d.results.length ? d.results.map(function (a) {
        var changes = a.changes && Object.keys(a.changes).length
          ? "<details><summary>view</summary><pre>" + esc(JSON.stringify(a.changes, null, 2)) + "</pre></details>"
          : '<span class="muted">-</span>';
        return "<tr><td>" + esc(new Date(a.timestamp).toLocaleString()) + "</td><td>" +
          esc(a.username || "-") + "</td><td>" + esc(a.action) + "</td><td>" + esc(a.model) +
          "</td><td>" + esc(a.object_id) + "</td><td>" + esc(a.ip_address || "-") +
          "</td><td>" + changes + "</td></tr>";
      }).join("") : emptyRow(7, "No entries.");
    } catch (err) {
      if (err.message !== "Unauthorized") toast(err.message, true);
    }
  }
  $("#audit-action").addEventListener("change", function () { loadAudit("/audit-logs/" + auditQuery()); });
  $("#audit-model").addEventListener("change", function () { loadAudit("/audit-logs/" + auditQuery()); });
  $("#audit-prev").addEventListener("click", function () { if (state.auditPrev) loadAudit(state.auditPrev); });
  $("#audit-next").addEventListener("click", function () { if (state.auditNext) loadAudit(state.auditNext); });

  /* ---------- start ---------- */
  var saved = sessionStorage.getItem("token");
  if (saved) {
    state.token = saved;
    boot().catch(function () { logout(); });
  }
})();
