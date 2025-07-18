import React, { useState, useEffect, useCallback, useRef } from 'react';
import {
  Box,
  Paper,
  Typography,
  Tabs,
  Tab,
  Chip,
  IconButton,
  TextField,
  Select,
  MenuItem,
  FormControl,
  InputLabel,
  Grid,
  Divider,
  Collapse,
  Alert,
  CircularProgress,
} from '@mui/material';
import RefreshIcon from '@mui/icons-material/Refresh';
import ExpandMoreIcon from '@mui/icons-material/ExpandMore';
import ExpandLessIcon from '@mui/icons-material/ExpandLess';
import FilterListIcon from '@mui/icons-material/FilterList';
import { format } from 'date-fns';
import axios from 'axios';
import { JournalFile, JournalEntry } from '../App';
import { HierarchicalTimeline } from './HierarchicalTimeline';
import { MemoryView } from './MemoryView';
import { LLMCallView } from './LLMCallView';
import { DetailedEntryView } from './DetailedEntryView';

// Debug flag - set to false in production
const DEBUG_LOGGING = false;

// Debug logging helpers
const debugLog = (...args: any[]) => {
  if (DEBUG_LOGGING) {
    console.log(...args);
  }
};

const debugError = (...args: any[]) => {
  if (DEBUG_LOGGING) {
    console.error(...args);
  }
};

// Utility function to clean up escaped newlines in JSON for better human readability
const cleanupJsonForDisplay = (obj: any): any => {
  if (typeof obj === 'string') {
    // Check if the string looks like JSON and try to parse it
    if (obj.trim().startsWith('{') || obj.trim().startsWith('[')) {
      try {
        const parsed = JSON.parse(obj);
        return cleanupJsonForDisplay(parsed);
      } catch (e) {
        // If parsing fails, just clean up the string
        return obj.replace(/\\\\n/g, '\n').replace(/\\n/g, '\n');
      }
    }
    // Convert escaped newlines to actual newlines for better readability
    // Handle both double-escaped (\\n) and single-escaped (\n) newlines
    return obj.replace(/\\\\n/g, '\n').replace(/\\n/g, '\n');
  } else if (Array.isArray(obj)) {
    return obj.map(cleanupJsonForDisplay);
  } else if (obj && typeof obj === 'object') {
    const cleaned: any = {};
    for (const [key, value] of Object.entries(obj)) {
      cleaned[key] = cleanupJsonForDisplay(value);
    }
    return cleaned;
  }
  return obj;
};

interface TabPanelProps {
  children?: React.ReactNode;
  index: number;
  value: number;
}

function TabPanel(props: TabPanelProps) {
  const { children, value, index, ...other } = props;
  return (
    <div hidden={value !== index} {...other}>
      {value === index && <Box>{children}</Box>}
    </div>
  );
}

interface JournalViewerProps {
  journal: JournalFile;
}

