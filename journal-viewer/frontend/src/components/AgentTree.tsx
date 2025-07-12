import React, { useState } from 'react';
import { TreeView } from '@mui/x-tree-view/TreeView';
import { TreeItem } from '@mui/x-tree-view/TreeItem';
import ExpandMoreIcon from '@mui/icons-material/ExpandMore';
import ChevronRightIcon from '@mui/icons-material/ChevronRight';
import ChevronLeftIcon from '@mui/icons-material/ChevronLeft';
import PersonIcon from '@mui/icons-material/Person';
import FolderIcon from '@mui/icons-material/Folder';
import DescriptionIcon from '@mui/icons-material/Description';
import { Box, Typography, Chip, IconButton, Collapse } from '@mui/material';
import { format } from 'date-fns';
import { AgentSummary, JournalFile } from '../App';

interface AgentTreeProps {
  agents: AgentSummary[];
  onSelectJournal: (journal: JournalFile) => void;
  selectedJournal: JournalFile | null;
  collapsed: boolean;
  onToggleCollapsed: (collapsed: boolean) => void;
}

export const AgentTree: React.FC<AgentTreeProps> = ({
  agents,
  onSelectJournal,
  selectedJournal,
  collapsed,
  onToggleCollapsed
}) => {
  const [localCollapsed, setLocalCollapsed] = useState(false);

  const handleSelect = (event: React.SyntheticEvent, nodeId: string) => {
    // Check if it's a journal file selection
    const parts = nodeId.split(':');
    if (parts.length === 3) {
      const [projectId, agentId, sessionId] = parts;

      // Find the journal
      for (const agent of agents) {
        if (agent.project_id === projectId && agent.agent_id === agentId) {
          const journal = agent.sessions.find(s => s.session_id === sessionId);
          if (journal) {
            onSelectJournal(journal);
            break;
          }
        }
      }
    }
  };

  const formatTime = (dateStr?: string) => {
    if (!dateStr) return 'N/A';
    try {
      return format(new Date(dateStr), 'MMM dd HH:mm:ss');
    } catch {
      return 'N/A';
    }
  };

  // When sidebar is collapsed, show just the toggle button
  if (collapsed) {
    return (
      <Box
        sx={{
          display: 'flex',
          flexDirection: 'column',
          alignItems: 'center',
          p: 1,
          height: '100%'
        }}
      >
        <IconButton
          onClick={() => onToggleCollapsed(false)}
          title="Expand agent sessions"
          sx={{ mb: 1 }}
        >
          <PersonIcon />
        </IconButton>
        {agents.length > 0 && (
          <Typography
            variant="caption"
            sx={{
              transform: 'rotate(90deg)',
              transformOrigin: 'center',
              fontSize: '0.6rem',
              color: 'text.secondary'
            }}
          >
            {agents.length}
          </Typography>
        )}
      </Box>
    );
  }

  return (
    <Box>
      <Box
        sx={{
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          p: 1,
          bgcolor: 'background.paper',
          borderBottom: 1,
          borderColor: 'divider'
        }}
      >
        <Typography variant="subtitle1" sx={{ fontWeight: 'bold' }}>
          Agent Sessions ({agents.length})
        </Typography>
        <Box>
          <IconButton
            size="small"
            onClick={() => setLocalCollapsed(!localCollapsed)}
            title={localCollapsed ? 'Expand sessions' : 'Collapse sessions'}
          >
            {localCollapsed ? <ChevronRightIcon /> : <ExpandMoreIcon />}
          </IconButton>
          <IconButton
            size="small"
            onClick={() => onToggleCollapsed(true)}
            title="Collapse sidebar"
          >
            <ChevronLeftIcon />
          </IconButton>
        </Box>
      </Box>

      <Collapse in={!localCollapsed}>
        <Box sx={{ p: 1 }}>
          <TreeView
        defaultCollapseIcon={<ExpandMoreIcon />}
        defaultExpandIcon={<ChevronRightIcon />}
        onNodeSelect={handleSelect}
        selected={selectedJournal ? `${selectedJournal.project_id}:${selectedJournal.agent_id}:${selectedJournal.session_id}` : ''}
        sx={{ flexGrow: 1, overflowY: 'auto' }}
      >
        {agents.map((agent) => (
          <TreeItem
            key={`${agent.project_id}:${agent.agent_id}`}
            nodeId={`${agent.project_id}:${agent.agent_id}`}
            label={
              <Box sx={{ display: 'flex', alignItems: 'center', py: 0.5 }}>
                <PersonIcon sx={{ mr: 1, fontSize: 18 }} />
                <Box sx={{ flexGrow: 1 }}>
                  <Typography variant="body2" sx={{ fontWeight: 'bold' }}>
                    {agent.agent_email || agent.agent_id}
                  </Typography>
                  <Box sx={{ display: 'flex', gap: 0.5, mt: 0.5 }}>
                    {agent.agent_type && (
                      <Chip label={agent.agent_type} size="small" />
                    )}
                    <Chip
                      label={`${agent.session_count} sessions`}
                      size="small"
                      variant="outlined"
                    />
                    <Chip
                      label={`${agent.total_entries} entries`}
                      size="small"
                      variant="outlined"
                    />
                  </Box>
                </Box>
              </Box>
            }
          >
            {agent.sessions.map((session) => (
              <TreeItem
                key={`${agent.project_id}:${agent.agent_id}:${session.session_id}`}
                nodeId={`${agent.project_id}:${agent.agent_id}:${session.session_id}`}
                label={
                  <Box sx={{ display: 'flex', alignItems: 'center', py: 0.5 }}>
                    <DescriptionIcon sx={{ mr: 1, fontSize: 16 }} />
                    <Box>
                      <Typography variant="body2">
                        Session {session.session_id}
                      </Typography>
                      <Typography variant="caption" color="text.secondary">
                        {formatTime(session.start_time)} - {formatTime(session.end_time)}
                      </Typography>
                      <Typography variant="caption" color="text.secondary" sx={{ ml: 1 }}>
                        ({session.entry_count} entries)
                      </Typography>
                    </Box>
                  </Box>
                }
              />
            ))}
          </TreeItem>
        ))}
          </TreeView>
        </Box>
      </Collapse>
    </Box>
  );
};
