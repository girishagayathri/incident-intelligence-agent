import React, { useCallback, useEffect, useRef, useState } from 'react';
import Sidebar from './components/Sidebar.jsx';
import ScenarioControls from './components/ScenarioControls.jsx';
import { ReadOnlyBadge, SimulatedBadge } from './components/StatusBadges.jsx';
import DashboardPage from './pages/DashboardPage.jsx';
import IncidentsPage from './pages/IncidentsPage.jsx';
import IncidentDetailPage from './pages/IncidentDetailPage.jsx';
import AgentsPage from './pages/AgentsPage.jsx';
import { api } from './services/api.js';

export default function App() {
  const [activeTab, setActiveTab] = useState('dashboard');
  const [dashboard, setDashboard] = useState(null);
  const [incidents, setIncidents] = useState([]);
  const [selectedIncidentData, setSelectedIncidentData] = useState(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [busy, setBusy] = useState(false);
  const [toast, setToast] = useState(null);
  const [errorBanner, setErrorBanner] = useState(null);
  const [wsConnected, setWsConnected] = useState(false);
  const wsRef = useRef(null);

  const showToast = useCallback((message, tone = 'info') => {
    setToast({ message, tone });
    setTimeout(() => {
      setToast((prev) => (prev?.message === message ? null : prev));
    }, 4500);
  }, []);

  const refreshData = useCallback(async () => {
    try {
      const [dash, incRes] = await Promise.all([
        api.getDashboard(),
        api.getIncidents(50),
      ]);
      setDashboard(dash);
      setIncidents(incRes.incidents || []);
      setErrorBanner(null);
    } catch (err) {
      setErrorBanner(`Backend unreachable at ${api.baseUrl}: ${err.message}`);
    }
  }, []);

  // Initial fetch + periodic fallback polling
  useEffect(() => {
    refreshData();
    const timer = setInterval(refreshData, 4000);
    return () => clearInterval(timer);
  }, [refreshData]);

  // WebSocket live updates (with graceful fallback to REST polling)
  useEffect(() => {
    let closed = false;
    let reconnectTimer;
    let pingTimer;

    function connect() {
      if (closed) return;
      try {
        const ws = new WebSocket(api.getWsUrl());
        wsRef.current = ws;

        ws.onopen = () => {
          if (closed) return;
          setWsConnected(true);
          pingTimer = setInterval(() => {
            if (ws.readyState === WebSocket.OPEN) ws.send('ping');
          }, 15000);
        };

        ws.onmessage = (evt) => {
          try {
            const payload = JSON.parse(evt.data);
            setDashboard(payload);
            if (payload?.recent_incidents) {
              setIncidents(payload.recent_incidents);
            }
            setErrorBanner(null);
          } catch {
            // ignore malformed frames
          }
        };

        ws.onclose = () => {
          setWsConnected(false);
          clearInterval(pingTimer);
          if (!closed) reconnectTimer = setTimeout(connect, 3500);
        };

        ws.onerror = () => {
          ws.close();
        };
      } catch {
        setWsConnected(false);
      }
    }

    connect();
    return () => {
      closed = true;
      clearInterval(pingTimer);
      clearTimeout(reconnectTimer);
      wsRef.current?.close();
    };
  }, []);

  const handleSelectIncident = useCallback(async (incidentId) => {
    setActiveTab('incident-detail');
    setDetailLoading(true);
    try {
      const data = await api.getIncidentDiagnosis(incidentId);
      setSelectedIncidentData(data);
    } catch (err) {
      showToast(`Failed to load diagnosis: ${err.message}`, 'error');
    } finally {
      setDetailLoading(false);
    }
  }, [showToast]);

  const handleTriggerDemo = async () => {
    setBusy(true);
    try {
      const res = await api.triggerDemoIncident();
      await refreshData();
      if (res.incident?.id) {
        setSelectedIncidentData({
          incident: res.incident,
          diagnosis: res.diagnosis,
        });
        setActiveTab('incident-detail');
        showToast(
          `Demo incident ${res.incident.id} diagnosed (${res.diagnosis?.confidence?.score?.toFixed(1)}% confidence)`,
          'success'
        );
      }
    } catch (err) {
      showToast(`Demo trigger failed: ${err.message}`, 'error');
    } finally {
      setBusy(false);
    }
  };

  const handleSelectScenario = async (scenarioId) => {
    setBusy(true);
    try {
      const res = await api.setScenario(scenarioId, scenarioId !== 'normal');
      await refreshData();
      if (res.incident) {
        showToast(
          `Scenario '${scenarioId}' triggered → ${res.incident.id} (${res.diagnosis?.confidence?.score?.toFixed(1)}% confidence)`,
          'success'
        );
      } else {
        showToast(`Switched simulator to '${scenarioId}' baseline.`, 'info');
      }
    } catch (err) {
      showToast(`Scenario change failed: ${err.message}`, 'error');
    } finally {
      setBusy(false);
    }
  };

  const handleToggleRun = async () => {
    const running = dashboard?.simulator?.running ?? true;
    try {
      await api.controlSimulation(running ? 'pause' : 'start');
      await refreshData();
      showToast(running ? 'Simulator paused.' : 'Simulator resumed.', 'info');
    } catch (err) {
      showToast(`Control failed: ${err.message}`, 'error');
    }
  };

  const handleReset = async () => {
    setBusy(true);
    try {
      await api.resetSimulation(false);
      await refreshData();
      if (activeTab === 'incident-detail') setActiveTab('dashboard');
      showToast('Simulator reset to nominal baseline metrics.', 'info');
    } catch (err) {
      showToast(`Reset failed: ${err.message}`, 'error');
    } finally {
      setBusy(false);
    }
  };

  const currentScenario = dashboard?.simulator?.scenario || 'normal';
  const isRunning = dashboard?.simulator?.running ?? true;

  return (
    <div className="min-h-screen bg-navy-950 text-slate-100 flex">
      <Sidebar
        activeTab={activeTab}
        onNavigate={setActiveTab}
        incidentCount={incidents.length}
        wsConnected={wsConnected}
        systemHealth={dashboard?.system_health}
      />

      <main className="flex-1 min-w-0 p-4 md:p-6 space-y-4 overflow-y-auto">
        {/* Top Header */}
        <header className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div>
            <h1 className="text-xl font-extrabold tracking-tight text-white">
              {activeTab === 'dashboard' && 'Operations Observability Dashboard'}
              {activeTab === 'incidents' && 'Incident Management'}
              {activeTab === 'incident-detail' && 'Root Cause Diagnosis Report'}
              {activeTab === 'agents' && 'Autonomous Agent Pipeline & Security'}
            </h1>
            <p className="text-xs text-slate-400">
              Level 1: Detection & Root Cause Diagnosis • Zero automated infrastructure modifications
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <ReadOnlyBadge />
            <SimulatedBadge />
          </div>
        </header>

        {/* Global Error Banner */}
        {errorBanner && (
          <div className="rounded-xl border border-rose-500/45 bg-rose-500/10 px-4 py-3 text-xs text-rose-200">
            {errorBanner}
          </div>
        )}

        {/* Toast Notification */}
        {toast && (
          <div
            className={`rounded-xl border px-4 py-2.5 text-xs font-medium flex items-center justify-between ${
              toast.tone === 'error'
                ? 'border-rose-500/45 bg-rose-500/15 text-rose-200'
                : toast.tone === 'success'
                ? 'border-emerald-500/45 bg-emerald-500/15 text-emerald-200'
                : 'border-cyan-500/40 bg-cyan-500/15 text-cyan-200'
            }`}
          >
            <span>{toast.message}</span>
            <button onClick={() => setToast(null)} className="ml-4 opacity-70 hover:opacity-100">
              ✕
            </button>
          </div>
        )}

        {/* Persistent Demo & Scenario Control Bar */}
        <ScenarioControls
          currentScenario={currentScenario}
          isRunning={isRunning}
          busy={busy}
          onTriggerDemo={handleTriggerDemo}
          onSelectScenario={handleSelectScenario}
          onToggleRun={handleToggleRun}
          onReset={handleReset}
        />

        {/* Active View */}
        {activeTab === 'dashboard' && (
          <DashboardPage
            dashboard={dashboard}
            onSelectIncident={handleSelectIncident}
            onOpenIncidents={() => setActiveTab('incidents')}
            onOpenAgents={() => setActiveTab('agents')}
          />
        )}

        {activeTab === 'incidents' && (
          <IncidentsPage
            incidents={incidents}
            onSelectIncident={handleSelectIncident}
            onTriggerDemo={handleTriggerDemo}
          />
        )}

        {activeTab === 'incident-detail' && (
          <IncidentDetailPage
            data={selectedIncidentData}
            loading={detailLoading}
            onBack={() => setActiveTab('incidents')}
          />
        )}

        {activeTab === 'agents' && <AgentsPage dashboard={dashboard} />}
      </main>
    </div>
  );
}
