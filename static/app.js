const APP_CONFIG = JSON.parse(document.getElementById('app-config').textContent);
const { role: ROLE, isExamDay } = APP_CONFIG;
let WORKERS = APP_CONFIG.workers || [];
let ALL_TICKETS_CACHE = [];
let WORKER_TICKETS_CACHE = [];
let CURRENT_HISTORY_FILTER = 'all';
let streamTimer = null;
let simMinuteCounter = 0;
let examActive = isExamDay;

const liveFeedSequence = [
  { time: "14:05", open: 1, pcs: 52, power: 4710, volt: 229.4, pf: 0.92 },
  { time: "14:15", open: 1, pcs: 64, power: 5680, volt: 228.5, pf: 0.92 },
  { time: "14:25", open: 1, pcs: 60, power: 5360, volt: 261.5, pf: 0.92 },
  { time: "14:30", open: 1, pcs: 60, power: 5340, volt: 229.1, pf: 0.92 },
  { time: "22:15", open: 0, pcs: 16, power: 1630, volt: 232.1, pf: 0.91 },
  { time: "02:30", open: 0, pcs: 0,  power: 880,  volt: 234.0, pf: 0.89 }
];

function showToast(msg) {
  const t = document.getElementById('toast');
  t.textContent = msg;
  t.classList.add('show');
  setTimeout(() => t.classList.remove('show'), 3200);
}

function switchTab(name, btn) {
  document.querySelectorAll('.tab-panel').forEach(p => p.classList.remove('active'));
  document.querySelectorAll('.tab-btn').forEach(b => b.classList.remove('active'));
  document.getElementById('tab-' + name).classList.add('active');
  if (btn) btn.classList.add('active');

  if (ROLE === 'admin') {
    if (name === 'maintenance') loadAdminTickets();
    if (name === 'staff') loadWorkers();
    if (name === 'history') loadLogs();
  } else {
    loadWorkerTickets();
  }
}

function setHistoryFilter(filter, btn) {
  CURRENT_HISTORY_FILTER = filter;
  document.querySelectorAll('.sub-pill').forEach(p => p.classList.remove('active'));
  if (btn) btn.classList.add('active');
  renderWorkerHistory();
}

function toggleDrawer(open) {
  document.getElementById('sim-drawer').classList.toggle('open', open);
  document.getElementById('drawer-backdrop').classList.toggle('open', open);
}

function closeWorkerDrawer() {
  document.getElementById('worker-detail-drawer').classList.remove('open');
  document.getElementById('worker-backdrop').classList.remove('open');
}

function statusBadge(s) {
  if (s === 'Resolved' || s === 'Authorized (Ignored)') return `<span class="badge b-green">${s}</span>`;
  if (s === 'Pending Review' || s === 'Verification Pending') return `<span class="badge b-amber">${s}</span>`;
  if (s === 'Assigned' || s === 'In Progress') return `<span class="badge b-blue">${s}</span>`;
  return `<span class="badge b-red">${s}</span>`;
}

function renderProofLinks(t) {
  let html = '';
  if (t.repair_photo) {
    html += `<a class="proof-thumb" href="/static/${t.repair_photo}" target="_blank">
      <img src="/static/${t.repair_photo}" alt="Part Proof" /> Damaged / New Part Photo
    </a>`;
  }
  if (t.receipt_photo) {
    html += `<a class="proof-thumb" href="/static/${t.receipt_photo}" target="_blank">
      <img src="/static/${t.receipt_photo}" alt="Receipt" /> Purchase Receipt
    </a>`;
  }
  return html ? `<div class="proof-row">${html}</div>` : '';
}

async function ticketAction(id, payload) {
  await fetch(`/api/tickets/${id}/action`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload)
  });
  showToast(`Ticket #${id} updated`);
  if (ROLE === 'admin') {
    await loadAdminTickets();
    await loadWorkers();
  } else {
    await loadWorkerTickets();
  }
}

