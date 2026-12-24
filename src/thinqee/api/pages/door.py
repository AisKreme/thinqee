# SPDX-License-Identifier: Apache-2.0
"""The door on `/` (Q23, ADR-022): the login page, and the setup page for a token-less instance.

Both are small, static, and honest about what they are. The login page never holds the token in JS —
it POSTs once to `/api/owner/login` (which sets the HttpOnly cookie, ADR-017) and then navigates to
`/console`. The setup page calls no owner API and serves no KB content; it exists so the first visit
to a fresh deployment explains the one env var that unlocks the rest.
"""

from __future__ import annotations

import html

from thinqee.api.pages.shell import shell_page

_DOOR_CSS = """
  .qsh-door{min-height:100dvh;display:flex;align-items:center;justify-content:center;
    padding:20px;box-sizing:border-box}
  .qsh-card{width:100%;max-width:360px;border:1px solid var(--qsh-border);border-radius:12px;
    padding:28px 26px;background:var(--qsh-surface)}
  .qsh-card .qsh-face{width:52px;height:52px;margin:0 auto 14px;
    animation:qsh-drift 6s ease-in-out infinite}
  @keyframes qsh-drift{0%,100%{transform:translateY(0)}50%{transform:translateY(-3px)}}
  @media (prefers-reduced-motion:reduce){.qsh-card .qsh-face{animation:none}}
  .qsh-card h1{font-size:16px;font-weight:600;margin:0 0 4px;text-align:center;
    color:var(--qsh-accent)}
  .qsh-card p.sub{color:var(--qsh-muted);font-size:12px;margin:0 0 20px;line-height:1.5;
    text-align:center}
  .qsh-card label{display:block;color:var(--qsh-muted);font-size:12px;margin:0 0 4px}
  .qsh-card input{width:100%;box-sizing:border-box;background:var(--qsh-bg);color:var(--qsh-fg);
    border:1px solid var(--qsh-border);border-radius:6px;padding:9px 10px;font:inherit;font-size:13px}
  .qsh-card input:focus{outline:none;border-color:var(--qsh-accent)}
  .qsh-card button{margin-top:14px;width:100%;background:var(--qsh-bg);color:var(--qsh-accent);
    border:1px solid var(--qsh-border);border-radius:6px;padding:9px 12px;font:inherit;
    font-size:13px;cursor:pointer}
  .qsh-card button:hover{border-color:var(--qsh-accent)}
  .qsh-card .err{color:var(--qsh-bad);font-size:12px;min-height:16px;margin:12px 0 0}
  .qsh-card p{color:var(--qsh-muted);font-size:13px;line-height:1.6}
  .qsh-card pre{background:var(--qsh-bg);border:1px solid var(--qsh-border);border-radius:6px;
    padding:10px 12px;font-size:12px;overflow-x:auto;color:var(--qsh-fg)}
  .qsh-card a{color:var(--qsh-accent)}
"""


def login_page(persona_name: str) -> str:
    """`/` with a token configured but no cookie yet: one field, one button (the token *is* the
    credential, ADR-015). On success the browser continues to the console."""
    name = html.escape(persona_name)
    body = f"""<div class="qsh-door">
  <form class="qsh-card" id="qsh-login">
    <img class="qsh-face" src="/favicon.svg" alt="">
    <h1>{name}</h1>
    <p class="sub">Sign in to manage this persona — its answers, its face, its knowledge.</p>
    <label for="qsh-token">Owner token</label>
    <input type="password" id="qsh-token" autocomplete="current-password" autofocus>
    <button type="submit">Sign in</button>
    <p class="err" id="qsh-err" role="alert"></p>
  </form>
</div>
<script>
(function () {{
  var err = document.getElementById("qsh-err");
  document.getElementById("qsh-login").onsubmit = function (ev) {{
    ev.preventDefault();
    err.textContent = "";
    var t = document.getElementById("qsh-token").value.trim();
    if (!t) return;
    fetch("/api/owner/login", {{
      method: "POST", headers: {{ "Content-Type": "application/json" }},
      body: JSON.stringify({{ token: t }}),
    }}).then(function (r) {{
      if (r.ok) {{ location.href = "/console"; return; }}
      err.textContent = r.status === 429
        ? "Too many attempts — wait a minute." : "That token was not accepted.";
    }}).catch(function () {{ err.textContent = "Could not reach the server."; }});
  }};
}})();
</script>"""
    return shell_page(title=name, body=body, extra_css=_DOOR_CSS)


def setup_page(persona_name: str) -> str:
    """`/` on a deployment with no owner token: the first-run page. No owner API, no KB content —
    just the one env var that turns the instance into an admin app, and the open studio."""
    name = html.escape(persona_name)
    body = f"""<div class="qsh-door">
  <div class="qsh-card">
    <img class="qsh-face" src="/favicon.svg" alt="">
    <h1>{name}</h1>
    <p class="sub">This thinqee instance has no owner yet.</p>
    <p>Set an owner token and restart to unlock the console — the queue of unanswered questions,
       the knowledge inspector, and the sign-in for the studio:</p>
    <pre>THINQEE_OWNER_TOKEN=$(openssl rand -hex 32)</pre>
    <p>The <a href="/studio">studio</a> is open meanwhile — design the face, theme and layout, and
       try both widget skins live.</p>
  </div>
</div>"""
    return shell_page(title=name, body=body, extra_css=_DOOR_CSS)
