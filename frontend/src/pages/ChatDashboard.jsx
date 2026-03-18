import { useState, useEffect, useRef, useCallback } from 'react';
import { useAuth } from '../context/AuthContext';
import { ArrowPathIcon, CloudArrowUpIcon, DocumentTextIcon } from '@heroicons/react/24/outline';

export default function ChatDashboard({ onPlotsChange, onProfileUpdate }) {
  const { user } = useAuth();
  const [file, setFile] = useState(null);
  const [isUploading, setIsUploading] = useState(false);
  const [dataDictionary, setDataDictionary] = useState([]);
  const [messages, setMessages] = useState([]);
  const [inputQuery, setInputQuery] = useState('');
  const [sessionId, setSessionId] = useState(localStorage.getItem('session_id') || null);
  const [isProcessing, setIsProcessing] = useState(false);
  const [isDictionaryOpen, setIsDictionaryOpen] = useState(false);
  const [refineTarget, setRefineTarget] = useState(null); // index of plot being refined
  const [refineQuery, setRefineQuery] = useState('');
  const chatEndRef = useRef(null);

  // Scroll to bottom on new messages
  useEffect(() => {
    if (messages.length > 0 || isProcessing) {
      chatEndRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' });
    }
  }, [messages, isProcessing]);

  // Sync plots array up to DashboardShell for PDF export
  useEffect(() => {
    if (onPlotsChange) {
      const plotMsgs = messages
        .filter(m => m.type === 'plot' && m.content)
        .map((m, i) => {
          // Find the user query that preceded this plot
          const userMsg = messages.slice(0, messages.indexOf(m)).reverse().find(um => um.role === 'user');
          return {
            plot_data: m.content,
            query: userMsg?.content || `Chart ${i + 1}`,
            story: m.story || ''
          };
        });
      onPlotsChange(plotMsgs);
    }
  }, [messages, onPlotsChange]);

  const loadHistory = useCallback(async () => {
    try {
      const headers = {};
      if (sessionId) headers['X-Session-ID'] = sessionId;
      const res = await fetch('/api/history', { credentials: 'include', headers });
      if (res.ok) {
        const data = await res.json();
        if (data.messages && data.messages.length > 0) {
          const restored = data.messages.map(m => ({
            role: m.role,
            type: m.type,
            content: m.type === 'plot' ? JSON.parse(m.plot_data) : m.content,
            story: m.type === 'story' ? m.content : undefined
          }));
          setMessages(restored);
        }
      }
    } catch (err) {
      console.error('Failed to load history', err);
    }
  }, [sessionId]);

  // Load chat history on mount and when sessionId changes
  useEffect(() => {
    if (sessionId) {
      loadHistory();
    }
  }, [sessionId, loadHistory]);

  const handleFileChange = (e) => {
    if (e.target.files && e.target.files[0]) {
      setFile(e.target.files[0]);
    }
  };

  const handleUpload = async () => {
    if (!file) return;
    setIsUploading(true);
    const formData = new FormData();
    formData.append('file', file);

    try {
      const response = await fetch('/api/upload', { method: 'POST', body: formData, credentials: 'include' });
      const data = await response.json();
      if (response.ok) {
        if (data.session_id) {
          setSessionId(data.session_id);
          localStorage.setItem('session_id', data.session_id);
        }
        setDataDictionary(data.data_dictionary);
        setMessages(prev => [...prev, {
          role: 'agent', type: 'text',
          content: 'Dataset uploaded successfully! Would you like me to clean the data before we proceed?'
        }]);
        // Trigger profile refresh
        if (onProfileUpdate) {
          onProfileUpdate();
        }
      } else {
        alert(data.error);
      }
    } catch (err) {
      console.error('Upload failed', err);
      alert('Upload failed');
    } finally {
      setIsUploading(false);
    }
  };

  const handleCleanData = async () => {
    setIsProcessing(true);
    setMessages(prev => [...prev, { role: 'user', type: 'text', content: 'Yes, please clean the data.' }]);

    try {
      const headers = { 'Content-Type': 'application/json' };
      if (sessionId) headers['X-Session-ID'] = sessionId;
      const response = await fetch('/api/clean', { method: 'POST', credentials: 'include', headers, body: JSON.stringify({ session_id: sessionId }) });
      const data = await response.json();
      if (response.ok) {
        setMessages(prev => [...prev, { role: 'agent', type: 'text', content: 'Data cleaned successfully! You can now ask me questions about the dataset.' }]);
      } else {
        setMessages(prev => [...prev, { role: 'agent', type: 'text', content: `Error cleaning data: ${data.error}` }]);
      }
    } catch (err) {
      console.error('Clean error:', err);
      setMessages(prev => [...prev, { role: 'agent', type: 'text', content: 'Failed to process cleaning request.' }]);
    } finally {
      setIsProcessing(false);
    }
  };

  const handleSkipCleaning = () => {
    setMessages(prev => [...prev,
      { role: 'user', type: 'text', content: 'No, skip cleaning.' },
      { role: 'agent', type: 'text', content: 'Understood. You can now ask me questions about the dataset.' }
    ]);
  };

  const handleSendQuery = async (e) => {
    e.preventDefault();
    if (!inputQuery.trim()) return;

    const query = inputQuery;
    setInputQuery('');
    setMessages(prev => [...prev, { role: 'user', type: 'text', content: query }]);
    setIsProcessing(true);

    try {
      const headers = { 'Content-Type': 'application/json' };
      if (sessionId) headers['X-Session-ID'] = sessionId;
      const response = await fetch('/api/query', {
        method: 'POST',
        headers,
        credentials: 'include',
        body: JSON.stringify({ query, session_id: sessionId }),
      });
      const data = await response.json();

      if (response.ok) {
        console.log('Query response received:', data);
        if (data.plot_data && typeof data.plot_data === 'object') {
          const plotMsg = { role: 'agent', type: 'plot', content: data.plot_data };
          setMessages(prev => [...prev, plotMsg]);

          // Trigger profile refresh to update message count and dashboard count
          if (onProfileUpdate) {
            onProfileUpdate();
          }

          // Auto-trigger storytelling
          fetchStory(data.plot_data, query);
        } else {
          setMessages(prev => [...prev, { role: 'agent', type: 'text', content: 'Error: Invalid plot data received' }]);
        }
      } else {
        const errorMsg = data.error || 'Failed to generate plot';
        console.error('Query error:', errorMsg);
        setMessages(prev => [...prev, { role: 'agent', type: 'text', content: `Error: ${errorMsg}` }]);
      }
    } catch (err) {
      console.error('Query error:', err);
      setMessages(prev => [...prev, { role: 'agent', type: 'text', content: `Failed to process query: ${err.message}` }]);
    } finally {
      setIsProcessing(false);
    }
  };

  const fetchStory = async (plotData, userQuery) => {
    try {
      const headers = { 'Content-Type': 'application/json' };
      if (sessionId) headers['X-Session-ID'] = sessionId;
      const res = await fetch('/api/storytelling', {
        method: 'POST',
        headers,
        credentials: 'include',
        body: JSON.stringify({ plot_json: plotData, user_query: userQuery, session_id: sessionId }),
      });
      const data = await res.json();
      if (res.ok && data.narrative) {
        setMessages(prev => [...prev, { role: 'agent', type: 'story', content: data.narrative }]);
      }
    } catch (err) {
      console.error('Storytelling failed', err);
    }
  };

  const handleRefine = async (plotContent) => {
    if (!refineQuery.trim()) return;
    setIsProcessing(true);
    setMessages(prev => [...prev, { role: 'user', type: 'text', content: `Refine: ${refineQuery}` }]);

    try {
      const headers = { 'Content-Type': 'application/json' };
      if (sessionId) headers['X-Session-ID'] = sessionId;
      const res = await fetch('/api/refine', {
        method: 'POST',
        headers,
        credentials: 'include',
        body: JSON.stringify({ plot_json: plotContent, refinement_query: refineQuery, session_id: sessionId }),
      });
      const data = await res.json();
      if (res.ok) {
        if (data.plot_data && typeof data.plot_data === 'object') {
          setMessages(prev => [...prev, { role: 'agent', type: 'plot', content: data.plot_data }]);
          fetchStory(data.plot_data, refineQuery);
        } else {
          setMessages(prev => [...prev, { role: 'agent', type: 'text', content: 'Error: Invalid plot data received' }]);
        }
      } else {
        const errorMsg = data.error || 'Failed to refine plot';
        setMessages(prev => [...prev, { role: 'agent', type: 'text', content: `Refinement error: ${errorMsg}` }]);
      }
    } catch (err) {
      console.error('Refine error:', err);
      setMessages(prev => [...prev, { role: 'agent', type: 'text', content: `Failed to refine plot: ${err.message}` }]);
    } finally {
      setIsProcessing(false);
      setRefineTarget(null);
      setRefineQuery('');
    }
  };

  return (
    <div className="flex-1 flex flex-col relative z-0 h-full overflow-hidden">

      {/* Header */}
      <div className="flex-shrink-0 p-2 md:p-3 z-30">
        <div className="max-w-6xl mx-auto flex justify-between items-center glass-panel rounded-3xl px-6 py-2 transition shadow-xl">
          <h1 className="text-xl font-bold flex items-center tracking-tight text-white">
            <span className="bg-gradient-to-br from-indigo-500 to-purple-600 p-2 rounded-lg mr-3 shadow-[0_0_20px_rgba(79,70,229,0.5)] glow-pulse">
              <DocumentTextIcon className="h-6 w-6 text-white" />
            </span>
            <span className="bg-gradient-to-r from-indigo-200 via-purple-200 to-pink-200 bg-clip-text text-transparent">BI Assistant</span>
          </h1>
          <span className="text-sm font-semibold text-slate-300 hidden sm:block">Welcome, <span className="text-indigo-300 font-bold">{user?.username}</span></span>
        </div>
      </div>

      {/* Chat History */}
      <div className="flex-1 overflow-y-auto p-4 md:p-4 relative custom-scrollbar">

        {/* Welcome & Upload */}
        {messages.length === 0 && (
          <div className="absolute inset-0 flex flex-col items-center justify-center p-4">
            <div className="glass-panel p-12 rounded-3xl max-w-md w-full text-center relative overflow-hidden fade-in-slide-up">
              <div className="absolute top-0 right-0 w-40 h-40 bg-indigo-600/20 rounded-full blur-3xl -mr-20 -mt-20 pointer-events-none animate-pulse"></div>
              <div className="absolute bottom-0 left-0 w-40 h-40 bg-purple-600/20 rounded-full blur-3xl -ml-20 -mb-20 pointer-events-none animate-pulse" style={{ animationDelay: '1s' }}></div>
              
              <div className="relative z-10 w-20 h-20 bg-gradient-to-br from-indigo-500 to-purple-600 border border-indigo-400/50 text-indigo-300 rounded-3xl flex items-center justify-center mx-auto mb-8 shadow-[0_0_30px_rgba(79,70,229,0.4)] glow-pulse">
                <svg className="w-10 h-10" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M19 11H5m14 0a2 2 0 012 2v6a2 2 0 01-2 2H5a2 2 0 01-2-2v-6a2 2 0 012-2m14 0V9a2 2 0 00-2-2M5 11V9a2 2 0 012-2m0 0V5a2 2 0 012-2h6a2 2 0 012 2v2M7 7h10"></path></svg>
              </div>
              <h2 className="text-4xl font-bold bg-gradient-to-r from-white via-indigo-100 to-purple-100 bg-clip-text text-transparent mb-3 tracking-tight relative z-10">Welcome, {user?.username}</h2>
              <p className="text-slate-300 mb-8 text-sm leading-relaxed font-medium relative z-10">Upload your CSV dataset and watch AI-powered analysis unfold with stunning visualizations.</p>

              <label className="block border-2 border-dashed border-indigo-500/50 hover:border-indigo-400 bg-indigo-600/5 hover:bg-indigo-600/15 rounded-2xl p-8 cursor-pointer transition-all duration-300 flex flex-col items-center justify-center mb-6 shadow-inner text-indigo-300 hover:text-indigo-200 hover:shadow-[0_0_20px_rgba(79,70,229,0.2)] relative z-10">
                <CloudArrowUpIcon className="h-12 w-12 mb-3 opacity-90 animate-bounce" />
                <span className="text-sm font-bold text-slate-200">{file ? file.name : "Select CSV File to Upload"}</span>
                <span className="text-xs text-slate-400 mt-2">or drag and drop</span>
                <input type="file" accept=".csv" className="hidden" onChange={handleFileChange} />
              </label>
              <button
                onClick={handleUpload}
                disabled={!file || isUploading}
                className={`w-full py-4 rounded-2xl font-bold transition-all duration-300 flex items-center justify-center text-sm shadow-lg relative z-10 ${!file || isUploading ? 'bg-slate-700/50 text-slate-500 cursor-not-allowed border border-slate-600' : 'bg-gradient-to-r from-indigo-600 to-purple-600 hover:from-indigo-500 hover:to-purple-500 text-white shadow-[0_0_25px_rgba(79,70,229,0.4)] hover:shadow-[0_0_40px_rgba(79,70,229,0.6)] border border-indigo-400/50 hover:border-indigo-300 transform hover:scale-105'}`}
              >
                {isUploading ? <><ArrowPathIcon className="h-5 w-5 animate-spin mr-2" /> Processing Upload...</> : '🚀 Upload Dataset'}
              </button>
            </div>
          </div>
        )}

        {/* Messages */}
        <div className="space-y-4 max-w-4xl mx-auto pb-24">
          {messages.map((msg, idx) => (
            <div key={idx} className={`flex ${msg.role === 'user' ? 'justify-end' : 'justify-start'}`}>
              <div className={`w-fit max-w-[85%] sm:max-w-[75%] rounded-2xl p-3 md:p-4 shadow-lg ${msg.role === 'user' ? 'bg-indigo-600 text-white rounded-tr-sm border border-indigo-500 shadow-[0_4px_20px_rgba(79,70,229,0.3)]' : 'glass-panel-light text-slate-200 rounded-tl-sm'}`}>

                {/* Text messages */}
                {msg.type === 'text' && (
                  <div className="text-[14px] leading-snug">
                    {msg.content}
                    {msg.content.includes("clean the data before we proceed") && (
                      <div className="mt-5 flex gap-3">
                        <button onClick={handleCleanData} disabled={isProcessing} className="bg-emerald-500/20 hover:bg-emerald-500/30 text-emerald-300 border border-emerald-500/30 text-xs px-5 py-2.5 rounded-lg font-semibold transition flex items-center">Yes, Clean Data</button>
                        <button onClick={handleSkipCleaning} className="bg-slate-700/50 hover:bg-slate-600/50 text-slate-400 border border-slate-600/50 text-xs px-5 py-2.5 rounded-lg font-semibold transition disabled:opacity-50" disabled={isProcessing}>No, skip</button>
                      </div>
                    )}
                  </div>
                )}

                {/* Plot messages */}
                {msg.type === 'plot' && (
                  <div className="w-full min-w-[300px] sm:min-w-[500px] md:min-w-[600px]">
                    <div className="flex justify-center glass-plot-container rounded-2xl p-4 md:p-6 relative group fade-in-slide-up">
                      <div className="absolute inset-0 bg-gradient-to-br from-indigo-600/5 to-purple-600/5 rounded-2xl pointer-events-none"></div>
                      <div className="relative z-10 w-full">
                        <PlotlyComponent plotData={msg.content} />
                      </div>
                    </div>
                    {/* Refine button */}
                    <div className="mt-3">
                      {refineTarget === idx ? (
                        <div className="flex gap-2">
                          <input
                            type="text"
                            value={refineQuery}
                            onChange={(e) => setRefineQuery(e.target.value)}
                            placeholder="Describe your refinement..."
                            className="flex-1 bg-white/5 border border-white/10 rounded-xl px-4 py-2.5 text-sm text-white placeholder-slate-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/50 transition"
                            onKeyDown={(e) => e.key === 'Enter' && handleRefine(msg.content, idx)}
                          />
                          <button onClick={() => handleRefine(msg.content)} disabled={isProcessing} className="bg-indigo-600 hover:bg-indigo-500 text-white text-xs font-bold px-4 py-2.5 rounded-xl transition">Go</button>
                          <button onClick={() => { setRefineTarget(null); setRefineQuery(''); }} className="bg-slate-700/50 text-slate-400 text-xs px-3 py-2.5 rounded-xl transition hover:bg-slate-600/50">✕</button>
                        </div>
                      ) : (
                        <button
                          onClick={() => setRefineTarget(idx)}
                          className="text-xs text-slate-500 hover:text-indigo-400 font-semibold transition flex items-center gap-1.5"
                        >
                          <svg className="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M11 5H6a2 2 0 00-2 2v11a2 2 0 002 2h11a2 2 0 002-2v-5m-1.414-9.414a2 2 0 112.828 2.828L11.828 15H9v-2.828l8.586-8.586z"></path></svg>
                          Refine this chart
                        </button>
                      )}
                    </div>
                  </div>
                )}

                {/* Storytelling messages */}
                {msg.type === 'story' && (
                  <div className="bg-gradient-to-r from-indigo-500/10 to-purple-500/10 border border-indigo-500/20 rounded-2xl p-4 backdrop-blur-sm shadow-lg hover:shadow-xl transition-all hover:border-indigo-500/40 hover:from-indigo-500/15 hover:to-purple-500/15">
                    <div className="flex items-center gap-2 mb-2">
                      <div className="relative w-4 h-4 flex items-center justify-center">
                        <div className="absolute inset-0 bg-indigo-500/20 rounded-full blur-sm"></div>
                        <svg className="w-3.5 h-3.5 text-indigo-400 relative z-10" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M12 6.253v13m0-13C10.832 5.477 9.246 5 7.5 5S4.168 5.477 3 6.253v13C4.168 18.477 5.754 18 7.5 18s3.332.477 4.5 1.253m0-13C13.168 5.477 14.754 5 16.5 5c1.747 0 3.332.477 4.5 1.253v13C19.832 18.477 18.247 18 16.5 18c-1.746 0-3.332.477-4.5 1.253"></path></svg>
                      </div>
                      <span className="text-[10px] font-bold text-indigo-300 uppercase tracking-widest">📊 Data Insight</span>
                    </div>
                    <p className="text-sm text-slate-200 leading-snug font-medium">{msg.content}</p>
                  </div>
                )}
              </div>
            </div>
          ))}

          {isProcessing && (
            <div className="flex justify-start">
              <div className="glass-panel-light rounded-2xl rounded-tl-sm p-5 flex items-center space-x-2 text-slate-400">
                <div className="w-2.5 h-2.5 bg-indigo-500 rounded-full animate-bounce"></div>
                <div className="w-2.5 h-2.5 bg-indigo-500 rounded-full animate-bounce" style={{ animationDelay: '0.2s' }}></div>
                <div className="w-2.5 h-2.5 bg-indigo-500 rounded-full animate-bounce" style={{ animationDelay: '0.4s' }}></div>
                <span className="text-sm ml-3 font-semibold text-indigo-200">Processing...</span>
              </div>
            </div>
          )}
          <div ref={chatEndRef} />
        </div>
      </div>

      {/* Input Area */}
      {dataDictionary.length > 0 && (
        <div className="flex-shrink-0 px-4 pb-1.5 pt-0 z-20">
          <div className="max-w-4xl mx-auto relative">

            {/* Data Dictionary Overlay */}
            <div className={`absolute bottom-full left-0 w-full max-w-3xl mb-4 z-50 overflow-hidden dictionary-reveal origin-bottom-left ${isDictionaryOpen ? 'dictionary-visible' : 'dictionary-hidden'}`}>
              <div className="super-glass rounded-[2.5rem] overflow-hidden flex flex-col max-h-[60vh] border border-slate-700/50">
                <div className="p-6 border-b border-white/5 bg-slate-900/60 text-white flex justify-between items-center sticky top-0 z-10 backdrop-blur-2xl">
                  <h3 className="text-sm font-bold text-slate-200 uppercase tracking-[0.2em] flex items-center">
                    <DocumentTextIcon className="h-5 w-5 mr-3 text-indigo-400" /> Data Dictionary
                  </h3>
                  <button onClick={() => setIsDictionaryOpen(false)} className="p-2 bg-slate-800/50 hover:bg-slate-700 rounded-full text-slate-400 hover:text-white transition">
                    <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M6 18L18 6M6 6l12 12"></path></svg>
                  </button>
                </div>
                <div className="flex-1 overflow-y-auto p-6 custom-scrollbar bg-slate-900/40">
                  <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
                    {dataDictionary.map((item, idx) => (
                      <div key={idx} className="bg-white/5 rounded-3xl border border-white/10 p-4 hover:bg-white/10 transition group shadow-inner">
                        <div className="flex justify-between items-start mb-3">
                          <span className="font-bold text-slate-100 text-[14px] truncate pr-2" title={item.column}>{item.column}</span>
                          <span className="text-[10px] uppercase font-bold bg-indigo-500/30 text-indigo-200 px-2.5 py-1 rounded-full border border-indigo-500/30">{item.type}</span>
                        </div>
                        <div className="flex flex-wrap gap-1.5 mt-2">
                          {item.samples.slice(0, 3).map((sample, sIdx) => (
                            <span key={sIdx} className="bg-black/40 border border-white/5 text-slate-300 px-2 py-1 rounded-lg text-[11px] truncate max-w-[120px]">{String(sample)}</span>
                          ))}
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              </div>
            </div>

            <form onSubmit={handleSendQuery} className="w-full relative flex items-center gap-4">
              {/* Dictionary Toggle */}
              <button
                type="button"
                onClick={() => setIsDictionaryOpen(!isDictionaryOpen)}
                className={`flex-shrink-0 flex items-center gap-2 px-4 py-1.5 rounded-[1.2rem] font-bold transition-all duration-300 border ${isDictionaryOpen ? 'bg-indigo-600 border-indigo-500 text-white shadow-[0_0_20px_rgba(79,70,229,0.4)]' : 'bg-white/5 border-white/10 text-slate-300 hover:bg-white/10 hover:text-white shadow-xl hover:shadow-indigo-500/10'} backdrop-blur-md`}
                title="Toggle Data Dictionary"
              >
                <DocumentTextIcon className={`h-5 w-5 transition-transform duration-500 ${isDictionaryOpen ? 'rotate-12 scale-110' : ''}`} />
                <span className="hidden sm:inline text-[13px] tracking-wide">Dictionary</span>
              </button>

              <div className="flex-1 relative group">
                <input
                  type="text"
                  value={inputQuery}
                  onChange={(e) => setInputQuery(e.target.value)}
                  placeholder="Describe the insights you need..."
                  className="w-full bg-white/5 border border-white/10 rounded-[1.5rem] pl-6 pr-14 py-2 focus:outline-none focus:ring-2 focus:ring-indigo-500/50 focus:border-transparent transition-all duration-300 text-[15px] text-white placeholder-slate-500 shadow-2xl backdrop-blur-md group-hover:bg-white/10"
                  disabled={isProcessing}
                />
                <button
                  type="submit"
                  disabled={isProcessing || !inputQuery.trim()}
                  className="absolute right-1.5 top-1/2 -translate-y-1/2 p-1.5 bg-indigo-600 hover:bg-indigo-500 disabled:bg-slate-800 disabled:text-slate-600 text-white rounded-[1rem] transition-all duration-300 shadow-[0_4px_15px_rgba(79,70,229,0.4)] hover:shadow-[0_4px_25px_rgba(79,70,229,0.6)] flex items-center justify-center h-8 w-8"
                >
                  <svg className="w-6 h-6 transform rotate-90 ml-1" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M12 19l9 2-9-18-9 18 9-2zm0 0v-8"></path></svg>
                </button>
              </div>
            </form>
            <div className="text-center mt-0.5">
              <span className="text-[11px] text-slate-500 font-medium whitespace-nowrap overflow-hidden text-ellipsis">AI predictions might contain inaccuracies. Verify critical data.</span>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

// Plotly Component - Direct implementation
function PlotlyComponent({ plotData }) {
  const containerRef = useRef(null);
  
  // Debug logging
  console.log('PlotlyComponent received plotData:', plotData);

  // Validate plot data structure
  if (!plotData) {
    console.error('PlotlyComponent: No plotData received');
    return <div className="p-4 text-red-400 bg-red-900/20 rounded-lg text-sm border border-red-500/20">No plot data received from server</div>;
  }

  if (typeof plotData !== 'object') {
    console.error('PlotlyComponent: plotData is not an object, type:', typeof plotData);
    return <div className="p-4 text-red-400 bg-red-900/20 rounded-lg text-sm border border-red-500/20">Invalid plot data format</div>;
  }

  if (!plotData.data || !Array.isArray(plotData.data)) {
    console.error('PlotlyComponent: Invalid or missing data array', plotData.data);
    return <div className="p-4 text-red-400 bg-red-900/20 rounded-lg text-sm border border-red-500/20">Invalid plot data structure: missing or non-array data</div>;
  }

  if (plotData.data.length === 0) {
    console.warn('PlotlyComponent: Empty data array');
    return <div className="p-4 text-yellow-400 bg-yellow-900/20 rounded-lg text-sm border border-yellow-500/20">No data to display in chart</div>;
  }

  // Use effect to render plot when component mounts or data changes
  useEffect(() => {
    if (!containerRef.current || !plotData.data) return;

    try {
      console.log('Rendering plot with Plotly.js');
      
      // Detect if this is a multi-row subplot (has xaxis3+ or yaxis3+)
      const hasMultipleRows = plotData.layout && (
        plotData.layout.xaxis3 || plotData.layout.yaxis3 ||
        plotData.layout.xaxis5 || plotData.layout.yaxis5
      );
      
      const layout = {
        ...plotData.layout,
        autosize: true,
        margin: hasMultipleRows
          ? { t: 90, r: 50, l: 70, b: 70 }  // Increased margins to prevent overlap in multi-row layouts
          : { t: 50, r: 30, l: 50, b: 40 },
        paper_bgcolor: '#1e293b',
        plot_bgcolor: '#0f172a',
        font: { family: 'Inter, sans-serif', color: '#cbd5e1' },
      };

      // Force responsive width but preserve height for multi-row subplots
      delete layout.width;
      if (hasMultipleRows && plotData.layout?.height) {
        // Keep the backend-specified height for multi-row subplots
        layout.height = plotData.layout.height;
        // Update the container's min-height to accommodate the plot
        if (containerRef.current) {
          containerRef.current.style.minHeight = `${plotData.layout.height}px`;
        }
      } else {
        delete layout.height;
      }
      layout.autosize = true;

      // Apply dark-theme styling to ALL axes (xaxis through xaxis5, yaxis through yaxis5)
      const axisStyle = { gridcolor: '#334155', zerolinecolor: '#475569' };
      const axisSuffixes = ['', '2', '3', '4', '5'];
      for (const suffix of axisSuffixes) {
        const xKey = `xaxis${suffix}`;
        const yKey = `yaxis${suffix}`;
        if (layout[xKey] || suffix === '') {
          if (!layout[xKey]) layout[xKey] = {};
          Object.assign(layout[xKey], axisStyle);
        }
        if (layout[yKey] || suffix === '') {
          if (!layout[yKey]) layout[yKey] = {};
          Object.assign(layout[yKey], axisStyle);
        }
      }

      const config = {
        responsive: true,
        displaylogo: false,
        modeBarButtonsToRemove: ['pan2d', 'lasso2d', 'select2d'],
      };

      // Use Plotly from window (loaded via CDN in index.html)
      if (window.Plotly) {
        window.Plotly.newPlot(containerRef.current, plotData.data, layout, config);
        console.log('Plot rendered successfully with window.Plotly');
      } else {
        console.error('Plotly.js not found in window object');
        setTimeout(() => {
          if (window.Plotly) {
            window.Plotly.newPlot(containerRef.current, plotData.data, layout, config);
            console.log('Plot rendered successfully after retry');
          } else {
            console.error('Plotly still not available');
          }
        }, 500);
      }
    } catch (error) {
      console.error('PlotlyComponent render error:', error);
    }
  }, [plotData]);

  return (
    <div className="w-full overflow-x-auto custom-scrollbar">
      <div
        ref={containerRef}
        style={{
          width: '100%',
          minHeight: '600px',
        }}
      />
    </div>
  );
}