async function submitWorkerForm(id) {
  const report = document.getElementById(`rep-${id}`).value.trim();
  const parts = document.getElementById(`parts-${id}`).value.trim();
  if (!report) {
    showToast("Please fill in Root Cause & Work Done.");
    return;
  }
  if (!parts) {
    showToast("Please enter Parts Replaced (or write 'None').");
    return;
  }

  const repairFile = document.getElementById(`photo-repair-${id}`).files[0];
  const receiptFile = document.getElementById(`photo-receipt-${id}`).files[0];

  const fd = new FormData();
  fd.append('report', report);
  fd.append('parts', parts);
  if (repairFile) fd.append('repair_photo', repairFile);
  if (receiptFile) fd.append('receipt_photo', receiptFile);

  const res = await fetch(`/api/tickets/${id}/submit`, { method: 'POST', body: fd });
  if (res.ok) {
    showToast(`✓ Submitted to Admin! Ticket moved to Work History.`);
    await loadWorkerTickets();
  } else {
    showToast("Submission failed. Please try again.");
  }
}

// ---------------- ADMIN TELEMETRY ----------------
function toggleStream() {
  const btn = document.getElementById('stream-btn');
  const dot = document.getElementById('live-dot');
  if (streamTimer) {
    clearInterval(streamTimer);
    streamTimer = null;
    btn.textContent = "▶ Live Stream";
    btn.classList.remove("running");
    dot.classList.remove("active");
    showToast("Live telemetry stream paused");
  } else {
    btn.textContent = "■ Stop Stream";
    btn.classList.add("running");
    dot.classList.add("active");
    pushNextStreamPacket();
    streamTimer = setInterval(pushNextStreamPacket, 3500);
  }
}

async function pushNextStreamPacket() {
  const item = liveFeedSequence[simMinuteCounter % liveFeedSequence.length];
  simMinuteCounter++;
  await postPacket({
    timestamp: `2026-04-06 ${item.time}:00`,
    voltage: item.volt,
    current: +(item.power / (item.volt * item.pf)).toFixed(2),
    power: item.power,
    power_factor: item.pf,
    is_lab_open: item.open,
    active_pcs: item.pcs
  });
}

async function toggleExam() {
  const res = await fetch('/api/toggle_exam', { method: 'POST' });
  const data = await res.json();
  examActive = data.is_exam_day;
  document.getElementById('exam-btn').textContent = examActive === 1 ? 'Exam Mode: ON' : 'Exam Mode: OFF';
  document.getElementById('kpi-schedule').textContent = examActive === 1 ? 'Schedule: Sunday/Exam Override' : 'Schedule: Regular';
  showToast(examActive === 1 ? "Sunday / Exam Override Enabled" : "Regular College Schedule Active");
}

async function sendPreset(type) {
  const presets = {
    normal:  { timestamp: "2026-04-06 14:30:00", voltage: 229.0, current: 23.5, power: 4950, power_factor: 0.92, is_lab_open: 1, active_pcs: 55 },
    sunday:  { timestamp: "2026-04-05 11:00:00", voltage: 230.2, current: 29.8, power: 6310, power_factor: 0.92, is_lab_open: examActive, active_pcs: 72 },
    wastage: { timestamp: "2026-04-06 22:30:00", voltage: 233.0, current: 9.2,  power: 1950, power_factor: 0.91, is_lab_open: 0, active_pcs: 20 },
    leakage: { timestamp: "2026-04-07 03:00:00", voltage: 234.5, current: 4.4,  power: 920,  power_factor: 0.89, is_lab_open: 0, active_pcs: 0  },
    voltage: { timestamp: "2026-04-06 15:10:00", voltage: 262.0, current: 22.0, power: 5300, power_factor: 0.92, is_lab_open: 1, active_pcs: 58 }
  };
  await postPacket(presets[type]);
  toggleDrawer(false);
}

