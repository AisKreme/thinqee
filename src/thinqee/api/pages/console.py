# SPDX-License-Identifier: Apache-2.0
"""The owner console page (Q12/Q14/Q15/Q16, re-headed onto the shell in Q23/ADR-022).

The page is only markup + fetch calls against `/api/owner/*`; the server gates it (`303 /` without
the login cookie), so the old embedded login view is gone — signing in happens at the door on `/`.

Two hard UI rules survive every redesign:
  * The page JS never holds the token. Every fetch rides the same-origin HttpOnly cookie the door's
    login POST set; a 401 mid-session just sends the browser back through the door.
  * Queue rows are visitor-authored text, so every cell is written with textContent. Not one
    innerHTML touches a question. This is the console's whole XSS surface, and it is closed.
"""

from __future__ import annotations

from thinqee.api.pages.shell import shell_header, shell_page

_CSS = """
  .qee-own-main{max-width:960px;margin:0 auto;padding:28px 20px 60px}
  .qee-own-main h2{font-size:12px;color:var(--qsh-muted);font-weight:400;text-transform:uppercase;
    letter-spacing:.6px;margin:30px 0 10px}
  .qee-own-stats{display:flex;flex-wrap:wrap;gap:10px}
  .qee-own-stat{border:1px solid var(--qsh-border);border-radius:10px;padding:12px 16px;
    min-width:120px;background:var(--qsh-surface)}
  .qee-own-stat span{display:block;color:var(--qsh-muted);font-size:11px;margin-bottom:2px}
  .qee-own-stat b{font-size:18px;font-weight:600}
  .qee-own-model b{font-size:13px;font-weight:600;word-break:break-all}
  .qee-own-model i{color:var(--qsh-muted);font-style:normal;font-size:11px;margin-left:6px}
  table{width:100%;border-collapse:collapse;font-size:13px}
  th{text-align:left;color:var(--qsh-muted);font-weight:400;padding:6px 10px;
    border-bottom:1px solid var(--qsh-border)}
  td{padding:8px 10px;border-bottom:1px solid var(--qsh-surface);vertical-align:top}
  td.v{color:var(--qsh-accent);white-space:nowrap}
  .qee-own-empty{color:var(--qsh-muted);padding:14px 10px}
  #qee-own-kb tr[data-note]{cursor:pointer}
  #qee-own-kb tr[data-note]:hover td{background:var(--qsh-surface)}
  #qee-own-kb td.no{color:var(--qsh-muted)}
  #qee-own-kb tr.uncovered td.cov{color:var(--qsh-warn)}
  #qee-own-kb tr.uncovered td.cov::after{content:" ·"}
  .qee-own-raw{min-height:200px;max-height:60vh;overflow:auto;white-space:pre-wrap;margin:0;
    background:var(--qsh-bg);border:1px solid var(--qsh-border);border-radius:6px;
    padding:12px 14px;font-size:12px;font-family:var(--qsh-font);color:var(--qsh-fg)}
  .qee-own-hint{color:var(--qsh-muted);font-size:12px;margin-top:22px;line-height:1.6}
  .qee-own-hint code{color:var(--qsh-fg)}
  td.act{text-align:right;white-space:nowrap}
  button.go{background:var(--qsh-surface);color:var(--qsh-accent);border:1px solid var(--qsh-border);
    border-radius:6px;padding:4px 10px;font:inherit;font-size:12px;cursor:pointer}
  button.go:hover{border-color:var(--qsh-accent)}
  .qee-own-modal{position:fixed;inset:0;background:rgba(10,8,6,.72);display:none;z-index:11;
    overflow:auto;padding:40px 16px}
  .qee-own-modal.on{display:block}
  .qee-own-card{max-width:680px;margin:0 auto;background:var(--qsh-surface);
    border:1px solid var(--qsh-border);border-radius:12px;padding:22px 24px}
  .qee-own-card h3{margin:0 0 4px;font-size:15px}
  .qee-own-q{color:var(--qsh-muted);font-size:13px;margin:0 0 18px;line-height:1.5}
  .qee-own-card label{display:block;color:var(--qsh-muted);font-size:12px;margin:14px 0 4px}
  .qee-own-card textarea,.qee-own-card input{width:100%;box-sizing:border-box;
    background:var(--qsh-bg);color:var(--qsh-fg);border:1px solid var(--qsh-border);
    border-radius:6px;padding:8px 10px;font:inherit;font-size:13px}
  .qee-own-card textarea{min-height:64px;resize:vertical}
  .qee-own-draft{min-height:200px;font-family:var(--qsh-font)}
  .qee-own-row{display:flex;gap:10px;margin-top:18px;align-items:center;flex-wrap:wrap}
  .qee-own-row .sp{flex:1}
  .qee-own-row button{background:var(--qsh-bg);color:var(--qsh-fg);
    border:1px solid var(--qsh-border);border-radius:6px;padding:7px 14px;font:inherit;
    font-size:13px;cursor:pointer}
  .qee-own-row button.primary{border-color:var(--qsh-accent);color:var(--qsh-accent)}
  .qee-own-row button:disabled{opacity:.5;cursor:default}
  .qee-own-note{color:var(--qsh-muted);font-size:12px;margin-top:12px;line-height:1.5}
  .qee-own-note code{color:var(--qsh-fg)}
"""

