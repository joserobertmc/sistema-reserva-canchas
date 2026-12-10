let state = { canchas: [], clientes: [], reservas: [], usuario: null };

function hoyISO() {
  const d = new Date();
  const m = String(d.getMonth() + 1).padStart(2, '0');
  const day = String(d.getDate()).padStart(2, '0');
  return `${d.getFullYear()}-${m}-${day}`;
}

function showAlert(msg, ok = true) {
  const el = document.getElementById('global-alert');
  el.textContent = msg;
  el.className = `alert ${ok ? 'ok' : 'err'}`;
  el.classList.remove('hidden');
  setTimeout(() => el.classList.add('hidden'), 5500);
}

async function api(url, opts = {}) {
  const res = await fetch(url, {
    headers: { 'Content-Type': 'application/json' },
    ...opts,
  });
  return res.json();
}

function switchTab(tabId) {
  document.querySelectorAll('.tab').forEach(b => b.classList.toggle('active', b.dataset.tab === tabId));
  document.querySelectorAll('.tab-panel').forEach(p => p.classList.toggle('active', p.id === tabId));
  if (tabId === 'tab-seguridad') cargarAuditoria();
}

function initHoras() {
  const sIni = document.getElementById('res-inicio');
  const sFin = document.getElementById('res-fin');
  sIni.innerHTML = '';
  sFin.innerHTML = '';
  for (let h = 8; h <= 21; h++) {
    sIni.innerHTML += `<option value="${h}">${String(h).padStart(2,'0')}:00</option>`;
  }
  for (let h = 9; h <= 22; h++) {
    sFin.innerHTML += `<option value="${h}">${String(h).padStart(2,'0')}:00</option>`;
  }
  sIni.value = '10';
  sFin.value = '12';
  actualizarEstimado();
}

function actualizarEstimado() {
  const idCancha = Number(document.getElementById('res-cancha').value);
  const ini = Number(document.getElementById('res-inicio').value);
  const fin = Number(document.getElementById('res-fin').value);
  const c = state.canchas.find(x => x.id_cancha === idCancha);
  const el = document.getElementById('res-estimado');
  if (!c || fin <= ini) { el.textContent = 'Rango inválido'; return; }
  const dur = fin - ini;
  let total = dur * c.tarifa_hora;
  let nota = '';
  if (dur >= 3 && dur <= 4) { total = total * 0.90; nota = ' (10% desc.)'; }
  el.textContent = `Bs. ${total.toFixed(2)}${nota}`;
}

async function cargarDatos() {
  const [cRes, cliRes, rRes] = await Promise.all([
    api('/api/canchas'),
    api('/api/clientes'),
    api('/api/reservas'),
  ]);
  state.canchas = cRes.canchas || [];
  state.clientes = cliRes.clientes || [];
  state.reservas = rRes.reservas || [];

  document.getElementById('kpi-canchas').textContent = state.canchas.filter(c => c.activa).length;
  document.getElementById('kpi-clientes').textContent = state.clientes.length;
  document.getElementById('kpi-activas').textContent = state.reservas.filter(r => r.estado === 'ACTIVA').length;
  document.getElementById('kpi-canceladas').textContent = state.reservas.filter(r => r.estado === 'CANCELADA').length;

  const selDisp = document.getElementById('disp-cancha');
  const selResC = document.getElementById('res-cancha');
  const prevDisp = selDisp.value;
  selDisp.innerHTML = state.canchas.map(c =>
    `<option value="${c.id_cancha}">${c.nombre} (Bs.${c.tarifa_hora}/h)${c.activa ? '' : ' [INACTIVA]'}</option>`
  ).join('');
  selResC.innerHTML = selDisp.innerHTML;
  if (prevDisp) selDisp.value = prevDisp;

  const selCli = document.getElementById('res-cliente');
  selCli.innerHTML = state.clientes.map(c =>
    `<option value="${c.id_cliente}">${c.nombre} — CI: ${c.ci}</option>`
  ).join('');

  renderClientes();
  renderReservas();
  actualizarEstimado();
  await consultarDisponibilidad();
}

function renderClientes() {
  const tb = document.getElementById('tabla-clientes');
  tb.innerHTML = state.clientes.map(c => `
    <tr>
      <td>#${c.id_cliente}</td><td>${c.nombre}</td><td>${c.ci}</td>
      <td>${c.telefono}</td><td>${c.correo || '-'}</td><td>${c.creado_en}</td>
    </tr>
  `).join('');
}

function renderReservas() {
  const filtro = document.getElementById('filtro-estado').value;
  const rows = filtro ? state.reservas.filter(r => r.estado === filtro) : state.reservas;
  const tb = document.getElementById('tabla-reservas');
  tb.innerHTML = rows.map(r => `
    <tr>
      <td>#${r.id_reserva}</td>
      <td>${r.cliente_nombre}<br/><small class="muted">CI: ${r.cliente_ci}</small></td>
      <td>${r.cancha_nombre}</td>
      <td>${r.fecha}</td>
      <td>${String(r.hora_inicio).padStart(2,'0')}:00 - ${String(r.hora_fin).padStart(2,'0')}:00</td>
      <td><strong>Bs. ${Number(r.monto_total).toFixed(2)}</strong></td>
      <td><span class="badge ${r.estado === 'ACTIVA' ? 'ok' : 'cancel'}">${r.estado}</span></td>
      <td>
        ${r.estado === 'ACTIVA'
          ? `<button class="btn danger" onclick="cancelarReserva(${r.id_reserva})">Cancelar</button>`
          : `<small class="muted">${r.motivo_cancelacion || 'Cancelada'}</small>`}
      </td>
    </tr>
  `).join('');
}