async function sendCustom() {
  const t = document.getElementById('sim-time').value || "14:30";
  const pcs = parseInt(document.getElementById('sim-pcs').value || 0);
  const power = parseFloat(document.getElementById('sim-power').value || 350);
  const volt = parseFloat(document.getElementById('sim-volt').value || 230);
  const open = parseInt(document.getElementById('sim-open').value);
  await postPacket({
    timestamp: `2026-04-06 ${t}:00`,
    voltage: volt,
    current: +(power / (volt * 0.91)).toFixed(2),
    power: power,
    power_factor: 0.91,
    is_lab_open: open,
    active_pcs: pcs
  });
  toggleDrawer(false);
}

async function postPacket(payload) {
  const res = await fetch('/api/ingest', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload)
  });
  const result = await res.json();
  if (result.status === 'ANOMALY') {
    showToast(`⚠ Anomaly: ${result.reason}`);
  } else {
    showToast(`✓ Normal Packet (${payload.power} W)`);
  }
  await loadLogs();
  await loadAdminTickets();
}

// ---------------- ADMIN TICKETS ----------------
async function loadAdminTickets() {
  const res = await fetch('/api/tickets');
  const tickets = await res.json();
  ALL_TICKETS_CACHE = tickets;

  const adminActionStatuses = ['Pending Review', 'Open', 'Declined', 'Verification Pending'];
  const needsAdminCount = tickets.filter(t => adminActionStatuses.includes(t.status)).length;

  const pill = document.getElementById('ticket-badge');
  if (needsAdminCount > 0) {
    pill.style.display = 'inline-block';
    pill.textContent = needsAdminCount;
  } else {
    pill.style.display = 'none';
  }

  const tbody = document.getElementById('admin-tickets-body');
  if (!tickets.length) {
    tbody.innerHTML = `<tr><td colspan="6" style="color: var(--muted);">No anomalies or maintenance tickets recorded yet.</td></tr>`;
    return;
  }

  const workerOptions = WORKERS.map(w => `<option value="${w.username}">${w.full_name} (${w.specialty})</option>`).join('');
  const workerNames = Object.fromEntries(WORKERS.map(w => [w.username, `${w.full_name} (${w.specialty})`]));

  tbody.innerHTML = tickets.map(t => {
    let actionHtml = '<span style="color: var(--muted);">Closed</span>';

    if (t.status === 'Pending Review') {
      actionHtml = `
        <div class="btn-group">
          <button class="btn-green btn-sm" onclick="ticketAction(${t.id}, {action:'authorize'})">Valid Reason</button>
          <button class="btn-red btn-sm" onclick="ticketAction(${t.id}, {action:'confirm'})">Confirm Anomaly</button>
        </div>`;
    } else if (t.status === 'Open' || t.status === 'Declined') {
      actionHtml = `
        <div style="display:grid; gap:6px; min-width:170px;">
          <select id="sel-${t.id}" style="padding:6px 8px; font-size:0.8rem;">${workerOptions}</select>
          <button class="btn-blue btn-sm" onclick="ticketAction(${t.id}, {action:'assign', worker: document.getElementById('sel-${t.id}').value})">Assign Worker</button>
        </div>`;
    } else if (t.status === 'Verification Pending') {
      actionHtml = `
        <div style="display:grid; gap:6px; min-width:195px;">
          <button class="btn-green btn-sm" onclick="ticketAction(${t.id}, {action:'verify_close'})">✓ Accept & Close</button>
          <input type="text" id="rej-${t.id}" placeholder="Reason if rejecting..." style="padding:5px 8px; font-size:0.78rem;" />
          <button class="btn-red btn-sm" onclick="ticketAction(${t.id}, {action:'reject_submission', reason: document.getElementById('rej-${t.id}').value || 'Proof incomplete / rework required'})">✕ Reject & Return</button>
        </div>`;
    } else if (t.status === 'Rework Needed') {
      actionHtml = `
        <div style="display:grid; gap:6px; min-width:170px;">
          <span style="color: #fbbf24; font-size: 0.76rem;">Returned for Rework</span>
          <select id="sel-${t.id}" style="padding:5px 8px; font-size:0.78rem;">${workerOptions}</select>
          <button class="btn-dark btn-sm" onclick="ticketAction(${t.id}, {action:'assign', worker: document.getElementById('sel-${t.id}').value})">Reassign Worker</button>
        </div>`;
    } else if (t.status === 'Assigned' || t.status === 'In Progress') {
      actionHtml = `<span style="color: var(--accent); font-size: 0.8rem;">With Technician</span>`;
    }

    let datesHtml = `<div class="meta-list">
      <span><strong>Detected:</strong> ${t.detected_at}</span>
      ${t.assigned_at ? `<span><strong>Assigned:</strong> ${t.assigned_at}</span>` : ''}
      ${t.submitted_at ? `<span><strong>Submitted:</strong> ${t.submitted_at}</span>` : ''}
      ${t.resolved_at ? `<span><strong>Closed:</strong> ${t.resolved_at}</span>` : ''}
    </div>`;

    let notes = '—';
    if (t.status === 'Declined' && t.decline_reason) {
      notes = `<span style="color:#f87171;">Worker Declined: ${t.decline_reason}</span>`;
    } else if (t.worker_report) {
      notes = `<strong>Work Done:</strong> ${t.worker_report}<br>
               <span style="color:var(--muted); font-size:0.78rem;"><strong>Parts:</strong> ${t.parts_replaced || 'None'}</span>
               ${renderProofLinks(t)}`;
      if (t.admin_reject_reason) {
        notes += `<div style="color:#fca5a5; font-size:0.78rem; margin-top:6px;"><strong>Rejected by Admin:</strong> ${t.admin_reject_reason}</div>`;
      }
    }

    return `
      <tr>
        <td><strong>#${t.id}</strong><br>${statusBadge(t.status)}</td>
        <td><strong>${t.lab_name}</strong>${datesHtml}</td>
        <td>${t.fault_type}<br><span style="color:var(--muted); font-size:0.76rem;">Priority: ${t.priority}</span></td>
        <td>${t.assigned_to ? (workerNames[t.assigned_to] || t.assigned_to) : 'Unassigned'}</td>
        <td>${notes}</td>
        <td>${actionHtml}</td>
      </tr>`;
  }).join('');
}

