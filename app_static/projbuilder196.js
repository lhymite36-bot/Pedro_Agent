// 1.9.6 Project Builder page (big multi-file apps, milestone by milestone) + Learned skills page (Learn from YouTube).
(function () {
  'use strict';
  const $ = (s, r) => (r || document).querySelector(s);
  const esc = (t) => String(t == null ? '' : t).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  const post = (url, b) => fetch(url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(b) })
    .then((r) => r.json()).catch((e) => ({ ok: false, error: String(e) }));
  const api = (b) => post('/api/project_builder', b);
  const X = '<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M18 6 6 18M6 6l12 12"/></svg>';
  const ICON = { done: '✓', doing: '◐', pending: '○', stuck: '⚠' };
  const STATUS = { planned: 'Plan ready: waiting for your OK', building: 'Building', waiting: 'Waiting for the free model limit', paused: 'Stopped',
    stopping: 'Stopping…', stuck: 'Stuck: needs a change', done: 'Done', error: 'Error' };
  let timer = null;

  function page(id, title) {
    const old = document.getElementById(id); if (old) old.remove();
    const p = document.createElement('div'); p.id = id; p.className = 'b180-page pb196';
    p.innerHTML = '<div class="b180-head"><button type="button" class="b180-x" aria-label="Close">' + X + '</button><b>' + esc(title) +
      '</b></div><div class="b180-body"></div>';
    document.body.appendChild(p);
    $('.b180-x', p).onclick = () => { clearInterval(timer); p.remove(); };
    return $('.b180-body', p);
  }

  // ---------------- Project Builder
  async function open() { clearInterval(timer); list(page('pb196', 'Project Builder')); }

  async function list(body) {
    clearInterval(timer);
    body.innerHTML = '<p class="pb-sub">Ped Bot plans a big app, shows you the plan, then builds it one step at a time: it writes the files, ' +
      'runs and tests them, fixes errors and saves a checkpoint after every step. Free models only.</p>' +
      '<button type="button" class="pb-btn pb-main" data-a="new">+ New project</button><div class="pb-list">Loading…</div>';
    $('[data-a=new]', body).onclick = () => form(body);
    const r = await api({ action: 'list' });
    const box = $('.pb-list', body);
    if (!r.ok) { box.innerHTML = '<div class="pb-err">' + esc(r.error) + '</div>'; return; }
    if (!r.projects.length) { box.innerHTML = '<p class="pb-sub">No projects yet. New projects are saved in ' + esc(r.root) + '.</p>'; return; }
    box.innerHTML = r.projects.map((p) => '<button type="button" class="pb-card" data-n="' + esc(p.name) + '"><b>' + esc(p.title || p.name) +
      '</b><span>' + esc(STATUS[p.status] || p.status) + ' · ' + p.done + '/' + p.total + ' steps</span><small>' + esc(p.path) + '</small></button>').join('');
    box.querySelectorAll('.pb-card').forEach((b) => (b.onclick = () => view(body, b.dataset.n)));
  }

  async function form(body) {
    clearInterval(timer);
    const t = await api({ action: 'templates' });
    const tpls = (t.templates || []);
    const kinds = t.kinds || {};
    body.innerHTML = '<button type="button" class="pb-link" data-a="back">‹ Projects</button><h3>New project</h3>' +
      '<label>Start from<select name="template"><option value="">Nothing (describe it below)</option>' +
      tpls.map((x) => '<option value="' + esc(x.id) + '">' + esc(x.label) + '</option>').join('') + '</select></label>' +
      '<label>Name<input name="name" maxlength="48" placeholder="e.g. Coin Hunt"></label>' +
      '<label>What should it do?<textarea name="goal" rows="4" placeholder="Describe the app or game: screens, features, look."></textarea></label>' +
      '<label>Type<select name="kind">' + Object.keys(kinds).map((k) => '<option value="' + esc(k) + '">' + esc(k + ' - ' + kinds[k]) + '</option>').join('') + '</select></label>' +
      '<label>Folder (optional)<input name="location" placeholder="Default: Documents\\PedBot Projects"></label>' +
      '<button type="button" class="pb-btn pb-main" data-a="plan">Make the plan</button><div class="pb-out"></div>';
    $('[data-a=back]', body).onclick = () => list(body);
    const sel = $('[name=template]', body);
    sel.onchange = () => { const x = tpls.find((y) => y.id === sel.value); if (x) { $('[name=kind]', body).value = x.kind; if (!$('[name=name]', body).value) $('[name=name]', body).value = x.name; } };
    $('[data-a=plan]', body).onclick = async (e) => {
      const btn = e.currentTarget; btn.disabled = true; btn.textContent = 'Planning (the best free model is thinking)…';
      const v = (n) => $('[name=' + n + ']', body).value.trim();
      const r = await api({ action: 'create', name: v('name'), goal: v('goal'), kind: v('kind'), location: v('location'), template: v('template') });
      btn.disabled = false; btn.textContent = 'Make the plan';
      if (!r.ok) { $('.pb-out', body).innerHTML = '<div class="pb-err">' + esc(r.error) + '</div>'; return; }
      view(body, r.project);
    };
  }

  async function view(body, name) {
    clearInterval(timer);
    body.innerHTML = '<button type="button" class="pb-link" data-a="back">‹ Projects</button><div class="pb-view">Loading…</div>';
    $('[data-a=back]', body).onclick = () => list(body);
    let lastShot = '';
    async function draw() {
      const r = await api({ action: 'status', project: name });
      const box = $('.pb-view', body); if (!box) { clearInterval(timer); return; }
      if (!r.ok) { box.innerHTML = '<div class="pb-err">' + esc(r.error) + '</div>'; return; }
      const p = r.project;
      const steps = p.milestones.map((m) => '<li class="pb-' + esc(m.status) + '"><i>' + (ICON[m.status] || '○') + '</i><div><b>' + m.n + '. ' + esc(m.title) +
        '</b>' + (m.attempts ? '<small> try ' + m.attempts + '</small>' : '') + (m.note ? '<p>' + esc(m.note) + '</p>' : '') + '</div></li>').join('');
      const btns = [];
      if (p.status === 'planned') btns.push('<button type="button" class="pb-btn pb-main" data-a="approve">Approve & build</button>');
      if (p.running) btns.push('<button type="button" class="pb-btn" data-a="stop">Stop</button>');
      if (!p.running && p.plan_approved && p.status !== 'done') btns.push('<button type="button" class="pb-btn pb-main" data-a="resume">Resume</button>');
      if (!p.running && p.checkpoints.length > 1) btns.push('<button type="button" class="pb-btn" data-a="undo">Undo last step</button>');
      btns.push('<button type="button" class="pb-btn" data-a="open">Open folder</button>');
      box.innerHTML = '<h3>' + esc(p.title) + '</h3><div class="pb-status pb-s-' + esc(p.status) + '">' + esc(STATUS[p.status] || p.status) + ' · ' + p.done + '/' + p.total +
        ' steps</div><div class="pb-path">Saved in <code>' + esc(p.path) + '</code></div>' +
        '<div class="pb-bar"><span style="width:' + Math.round(100 * p.done / Math.max(1, p.total)) + '%"></span></div>' +
        '<div class="pb-btns">' + btns.join('') + '</div><ol class="pb-steps">' + steps + '</ol>' +
        (p.shots && p.shots.length ? '<h4>Latest screenshot</h4><img class="pb-shot" alt="screenshot">' : '') +
        (p.status === 'planned' || p.status === 'paused' || p.status === 'stuck' ? '<details><summary>Change the plan</summary><textarea class="pb-rev" rows="3" placeholder="e.g. add a high score table"></textarea><button type="button" class="pb-btn" data-a="revise">Update plan</button></details>' : '') +
        '<details' + (p.status === 'planned' ? ' open' : '') + '><summary>Plan (PLAN.md)</summary><pre class="pb-plan">' + esc(r.plan) + '</pre></details>' +
        '<details><summary>Log</summary><pre class="pb-log">' + esc((p.log || []).join('\n')) + '</pre></details>' +
        (p.run ? '<p class="pb-sub">Run it: <code>' + esc(p.run) + '</code></p>' : '') + '<div class="pb-out"></div>';
      if (p.shots && p.shots.length) {
        const s = p.shots[p.shots.length - 1];
        if (s !== lastShot) { const im = await api({ action: 'image', project: name, path: s }); if (im.ok) { lastShot = s; box.dataset.shot = im.data; } }
        const img = $('.pb-shot', box); if (img && box.dataset.shot) img.src = box.dataset.shot;
      }
      box.querySelectorAll('[data-a]').forEach((b) => (b.onclick = async () => {
        const a = b.dataset.a; b.disabled = true;
        if (a === 'undo' && !confirm('Put the files back to the checkpoint before the last step? (The current files are saved as a checkpoint first.)')) { b.disabled = false; return; }
        const extra = a === 'revise' ? { request: ($('.pb-rev', box) || {}).value || '' } : {};
        const res = await api({ action: a, project: name, ...extra });
        if (!res.ok) { $('.pb-out', box).innerHTML = '<div class="pb-err">' + esc(res.error) + '</div>'; }
        draw();
      }));
      if (!p.running && timer && ['done', 'paused', 'stuck', 'planned', 'error'].includes(p.status)) { clearInterval(timer); timer = null; }
      else if (p.running && !timer) timer = setInterval(draw, 2000);
    }
    await draw();
    timer = setInterval(draw, 2000);
  }

  // ---------------- Learned skills (Learn from YouTube)
  const sk = (b) => post('/api/learned_skills', b);
  async function openSkills() {
    clearInterval(timer);
    const body = page('pb196s', 'Learned skills');
    body.innerHTML = '<p class="pb-sub">Paste a YouTube video or playlist link. Ped Bot reads the transcript, looks at the key frames for exact ' +
      'settings and hotkeys, and saves a step-by-step skill that every bot uses when it is relevant. Free tools only.</p>' +
      '<label>YouTube link<input name="url" placeholder="https://www.youtube.com/watch?v=…"></label>' +
      '<label>Skill name (optional)<input name="name" placeholder="e.g. Blender donut basics"></label>' +
      '<button type="button" class="pb-btn pb-main" data-a="learn">Learn from YouTube</button><div class="pb-out"></div><h3>Your skills</h3><div class="pb-skills">Loading…</div>';
    $('[data-a=learn]', body).onclick = async (e) => {
      const btn = e.currentTarget; btn.disabled = true; btn.textContent = 'Learning…';
      const r = await sk({ action: 'learn', url: $('[name=url]', body).value.trim(), name: $('[name=name]', body).value.trim() });
      btn.disabled = false; btn.textContent = 'Learn from YouTube';
      $('.pb-out', body).innerHTML = r.ok ? '<div class="pb-ok">' + esc(r.message) + '</div>' : '<div class="pb-err">' + esc(r.error) + '</div>';
      if (r.ok && r.job) poll(body, r.job);
      refresh(body);
    };
    refresh(body);
  }
  function poll(body, job) {
    clearInterval(timer);
    timer = setInterval(async () => {
      const r = await sk({ action: 'job', job: job });
      const o = $('.pb-out', body); if (!o) { clearInterval(timer); return; }
      o.innerHTML = '<div class="' + (r.status === 'failed' ? 'pb-err' : 'pb-ok') + '">' + esc(r.message || r.error || '') + '</div>';
      if (['done', 'failed'].includes(r.status)) { clearInterval(timer); refresh(body); }
    }, 2500);
  }
  async function refresh(body) {
    const r = await sk({ action: 'list' });
    const box = $('.pb-skills', body); if (!box) return;
    if (!r.ok) { box.innerHTML = '<div class="pb-err">' + esc(r.error) + '</div>'; return; }
    if (!r.skills.length) { box.innerHTML = '<p class="pb-sub">No learned skills yet.</p>'; return; }
    box.innerHTML = r.skills.map((s) => '<div class="pb-card"><b>' + esc(s.title) + '</b><span>' + esc(s.description || '') + '</span><small>' +
      esc(s.source || '') + '</small><div class="pb-btns"><button type="button" class="pb-btn" data-v="' + esc(s.id) + '">View</button>' +
      '<button type="button" class="pb-btn pb-del" data-d="' + esc(s.id) + '">Delete</button></div><pre class="pb-plan" hidden></pre></div>').join('');
    box.querySelectorAll('[data-v]').forEach((b) => (b.onclick = async () => {
      const pre = b.closest('.pb-card').querySelector('pre');
      if (!pre.hidden) { pre.hidden = true; return; }
      const r2 = await sk({ action: 'read', id: b.dataset.v }); pre.textContent = r2.ok ? r2.text : r2.error; pre.hidden = false;
    }));
    box.querySelectorAll('[data-d]').forEach((b) => (b.onclick = async () => {
      if (!confirm('Delete this learned skill? Bots will stop using it.')) return;
      const r2 = await sk({ action: 'delete', id: b.dataset.d });
      if (!r2.ok) alert(r2.error); refresh(body);
    }));
  }

  window.pbProjects = { open };
  window.pbSkills = { open: openSkills };
})();
