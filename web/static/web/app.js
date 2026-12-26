/* Leave Management frontend: plain JavaScript, talks to the REST API on the same domain. */
(function () {
  "use strict";

  var API = "/api";
  var MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  var state = {
    token: null, me: null, types: [], auditPrev: null, auditNext: null,
    calY: 0, calM: 0,
  };

  function $(sel) { return document.querySelector(sel); }
  function $all(sel) { return Array.prototype.slice.call(document.querySelectorAll(sel)); }
  function pad(n) { return String(n).padStart(2, "0"); }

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

  function authHeaders(extra) {
    var h = Object.assign({ "Content-Type": "application/json" }, extra || {});
    if (state.token) h.Authorization = "Bearer " + state.token;
    return h;
  }

  async function api(path, opts) {
    opts = opts || {};
    var res = await fetch(API + path, Object.assign({}, opts, { headers: authHeaders() }));
    var data = null;
    try { data = await res.json(); } catch (e) { /* empty body */ }
    if (res.status === 401 && state.token) {
      logout("Session expired. Please sign in again.");
      throw new Error("Unauthorized");
    }
    if (!res.ok) throw new Error(formatError(data) || "Request failed (" + res.status + ")");
    return data;
  }

  function onError(err) { if (err.message !== "Unauthorized") toast(err.message, true); }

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
  function weekday(dateStr) {
    return ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"][new Date(dateStr + "T00:00:00").getDay()];
  }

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
    $("#who-avatar").textContent = name.charAt(0).toUpperCase();
    $("#who-role").textContent = state.me.role;

    var role = state.me.role;
    $("#tab-team").hidden = !(role === "MANAGER" || role === "HR");
    ["#tab-analytics", "#tab-holidays", "#tab-audit"].forEach(function (sel) {
      $(sel).hidden = role !== "HR";
    });
    $("#cal-scope").textContent = role === "HR" ? "Showing everyone"
      : role === "MANAGER" ? "Showing you and your team" : "Showing you and your team mates";

    var now = new Date();
    state.calY = now.getFullYear();
    state.calM = now.getMonth() + 1;
    $("#an-year").value = now.getFullYear();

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

  $("#pw-toggle").addEventListener("click", function () {
    var input = $("#login-password");
    var show = input.type === "password";
    input.type = show ? "text" : "password";
    this.textContent = show ? "Hide" : "Show";
    this.setAttribute("aria-label", show ? "Hide password" : "Show password");
  });

  $("#logout-btn").addEventListener("click", function () { logout(); });

  /* ---------- tabs ---------- */
  function switchTab(name) {
    $all(".tab").forEach(function (t) { t.classList.toggle("active", t.dataset.tab === name); });
    $all(".panel").forEach(function (p) { p.hidden = p.id !== "panel-" + name; });
    if (name === "mine") loadMine();
    if (name === "calendar") loadCalendar();
    if (name === "team") loadTeam();
    if (name === "analytics") loadAnalytics();
    if (name === "holidays") loadHolidays();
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
    try { await Promise.all([loadBalances(), loadMyRequests()]); } catch (err) { onError(err); }
  }

  // Live "working days + team clash" hint under the date pickers.
  var previewTimer;
  var previewSeq = 0;
  function schedulePreview() {
    clearTimeout(previewTimer);
    previewTimer = setTimeout(updatePreview, 250);
  }
  async function updatePreview() {
    var el = $("#apply-preview");
    var from = $("#apply-from").value;
    var to = $("#apply-to").value;
    if (!from || !to) { el.hidden = true; return; }
    if (from > to) {
      el.className = "hint warn";
      el.textContent = "The 'To' date is before the 'From' date.";
      el.hidden = false;
      return;
    }
    var seq = ++previewSeq;
    try {
      var d = await api("/leaves/preview/?from_date=" + from + "&to_date=" + to);
      if (seq !== previewSeq) return;
      var html = "<strong>" + d.days + " working day" + (d.days === 1 ? "" : "s") + "</strong>";
      if (d.skipped.length) {
        html += " &middot; not counted: " + d.skipped.map(function (s) {
          return esc(weekday(s.date)) + " " + esc(s.date.slice(5)) + " (" + esc(s.reason) + ")";
        }).join(", ");
      }
      if (d.team_conflicts.length) {
        html += "<br>&#9888; Already on leave in your team: " + d.team_conflicts.map(function (c) {
          return esc(c.username) + " (" + esc(c.from_date) + " to " + esc(c.to_date) + ")";
        }).join(", ");
      }
      el.className = "hint" + (d.days === 0 || d.team_conflicts.length ? " warn" : "");
      el.innerHTML = html;
      el.hidden = false;
    } catch (err) {
      if (seq !== previewSeq || err.message === "Unauthorized") return;
      el.className = "hint warn";
      el.textContent = err.message;
      el.hidden = false;
    }
  }
  $("#apply-from").addEventListener("change", schedulePreview);
  $("#apply-to").addEventListener("change", schedulePreview);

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
      $("#apply-preview").hidden = true;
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
      onError(err);
      b.disabled = false;
    }
  });

  /* ---------- team calendar ---------- */
  async function loadCalendar() {
    var ym = state.calY + "-" + pad(state.calM);
    try {
      var d = await api("/leaves/calendar/?month=" + ym);
      renderCalendar(d);
    } catch (err) { onError(err); }
  }

  function renderCalendar(d) {
    var y = state.calY, m = state.calM;
    $("#cal-title").textContent = ["January", "February", "March", "April", "May", "June", "July",
      "August", "September", "October", "November", "December"][m - 1] + " " + y;

    var holidays = {};
    d.holidays.forEach(function (h) { holidays[h.date] = h.name; });
    var today = new Date();
    var todayKey = today.getFullYear() + "-" + pad(today.getMonth() + 1) + "-" + pad(today.getDate());

    var html = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"].map(function (n) {
      return '<div class="cal-head">' + n + "</div>";
    }).join("");

    var offset = (new Date(y, m - 1, 1).getDay() + 6) % 7;   // Monday = 0
    var daysInMonth = new Date(y, m, 0).getDate();
    for (var i = 0; i < offset; i++) html += '<div class="cal-day blank"></div>';

    for (var day = 1; day <= daysInMonth; day++) {
      var key = y + "-" + pad(m) + "-" + pad(day);
      var isWeekend = (offset + day - 1) % 7 >= 5;
      var isHoliday = Object.prototype.hasOwnProperty.call(holidays, key);
      var cls = "cal-day" + (isWeekend ? " weekend" : "") + (isHoliday ? " holiday" : "") +
        (key === todayKey ? " today" : "");
      var inner = '<div class="num">' + day + "</div>";
      if (isHoliday) inner += '<div class="hol">' + esc(holidays[key]) + "</div>";

      if (!isWeekend && !isHoliday) {
        var people = d.leaves.filter(function (l) { return l.from_date <= key && l.to_date >= key; });
        people.slice(0, 3).forEach(function (l) {
          inner += '<span class="chip-leave c-' + esc(l.status) + (l.user === state.me.id ? " mine" : "") +
            '" title="' + esc(l.username + ": " + l.leave_type + ", " + l.from_date + " to " +
            l.to_date + " (" + l.status + ")") + '">' + esc(l.username) + "</span>";
        });
        if (people.length > 3) {
          inner += '<div class="chip-more" title="' + esc(people.slice(3).map(function (l) {
            return l.username;
          }).join(", ")) + '">+' + (people.length - 3) + " more</div>";
        }
      }
      html += '<div class="' + cls + '">' + inner + "</div>";
    }
    $("#cal-grid").innerHTML = html;
  }

  function moveMonth(delta) {
    state.calM += delta;
    if (state.calM < 1) { state.calM = 12; state.calY -= 1; }
    if (state.calM > 12) { state.calM = 1; state.calY += 1; }
    loadCalendar();
  }
  $("#cal-prev").addEventListener("click", function () { moveMonth(-1); });
  $("#cal-next").addEventListener("click", function () { moveMonth(1); });
  $("#cal-today").addEventListener("click", function () {
    var n = new Date();
    state.calY = n.getFullYear();
    state.calM = n.getMonth() + 1;
    loadCalendar();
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
        var pending = l.status === "PENDING";
        var actions = pending
          ? '<button class="btn ok" data-act="approve" data-id="' + l.id + '">Approve</button>' +
            '<button class="btn bad" data-act="reject" data-id="' + l.id + '">Reject</button>' : "";
        var check = pending ? '<span class="muted small">checking...</span>' : '<span class="muted">-</span>';
        return "<tr><td>" + esc(l.username) + "</td><td>" + esc(typeName(l.leave_type)) +
          "</td><td>" + esc(l.from_date) + "</td><td>" + esc(l.to_date) + "</td><td>" +
          esc(l.days) + "</td><td>" + esc(l.reason) + "</td><td>" + statusChip(l.status) +
          '</td><td data-cov="' + l.id + '">' + check + '</td><td class="actions">' + actions + "</td></tr>";
      }).join("") : emptyRow(9, "Nothing here.");

      rows.filter(function (l) { return l.status === "PENDING"; }).forEach(fillCoverage);
    } catch (err) { onError(err); }
  }

  async function fillCoverage(l) {
    try {
      var c = await api("/leaves/" + l.id + "/conflicts/");
      var cell = document.querySelector('[data-cov="' + l.id + '"]');
      if (!cell) return;
      if (c.count) {
        var tip = c.conflicts.map(function (x) {
          return x.username + " (" + x.from_date + " to " + x.to_date + ", " + x.status + ")";
        }).join("; ");
        cell.innerHTML = '<span class="warn-chip" title="' + esc(tip) + '">&#9888; ' + c.count +
          " teammate" + (c.count === 1 ? "" : "s") + " off</span>";
      } else {
        cell.innerHTML = '<span class="ok-text">No overlap</span>';
      }
    } catch (err) { /* the warning is optional */ }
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
      onError(err);
      b.disabled = false;
    }
  });

  /* ---------- analytics (HR) ---------- */
  function hbars(el, items) {
    var max = Math.max.apply(null, items.map(function (i) { return i.days; }).concat([1]));
    el.innerHTML = items.length ? items.map(function (i) {
      return '<div class="hrow"><div class="hl"><span>' + esc(i.name) + "</span><strong>" +
        esc(i.days) + '</strong></div><div class="htrack"><div class="hfill" style="width:' +
        (i.days / max * 100) + '%"></div></div></div>';
    }).join("") : '<p class="muted small">No approved leave yet.</p>';
  }

  async function loadAnalytics() {
    var year = parseInt($("#an-year").value, 10) || new Date().getFullYear();
    try {
      var d = await api("/analytics/summary/?year=" + year);
      var t = d.totals;
      var cards = [
        ["Requests in " + d.year, t.requests],
        ["Approved days", t.approved_days],
        ["Pending (all years)", d.pending_all_years],
        ["On leave today", d.on_leave_today],
        ["Rejected", t.rejected],
      ];
      $("#kpis").innerHTML = cards.map(function (c) {
        return '<div class="kpi"><div class="k-num">' + esc(c[1]) + '</div><div class="k-label">' +
          esc(c[0]) + "</div></div>";
      }).join("");

      var max = Math.max.apply(null, d.by_month.map(function (m) { return m.days; }).concat([1]));
      $("#chart-month").innerHTML = d.by_month.map(function (m) {
        return '<div class="vcol"><div class="vval">' + (m.days || "") + '</div><div class="vbar" style="height:' +
          (m.days / max * 80) + '%"></div><div class="vlab">' + MONTHS[m.month - 1] + "</div></div>";
      }).join("");
      hbars($("#chart-type"), d.by_leave_type);
      hbars($("#chart-dept"), d.by_department);
    } catch (err) { onError(err); }
  }
  $("#an-year").addEventListener("change", loadAnalytics);

  $("#export-btn").addEventListener("click", async function () {
    var year = parseInt($("#an-year").value, 10) || new Date().getFullYear();
    try {
      var res = await fetch(API + "/leaves/export/?date_from=" + year + "-01-01&date_to=" + year + "-12-31", {
        headers: authHeaders(),
      });
      if (res.status === 401) { logout("Session expired. Please sign in again."); return; }
      if (!res.ok) throw new Error("Export failed (" + res.status + ")");
      var blob = await res.blob();
      var url = URL.createObjectURL(blob);
      var a = document.createElement("a");
      a.href = url;
      a.download = "leave_requests_" + year + ".csv";
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
      toast("CSV downloaded.");
    } catch (err) { onError(err); }
  });

  /* ---------- holidays (HR) ---------- */
  async function loadHolidays() {
    try {
      var rows = await fetchAll("/holidays/");
      var today = new Date().toISOString().slice(0, 10);
      $("#hol-body").innerHTML = rows.length ? rows.map(function (h) {
        return '<tr class="' + (h.date < today ? "past" : "") + '"><td>' + esc(h.date) + "</td><td>" +
          esc(weekday(h.date)) + "</td><td>" + esc(h.name) + '</td><td><button class="btn bad" data-del="' +
          h.id + '">Delete</button></td></tr>';
      }).join("") : emptyRow(4, "No holidays added.");
    } catch (err) { onError(err); }
  }

  $("#holiday-form").addEventListener("submit", async function (e) {
    e.preventDefault();
    var errEl = $("#hol-error");
    errEl.hidden = true;
    try {
      await api("/holidays/", {
        method: "POST",
        body: JSON.stringify({ date: $("#hol-date").value, name: $("#hol-name").value.trim() }),
      });
      e.target.reset();
      toast("Holiday added.");
      loadHolidays();
    } catch (err) {
      if (err.message !== "Unauthorized") { errEl.textContent = err.message; errEl.hidden = false; }
    }
  });

  $("#hol-body").addEventListener("click", async function (e) {
    var b = e.target.closest("[data-del]");
    if (!b || !window.confirm("Delete this holiday?")) return;
    try {
      await api("/holidays/" + b.dataset.del + "/", { method: "DELETE" });
      toast("Holiday deleted.");
      loadHolidays();
    } catch (err) { onError(err); }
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
    } catch (err) { onError(err); }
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