// ---------------- ADMIN WORKER DIRECTORY + POLISHED PROFILE DRAWER ----------------
async function loadWorkers() {
  const res = await fetch('/api/workers');
  const stats = await res.json();
  WORKERS = stats.map(s => ({ id: s.id, username: s.username, full_name: s.full_name, specialty: s.specialty }));

  const grid = document.getElementById('staff-stats-grid');
  if (!grid) return;

  grid.innerHTML = stats.map(w => `
    <div class="staff-card" onclick="openWorkerDetails('${w.username}')">
      <div style="display:flex; justify-content:space-between; align-items:flex-start; gap:8px;">
        <div>
          <strong style="font-size:1.02rem;">${w.full_name}</strong>
          <div style="font-size:0.78rem; color:var(--accent);">${w.specialty} • @${w.username}</div>
        </div>
        <button class="btn-red btn-sm" onclick="event.stopPropagation(); removeWorker(${w.id}, '${w.full_name}')">Remove</button>
      </div>
      <div class="stat-mini-row">
        <div class="stat-mini"><strong>${w.total_assigned}</strong><span>Total</span></div>
        <div class="stat-mini"><strong style="color:#34d399;">${w.resolved_count}</strong><span>Solved</span></div>
        <div class="stat-mini"><strong style="color:#38bdf8;">${w.active_count}</strong><span>Active</span></div>
        <div class="stat-mini"><strong style="color:#f87171;">${w.declined_count}</strong><span>Declined</span></div>
      </div>
      <div style="font-size:0.76rem; color:var(--accent);">Click card to view full profile & audit log →</div>
    </div>`).join('');
}