_MAIN = """<div class="qee-own-main">
  <h2>Deployed right now</h2>
  <div class="qee-own-stats" id="qee-own-stats"></div>
  <h2>Models</h2>
  <div class="qee-own-stats" id="qee-own-models"></div>
  <p class="qee-own-hint">
    Read-only: the model each agent role runs on. Change them per role with
    <code>AI_MODEL</code>, <code>AI_MODEL_FAST</code>, <code>AI_MODEL_JUDGE</code>,
    <code>AI_MODEL_INTERVIEWER</code>, <code>AI_MODEL_LIBRARIAN</code>, <code>AI_MODEL_DIGEST</code>
    in the environment and restart — keys never appear here.
  </p>
  <h2>Questions your notes could not answer</h2>
  <div id="qee-own-queue"></div>
  <p class="qee-own-hint">
    This is your content roadmap. Turn one into a note:
    <code>thinqee queue review --id &lt;n&gt;</code> — it interviews you, drafts the note unsigned,
    and you sign and commit it. The answer improves on the next deploy, and the chip cache re-warms
    itself. Nothing here is ever written to your knowledge base for you.
  </p>
  <h2>Knowledge base</h2>
  <p class="qee-own-hint" id="qee-own-kb-sha"></p>
  <div id="qee-own-kb"></div>
  <p class="qee-own-hint">
    Read-only: this is what your persona actually knows right now. To change a note, edit it in the
    repo, sign it, and commit — the server never writes here. A signed note with no covering eval
    item is marked (·) — a blind spot in your gate.
  </p>
</div>
<div class="qee-own-modal" id="qee-own-modal">
  <div class="qee-own-card">
    <h3 id="qee-own-mtitle">Turn a gap into a note</h3>
    <p class="qee-own-q" id="qee-own-mq"></p>
    <div id="qee-own-step"></div>
  </div>
</div>"""

