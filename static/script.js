const APP_CONFIG = JSON.parse(document.getElementById('app-config').textContent);
const { role: ROLE, isExamDay } = APP_CONFIG;
let WORKERS = APP_CONFIG.workers || [];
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
}

function toggleDrawer(open) {
  document.getElementById('sim-drawer').classList.toggle('open', open);
  document.getElementById('drawer-backdrop').classList.toggle('open', open);
}

function statusBadge(s) {
  if (s === 'Resolved' || s === 'Authorized (Ignored)') return `<span class="badge b-green">${s}</span>`;
  if (s === 'Pending Review' || s === 'Verification Pending') return `<span class="badge b-amber">${s}</span>`;
  if (s === 'Assigned' || s === 'In Progress') return `<span class="badge b-blue">${s}</span>`;
  return `<span class="badge b-red">${s}</span>`;
}

async function ticketAction(id, payload) {
  await fetch(`/api/tickets/${id}/action`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload)
  });
  showToast(`Ticket #${id} updated (${payload.action})`);
  if (ROLE === 'admin') loadAdminTickets();
  else loadWorkerTickets();
}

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
    showToast(`⚠ Anomaly Detected: ${result.reason}`);
  } else {
    showToast(`✓ Normal Packet Logged (${payload.power} W)`);
  }
  await loadLogs();
  await loadAdminTickets();
}

async function loadAdminTickets() {
  const res = await fetch('/api/tickets');
  const tickets = await res.json();

  const activeCount = tickets.filter(t => !['Resolved', 'Authorized (Ignored)'].includes(t.status)).length;
  const pill = document.getElementById('ticket-badge');
  if (activeCount > 0) {
    pill.style.display = 'inline-block';
    pill.textContent = activeCount;
  } else {
    pill.style.display = 'none';
  }

  const tbody = document.getElementById('admin-tickets-body');
  if (!tickets.length) {
    tbody.innerHTML = `<tr><td colspan="8" style="color: var(--muted);">No anomalies or maintenance tickets recorded yet.</td></tr>`;
    return;
  }

  const workerOptions = WORKERS.map(w => `<option value="${w.username}">${w.full_name}</option>`).join('');
  const workerNames = Object.fromEntries(WORKERS.map(w => [w.username, w.full_name]));

  tbody.innerHTML = tickets.map(t => {
    let actionHtml = '<span style="color: var(--muted);">Completed</span>';

    if (t.status === 'Pending Review') {
      actionHtml = `
        <div class="btn-group">
          <button class="btn-green btn-sm" onclick="ticketAction(${t.id}, {action:'authorize'})">Valid Reason</button>
          <button class="btn-red btn-sm" onclick="ticketAction(${t.id}, {action:'confirm'})">Confirm Anomaly</button>
        </div>`;
    } else if (t.status === 'Open' || t.status === 'Declined') {
      actionHtml = `
        <div class="btn-group">
          <select id="sel-${t.id}" style="width:auto; padding:4px 8px; font-size:0.78rem;">${workerOptions}</select>
          <button class="btn-blue btn-sm" onclick="ticketAction(${t.id}, {action:'assign', worker: document.getElementById('sel-${t.id}').value})">Assign</button>
        </div>`;
    } else if (t.status === 'Verification Pending') {
      actionHtml = `<button class="btn-green btn-sm" onclick="ticketAction(${t.id}, {action:'verify_close'})">Verify & Close</button>`;
    } else if (t.status === 'Assigned' || t.status === 'In Progress') {
      actionHtml = `<span style="color: var(--accent); font-size: 0.8rem;">Awaiting Worker...</span>`;
    }

    let notes = '—';
    if (t.status === 'Declined' && t.decline_reason) {
      notes = `<span style="color:#f87171;">Declined: ${t.decline_reason}</span>`;
    } else if (t.worker_report) {
      notes = `<strong>Action:</strong> ${t.worker_report}<br><span style="color:var(--muted);">Parts: ${t.parts_replaced || 'None'}</span>`;
    }

    return `
      <tr>
        <td><strong>#${t.id}</strong></td>
        <td>${t.lab_name}<br><span style="color:var(--muted); font-size:0.76rem;">${t.detected_at}</span></td>
        <td>${t.fault_type}</td>
        <td>${t.priority}</td>
        <td>${statusBadge(t.status)}</td>
        <td>${t.assigned_to ? (workerNames[t.assigned_to] || t.assigned_to) : 'Unassigned'}</td>
        <td>${notes}</td>
        <td>${actionHtml}</td>
      </tr>`;
  }).join('');
}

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

async function loadWorkerTickets() {
  const res = await fetch('/api/tickets');
  const tickets = await res.json();
  const box = document.getElementById('worker-tasks-container');
  if (!tickets.length) {
    box.innerHTML = `<p style="color: var(--muted);">No maintenance tasks assigned to you right now.</p>`;
    return;
  }

  box.innerHTML = tickets.map(t => {
    let bodyHtml = '';
    if (t.status === 'Assigned') {
      bodyHtml = `
        <div style="margin-top: 12px;" class="btn-group">
          <button class="btn-green" onclick="ticketAction(${t.id}, {action:'accept'})">Accept Task</button>
          <input type="text" id="dec-${t.id}" placeholder="Reason if declining..." style="width: 240px;" />
          <button class="btn-red" onclick="ticketAction(${t.id}, {action:'decline', reason: document.getElementById('dec-${t.id}').value || 'Schedule conflict'})">Decline / Inform Admin</button>
        </div>`;
    } else if (t.status === 'In Progress') {
      bodyHtml = `
        <div style="margin-top: 12px; display: grid; gap: 10px;">
          <div>
            <label>Root Cause & Action Taken (or explain if unable to resolve)</label>
            <textarea id="rep-${t.id}" rows="2" placeholder="e.g., Inspected lab distribution board, tightened neutral terminal and verified voltage..."></textarea>
          </div>
          <div>
            <label>Components / Parts Replaced</label>
            <input type="text" id="parts-${t.id}" placeholder="e.g., 1x 32A MCB / SMPS Unit / None" />
          </div>
          <div>
            <button class="btn-blue" onclick="ticketAction(${t.id}, {
              action: 'submit_report',
              report: document.getElementById('rep-${t.id}').value,
              parts: document.getElementById('parts-${t.id}').value
            })">Submit Report to Admin</button>
          </div>
        </div>`;
    } else if (t.worker_report) {
      bodyHtml = `<p style="margin: 10px 0 0; font-size: 0.88rem; color: var(--muted);">
        <strong>Submitted Report:</strong> ${t.worker_report} | <strong>Parts:</strong> ${t.parts_replaced}
      </p>`;
    }

    return `
      <div class="task-card">
        <div class="task-top">
          <div>
            <strong>Ticket #${t.id} — ${t.fault_type}</strong>
            <div style="font-size: 0.84rem; color: var(--accent); margin-top: 3px;">Location: ${t.lab_name} • Detected: ${t.detected_at}</div>
          </div>
          <div>${statusBadge(t.status)}</div>
        </div>
        ${bodyHtml}
      </div>`;
  }).join('');
}

if (ROLE === 'admin') {
  loadLogs();
  loadAdminTickets();
} else {
  loadWorkerTickets();
}
