function resolveApiBase() {
  if (import.meta.env.VITE_API_BASE_URL) {
    return import.meta.env.VITE_API_BASE_URL.replace(/\/$/, '');
  }
  if (typeof window !== 'undefined') {
    const { hostname, port, origin } = window.location;
    // Local Vite dev server proxies or talks to backend on :8000
    if ((hostname === 'localhost' || hostname === '127.0.0.1') && port === '5173') {
      return `http://${hostname}:8000`;
    }
    // Single-URL production deploy (FastAPI serves built React app on same origin)
    return origin;
  }
  return 'http://localhost:8000';
}

const API_BASE = resolveApiBase();

async function request(path, options = {}) {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: { 'Content-Type': 'application/json', ...(options.headers || {}) },
    ...options,
  });
  if (!res.ok) {
    let message = `Request failed (${res.status})`;
    try {
      const body = await res.json();
      if (body?.detail) message = body.detail;
    } catch {
      // ignore json parse error
    }
    throw new Error(message);
  }
  return res.json();
}

export const api = {
  baseUrl: API_BASE,
  getWsUrl() {
    const base = API_BASE.replace(/^http/, 'ws');
    return `${base}/ws/telemetry`;
  },
  getHealth: () => request('/api/health'),
  getDashboard: () => request('/api/dashboard'),
  getMetrics: (limit = 60) => request(`/api/metrics?limit=${limit}`),
  getIncidents: (limit = 50) => request(`/api/incidents?limit=${limit}`),
  getIncident: (id) => request(`/api/incidents/${encodeURIComponent(id)}`),
  getIncidentDiagnosis: (id) => request(`/api/incidents/${encodeURIComponent(id)}/diagnosis`),
  getAgentsStatus: () => request('/api/agents/status'),
  triggerDemoIncident: () => request('/api/demo/trigger', { method: 'POST' }),
  setScenario: (scenario, autoInvestigate = true) =>
    request('/api/simulation/scenario', {
      method: 'POST',
      body: JSON.stringify({ scenario, auto_investigate: autoInvestigate }),
    }),
  controlSimulation: (action) =>
    request('/api/simulation/control', {
      method: 'POST',
      body: JSON.stringify({ action }),
    }),
  resetSimulation: (clearIncidents = false) =>
    request('/api/simulation/reset', {
      method: 'POST',
      body: JSON.stringify({ clear_incidents: clearIncidents }),
    }),
  testReadOnlyGuard: () => request('/api/security/test-readonly', { method: 'POST' }),
};