async function openWorkerDetails(username) {
  const r = await fetch('/api/tickets');
  ALL_TICKETS_CACHE = await r.json();

  const w = WORKERS.find(x => x.username === username);
  if (!w) return;

  const wTickets = ALL_TICKETS_CACHE.filter(t => t.assigned_to === username);
  const solvedCount = wTickets.filter(t => t.status === 'Resolved').length;
  const activeCount = wTickets.filter(t => ['Assigned', 'In Progress', 'Rework Needed', 'Verification Pending'].includes(t.status)).length;
  const declinedCount = wTickets.filter(t => t.status === 'Declined').length;
  const initials = w.full_name.split(' ').map(p => p[0]).join('').slice(0, 2).toUpperCase();

  const historyRows = wTickets.length ? wTickets.map(t => {
    const cls = t.status === 'Resolved' ? 'solved' : (t.status === 'Declined' || t.status === 'Rework Needed' ? 'declined' : '');
    return `
      <div class="hist-item ${cls}">
        <div style="display:flex; justify-content:space-between; align-items:flex-start; gap:8px;">
          <strong style="font-size:0.9rem;">#${t.id} • ${t.fault_type}</strong>
          ${statusBadge(t.status)}
        </div>
        <div class="meta-list">
          <span><strong>Assigned:</strong> ${t.assigned_at || t.detected_at}</span>
          ${t.submitted_at ? `<span><strong>Submitted:</strong> ${t.submitted_at}</span>` : ''}
          ${t.resolved_at ? `<span><strong>Verified & Closed:</strong> ${t.resolved_at}</span>` : ''}
        </div>
        ${t.decline_reason ? `<div style="color:#f87171; font-size:0.8rem; margin-top:6px;"><strong>Worker Declined:</strong> ${t.decline_reason}</div>` : ''}
        ${t.worker_report ? `<div style="font-size:0.82rem; margin-top:6px;"><strong>Report:</strong> ${t.worker_report} <span style="color:var(--muted);">(Parts: ${t.parts_replaced || 'None'})</span></div>` : ''}
        ${t.admin_reject_reason ? `<div style="color:#fca5a5; font-size:0.8rem; margin-top:6px;"><strong>Admin Rejected:</strong> ${t.admin_reject_reason}</div>` : ''}
        ${renderProofLinks(t)}
      </div>`;
  }).join('') : `<p style="color:var(--muted); font-size:0.85rem;">No tickets assigned to this technician yet.</p>`;

  document.getElementById('worker-detail-body').innerHTML = `
    <div class="profile-hero">
      <div class="profile-top">
        <div class="avatar-circle">${initials}</div>
        <div>
          <div style="font-size:1.15rem; font-weight:700;">${w.full_name}</div>
          <div style="color:var(--accent); font-size:0.84rem; font-weight:600;">${w.specialty}</div>
        </div>
      </div>
      <div class="profile-specs">
        <div><span>System ID</span><strong>@${w.username}</strong></div>
        <div><span>Assigned Zone</span><strong>CSE Lab Block</strong></div>
        <div><span>Shift Schedule</span><strong>09:00 AM – 06:00 PM</strong></div>
        <div><span>Account Status</span><strong style="color:#34d399;">Active Staff</strong></div>
      </div>
      <div class="stat-mini-row" style="margin-bottom:0;">
        <div class="stat-mini"><strong>${wTickets.length}</strong><span>Total</span></div>
        <div class="stat-mini"><strong style="color:#34d399;">${solvedCount}</strong><span>Solved</span></div>
        <div class="stat-mini"><strong style="color:#38bdf8;">${activeCount}</strong><span>Active</span></div>
        <div class="stat-mini"><strong style="color:#f87171;">${declinedCount}</strong><span>Declined</span></div>
      </div>
    </div>
    <div style="font-size:0.76rem; color:var(--muted); text-transform:uppercase; letter-spacing:0.05em; margin-bottom:10px;">
      Complete Work & Resolution Log
    </div>
    ${historyRows}
  `;

  document.getElementById('worker-detail-drawer').classList.add('open');
  document.getElementById('worker-backdrop').classList.add('open');
}

