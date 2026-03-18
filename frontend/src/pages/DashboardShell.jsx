import { useState, useRef } from 'react';
import { useAuth } from '../context/AuthContext';
import ChatDashboard from './ChatDashboard';
import ProfilePanel from './ProfilePanel';
import {
  ChatBubbleLeftRightIcon,
  UserCircleIcon,
  ArrowDownTrayIcon,
  ArrowRightStartOnRectangleIcon,
} from '@heroicons/react/24/outline';

export default function DashboardShell() {
  const { logout } = useAuth();
  const [activeView, setActiveView] = useState('chat');
  const [plots, setPlots] = useState([]);
  const profilePanelRef = useRef(null);

  const handleProfileRefresh = () => {
    if (profilePanelRef.current) {
      profilePanelRef.current.refetch();
    }
  };

  const handleExportPDF = async () => {
    if (plots.length === 0) {
      alert('No dashboards to export yet.');
      return;
    }

    try {
      const sessionId = localStorage.getItem('session_id');
      const headers = { 'Content-Type': 'application/json' };
      if (sessionId) {
        headers['X-Session-ID'] = sessionId;
      }

      const response = await fetch('/api/export-pdf', {
        method: 'POST',
        headers,
        credentials: 'include',
        body: JSON.stringify({ plots, session_id: sessionId }),
      });

      if (!response.ok) {
        const err = await response.json();
        alert(err.error || 'Export failed');
        return;
      }

      const blob = await response.blob();
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = 'bi_dashboard_report.pdf';
      a.click();
      window.URL.revokeObjectURL(url);
    } catch (err) {
      console.error('Export failed', err);
      alert('Failed to export PDF');
    }
  };

  const handleLogout = async () => {
    await logout();
  };

  const menuItems = [
    { id: 'chat', label: 'Chat', icon: ChatBubbleLeftRightIcon },
    { id: 'profile', label: 'Profile', icon: UserCircleIcon },
    { id: 'export', label: 'Export PDF', icon: ArrowDownTrayIcon, action: handleExportPDF },
  ];

  return (
    <div className="flex h-screen bg-[#0a0e1a] relative overflow-hidden font-sans">
      {/* Dynamic Background */}
      <div className="absolute top-[-20%] left-[-10%] w-[50%] h-[50%] bg-indigo-900/20 rounded-full blur-[120px] mix-blend-screen pointer-events-none"></div>
      <div className="absolute bottom-[-20%] right-[-10%] w-[50%] h-[50%] bg-purple-900/20 rounded-full blur-[120px] mix-blend-screen pointer-events-none"></div>

      {/* ── Left Menu Strip ─────────────────────────────────── */}
      <div className="relative z-50 w-[68px] flex flex-col items-center py-6 border-r border-white/5"
        style={{
          background: 'rgba(10, 14, 26, 0.85)',
          backdropFilter: 'blur(40px) saturate(1.8)',
          WebkitBackdropFilter: 'blur(40px) saturate(1.8)',
        }}
      >
        {/* Logo */}
        <div className="w-10 h-10 bg-indigo-600 rounded-xl flex items-center justify-center mb-8 shadow-[0_0_20px_rgba(79,70,229,0.5)]">
          <svg className="w-5 h-5 text-white" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M9 19v-6a2 2 0 00-2-2H5a2 2 0 00-2 2v6a2 2 0 002 2h2a2 2 0 002-2zm0 0V9a2 2 0 012-2h2a2 2 0 012 2v10m-6 0a2 2 0 002 2h2a2 2 0 002-2m0 0V5a2 2 0 012-2h2a2 2 0 012 2v14a2 2 0 01-2 2h-2a2 2 0 01-2-2z"></path>
          </svg>
        </div>

        {/* Nav Items */}
        <div className="flex flex-col items-center gap-2 flex-1">
          {menuItems.map((item) => {
            const Icon = item.icon;
            const isActive = !item.action && activeView === item.id;
            return (
              <button
                key={item.id}
                onClick={() => item.action ? item.action() : setActiveView(item.id)}
                className={`group relative w-11 h-11 rounded-xl flex items-center justify-center transition-all duration-300
                  ${isActive
                    ? 'bg-indigo-600/20 text-indigo-400 shadow-[0_0_15px_rgba(99,102,241,0.2)]'
                    : 'text-slate-500 hover:text-slate-200 hover:bg-white/5'
                  }`}
                title={item.label}
              >
                {isActive && (
                  <div className="absolute left-[-10px] w-[3px] h-6 bg-indigo-500 rounded-r-full shadow-[0_0_8px_rgba(99,102,241,0.6)]"></div>
                )}
                <Icon className="h-5 w-5" />
                {/* Tooltip */}
                <div className="absolute left-full ml-3 px-3 py-1.5 bg-slate-800 border border-slate-700 text-white text-xs font-semibold rounded-lg opacity-0 group-hover:opacity-100 pointer-events-none transition-opacity duration-200 whitespace-nowrap shadow-xl z-50">
                  {item.label}
                </div>
              </button>
            );
          })}
        </div>

        {/* Bottom: Logout */}
        <button
          onClick={handleLogout}
          className="group relative w-11 h-11 rounded-xl flex items-center justify-center text-slate-600 hover:text-red-400 hover:bg-red-500/10 transition-all duration-300"
          title="Logout"
        >
          <ArrowRightStartOnRectangleIcon className="h-5 w-5" />
          <div className="absolute left-full ml-3 px-3 py-1.5 bg-slate-800 border border-slate-700 text-white text-xs font-semibold rounded-lg opacity-0 group-hover:opacity-100 pointer-events-none transition-opacity duration-200 whitespace-nowrap shadow-xl z-50">
            Logout
          </div>
        </button>
      </div>

      {/* ── Content Area ────────────────────────────────────── */}
      <div className="flex-1 relative overflow-hidden">
        {activeView === 'chat' && <ChatDashboard onPlotsChange={setPlots} onProfileUpdate={handleProfileRefresh} />}
        {activeView === 'profile' && <ProfilePanel ref={profilePanelRef} />}
      </div>
    </div>
  );
}
