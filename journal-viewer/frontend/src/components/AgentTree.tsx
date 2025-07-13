import React, { useState } from 'react';
import { TreeView } from '@mui/x-tree-view/TreeView';
import { TreeItem } from '@mui/x-tree-view/TreeItem';
import ExpandMoreIcon from '@mui/icons-material/ExpandMore';
import ChevronRightIcon from '@mui/icons-material/ChevronRight';
import ChevronLeftIcon from '@mui/icons-material/ChevronLeft';
import PersonIcon from '@mui/icons-material/Person';
import FolderIcon from '@mui/icons-material/Folder';
import DescriptionIcon from '@mui/icons-material/Description';
import DeleteIcon from '@mui/icons-material/Delete';
import { Box, Typography, Chip, IconButton, Tooltip } from '@mui/material';
import axios from 'axios';
import { format } from 'date-fns';
import { AgentSummary, JournalFile } from '../App';

interface AgentTreeProps {
  agents: AgentSummary[];
  onSelectJournal: (journal: JournalFile) => void;
  selectedJournal: JournalFile | null;
  collapsed: boolean;
  onToggleCollapsed: (collapsed: boolean) => void;
  onReload?: () => void;
}

export const AgentTree: React.FC<AgentTreeProps> = ({
  agents,
  onSelectJournal,
  selectedJournal,
  collapsed,
  onToggleCollapsed,
  onReload
}) => {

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

  const handleDeleteSession = async (session: JournalFile, event: React.MouseEvent) => {
    event.stopPropagation(); // Prevent tree item selection

    if (!window.confirm(`Delete session ${session.session_id}? This cannot be undone.`)) {
      return;
    }

    try {
      await axios.delete(`/api/journal/${encodeURIComponent(session.file_path)}`);

      // If the deleted session was selected, clear the selection
      if (selectedJournal && selectedJournal.file_path === session.file_path) {
        onSelectJournal(null as any);
      }

      onReload?.(); // Reload the agent list
    } catch (error) {
      console.error('Failed to delete session:', error);
      alert('Failed to delete session. Please try again.');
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
        <IconButton
          size="small"
          onClick={() => onToggleCollapsed(true)}
          title="Collapse sidebar"
        >
          <ChevronLeftIcon />
        </IconButton>
      </Box>

      <Box sx={{ p: 1 }}>
          <TreeView
        defaultCollapseIcon={<ExpandMoreIcon />}
        defaultExpandIcon={<ChevronRightIcon />}
        onNodeSelect={handleSelect}
        selected={selectedJournal ? `${selectedJournal.project_id}:${selectedJournal.agent_id}:${selectedJournal.session_id}` : ''}
        sx={{ flexGrow: 1, overflowY: 'auto' }}
      >
        {agents.map((agent) => (
          <Box key={`${agent.project_id}:${agent.agent_id}`}>
            <Box sx={{ display: 'flex', alignItems: 'center', py: 1, px: 1, bgcolor: 'rgba(255,255,255,0.05)' }}>
              <PersonIcon sx={{ mr: 1, fontSize: 18 }} />
              <Typography variant="body2" sx={{ fontWeight: 'bold' }}>
                {agent.agent_email || agent.agent_id}
              </Typography>
              {agent.agent_type && (
                <Chip label={agent.agent_type} size="small" sx={{ ml: 1 }} />
              )}
            </Box>
            {agent.sessions.map((session) => (
              <TreeItem
                key={`${agent.project_id}:${agent.agent_id}:${session.session_id}`}
                nodeId={`${agent.project_id}:${agent.agent_id}:${session.session_id}`}
                label={
                  <Box sx={{
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'space-between',
                    py: 0.5,
                    pr: 1,
                    width: '100%',
                    minWidth: 0
                  }}>
                    <Box sx={{ display: 'flex', alignItems: 'center', flex: 1, minWidth: 0 }}>
                      <DescriptionIcon sx={{ mr: 1, fontSize: 16, flexShrink: 0 }} />
                      <Box sx={{ minWidth: 0, flex: 1 }}>
                        <Typography variant="body2" sx={{ wordBreak: 'break-all' }}>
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
                    <Box sx={{ flexShrink: 0, ml: 1 }}>
                      <Tooltip title="Delete session">
                        <IconButton
                          size="small"
                          onClick={(e) => handleDeleteSession(session, e)}
                          sx={{
                            color: 'error.main',
                            opacity: 0.7,
                            '&:hover': {
                              opacity: 1,
                              backgroundColor: 'rgba(211, 47, 47, 0.1)'
                            }
                          }}
                        >
                          <DeleteIcon fontSize="small" />
                        </IconButton>
                      </Tooltip>
                    </Box>
                  </Box>
                }
              />
            ))}
          </Box>
        ))}
          </TreeView>
        </Box>
    </Box>
  );
};