async function consultarDisponibilidad() {
  const canchaId = document.getElementById('disp-cancha').value || '1';
  const fecha = document.getElementById('disp-fecha').value || hoyISO();
  const res = await api(`/api/disponibilidad?cancha_id=${canchaId}&fecha=${fecha}`);
  const grid = document.getElementById('disp-grid');
  if (!res.ok) { grid.innerHTML = `<p class="muted">${res.mensaje}</p>`; return; }
  grid.innerHTML = res.franjas.map(f => `
    <div class="slot ${f.disponible ? 'free' : 'busy'}"
         onclick="${f.disponible ? `prellenarReserva(${canchaId}, '${fecha}', ${f.hora_inicio}, ${f.hora_fin})` : ''}">
      <div class="slot-time">${f.etiqueta}</div>
      <div class="slot-status">${f.disponible ? 'Disponible (Clic para reservar)' : 'Ocupada: ' + (f.ocupante || '')}</div>
    </div>
  `).join('');
}

function prellenarReserva(canchaId, fecha, ini, fin) {
  document.getElementById('res-cancha').value = String(canchaId);
  document.getElementById('res-fecha').value = fecha;
  document.getElementById('res-inicio').value = String(ini);
  document.getElementById('res-fin').value = String(fin);
  actualizarEstimado();
  switchTab('tab-reservas');
}

async function cancelarReserva(idReserva) {
  const motivo = prompt(`Ingrese motivo de cancelación para la reserva #${idReserva}:`, 'Solicitud del cliente');
  if (motivo === null) return;
  const res = await api('/api/reservas/cancelar', {
    method: 'POST',
    body: JSON.stringify({ id_reserva: idReserva, motivo }),
  });
  showAlert(res.mensaje, res.ok);
  if (res.ok) await cargarDatos();
}

async function cargarAuditoria() {
  const res = await api('/api/auditoria');
  if (!res.ok) return;
  document.getElementById('tabla-sec-users').innerHTML = res.auditoria.usuarios.map(u => `
    <tr><td><strong>${u.username}</strong></td><td>${u.rol}</td><td><code>${u.hash_preview}</code></td></tr>
  `).join('');
  document.getElementById('tabla-sec-logs').innerHTML = res.auditoria.logs.map(l => `
    <tr><td>${l.fecha_hora}</td><td>${l.usuario}</td><td><code>${l.accion}</code></td><td>${l.detalle}</td></tr>
  `).join('');
}

async function verificarSesion() {
  const res = await api('/api/sesion');
  const loginView = document.getElementById('login-view');
  const appView = document.getElementById('app-view');
  const userBar = document.getElementById('user-bar');
  if (res.autenticado) {
    state.usuario = res.usuario;
    loginView.classList.add('hidden');
    appView.classList.remove('hidden');
    userBar.innerHTML = `<span>Sesión: <strong>${res.usuario.usr}</strong> (${res.usuario.rol})</span>
      <button class="btn secondary" id="btn-logout">Cerrar Sesión</button>`;
    document.getElementById('btn-logout').onclick = async () => {
      await api('/api/logout', { method: 'POST' });
      verificarSesion();
    };
    await cargarDatos();
  } else {
    state.usuario = null;
    appView.classList.add('hidden');
    loginView.classList.remove('hidden');
    userBar.innerHTML = '<span>No autenticado</span>';
  }
}

document.addEventListener('DOMContentLoaded', () => {
  document.getElementById('disp-fecha').value = hoyISO();
  document.getElementById('res-fecha').value = hoyISO();
  initHoras();

  document.querySelectorAll('.tab').forEach(btn => {
    btn.addEventListener('click', () => switchTab(btn.dataset.tab));
  });
  document.getElementById('btn-consultar-disp').onclick = consultarDisponibilidad;
  document.getElementById('btn-refrescar-res').onclick = cargarDatos;
  document.getElementById('filtro-estado').onchange = renderReservas;
  document.getElementById('res-cancha').onchange = actualizarEstimado;
  document.getElementById('res-inicio').onchange = actualizarEstimado;
  document.getElementById('res-fin').onchange = actualizarEstimado;

  document.getElementById('login-form').onsubmit = async (e) => {
    e.preventDefault();
    const res = await api('/api/login', {
      method: 'POST',
      body: JSON.stringify({
        username: document.getElementById('login-user').value,
        password: document.getElementById('login-pass').value,
      }),
    });
    const msgEl = document.getElementById('login-msg');
    if (res.ok) {
      msgEl.classList.add('hidden');
      verificarSesion();
    } else {
      msgEl.textContent = res.mensaje;
      msgEl.className = 'alert err';
      msgEl.classList.remove('hidden');
    }
  };

  document.getElementById('cliente-form').onsubmit = async (e) => {
    e.preventDefault();
    const res = await api('/api/clientes', {
      method: 'POST',
      body: JSON.stringify({
        nombre: document.getElementById('cli-nombre').value,
        ci: document.getElementById('cli-ci').value,
        telefono: document.getElementById('cli-tel').value,
        correo: document.getElementById('cli-correo').value,
      }),
    });
    showAlert(res.mensaje, res.ok);
    if (res.ok) { e.target.reset(); await cargarDatos(); }
  };

  document.getElementById('reserva-form').onsubmit = async (e) => {
    e.preventDefault();
    const res = await api('/api/reservas', {
      method: 'POST',
      body: JSON.stringify({
        id_cliente: document.getElementById('res-cliente').value,
        id_cancha: document.getElementById('res-cancha').value,
        fecha: document.getElementById('res-fecha').value,
        hora_inicio: document.getElementById('res-inicio').value,
        hora_fin: document.getElementById('res-fin').value,
      }),
    });
    showAlert(res.mensaje, res.ok);
    if (res.ok) await cargarDatos();
  };

  verificarSesion();
});
