import { useState, useEffect, useImperativeHandle, forwardRef } from 'react';
import {
  ChatBubbleLeftRightIcon,
  CircleStackIcon,
  ChartBarIcon
} from '@heroicons/react/24/outline';

const ProfilePanel = forwardRef((props, ref) => {
  const [stats, setStats] = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    fetchProfile();
  }, []);

  const fetchProfile = async () => {
    try {
      const res = await fetch('/api/profile', { credentials: 'include' });
      const data = await res.json();
      setStats(data);
    } catch (err) {
      console.error('Failed to fetch profile', err);
    } finally {
      setLoading(false);
    }
  };

  // Expose fetchProfile to parent components via ref
  useImperativeHandle(ref, () => ({
    refetch: fetchProfile
  }));

  const statCards = [
    { label: 'Messages Sent', value: stats?.total_messages || 0, icon: ChatBubbleLeftRightIcon, color: 'indigo' },
    { label: 'Datasets Uploaded', value: stats?.total_datasets || 0, icon: CircleStackIcon, color: 'emerald' },
    { label: 'Dashboards Generated', value: stats?.total_dashboards || 0, icon: ChartBarIcon, color: 'purple' },
  ];

  const colorMap = {
    indigo: { bg: 'bg-indigo-500/10', border: 'border-indigo-500/20', text: 'text-indigo-400', glow: 'shadow-[0_0_20px_rgba(99,102,241,0.15)]' },
    emerald: { bg: 'bg-emerald-500/10', border: 'border-emerald-500/20', text: 'text-emerald-400', glow: 'shadow-[0_0_20px_rgba(52,211,153,0.15)]' },
    purple: { bg: 'bg-purple-500/10', border: 'border-purple-500/20', text: 'text-purple-400', glow: 'shadow-[0_0_20px_rgba(168,85,247,0.15)]' },
  };

  if (loading) {
    return (
      <div className="flex items-center justify-center h-full">
        <div className="w-8 h-8 border-2 border-indigo-500 border-t-transparent rounded-full animate-spin"></div>
      </div>
    );
  }

  return (
    <div className="h-full overflow-y-auto custom-scrollbar p-8 md:p-12">
      <div className="max-w-3xl mx-auto">
        {/* Header */}
        <div className="mb-10">
          <h1 className="text-3xl font-bold text-white tracking-tight mb-2">Profile</h1>
          <p className="text-slate-400 text-sm">Your account overview and usage statistics.</p>
        </div>

        {/* User Info Card */}
        <div className="glass-panel rounded-3xl p-8 mb-8">
          <div className="flex items-center gap-5 mb-6">
            <div className="w-16 h-16 bg-gradient-to-br from-indigo-500 to-purple-600 rounded-2xl flex items-center justify-center text-white text-2xl font-bold shadow-[0_0_30px_rgba(99,102,241,0.3)]">
              {stats?.username?.charAt(0)?.toUpperCase() || '?'}
            </div>
            <div>
              <h2 className="text-xl font-bold text-white">{stats?.username}</h2>
              <p className="text-sm text-slate-400 mt-1">ID: <span className="text-indigo-400 font-mono font-semibold">{stats?.user_id || 'N/A'}</span></p>
            </div>
          </div>
        </div>

        {/* Stats Grid */}
        <div className="grid grid-cols-1 md:grid-cols-3 gap-5">
          {statCards.map((card) => {
            const colors = colorMap[card.color];
            const Icon = card.icon;
            return (
              <div
                key={card.label}
                className={`glass-panel rounded-3xl p-6 border ${colors.border} ${colors.glow} transition-all duration-300 hover:scale-[1.02]`}
              >
                <div className={`w-12 h-12 ${colors.bg} rounded-xl flex items-center justify-center mb-4`}>
                  <Icon className={`h-6 w-6 ${colors.text}`} />
                </div>
                <div className={`text-3xl font-bold ${colors.text} mb-1`}>{card.value}</div>
                <div className="text-sm text-slate-400 font-medium">{card.label}</div>
              </div>
            );
          })}
        </div>

        {/* Account Age */}
        {stats?.created_at && (
          <div className="mt-8 text-center">
            <p className="text-xs text-slate-600">
              Member since {new Date(stats.created_at).toLocaleDateString('en-US', { year: 'numeric', month: 'long', day: 'numeric' })}
            </p>
          </div>
        )}
      </div>
    </div>
  );
});

ProfilePanel.displayName = 'ProfilePanel';

export default ProfilePanel;