export const JournalViewer: React.FC<JournalViewerProps> = ({ journal }) => {
  const [entries, setEntries] = useState<JournalEntry[]>([]);
  const [filteredEntries, setFilteredEntries] = useState<JournalEntry[]>([]);
  const [summary, setSummary] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [tabValue, setTabValue] = useState(1); // Start with timeline view
  const [expandedEntries, setExpandedEntries] = useState<Set<number>>(new Set());
  const [selectedEntryIndex, setSelectedEntryIndex] = useState<number | null>(null);
  const [previewEntry, setPreviewEntry] = useState<{ entry: JournalEntry; index: number } | null>(null);
  const [detailedEntry, setDetailedEntry] = useState<JournalEntry | null>(null);

  // WebSocket reconnection state
  const [isReconnecting, setIsReconnecting] = useState(false);
  const wsRef = useRef<WebSocket | null>(null);
  const reconnectTimeoutRef = useRef<NodeJS.Timeout | null>(null);
  const reconnectAttemptsRef = useRef(0);

  // Filters
  const [entryTypeFilter, setEntryTypeFilter] = useState<string>('all');
  const [brainFilter, setBrainFilter] = useState<string>('all');
  const [searchTerm, setSearchTerm] = useState('');
  const [showFilters, setShowFilters] = useState(false);


  const connectWebSocket = useCallback(() => {
    // Don't create new connection if one is already connecting or connected
    if (wsRef.current &&
        (wsRef.current.readyState === WebSocket.CONNECTING ||
         wsRef.current.readyState === WebSocket.OPEN)) {
      return;
    }

    // Close existing connection if any
    if (wsRef.current && wsRef.current.readyState !== WebSocket.CLOSED) {
      wsRef.current.close();
    }

    const wsUrl = `ws://localhost:8001/ws/journal/${encodeURIComponent(journal.file_path)}`;
    debugLog('Connecting to WebSocket:', wsUrl);

    const ws = new WebSocket(wsUrl);
    wsRef.current = ws;

    ws.onopen = () => {
      debugLog('WebSocket connected for journal updates');
      reconnectAttemptsRef.current = 0;
      setIsReconnecting(false);
      setError(null);
    };

    ws.onmessage = (event) => {
      try {
        const message = JSON.parse(event.data);

        if (message.type === 'initial_entries') {
          // Replace all entries with the initial data
          debugLog('Received initial entries:', message.entries.length);

          // Debug: Check the raw data
          const hierarchical = message.entries.find((e: any) => e.entry_type === 'hierarchical_journal');
          if (hierarchical) {
            debugLog('Hierarchical journal executions:', hierarchical.data.executions?.length || 0);
            // Check first execution's sub-executions
            if (hierarchical.data.executions && hierarchical.data.executions[0]) {
              const firstExec = hierarchical.data.executions[0];
              debugLog('First execution sub-executions count:', firstExec.sub_executions?.length || 0);
              debugLog('First execution sub-execution names:', firstExec.sub_executions?.map((se: any) => se.module_name));

              // Check the raw JSON string length to see if data is being truncated
              const jsonStr = JSON.stringify(firstExec);
              debugLog('First execution JSON length:', jsonStr.length);
              debugLog('First execution JSON preview:', jsonStr.substring(0, 500) + '...');
            }
          }

          // Force React to detect the change by creating a new array
          setEntries([...message.entries]);
          setLoading(false);
          setError(null);
        } else if (message.type === 'new_entry') {
          // Add new entry to the list
          debugLog('Received new entry:', message.entry.entry_type);
          setEntries(prev => [...prev, message.entry]);
        } else if (message.type === 'error') {
          debugError('WebSocket error:', message.message);
          setError(message.message);
          setLoading(false);
        }
      } catch (err) {
        debugError('Failed to parse WebSocket message:', err);
      }
    };

    ws.onclose = (event) => {
      debugLog('WebSocket disconnected', event.code, event.reason);

      // Only attempt reconnection if it wasn't a clean close (code 1000) or intentional close
      if (event.code !== 1000 && event.code !== 1001 && reconnectAttemptsRef.current < 5) {
        setIsReconnecting(true);
        const delay = Math.min(1000 * Math.pow(2, reconnectAttemptsRef.current), 30000);
        debugLog(`Reconnecting in ${delay}ms (attempt ${reconnectAttemptsRef.current + 1}/5)`);

        // Clear any existing timeout
        if (reconnectTimeoutRef.current) {
          clearTimeout(reconnectTimeoutRef.current);
        }

        reconnectTimeoutRef.current = setTimeout(() => {
          reconnectAttemptsRef.current += 1;
          connectWebSocket();
        }, delay);
      } else if (event.code !== 1000 && event.code !== 1001) {
        setError('Connection lost. Please refresh the page.');
        setIsReconnecting(false);
      }
    };

    ws.onerror = (error) => {
      debugError('WebSocket error:', error);
      setError('WebSocket connection failed');
      setLoading(false);
    };
  }, [journal.file_path]);

  useEffect(() => {
    // Don't load journal via HTTP, let WebSocket provide initial data
    setLoading(true);
    reconnectAttemptsRef.current = 0; // Reset attempts when journal changes

    // Connect WebSocket
    connectWebSocket();

    // Load summary separately (not real-time)
    loadSummary();

    // Cleanup WebSocket on unmount or journal change
    return () => {
      if (wsRef.current) {
        wsRef.current.close();
        wsRef.current = null;
      }
      if (reconnectTimeoutRef.current) {
        clearTimeout(reconnectTimeoutRef.current);
        reconnectTimeoutRef.current = null;
      }
      setIsReconnecting(false);
    };
  }, [journal.file_path, connectWebSocket]); // Include connectWebSocket but it should be stable

  useEffect(() => {
    // Apply filters
    let filtered = entries;

    if (entryTypeFilter !== 'all') {
      filtered = filtered.filter(e => e.entry_type === entryTypeFilter);
    }

    if (brainFilter !== 'all') {
      filtered = filtered.filter(e => e.brain_name === brainFilter);
    }

    if (searchTerm) {
      const term = searchTerm.toLowerCase();
      filtered = filtered.filter(e =>
        JSON.stringify(e.data).toLowerCase().includes(term)
      );
    }

    setFilteredEntries(filtered);
  }, [entries, entryTypeFilter, brainFilter, searchTerm]);

  const loadJournal = async () => {
    try {
      setLoading(true);
      setError(null);

      const [entriesRes, summaryRes] = await Promise.all([
        axios.get<JournalEntry[]>(`/api/journal/${encodeURIComponent(journal.file_path)}/entries`),
        axios.get(`/api/journal/${encodeURIComponent(journal.file_path)}/summary`)
      ]);

      setEntries(entriesRes.data);
      setSummary(summaryRes.data);
    } catch (err) {
      setError('Failed to load journal');
      debugError(err);
    } finally {
      setLoading(false);
    }
  };

  const loadSummary = async () => {
    try {
      const summaryRes = await axios.get(`/api/journal/${encodeURIComponent(journal.file_path)}/summary`);
      setSummary(summaryRes.data);
    } catch (err) {
      // Summary is optional, don't show error
      debugLog('No summary available');
    }
  };

  const toggleEntry = (index: number) => {
    const newExpanded = new Set(expandedEntries);
    if (newExpanded.has(index)) {
      newExpanded.delete(index);
    } else {
      newExpanded.add(index);
    }
    setExpandedEntries(newExpanded);
  };

  const getEntryIcon = (type: string) => {
    const icons: Record<string, string> = {
      'brain_activation': '🧠',
      'tool_execution': '🔧',
      'llm_call': '🤖',
      'memory_snapshot': '💾',
      'message_received': '📧',
      'agent_thought': '💭',
      'brain_decision': '🎯',
      'error': '❌',
      'state_change': '📝',
      'context_update': '🔄',
      'task_list_update': '✅',
    };
    return icons[type] || '📄';
  };

  const getUniqueValues = (key: 'entry_type' | 'brain_name') => {
    const values = new Set<string>();
    entries.forEach(entry => {
      const value = entry[key];
      if (value) values.add(value);
    });
    return Array.from(values).sort();
  };

  const renderEntryContent = (entry: JournalEntry) => {
    switch (entry.entry_type) {
      case 'llm_call':
        return <LLMCallView data={entry.data} />;
      case 'memory_snapshot':
        return <MemoryView data={entry.data} />;
      default:
        return (
          <Paper sx={{ p: 2, bgcolor: 'background.default', maxHeight: 400, overflow: 'auto' }}>
            <Typography
              component="pre"
              sx={{
                fontFamily: 'monospace',
                fontSize: '0.875rem',
                whiteSpace: 'pre-wrap',
                wordBreak: 'break-word',
              }}
            >
              {JSON.stringify(cleanupJsonForDisplay(entry.data), null, 2)}
            </Typography>
          </Paper>
        );
    }
  };

  const handleTimelineEntryPreview = (entry: JournalEntry, index: number) => {
    setPreviewEntry({ entry, index });
  };

  const handleTimelineEntrySelect = (entry: JournalEntry, index: number) => {
    // Open detailed view instead of switching tabs
    setDetailedEntry(entry);
    setPreviewEntry(null); // Clear preview
  };

  if (loading) {
    return (
      <Box display="flex" justifyContent="center" alignItems="center" height="100%">
        <CircularProgress />
      </Box>
    );
  }

  if (error) {
    return (
      <Alert severity="error">
        {error}
        {isReconnecting && (
          <Box mt={1}>
            <Typography variant="caption">
              Reconnecting... (Attempt {reconnectAttemptsRef.current + 1}/5)
            </Typography>
          </Box>
        )}
      </Alert>
    );
  }

  return (
    <Paper sx={{ height: '100%', display: 'flex', flexDirection: 'column' }}>
      <Box p={2}>
        <Grid container spacing={2} alignItems="center">
          <Grid item xs>
            <Typography variant="h6">
              {journal.agent_id} - Session {journal.session_id}
            </Typography>
            <Typography variant="body2" color="text.secondary">
              {journal.entry_count} entries •
              {journal.start_time && ` Started ${format(new Date(journal.start_time), 'PPpp')}`}
            </Typography>
          </Grid>
          <Grid item>
            <IconButton onClick={() => setShowFilters(!showFilters)}>
              <FilterListIcon />
            </IconButton>
            <IconButton onClick={loadJournal}>
              <RefreshIcon />
            </IconButton>
          </Grid>
        </Grid>

        <Collapse in={showFilters}>
          <Box mt={2}>
            <Grid container spacing={2}>
              <Grid item xs={4}>
                <FormControl fullWidth size="small">
                  <InputLabel>Entry Type</InputLabel>
                  <Select
                    value={entryTypeFilter}
                    onChange={(e) => setEntryTypeFilter(e.target.value)}
                    label="Entry Type"
                  >
                    <MenuItem value="all">All Types</MenuItem>
                    {getUniqueValues('entry_type').map(type => (
                      <MenuItem key={type} value={type}>
                        {getEntryIcon(type)} {type}
                      </MenuItem>
                    ))}
                  </Select>
                </FormControl>
              </Grid>
              <Grid item xs={4}>
                <FormControl fullWidth size="small">
                  <InputLabel>Brain</InputLabel>
                  <Select
                    value={brainFilter}
                    onChange={(e) => setBrainFilter(e.target.value)}
                    label="Brain"
                  >
                    <MenuItem value="all">All Brains</MenuItem>
                    {getUniqueValues('brain_name').map(brain => (
                      <MenuItem key={brain} value={brain}>{brain}</MenuItem>
                    ))}
                  </Select>
                </FormControl>
              </Grid>
              <Grid item xs={4}>
                <TextField
                  fullWidth
                  size="small"
                  label="Search"
                  value={searchTerm}
                  onChange={(e) => setSearchTerm(e.target.value)}
                />
              </Grid>
            </Grid>
          </Box>
        </Collapse>
      </Box>

      <Divider />

      <Box sx={{ borderBottom: 1, borderColor: 'divider' }}>
        <Tabs value={tabValue} onChange={(_, v) => setTabValue(v)}>
          <Tab label={`Entries (${filteredEntries.length})`} />
          <Tab label="Timeline" />
          <Tab label="Summary" />
          <Tab label="Raw Data" />
        </Tabs>
      </Box>

      <Box sx={{ flex: 1, overflow: 'auto' }}>
        <TabPanel value={tabValue} index={0}>
          <Box p={2}>
            {filteredEntries.map((entry, index) => {
              const isSelected = selectedEntryIndex === index;
              return (
              <Paper
                key={index}
                sx={{
                  mb: 2,
                  p: 2,
                  border: isSelected ? '2px solid' : 'none',
                  borderColor: isSelected ? 'primary.main' : 'transparent',
                  bgcolor: isSelected ? 'action.selected' : 'background.paper'
                }}
                elevation={isSelected ? 4 : 2}
                onDoubleClick={() => setDetailedEntry(entry)}
              >
                <Box
                  display="flex"
                  alignItems="center"
                  justifyContent="space-between"
                  sx={{ cursor: 'pointer' }}
                  onClick={() => toggleEntry(index)}
                >
                  <Box display="flex" alignItems="center" gap={1}>
                    <Typography variant="h6">
                      {getEntryIcon(entry.entry_type)}
                    </Typography>
                    <Box>
                      <Typography variant="body1">
                        {entry.entry_type.replace(/_/g, ' ').toUpperCase()}
                      </Typography>
                      <Box display="flex" gap={1}>
                        <Typography variant="caption" color="text.secondary">
                          {format(new Date(entry.timestamp), 'HH:mm:ss.SSS')}
                        </Typography>
                        {entry.brain_name && (
                          <Chip label={entry.brain_name} size="small" />
                        )}
                      </Box>
                    </Box>
                  </Box>
                  <IconButton size="small">
                    {expandedEntries.has(index) ? <ExpandLessIcon /> : <ExpandMoreIcon />}
                  </IconButton>
                </Box>

                <Collapse in={expandedEntries.has(index)}>
                  <Box mt={2}>
                    {renderEntryContent(entry)}
                  </Box>
                </Collapse>
              </Paper>
            );
            })}
          </Box>
        </TabPanel>

        <TabPanel value={tabValue} index={1}>
          <Box sx={{ display: 'flex', flex: 1, overflow: 'hidden', maxWidth: '100%' }}>
            <Box sx={{ flex: 1, overflow: 'hidden', maxWidth: '100%', width: 0 }}>
              <HierarchicalTimeline
                entries={filteredEntries}
                onEntrySelect={handleTimelineEntrySelect}
                onEntryPreview={handleTimelineEntryPreview}
                selectedEntryIndex={selectedEntryIndex ?? undefined}
              />
            </Box>
            {previewEntry && (
              <Box sx={{ width: '400px', borderLeft: 1, borderColor: 'divider', p: 2 }}>
                <Typography variant="subtitle1" gutterBottom>
                  Preview: {previewEntry.entry.entry_type.replace(/_/g, ' ').toUpperCase()}
                </Typography>
                <Typography variant="caption" color="text.secondary" display="block" sx={{ mb: 2 }}>
                  {format(new Date(previewEntry.entry.timestamp), 'HH:mm:ss.SSS')}
                  {previewEntry.entry.brain_name && ` • ${previewEntry.entry.brain_name}`}
                </Typography>
                <Box sx={{ maxHeight: '400px', overflow: 'auto' }}>
                  {renderEntryContent(previewEntry.entry)}
                </Box>
              </Box>
            )}
          </Box>
        </TabPanel>

        <TabPanel value={tabValue} index={2}>
          <Box p={2}>
            {summary ? (
              <Paper sx={{ p: 2, bgcolor: 'background.default', maxHeight: 600, overflow: 'auto' }}>
                <Typography
                  component="pre"
                  sx={{
                    fontFamily: 'monospace',
                    fontSize: '0.875rem',
                    whiteSpace: 'pre-wrap',
                    wordBreak: 'break-word',
                  }}
                >
                  {JSON.stringify(cleanupJsonForDisplay(summary), null, 2)}
                </Typography>
              </Paper>
            ) : (
              <Typography>No summary available</Typography>
            )}
          </Box>
        </TabPanel>

        <TabPanel value={tabValue} index={3}>
          <Box p={2}>
            <Paper sx={{ p: 2, bgcolor: 'background.default', maxHeight: 600, overflow: 'auto' }}>
              <Typography
                component="pre"
                sx={{
                  fontFamily: 'monospace',
                  fontSize: '0.875rem',
                  whiteSpace: 'pre-wrap',
                  wordBreak: 'break-word',
                }}
              >
                {JSON.stringify(cleanupJsonForDisplay(entries), null, 2)}
              </Typography>
            </Paper>
          </Box>
        </TabPanel>
      </Box>

      {/* Detailed Entry View Dialog */}
      <DetailedEntryView
        entry={detailedEntry}
        open={detailedEntry !== null}
        onClose={() => setDetailedEntry(null)}
      />
    </Paper>
  );
};
