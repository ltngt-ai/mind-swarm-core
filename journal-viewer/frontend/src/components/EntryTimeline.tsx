import React, { useRef } from 'react';
import { Box, Typography, Paper, Chip, IconButton, Stack, Tooltip } from '@mui/material';
import { KeyboardArrowLeft, KeyboardArrowRight } from '@mui/icons-material';
import { format } from 'date-fns';
import { JournalEntry } from '../App';

interface EntryTimelineProps {
  entries: JournalEntry[];
  onEntrySelect?: (entry: JournalEntry, index: number) => void;
  onEntryPreview?: (entry: JournalEntry, index: number) => void;
  selectedEntryIndex?: number;
}

export const EntryTimeline: React.FC<EntryTimelineProps> = ({
  entries,
  onEntrySelect,
  onEntryPreview,
  selectedEntryIndex
}) => {
  const clickTimeoutRef = useRef<NodeJS.Timeout | null>(null);
  const timelineRef = useRef<HTMLDivElement>(null);

  const scrollTimeline = (direction: 'left' | 'right') => {
    if (timelineRef.current) {
      const scrollAmount = 300;
      timelineRef.current.scrollBy({
        left: direction === 'left' ? -scrollAmount : scrollAmount,
        behavior: 'smooth'
      });
    }
  };
  const getEntryColor = (type: string) => {
    const colorMap: Record<string, string> = {
      'brain_activation': '#2196f3',
      'tool_execution': '#ff9800',
      'llm_call': '#9c27b0',
      'error': '#f44336',
      'brain_decision': '#4caf50',
      'message_received': '#ff5722',
      'module_execution': '#607d8b',
      'session_metadata': '#795548',
      'brain_transition': '#e91e63',
    };
    return colorMap[type] || '#757575';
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
      'module_execution': '⚙️',
      'session_metadata': 'ℹ️',
      'brain_transition': '🔄',
    };
    return icons[type] || '📄';
  };

  const getEntrySummary = (entry: JournalEntry): string => {
    switch (entry.entry_type) {
      case 'brain_activation':
        return `Activated: ${entry.data.message || 'No message'}`;
      case 'tool_execution':
        return `Tool: ${entry.data.tool_name} ${entry.data.success ? '✓' : '✗'}`;
      case 'llm_call':
        return `Model: ${entry.data.model} (${entry.data.tokens_used?.total || 0} tokens)`;
      case 'brain_decision':
        return `Decision: ${entry.data.decision} → ${entry.data.next_brain || 'continue'}`;
      case 'error':
        return `Error: ${entry.data.error_message}`;
      case 'message_received':
        return `From: ${entry.data.from_agent} - ${entry.data.subject}`;
      case 'agent_thought':
        return `${entry.data.thought_type}: ${entry.data.content?.substring(0, 50)}...`;
      case 'module_execution':
        return `${entry.data.module_name} (${entry.data.phase})`;
      case 'session_metadata':
        return `Agent: ${entry.data.agent_id}`;
      default:
        return entry.entry_type.replace(/_/g, ' ');
    }
  };

  const handleEntryClick = (entry: JournalEntry, index: number) => {
    // Clear any existing timeout
    if (clickTimeoutRef.current) {
      clearTimeout(clickTimeoutRef.current);
      clickTimeoutRef.current = null;
    }

    // Delay the preview to allow for double-click
    clickTimeoutRef.current = setTimeout(() => {
      if (onEntryPreview) {
        onEntryPreview(entry, index);
      }
      clickTimeoutRef.current = null;
    }, 250);
  };

  const handleEntryDoubleClick = (entry: JournalEntry, index: number) => {
    // Clear the single-click timeout
    if (clickTimeoutRef.current) {
      clearTimeout(clickTimeoutRef.current);
      clickTimeoutRef.current = null;
    }

    if (onEntrySelect) {
      onEntrySelect(entry, index);
    }
  };

  return (
    <Box sx={{ height: '100%', display: 'flex', flexDirection: 'column' }}>
      <Stack direction="row" justifyContent="space-between" alignItems="center" sx={{ p: 2, pb: 1 }}>
        <Typography variant="h6">
          Execution Timeline ({entries.length} entries)
        </Typography>
        <Stack direction="row" spacing={1}>
          <Tooltip title="Scroll left">
            <IconButton size="small" onClick={() => scrollTimeline('left')}>
              <KeyboardArrowLeft />
            </IconButton>
          </Tooltip>
          <Tooltip title="Scroll right">
            <IconButton size="small" onClick={() => scrollTimeline('right')}>
              <KeyboardArrowRight />
            </IconButton>
          </Tooltip>
        </Stack>
      </Stack>

      {/* Horizontal Timeline */}
      <Box
        ref={timelineRef}
        sx={{
          height: '400px',
          overflowX: 'auto',
          overflowY: 'hidden',
          mx: 2,
          mb: 2,
          '&::-webkit-scrollbar': {
            height: '8px',
          },
          '&::-webkit-scrollbar-track': {
            backgroundColor: 'rgba(255,255,255,0.1)',
          },
          '&::-webkit-scrollbar-thumb': {
            backgroundColor: 'rgba(255,255,255,0.4)',
            borderRadius: '4px',
          },
          '&::-webkit-scrollbar-thumb:hover': {
            backgroundColor: 'rgba(255,255,255,0.6)',
          }
        }}
      >
        <Box
          sx={{
            display: 'flex',
            alignItems: 'flex-end',
            minWidth: `${entries.length * 120 + 200}px`,
            width: `${entries.length * 120 + 200}px`, // Force actual width, not just min
            height: '300px',
            position: 'relative',
            pb: 4
          }}
        >
          {/* Timeline line */}
          <Box
            sx={{
              position: 'absolute',
              bottom: '60px',
              left: 0,
              right: 0,
              height: '2px',
              bgcolor: 'divider'
            }}
          />

          {entries.map((entry, index) => {
            const isSelected = selectedEntryIndex === index;
            return (
              <Box
                key={index}
                sx={{
                  display: 'flex',
                  flexDirection: 'column',
                  alignItems: 'center',
                  minWidth: '120px',
                  cursor: 'pointer',
                  transition: 'all 0.2s ease',
                  '&:hover': {
                    transform: 'scale(1.05)',
                  }
                }}
                onClick={() => handleEntryClick(entry, index)}
                onDoubleClick={() => handleEntryDoubleClick(entry, index)}
              >
                {/* Entry content */}
                <Paper
                  elevation={isSelected ? 8 : 2}
                  sx={{
                    p: 1,
                    mb: 1,
                    minHeight: '120px',
                    width: '100px',
                    display: 'flex',
                    flexDirection: 'column',
                    alignItems: 'center',
                    justifyContent: 'center',
                    border: isSelected ? '2px solid' : 'none',
                    borderColor: isSelected ? 'primary.main' : 'transparent',
                    bgcolor: isSelected ? 'action.selected' : 'background.paper',
                    '&:hover': {
                      elevation: 4,
                      bgcolor: 'action.hover'
                    }
                  }}
                >
                  <Typography variant="h6" sx={{ mb: 0.5 }}>
                    {getEntryIcon(entry.entry_type)}
                  </Typography>
                  <Typography
                    variant="caption"
                    sx={{
                      textAlign: 'center',
                      fontSize: '0.7rem',
                      lineHeight: 1.2,
                      color: 'text.secondary'
                    }}
                  >
                    {entry.entry_type.replace(/_/g, ' ').toUpperCase()}
                  </Typography>
                  {entry.brain_name && (
                    <Chip
                      label={entry.brain_name}
                      size="small"
                      sx={{
                        mt: 0.5,
                        fontSize: '0.6rem',
                        height: '16px',
                        '& .MuiChip-label': {
                          px: 0.5
                        }
                      }}
                    />
                  )}
                </Paper>

                {/* Timeline dot */}
                <Box
                  sx={{
                    width: '12px',
                    height: '12px',
                    borderRadius: '50%',
                    bgcolor: getEntryColor(entry.entry_type),
                    border: '2px solid',
                    borderColor: 'background.paper',
                    mb: 1,
                    zIndex: 1
                  }}
                />

                {/* Timestamp */}
                <Typography
                  variant="caption"
                  sx={{
                    textAlign: 'center',
                    fontSize: '0.65rem',
                    color: 'text.secondary',
                    transform: 'rotate(-45deg)',
                    transformOrigin: 'center',
                    whiteSpace: 'nowrap'
                  }}
                >
                  {format(new Date(entry.timestamp), 'HH:mm:ss')}
                </Typography>
              </Box>
            );
          })}
        </Box>
      </Box>

      {/* Instructions */}
      <Typography variant="caption" color="text.secondary" sx={{ textAlign: 'center', mt: 1 }}>
        Single click to preview • Double click to view details
      </Typography>
    </Box>
  );
};
