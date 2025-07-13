import React, { useState, useEffect } from 'react';
import { ThemeProvider, createTheme } from '@mui/material/styles';
import CssBaseline from '@mui/material/CssBaseline';
import Box from '@mui/material/Box';
import AppBar from '@mui/material/AppBar';
import Toolbar from '@mui/material/Toolbar';
import Typography from '@mui/material/Typography';
import CircularProgress from '@mui/material/CircularProgress';
import Alert from '@mui/material/Alert';
import Grid from '@mui/material/Grid';
import Paper from '@mui/material/Paper';
import { AgentTree } from './components/AgentTree';
import { JournalViewer } from './components/JournalViewer';
import { StatsPanel } from './components/StatsPanel';
import axios from 'axios';

const darkTheme = createTheme({
  palette: {
    mode: 'dark',
  },
});

export interface AgentSummary {
  project_id: string;
  agent_id: string;
  agent_email?: string;
  agent_type?: string;
  session_count: number;
  total_entries: number;
  last_active?: string;
  sessions: JournalFile[];
}

export interface JournalFile {
  project_id: string;
  agent_id: string;
  session_id: string;
  file_path: string;
  start_time?: string;
  end_time?: string;
  entry_count: number;
  has_summary: boolean;
}

export interface JournalEntry {
  timestamp: string;
  entry_type: string;
  brain_name?: string;
  data: any;
  // Additional fields for hierarchical journals
  executions?: any[];
  transitions?: any[];
  start_time?: string;
  end_time?: string;
  agent_id?: string;
  agent_type?: string;
  total_duration_ms?: number;
}

export default function App() {
  const [agents, setAgents] = useState<AgentSummary[]>([]);
  const [selectedJournal, setSelectedJournal] = useState<JournalFile | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [stats, setStats] = useState<any>(null);
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);

  useEffect(() => {
    loadData();

    // Setup polling for real-time updates (simpler than WebSocket)
    const pollInterval = setInterval(async () => {
      try {
        const [agentsRes, statsRes] = await Promise.all([
          axios.get<AgentSummary[]>('/api/agents'),
          axios.get('/api/stats')
        ]);

        // Only update if data has changed
        if (JSON.stringify(agentsRes.data) !== JSON.stringify(agents)) {
          setAgents(agentsRes.data);
        }
        if (JSON.stringify(statsRes.data) !== JSON.stringify(stats)) {
          setStats(statsRes.data);
        }
      } catch (error) {
        console.error('Failed to poll for updates:', error);
      }
    }, 2000); // Poll every 2 seconds

    // Cleanup on unmount
    return () => {
      clearInterval(pollInterval);
    };
  }, []);

  const loadData = async () => {
    try {
      setLoading(true);
      setError(null);

      const [agentsRes, statsRes] = await Promise.all([
        axios.get<AgentSummary[]>('/api/agents'),
        axios.get('/api/stats')
      ]);

      setAgents(agentsRes.data);
      setStats(statsRes.data);
    } catch (err) {
      setError('Failed to load journal data');
      console.error(err);
    } finally {
      setLoading(false);
    }
  };

  return (
    <ThemeProvider theme={darkTheme}>
      <CssBaseline />
      <Box sx={{ display: 'flex', flexDirection: 'column', height: '100vh' }}>
        <AppBar position="static" sx={{ minHeight: 'auto' }}>
          <Toolbar variant="dense" sx={{ minHeight: '40px !important' }}>
            <Typography variant="subtitle1" component="div" sx={{ flexGrow: 1, fontWeight: 'bold' }}>
              M-Brain Journal Viewer
            </Typography>
            {stats && (
              <Typography variant="caption" sx={{ mr: 1 }}>
                {stats.total_agents} agents • {stats.total_sessions} sessions • {stats.total_entries} entries
              </Typography>
            )}
          </Toolbar>
        </AppBar>

        <Box sx={{ flex: 1, overflow: 'hidden', p: 2 }}>
          {loading && (
            <Box display="flex" justifyContent="center" alignItems="center" height="100%">
              <CircularProgress />
            </Box>
          )}

          {error && (
            <Alert severity="error" sx={{ mb: 2 }}>{error}</Alert>
          )}

          {!loading && !error && (
            <Box sx={{ display: 'flex', height: '100%' }}>
              {/* Sidebar */}
              <Box
                sx={{
                  width: sidebarCollapsed ? '40px' : '300px',
                  minWidth: sidebarCollapsed ? '40px' : '300px',
                  maxWidth: sidebarCollapsed ? '40px' : '300px',
                  flexShrink: 0,
                  transition: 'width 0.3s ease',
                  borderRight: 1,
                  borderColor: 'divider',
                  overflow: 'hidden'
                }}
              >
                <Paper sx={{ height: '100%', overflow: 'auto' }}>
                  <AgentTree
                    agents={agents}
                    onSelectJournal={setSelectedJournal}
                    selectedJournal={selectedJournal}
                    collapsed={sidebarCollapsed}
                    onToggleCollapsed={setSidebarCollapsed}
                    onReload={loadData}
                  />
                </Paper>
              </Box>

              {/* Main content */}
              <Box sx={{ flex: 1, height: '100%' }}>
                {selectedJournal ? (
                  <JournalViewer journal={selectedJournal} />
                ) : (
                  <StatsPanel stats={stats} agents={agents} />
                )}
              </Box>
            </Box>
          )}
        </Box>
      </Box>
    </ThemeProvider>
  );
}
