// 1.9.7 Freebuff MCP bridge: Settings > Updates gets a "Freebuff on this PC" card with the
// ready-to-paste MCP config, a Copy button, and the MCP stop switch (blocks Freebuff's PC control).
(function () {
  'use strict';
  let card = null, info = null;

  function el(tag, cls, text) { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; }

  async function load() {
    try { info = await (await fetch('/api/freebuff_mcp')).json(); } catch (e) { info = null; }
    render();
  }

  async function setStop(on) {
    try {
      info = await (await fetch('/api/freebuff_mcp', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ stop: on }) })).json();
    } catch (e) {}
    render();
  }

  function render() {
    if (!card) return;
    const st = card.querySelector('.fb-status'), pre = card.querySelector('pre'), btn = card.querySelector('.fb-stop');
    if (!info || !info.ok) { st.textContent = 'Could not read the Freebuff setup.'; return; }
    pre.textContent = info.config_text;
    if (info.safe_mode_paused) st.textContent = 'Ped Bot safe mode (Pause all) is on, so Freebuff cannot control this PC.';
    else if (info.mcp_stop_switch) st.textContent = 'Stopped: Freebuff cannot click, type, open apps or write files.';
    else st.textContent = 'Freebuff may control this PC once it is connected.';
    btn.textContent = info.mcp_stop_switch ? 'Allow Freebuff again' : 'Stop Freebuff control';
    btn.dataset.on = info.mcp_stop_switch ? '1' : '0';
  }

  function build() {
    const pane = document.getElementById('p-updates');
    if (!pane || card) return;
    card = el('div', 'field col fb-card');
    const title = el('div'); title.appendChild(document.createTextNode('Freebuff on this PC'));
    title.appendChild(el('small', null, 'Lets Freebuff Desktop / Buffy see this screen and click or type through Ped Bot. In Freebuff Desktop open Settings, then MCP, choose Add server and paste this:'));
    card.appendChild(title);
    const pre = el('pre', 'fb-json'); pre.style.cssText = 'white-space:pre-wrap;word-break:break-all;user-select:text;font-size:12px;margin:6px 0;padding:8px;border-radius:10px;background:rgba(127,127,127,.12)';
    card.appendChild(pre);
    card.appendChild(el('small', 'fb-status', ''));
    const row = el('span');
    const copy = el('button', 'btn', 'Copy config'); copy.type = 'button';
    copy.onclick = async () => {
      const text = (info && info.config_text) || pre.textContent;
      try { await navigator.clipboard.writeText(text); copy.textContent = 'Copied'; }
      catch (e) { const r = document.createRange(); r.selectNodeContents(pre); const s = getSelection(); s.removeAllRanges(); s.addRange(r); copy.textContent = 'Press Ctrl+C'; }
      setTimeout(() => { copy.textContent = 'Copy config'; }, 2000);
    };
    const stop = el('button', 'btn fb-stop', 'Stop Freebuff control'); stop.type = 'button';
    stop.onclick = () => setStop(stop.dataset.on !== '1');
    row.appendChild(copy); row.appendChild(document.createTextNode(' ')); row.appendChild(stop);
    card.appendChild(row);
    pane.appendChild(card);
    load();
  }

  function boot() {
    let tries = 0;
    const t = setInterval(() => { build(); if (card || ++tries > 20) clearInterval(t); }, 500);
    document.addEventListener('click', (e) => { if (card && e.target && e.target.closest && e.target.closest('[data-pane="p-updates"]')) load(); });
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot); else boot();
})();