async function addNewWorker(e) {
  e.preventDefault();
  const payload = {
    full_name: document.getElementById('w-name').value,
    specialty: document.getElementById('w-spec').value,
    username: document.getElementById('w-user').value,
    password: document.getElementById('w-pass').value
  };
  const res = await fetch('/api/workers', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload)
  });
  const data = await res.json();
  if (!res.ok) {
    showToast(data.error || "Could not add technician");
    return;
  }
  e.target.reset();
  showToast(`Added technician ${payload.full_name}`);
  await loadWorkers();
  await loadAdminTickets();
}

async function removeWorker(id, name) {
  if (!confirm(`Remove technician ${name}?`)) return;
  await fetch(`/api/workers/${id}`, { method: 'DELETE' });
  showToast(`Removed ${name}`);
  await loadWorkers();
  await loadAdminTickets();
}

// ---------------- CHART & LOGS ----------------
function drawChart(rows) {
  const canvas = document.getElementById('powerChart');
  if (!canvas) return;
  const ctx = canvas.getContext('2d');
  const w = canvas.width, h = canvas.height;
  ctx.clearRect(0, 0, w, h);
  if (!rows.length) return;

  const ordered = [...rows].reverse();
  const maxP = Math.max(7500, ...ordered.map(r => r.power));
  const padX = 48, padY = 22, plotW = w - padX * 2, plotH = h - padY * 2;

  ctx.strokeStyle = '#1f2937'; ctx.lineWidth = 1;
  for (let i = 0; i <= 3; i++) {
    const y = padY + (plotH / 3) * i;
    ctx.beginPath(); ctx.moveTo(padX, y); ctx.lineTo(w - padX, y); ctx.stroke();
    ctx.fillStyle = '#6b7280'; ctx.font = '11px sans-serif';
    ctx.fillText(Math.round(maxP * (1 - i / 3)) + 'W', 4, y + 4);
  }

  ctx.strokeStyle = '#38bdf8'; ctx.lineWidth = 2.5;
  ctx.beginPath();
  ordered.forEach((r, idx) => {
    const x = padX + (ordered.length === 1 ? plotW / 2 : (idx / (ordered.length - 1)) * plotW);
    const y = padY + plotH - (r.power / maxP) * plotH;
    if (idx === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
  });
  ctx.stroke();

  ordered.forEach((r, idx) => {
    const x = padX + (ordered.length === 1 ? plotW / 2 : (idx / (ordered.length - 1)) * plotW);
    const y = padY + plotH - (r.power / maxP) * plotH;
    ctx.fillStyle = r.status === 'ANOMALY' ? '#ef4444' : '#10b981';
    ctx.beginPath(); ctx.arc(x, y, 5, 0, Math.PI * 2); ctx.fill();
  });
}

async function loadLogs() {
  const res = await fetch('/api/logs');
  const rows = await res.json();
  if (rows.length > 0) {
    const latest = rows[0];
    document.getElementById('kpi-power').textContent = `${latest.power} W`;
    document.getElementById('kpi-time').textContent = `Updated: ${latest.timestamp}`;
    document.getElementById('kpi-voltage').textContent = `${latest.voltage} V`;
    document.getElementById('kpi-pcs').textContent = `${latest.active_pcs} / 90 PCs`;
    const statusEl = document.getElementById('kpi-status');
    statusEl.textContent = latest.status;
    statusEl.style.color = latest.status === 'ANOMALY' ? '#ef4444' : '#10b981';
    document.getElementById('kpi-reason').textContent = latest.reason;
  }
  drawChart(rows);

  document.getElementById('recent-logs-body').innerHTML = rows.slice(0, 5).map(r => `
    <tr>
      <td>${r.timestamp}</td>
      <td>${r.voltage} V</td>
      <td>${r.power} W</td>
      <td>${r.active_pcs}</td>
      <td><span class="badge ${r.status === 'ANOMALY' ? 'b-red' : 'b-green'}">${r.status}</span></td>
      <td>${r.reason}</td>
    </tr>`).join('');

  document.getElementById('logs-body').innerHTML = rows.map(r => `
    <tr>
      <td>${r.timestamp}</td>
      <td>${r.voltage} V</td>
      <td>${r.power} W</td>
      <td>${r.active_pcs}</td>
      <td><span class="badge ${r.status === 'ANOMALY' ? 'b-red' : 'b-green'}">${r.status}</span></td>
      <td>${r.confidence}%</td>
      <td>${r.reason}</td>
    </tr>`).join('');
}

// ---------------- WORKER PORTAL (ACTIVE WORKING TAB + 3-SECTION HISTORY TAB) ----------------
async function loadWorkerTickets() {
  const res = await fetch('/api/tickets');
  WORKER_TICKETS_CACHE = await res.json();

  const activeTasks = WORKER_TICKETS_CACHE.filter(t => ['Assigned', 'In Progress', 'Rework Needed'].includes(t.status));

  const pill = document.getElementById('worker-active-badge');
  if (pill) {
    if (activeTasks.length > 0) {
      pill.style.display = 'inline-block';
      pill.textContent = activeTasks.length;
    } else {
      pill.style.display = 'none';
    }
  }

  const activeBox = document.getElementById('worker-tasks-container');
  if (!activeTasks.length) {
    activeBox.innerHTML = `<p style="color: var(--muted);">No active tasks right now. Check the <strong>Work History</strong> tab for your submitted, solved, and declined jobs.</p>`;
  } else {
    activeBox.innerHTML = activeTasks.map(t => {
      let rejectHtml = '';
      if (t.status === 'Rework Needed' && t.admin_reject_reason) {
        rejectHtml = `
          <div class="reject-banner">
            <strong>✕ Admin Declined Your Submission:</strong> ${t.admin_reject_reason}<br>
            <span style="font-size:0.78rem;">Your previous report is shown below—update the fix or proof and resubmit.</span>
          </div>`;
      }

      let prevSubmissionHtml = '';
      if (t.worker_report) {
        prevSubmissionHtml = `
          <div style="margin-top: 10px; padding: 10px; background: #0b1120; border: 1px solid var(--border); border-radius: 8px; font-size: 0.84rem;">
            <div><strong>Previous Report:</strong> ${t.worker_report}</div>
            <div style="color: var(--muted); margin-top: 3px;"><strong>Parts:</strong> ${t.parts_replaced || 'None'}</div>
            ${renderProofLinks(t)}
          </div>`;
      }

      let actionFormHtml = '';
      if (t.status === 'Assigned') {
        actionFormHtml = `
          <div style="margin-top: 14px;" class="btn-group">
            <button class="btn-green" onclick="ticketAction(${t.id}, {action:'accept'})">✓ Accept Work Order</button>
            <input type="text" id="dec-${t.id}" placeholder="Reason if declining..." style="max-width: 260px;" />
            <button class="btn-red" onclick="ticketAction(${t.id}, {action:'decline', reason: document.getElementById('dec-${t.id}').value || 'Schedule conflict'})">Decline</button>
          </div>`;
      } else if (t.status === 'In Progress' || t.status === 'Rework Needed') {
        actionFormHtml = `
          <div style="margin-top: 14px; display: grid; gap: 12px; border-top: 1px solid var(--border); padding-top: 12px;">
            <div>
              <label>Root Cause & Repair Details (Required)</label>
              <textarea id="rep-${t.id}" rows="2" placeholder="Describe what was broken and how you fixed it..." required>${t.worker_report || ''}</textarea>
            </div>
            <div>
              <label>Components / Parts Replaced or Checked (Required — write 'None' if no part changed)</label>
              <input type="text" id="parts-${t.id}" value="${t.parts_replaced || ''}" placeholder="e.g., 1x 32A MCB / SMPS Unit / None" required />
            </div>
            <div class="form-grid-2">
              <div>
                <label>Damaged Part / New Replaced Part Photo (Optional)</label>
                <input type="file" id="photo-repair-${t.id}" accept="image/*" />
              </div>
              <div>
                <label>Purchase Receipt / Bill Photo (Optional)</label>
                <input type="file" id="photo-receipt-${t.id}" accept="image/*" />
              </div>
            </div>
            <div>
              <button class="btn-blue" onclick="submitWorkerForm(${t.id})">Submit Complete Report to Admin</button>
            </div>
          </div>`;
      }

      return `
        <div class="task-card">
          <div class="task-top">
            <div>
              <strong style="font-size: 1rem;">Ticket #${t.id} — ${t.fault_type}</strong>
              <div style="font-size: 0.83rem; color: var(--accent); margin-top: 3px;">Location: ${t.lab_name}</div>
              <div class="meta-list">
                <span><strong>Anomaly Detected:</strong> ${t.detected_at}</span>
                ${t.assigned_at ? `<span><strong>Assigned by Admin:</strong> ${t.assigned_at}</span>` : ''}
              </div>
            </div>
            <div>${statusBadge(t.status)}</div>
          </div>
          ${rejectHtml}
          ${prevSubmissionHtml}
          ${actionFormHtml}
        </div>`;
    }).join('');
  }

  renderWorkerHistory();
}

function renderWorkerHistory() {
  const historyBox = document.getElementById('worker-history-container');
  if (!historyBox) return;

  // Include Verification Pending, Resolved, Declined, AND Rework Needed (Admin-rejected) in History
  const allHistory = WORKER_TICKETS_CACHE.filter(t =>
    ['Verification Pending', 'Resolved', 'Declined', 'Rework Needed'].includes(t.status)
  );

  let filtered = allHistory;
  if (CURRENT_HISTORY_FILTER === 'solved') {
    filtered = allHistory.filter(t => t.status === 'Resolved');
  } else if (CURRENT_HISTORY_FILTER === 'declined') {
    filtered = allHistory.filter(t => ['Declined', 'Rework Needed'].includes(t.status));
  }

  if (!filtered.length) {
    historyBox.innerHTML = `<p style="color: var(--muted);">No records found in this section yet.</p>`;
    return;
  }

  historyBox.innerHTML = filtered.map(t => `
    <div class="task-card">
      <div class="task-top">
        <div>
          <strong>Ticket #${t.id} — ${t.fault_type}</strong>
          <div style="font-size: 0.82rem; color: var(--accent); margin-top: 2px;">${t.lab_name}</div>
          <div class="meta-list">
            <span><strong>Assigned:</strong> ${t.assigned_at || t.detected_at}</span>
            ${t.submitted_at ? `<span><strong>Submitted:</strong> ${t.submitted_at}</span>` : ''}
            ${t.resolved_at ? `<span><strong>Verified & Closed by Admin:</strong> ${t.resolved_at}</span>` : ''}
          </div>
        </div>
        <div>${statusBadge(t.status)}</div>
      </div>
      ${t.decline_reason ? `<div style="color:#f87171; font-size:0.84rem; margin-top:8px;"><strong>You Declined:</strong> ${t.decline_reason}</div>` : ''}
      ${t.admin_reject_reason ? `<div class="reject-banner"><strong>Admin Declined Submission:</strong> ${t.admin_reject_reason}</div>` : ''}
      ${t.worker_report ? `
        <div style="margin-top:8px; font-size:0.85rem;">
          <div><strong>Work Done:</strong> ${t.worker_report}</div>
          <div style="color:var(--muted); margin-top:2px;"><strong>Parts:</strong> ${t.parts_replaced || 'None'}</div>
          ${renderProofLinks(t)}
        </div>` : ''}
    </div>`).join('');
}

if (ROLE === 'admin') {
  loadLogs();
  loadAdminTickets();
  loadWorkers();
} else {
  loadWorkerTickets();
}