_SCRIPT = """<script>
(function () {
  var el = function (id) { return document.getElementById(id); };
  // No token in JS: every request rides the same-origin HttpOnly cookie the door's login POST set.
  // The server already gates this page (303 → / without the cookie); a 401 mid-session means the
  // cookie went stale — back through the door.
  function door() { location.href = "/"; }
  function api(path) {
    return fetch(path).then(function (r) {
      if (r.status === 401) { door(); throw new Error("signed out"); }
      if (!r.ok) throw new Error("owner api " + r.status);
      return r.json();
    });
  }

  function stat(label, value) {
    var d = document.createElement("div");
    d.className = "qee-own-stat";
    var s = document.createElement("span"); s.textContent = label;
    var b = document.createElement("b"); b.textContent = value;
    d.appendChild(s); d.appendChild(b);
    return d;
  }
  function renderStatus(s) {
    el("qsh-name").textContent = s.persona_name;      // the shell header's brand
    var box = el("qee-own-stats");
    box.textContent = "";
    box.appendChild(stat("open questions", String(s.pending_count)));
    box.appendChild(stat("helpful votes", String(s.praise_count)));   // Q16: positive feedback, a counter
    box.appendChild(stat("signed notes", String(s.note_count)));
    box.appendChild(stat("knowledge base", s.kb_sha.slice(0, 7)));
    box.appendChild(stat("engine", s.engine_version));
    renderModels(s.models);
  }
  // Q26: the effective model slug per agent role — read-only, slugs only (the server never sends
  // a key). A role on the default is marked so an override stands out.
  function renderModels(models) {
    var box = el("qee-own-models");
    box.textContent = "";
    if (!models) return;
    ["default", "fast", "judge", "interviewer", "librarian", "digest"].forEach(function (role) {
      if (!(role in models)) return;
      var d = document.createElement("div");
      d.className = "qee-own-stat qee-own-model";
      var s = document.createElement("span"); s.textContent = role;
      var b = document.createElement("b"); b.textContent = models[role];
      d.appendChild(s); d.appendChild(b);
      if (role !== "default" && models[role] === models.default) {
        var i = document.createElement("i"); i.textContent = "= default"; d.appendChild(i);
      }
      box.appendChild(d);
    });
  }
  function renderQueue(rows) {
    var box = el("qee-own-queue");
    box.textContent = "";
    if (!rows.length) {
      var p = document.createElement("p");
      p.className = "qee-own-empty";
      p.textContent = "Nothing open. Every question so far was answered from your notes.";
      box.appendChild(p);
      return;
    }
    var table = document.createElement("table");
    var head = document.createElement("tr");
    ["#", "verdict", "lane", "hits", "question", ""].forEach(function (h) {
      var th = document.createElement("th"); th.textContent = h; head.appendChild(th);
    });
    table.appendChild(head);
    rows.forEach(function (row) {
      var tr = document.createElement("tr");
      // textContent everywhere: these questions are visitor input, and this is the one place the
      // console could be talked into running someone else's script. It cannot. `hits` (Q16) is the
      // number of visitors who rated an answer unhelpful — shown only for those rows, else a dash.
      var hits = row.verdict === "answered_unhelpful" ? String(row.hits || 1) : "—";
      [String(row.id), row.verdict, row.lane || "—", hits, row.question_text].forEach(function (v, i) {
        var td = document.createElement("td");
        if (i === 1) td.className = "v";
        td.textContent = v;
        tr.appendChild(td);
      });
      var act = document.createElement("td"); act.className = "act";
      var go = document.createElement("button"); go.type = "button"; go.className = "go";
      go.textContent = "review";
      go.onclick = function () { review(row); };
      var pro = document.createElement("button"); pro.type = "button"; pro.className = "go";
      pro.textContent = "promote"; pro.style.marginLeft = "8px";
      pro.onclick = function () { promote(row); };
      act.appendChild(go); act.appendChild(pro); tr.appendChild(act);
      table.appendChild(tr);
    });
    box.appendChild(table);
  }

  // The read-only KB inspector: every deployed note, its lane/signed/coverage, click for raw markdown.
  function renderKB(data) {
    el("qee-own-kb-sha").textContent =
      "deployed = " + String(data.kb_sha).slice(0, 12) + " — compare with your git rev-parse HEAD.";
    var box = el("qee-own-kb"); box.textContent = "";
    var table = document.createElement("table");
    var head = document.createElement("tr");
    ["topic", "lane", "type", "signed", "conf", "updated", "words", "evals"].forEach(function (h) {
      var th = document.createElement("th"); th.textContent = h; head.appendChild(th);
    });
    table.appendChild(head);
    data.notes.forEach(function (n) {
      var tr = document.createElement("tr");
      tr.setAttribute("data-note", n.topic);
      // eval_items: array of ids | null (no eval file). null → "—", empty array → a blind spot.
      var cov = n.eval_items === null ? "—" : String(n.eval_items.length);
      if (n.signed && n.eval_items !== null && n.eval_items.length === 0) tr.className = "uncovered";
      var cells = [n.topic, n.lane, n.type, n.signed ? "✓" : "✗",
                   n.confidence, n.updated, String(n.words), cov];
      cells.forEach(function (v, i) {
        var td = document.createElement("td");
        if (i === 1) td.className = "v";            // lane, in the accent
        if (i === 7) {
          td.className = "cov";
          if (n.eval_items && n.eval_items.length) td.title = n.eval_items.join(", ");  // the covering ids
        }
        td.textContent = v;                          // textContent everywhere — the console's rule
        tr.appendChild(td);
      });
      tr.onclick = function () { showNote(n.topic); };
      table.appendChild(tr);
    });
    box.appendChild(table);
  }
  function showNote(topic) {
    el("qee-own-mtitle").textContent = "Note";
    el("qee-own-mq").textContent = topic;            // the note's topic — owner content, still textContent
    var step = el("qee-own-step"); step.textContent = "Loading…";
    el("qee-own-modal").classList.add("on");
    api("/api/owner/kb/" + encodeURIComponent(topic)).then(function (d) {
      step.textContent = "";
      var pre = document.createElement("pre"); pre.className = "qee-own-raw";
      pre.textContent = d.raw;                        // raw markdown as text, never parsed as HTML
      step.appendChild(pre);
      var bar = document.createElement("div"); bar.className = "qee-own-row";
      var close = document.createElement("button"); close.type = "button"; close.textContent = "close";
      close.onclick = closeModal;
      var sp = document.createElement("span"); sp.className = "sp";
      var path = document.createElement("span"); path.className = "qee-own-note"; path.textContent = d.path;
      bar.appendChild(close); bar.appendChild(sp); bar.appendChild(path);
      step.appendChild(bar);
    }).catch(function (e) { step.textContent = e.message; });
  }

  function post(path, body) {
    return fetch(path, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    }).then(function (r) {
      if (r.status === 401) { door(); throw new Error("signed out"); }
      return r.json().then(function (j) {
        if (!r.ok) throw new Error(j.detail || ("owner api " + r.status));
        return j;
      });
    });
  }
  function closeModal() { el("qee-own-modal").classList.remove("on"); }
  function download(name, content) {
    var blob = new Blob([content], { type: "text/markdown" });
    var url = URL.createObjectURL(blob);
    var a = document.createElement("a");
    a.href = url; a.download = String(name).replace(/.*\\//, "");   // just the filename, no path
    document.body.appendChild(a); a.click(); a.remove(); URL.revokeObjectURL(url);
  }

  // The gap interview: pick a question → the model asks follow-ups → your answers become an UNSIGNED
  // draft you download. Nothing is written to the knowledge base on the server.
  function review(row) {
    el("qee-own-mtitle").textContent = "Turn a gap into a note";
    el("qee-own-mq").textContent = row.question_text;   // visitor input → textContent
    var step = el("qee-own-step");
    step.textContent = "Loading questions…";
    el("qee-own-modal").classList.add("on");
    post("/api/owner/interview/questions", { question: row.question_text })
      .then(function (r) { askAnswers(row, r.questions); })
      .catch(function (e) { step.textContent = e.message; });
  }
  function askAnswers(row, questions) {
    var step = el("qee-own-step"); step.textContent = "";
    var inputs = [];
    questions.forEach(function (q) {
      var lab = document.createElement("label"); lab.textContent = q;
      var ta = document.createElement("textarea");
      step.appendChild(lab); step.appendChild(ta);
      inputs.push({ q: q, ta: ta });
    });
    var bar = document.createElement("div"); bar.className = "qee-own-row";
    var cancel = document.createElement("button"); cancel.type = "button"; cancel.textContent = "cancel";
    cancel.onclick = closeModal;
    var sp = document.createElement("span"); sp.className = "sp";
    var make = document.createElement("button"); make.type = "button"; make.className = "primary";
    make.textContent = "Draft the note";
    make.onclick = function () {
      make.disabled = true; make.textContent = "Drafting…";
      var answers = inputs.map(function (x) { return { q: x.q, a: x.ta.value }; });
      post("/api/owner/interview/draft", { question: row.question_text, answers: answers })
        .then(function (d) { showDraft(row, d); })
        .catch(function (e) { make.disabled = false; make.textContent = "Draft the note"; alert(e.message); });
    };
    bar.appendChild(cancel); bar.appendChild(sp); bar.appendChild(make);
    step.appendChild(bar);
  }
  function showDraft(row, d) {
    var step = el("qee-own-step"); step.textContent = "";
    var ta = document.createElement("textarea"); ta.className = "qee-own-draft";
    ta.value = d.content; ta.readOnly = true;
    step.appendChild(ta);
    var note = document.createElement("p"); note.className = "qee-own-note";
    if (d.dir === null) {
      note.textContent = "This is a logistics fact — add it to logistics.yaml by hand, then commit.";
    } else {
      note.appendChild(document.createTextNode("Save as "));
      var code = document.createElement("code"); code.textContent = d.filename; note.appendChild(code);
      note.appendChild(document.createTextNode(
        ", sign it, commit (sign: " + d.topic + " (from queue)), then redeploy — serve re-warms the cache."));
    }
    step.appendChild(note);
    var bar = document.createElement("div"); bar.className = "qee-own-row";
    var close = document.createElement("button"); close.type = "button"; close.textContent = "close";
    close.onclick = function () { closeModal(); open(); };
    var sp = document.createElement("span"); sp.className = "sp";
    var copy = document.createElement("button"); copy.type = "button"; copy.textContent = "Copy";
    copy.onclick = function () {
      try { navigator.clipboard.writeText(d.content); copy.textContent = "Copied ✓"; } catch (e) {}
    };
    var save = document.createElement("button"); save.type = "button"; save.className = "primary";
    save.textContent = d.dir === null ? "Download" : "Download & resolve";
    save.onclick = function () {
      download(d.filename || (d.topic + ".md"), d.content);
      if (d.dir !== null) {
        post("/api/owner/queue/" + row.id + "/resolve", { note_path: d.filename })
          .then(function () { closeModal(); open(); }).catch(function (e) { alert(e.message); });
      } else { closeModal(); open(); }
    };
    bar.appendChild(close); bar.appendChild(sp); bar.appendChild(copy); bar.appendChild(save);
    step.appendChild(bar);
  }

  // Promote a real question into the eval set — as a snippet you paste into evals/questions.md.
  function promote(row) {
    el("qee-own-mtitle").textContent = "Add to the eval set";
    el("qee-own-mq").textContent = row.question_text;
    var step = el("qee-own-step"); step.textContent = "";
    var p = document.createElement("p"); p.className = "qee-own-note";
    p.textContent = "Add this to your eval set. Which outcome should it always get?";
    step.appendChild(p);
    var bar = document.createElement("div"); bar.className = "qee-own-row";
    ["answer", "refuse", "no_coverage"].forEach(function (exp) {
      var b = document.createElement("button"); b.type = "button"; b.textContent = exp;
      b.onclick = function () {
        post("/api/owner/queue/" + row.id + "/promote", { expected: exp })
          .then(showSnippet).catch(function (e) { alert(e.message); });
      };
      bar.appendChild(b);
    });
    var sp = document.createElement("span"); sp.className = "sp"; bar.appendChild(sp);
    var cancel = document.createElement("button"); cancel.type = "button"; cancel.textContent = "cancel";
    cancel.onclick = closeModal; bar.appendChild(cancel);
    step.appendChild(bar);
    el("qee-own-modal").classList.add("on");
  }
  function showSnippet(r) {
    var step = el("qee-own-step"); step.textContent = "";
    var ta = document.createElement("textarea"); ta.className = "qee-own-draft";
    ta.value = r.snippet; ta.readOnly = true; step.appendChild(ta);
    var note = document.createElement("p"); note.className = "qee-own-note";
    note.appendChild(document.createTextNode("Paste into "));
    var code = document.createElement("code"); code.textContent = r.target_hint; note.appendChild(code);
    note.appendChild(document.createTextNode(" and commit — the engine never edits it for you."));
    step.appendChild(note);
    var bar = document.createElement("div"); bar.className = "qee-own-row";
    var close = document.createElement("button"); close.type = "button"; close.textContent = "close";
    close.onclick = function () { closeModal(); open(); };
    var sp = document.createElement("span"); sp.className = "sp";
    var copy = document.createElement("button"); copy.type = "button"; copy.className = "primary";
    copy.textContent = "Copy";
    copy.onclick = function () {
      try { navigator.clipboard.writeText(r.snippet); copy.textContent = "Copied ✓"; } catch (e) {}
    };
    bar.appendChild(close); bar.appendChild(sp); bar.appendChild(copy);
    step.appendChild(bar);
  }

  function open() {
    Promise.all([api("/api/owner/status"), api("/api/owner/queue"), api("/api/owner/kb")])
      .then(function (r) {
        renderStatus(r[0]);
        renderQueue(r[1].items);
        renderKB(r[2]);
      }).catch(function (e) { if (e.message !== "signed out") alert(e.message); });
  }

  // Stateless sign-out: clear the cookie server-side, then back through the door either way.
  el("qsh-bye").onclick = function () { post("/api/owner/logout", {}).then(door, door); };

  open();
})();
</script>"""

CONSOLE_PAGE_HTML = shell_page(
    title="console",
    body=shell_header("console") + "\n" + _MAIN + "\n" + _SCRIPT,
    extra_css=_CSS,
)
