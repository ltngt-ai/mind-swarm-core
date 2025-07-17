import React, { useState, useMemo, useRef } from 'react';
import {
  Box,
  Typography,
  Paper,
  Chip,
  IconButton,
  Collapse,
  Stack,
  Tooltip
} from '@mui/material';
import {
  ExpandMore,
  ExpandLess,
  ChevronRight,
  KeyboardArrowDown,
  KeyboardArrowRight,
  KeyboardArrowLeft
} from '@mui/icons-material';
import { format } from 'date-fns';
import { JournalEntry } from '../App';

// Debug flag - set to false in production
const DEBUG_LOGGING = false;

// Debug logging helper
const debugLog = (...args: any[]) => {
  if (DEBUG_LOGGING) {
    console.log(...args);
  }
};

interface ModuleNode {
  startEntry: JournalEntry;
  endEntry?: JournalEntry;
  startIndex: number;
  endIndex?: number;
  children: ModuleNode[];
  llmCalls: Array<{ entry: JournalEntry; index: number }>;
  toolCalls: Array<{ entry: JournalEntry; index: number }>;
  depth: number;
}

interface HierarchicalTimelineProps {
  entries: JournalEntry[];
  onEntrySelect?: (entry: JournalEntry, index: number) => void;
  onEntryPreview?: (entry: JournalEntry, index: number) => void;
  selectedEntryIndex?: number;
}

export const HierarchicalTimeline: React.FC<HierarchicalTimelineProps> = ({
  entries,
  onEntrySelect,
  onEntryPreview,
  selectedEntryIndex
}) => {
  const [expandedModules, setExpandedModules] = useState<Set<string>>(new Set());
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

  // Build hierarchical structure from the raw hierarchical journal data
  const moduleTree = useMemo(() => {
    const roots: ModuleNode[] = [];

    // Find the hierarchical journal entry
    const hierarchicalEntry = entries.find(e => e.entry_type === 'hierarchical_journal');
    if (!hierarchicalEntry) {
      debugLog('No hierarchical journal entry found in entries');
      return roots;
    }

    const journalData = hierarchicalEntry.data;
    debugLog('=== HIERARCHICAL JOURNAL DATA ===');
    debugLog('Total executions in journal data:', journalData.executions?.length || 0);
    if (journalData.executions) {
      journalData.executions.forEach((exec: any, idx: number) => {
        debugLog(`Execution ${idx}: ${exec.module_name} (${exec.brain_name}) - timestamp: ${exec.timestamp}`);
      });
    }

    // Process execution maintaining hierarchy but with proper LLM/tool calls
    const processExecution = (execution: any, depth: number = 0, executionIndex?: number): ModuleNode => {
      const node: ModuleNode = {
        startEntry: {
          timestamp: new Date(execution.timestamp),
          entry_type: 'module_execution',
          brain_name: execution.brain_name,
          data: {
            ...execution,
            _debugExecutionIndex: executionIndex // Add debug index
          }
        } as any,
        startIndex: executionIndex ?? 0,
        children: [],
        llmCalls: [],
        toolCalls: [],
        depth
      };

      // Add LLM calls from this execution
      if (execution.llm_calls) {
        execution.llm_calls.forEach((llmCall: any, idx: number) => {
          node.llmCalls.push({
            entry: {
              timestamp: new Date(llmCall.timestamp || execution.timestamp),
              entry_type: 'llm_call',
              brain_name: execution.brain_name,
              data: {
                ...llmCall,
                module_context: execution.module_name
              }
            } as any,
            index: idx
          });
        });
      }

      // Add tool calls from this execution
      if (execution.tools_called_full) {
        debugLog(`Execution ${execution.module_name} has ${execution.tools_called_full.length} full tool calls`);
        execution.tools_called_full.forEach((toolCall: any, idx: number) => {
          node.toolCalls.push({
            entry: {
              timestamp: new Date(toolCall.timestamp || execution.timestamp),
              entry_type: 'tool_execution',
              brain_name: execution.brain_name,
              data: {
                ...toolCall,
                module_context: execution.module_name
              }
            } as any,
            index: idx
          });
        });
      } else if (execution.tools_called) {
        debugLog(`Execution ${execution.module_name} has ${execution.tools_called.length} tool calls (simple format)`);
        execution.tools_called.forEach((toolCall: any, idx: number) => {
          node.toolCalls.push({
            entry: {
              timestamp: new Date(toolCall.timestamp || execution.timestamp),
              entry_type: 'tool_execution',
              brain_name: execution.brain_name,
              data: {
                ...toolCall,
                module_context: execution.module_name
              }
            } as any,
            index: idx
          });
        });
      }

      // Recursively process sub-executions
      if (execution.sub_executions) {
        execution.sub_executions.forEach((subExecution: any) => {
          node.children.push(processExecution(subExecution, depth + 1));
        });
      }

      return node;
    };

    // Create a chronological timeline of all events
    const chronologicalEvents: ModuleNode[] = [];

    // Add session start as a node
    if (journalData.start_time) {
      const sessionStartNode: ModuleNode = {
        startEntry: {
          timestamp: new Date(journalData.start_time),
          entry_type: 'session_start',
          brain_name: null,
          data: {
            module_name: 'Session Start',
            phase: 'start',
            agent_id: journalData.agent_id,
            agent_type: journalData.agent_type
          }
        } as any,
        startIndex: -1, // Session start gets special index
        children: [],
        llmCalls: [],
        toolCalls: [],
        depth: 0
      };
      chronologicalEvents.push(sessionStartNode);
    }

    // Process root executions - maintain hierarchy
    if (journalData.executions) {
      debugLog('Processing executions from journal data:', journalData.executions.length);
      journalData.executions.forEach((execution: any, idx: number) => {
        debugLog(`Processing execution ${idx}: ${execution.module_name} (${execution.brain_name})`);
        const processedNode = processExecution(execution, 0, idx);
        chronologicalEvents.push(processedNode);
        debugLog(`Added execution ${idx} to chronological events. Total llm_calls: ${processedNode.llmCalls.length}, tools: ${processedNode.toolCalls.length}`);
      });
      debugLog('Total chronological events after executions:', chronologicalEvents.length);
    }

    // Add state changes as nodes
    if (journalData.state_changes) {
      debugLog('Processing state changes:', journalData.state_changes.length);
    debugLog('State changes data:', journalData.state_changes);
      journalData.state_changes.forEach((stateChange: any, idx: number) => {
        debugLog(`State change ${idx}: ${stateChange.state_type} at ${stateChange.timestamp}`);
        const stateChangeNode: ModuleNode = {
          startEntry: {
            timestamp: new Date(stateChange.timestamp),
            entry_type: 'state_change',
            brain_name: stateChange.brain_name,
            data: {
              module_name: `State Change: ${stateChange.state_type}`,
              phase: 'state_change',
              state_type: stateChange.state_type,
              change_description: stateChange.change_description,
              old_value: stateChange.old_value,
              new_value: stateChange.new_value,
              // Include all original data for preview
              ...stateChange
            }
          } as any,
          startIndex: -100 - idx, // State changes get unique negative indices
          children: [],
          llmCalls: [],
          toolCalls: [],
          depth: 0
        };
        chronologicalEvents.push(stateChangeNode);
      });
    }

    // Add brain decisions as nodes
    if (journalData.brain_decisions) {
      journalData.brain_decisions.forEach((brainDecision: any, idx: number) => {
        const brainDecisionNode: ModuleNode = {
          startEntry: {
            timestamp: new Date(brainDecision.timestamp),
            entry_type: 'brain_decision',
            brain_name: brainDecision.brain_name,
            data: {
              module_name: `Brain Decision: ${brainDecision.decision}`,
              phase: 'brain_decision',
              decision: brainDecision.decision,
              next_brain: brainDecision.next_brain,
              reasoning: brainDecision.reasoning,
              context: brainDecision.context,
              // Include all original data for preview
              ...brainDecision
            }
          } as any,
          startIndex: -200 - idx, // Brain decisions get unique negative indices
          children: [],
          llmCalls: [],
          toolCalls: [],
          depth: 0
        };
        chronologicalEvents.push(brainDecisionNode);
      });
    }

    // Add brain transitions as nodes
    if (journalData.transitions) {
      journalData.transitions.forEach((transition: any, idx: number) => {
        const transitionNode: ModuleNode = {
          startEntry: {
            timestamp: new Date(transition.timestamp),
            entry_type: 'brain_transition',
            brain_name: transition.to_brain,
            data: {
              module_name: `Brain Transition: ${transition.from_brain} → ${transition.to_brain}`,
              phase: 'transition',
              from_brain: transition.from_brain,
              to_brain: transition.to_brain
            }
          } as any,
          startIndex: -300 - idx, // Brain transitions get unique negative indices
          children: [],
          llmCalls: [],
          toolCalls: [],
          depth: 0
        };
        chronologicalEvents.push(transitionNode);
      });
    }

    // Add session end as a node
    if (journalData.end_time) {
      const sessionEndNode: ModuleNode = {
        startEntry: {
          timestamp: new Date(journalData.end_time),
          entry_type: 'session_end',
          brain_name: null,
          data: {
            module_name: 'Session End',
            phase: 'end',
            total_duration_ms: journalData.total_duration_ms
          }
        } as any,
        startIndex: -3, // Session end gets special index
        children: [],
        llmCalls: [],
        toolCalls: [],
        depth: 0
      };
      chronologicalEvents.push(sessionEndNode);
    }

    // Sort all events by timestamp to ensure chronological order
    chronologicalEvents.sort((a, b) => {
      const timeA = new Date(a.startEntry.timestamp).getTime();
      const timeB = new Date(b.startEntry.timestamp).getTime();
      return timeA - timeB;
    });

    // Debug: Check for duplicate timestamps that might cause issues
    const timestampMap = new Map<string, number>();
    chronologicalEvents.forEach((event, idx) => {
      const timestamp = event.startEntry.timestamp.toString();
      if (timestampMap.has(timestamp)) {
        console.warn(`Duplicate timestamp found at indices ${timestampMap.get(timestamp)} and ${idx}: ${timestamp}`);
      }
      timestampMap.set(timestamp, idx);
    });

    // Debug: Log the chronological sequence
    debugLog('Chronological events order:');
    chronologicalEvents.forEach((event, idx) => {
      debugLog(`${idx}: ${event.startEntry.entry_type} (${event.startEntry.brain_name || 'system'}) at ${event.startEntry.timestamp}`);
      if (event.startEntry.data?.module_name) {
        debugLog(`   Module: ${event.startEntry.data.module_name}`);
      }
      if (event.startEntry.data?.name) {
        debugLog(`   Tool: ${event.startEntry.data.name}`);
      }
    });

    debugLog('=== FINAL MODULE TREE ===');
    debugLog('Total events in chronologicalEvents:', chronologicalEvents.length);
    chronologicalEvents.forEach((event, idx) => {
      const type = event.startEntry.entry_type;
      const name = event.startEntry.data?.module_name || type;
      debugLog(`${idx}: ${type} - ${name}`);
    });

    return chronologicalEvents;
  }, [entries]);

  const toggleModule = (moduleKey: string) => {
    setExpandedModules(prev => {
      const newSet = new Set(prev);
      if (newSet.has(moduleKey)) {
        newSet.delete(moduleKey);
      } else {
        newSet.add(moduleKey);
      }
      return newSet;
    });
  };

  const handleModuleClick = (entry: JournalEntry, index: number, moduleKey: string, hasChildren: boolean) => {
    debugLog('Clicked entry data:', entry.data);
    debugLog('Sub-executions in clicked entry:', entry.data.sub_executions?.length || 0);
    // Clear any existing timeout
    if (clickTimeoutRef.current) {
      clearTimeout(clickTimeoutRef.current);
      clickTimeoutRef.current = null;
    }

    // Always toggle expansion if it has children
    if (hasChildren) {
      toggleModule(moduleKey);
    }

    // Delay the preview to allow for double-click
    clickTimeoutRef.current = setTimeout(() => {
      if (onEntryPreview) {
        onEntryPreview(entry, index);
      }
      clickTimeoutRef.current = null;
    }, 250);
  };

  const handleModuleDoubleClick = (entry: JournalEntry, index: number) => {
    // Clear the single-click timeout
    if (clickTimeoutRef.current) {
      clearTimeout(clickTimeoutRef.current);
      clickTimeoutRef.current = null;
    }

    if (onEntrySelect) {
      onEntrySelect(entry, index);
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
      'session_start': '#4caf50',
      'session_end': '#f44336',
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
      'session_start': '▶️',
      'session_end': '⏹️',
    };
    return icons[type] || '📄';
  };

  const renderHorizontalModuleNode = (entry: JournalEntry, index: number) => {
    const moduleName = entry.data.module_name || entry.entry_type || 'unknown';
    const expansionKey = `${moduleName}_${entry.timestamp}_${index}`; // Stable key for expansion state
    const isExpanded = expandedModules.has(expansionKey);
    const isSelected = selectedEntryIndex === index;

    debugLog(`Rendering node: ${entry.entry_type} with moduleName: ${moduleName}`);

    // For non-execution entries (state changes, session events), render a simpler card
    if (entry.entry_type !== 'module_execution') {
      return (
        <Box
          key={`state-${index}-${entry.timestamp}`}
          sx={{
            display: 'flex',
            flexDirection: 'column',
            alignItems: 'center',
            minWidth: '80px', // Smaller width for state changes
            cursor: 'pointer',
            transition: 'all 0.2s ease',
            opacity: 0.7, // Make state changes less prominent
            '&:hover': {
              opacity: 1,
              transform: 'scale(1.05)',
            }
          }}
        >
          <Paper
            elevation={1}
            sx={{
              p: 0.5,
              mb: 1,
              minHeight: '60px',
              width: '70px',
              display: 'flex',
              flexDirection: 'column',
              alignItems: 'center',
              justifyContent: 'center',
              bgcolor: 'action.hover',
            }}
            onClick={() => onEntryPreview?.(entry, index)}
          >
            <Typography variant="h6" sx={{ fontSize: '1.2rem' }}>
              {getEntryIcon(entry.entry_type)}
            </Typography>
            <Typography
              variant="caption"
              sx={{
                fontSize: '0.55rem',
                textAlign: 'center',
                lineHeight: 1.1,
                mt: 0.5
              }}
            >
              {moduleName.replace('State Change: ', '')}
            </Typography>
          </Paper>
        </Box>
      );
    }

    // Use the execution data directly - no global searching!
    // Create a module node from the entry's execution data
    debugLog(`Creating moduleNode for ${moduleName}, sub_executions count:`, entry.data.sub_executions?.length || 0);
    if (entry.data.sub_executions) {
      debugLog(`Sub-execution names for ${moduleName} (debug index: ${entry.data._debugExecutionIndex}):`, entry.data.sub_executions.map((se: any) => se.module_name));
    }
    const moduleNode = {
      startEntry: entry,
      children: (entry.data.sub_executions || []).map((subExec: any) => ({
        startEntry: {
          timestamp: new Date(subExec.timestamp),
          entry_type: 'module_execution',
          brain_name: subExec.brain_name,
          data: subExec
        },
        children: [],
        llmCalls: (subExec.llm_calls || []).map((llmCall: any, idx: number) => ({
          entry: {
            timestamp: new Date(llmCall.timestamp || subExec.timestamp),
            entry_type: 'llm_call',
            brain_name: subExec.brain_name,
            data: {
              ...llmCall,
              module_context: subExec.module_name  // Add the module context
            }
          },
          index: idx
        })),
        toolCalls: (subExec.tools_called || []).map((toolCall: any, idx: number) => ({
          entry: {
            timestamp: new Date(toolCall.timestamp || subExec.timestamp),
            entry_type: 'tool_execution',
            brain_name: subExec.brain_name,
            data: {
              ...toolCall,
              module_context: subExec.module_name  // Add the module context
            }
          },
          index: idx
        })),
        depth: 1
      })),
      llmCalls: (entry.data.llm_calls || []).map((llmCall: any, idx: number) => ({
        entry: {
          timestamp: new Date(llmCall.timestamp || entry.timestamp),
          entry_type: 'llm_call',
          brain_name: entry.brain_name,
          data: {
            ...llmCall,
            module_context: entry.data.module_name  // Add the module context
          }
        },
        index: idx
      })),
      toolCalls: (entry.data.tools_called || []).map((toolCall: any, idx: number) => ({
        entry: {
          timestamp: new Date(toolCall.timestamp || entry.timestamp),
          entry_type: 'tool_execution',
          brain_name: entry.brain_name,
          data: {
            ...toolCall,
            module_context: entry.data.module_name  // Add the module context
          }
        },
        index: idx
      })),
      depth: 0
    };

    const hasChildren = moduleNode && (
      moduleNode.children.length > 0 ||
      moduleNode.llmCalls.length > 0 ||
      moduleNode.toolCalls.length > 0
    );

    return (
      <Box
        key={`module-${index}-${entry.timestamp}-${moduleName}`} // Stable key based on index and data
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
      >
        {/* Main Module Card */}
        <Paper
          elevation={isSelected ? 8 : 4}
          sx={{
            p: 1,
            mb: 1,
            minHeight: '120px',
            width: '110px',
            display: 'flex',
            flexDirection: 'column',
            alignItems: 'center',
            justifyContent: 'center',
            border: isSelected ? '2px solid' : (entry.data.success === false ? '2px solid' : 'none'),
            borderColor: isSelected ? 'primary.main' : (entry.data.success === false ? 'error.main' : 'transparent'),
            bgcolor: isSelected ? 'action.selected' : (entry.data.success === false ? 'error.light' : 'background.paper'),
            borderRadius: 2,
          }}
          onClick={() => handleModuleClick(entry, index, expansionKey, hasChildren || false)}
          onDoubleClick={() => handleModuleDoubleClick(entry, index)}
        >
          <Stack direction="row" spacing={0.5} sx={{ mb: 1 }}>
            <Typography variant="h6">
              {entry.data.success === false ? '❌' : getEntryIcon(entry.entry_type)}
            </Typography>
            {hasChildren && (
              <Typography variant="caption" sx={{ fontSize: '0.8rem' }}>
                {isExpanded ? '▼' : '▶'}
              </Typography>
            )}
          </Stack>

          <Typography
            variant="caption"
            sx={{
              textAlign: 'center',
              fontSize: '0.7rem',
              lineHeight: 1.1,
              fontWeight: 'bold',
              mb: 0.5
            }}
          >
            {moduleName}
            {entry.data?._debugExecutionIndex !== undefined && ` (#${entry.data._debugExecutionIndex})`}
          </Typography>

          {entry.brain_name && (
            <Chip
              label={entry.brain_name}
              size="small"
              sx={{
                fontSize: '0.6rem',
                height: '16px',
                mb: 0.5,
                '& .MuiChip-label': {
                  px: 0.5
                }
              }}
            />
          )}

          {moduleNode && (
            <Stack direction="row" spacing={0.5} sx={{ mt: 0.5 }}>
              {moduleNode.children.length > 0 && (
                <Chip
                  label={`${moduleNode.children.length}⚙️`}
                  size="small"
                  sx={{
                    fontSize: '0.5rem',
                    height: '14px',
                    bgcolor: moduleNode.children.some((child: any) => child.startEntry.data.success === false) ? 'error.light' : 'default',
                    '& .MuiChip-label': {
                      px: 0.3
                    }
                  }}
                />
              )}
              {moduleNode.llmCalls.length > 0 && (
                <Chip
                  label={`${moduleNode.llmCalls.length}🤖`}
                  size="small"
                  sx={{
                    fontSize: '0.5rem',
                    height: '14px',
                    '& .MuiChip-label': {
                      px: 0.3
                    }
                  }}
                />
              )}
              {moduleNode.toolCalls.length > 0 && (
                <Chip
                  label={`${moduleNode.toolCalls.length}🔧`}
                  size="small"
                  sx={{
                    fontSize: '0.5rem',
                    height: '14px',
                    '& .MuiChip-label': {
                      px: 0.3
                    }
                  }}
                />
              )}
            </Stack>
          )}
        </Paper>

        {/* Expanded Content Below */}
        {isExpanded && moduleNode && (
          <Box sx={{ mb: 1, display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 0.5 }}>
            {/* LLM Calls */}
            {moduleNode.llmCalls.map(({ entry: llmEntry, index: llmIndex }: any) => (
              <Paper
                key={`llm-${index}-${llmIndex}-${llmEntry.timestamp}`}
                elevation={1}
                sx={{
                  p: 0.5,
                  width: '100px',
                  display: 'flex',
                  flexDirection: 'column',
                  alignItems: 'center',
                  cursor: 'pointer',
                  border: selectedEntryIndex === llmIndex ? '1px solid' : 'none',
                  borderColor: selectedEntryIndex === llmIndex ? 'primary.main' : 'transparent',
                  bgcolor: selectedEntryIndex === llmIndex ? 'action.selected' : 'rgba(156, 39, 176, 0.1)',
                  '&:hover': {
                    bgcolor: 'action.hover'
                  }
                }}
                onClick={(e) => {
                  e.stopPropagation();
                  debugLog('LLM call clicked:', llmEntry.data);
                  debugLog('LLM call module_context:', llmEntry.data.module_context);
                  onEntrySelect?.(llmEntry, llmIndex);
                }}
              >
                <Typography variant="caption" sx={{ fontSize: '0.6rem' }}>
                  🤖 {llmEntry.data.model || 'LLM'}
                </Typography>
                {llmEntry.data.tokens_used && (
                  <Typography variant="caption" sx={{ fontSize: '0.5rem', color: 'text.secondary' }}>
                    {llmEntry.data.tokens_used.total || 0}t
                  </Typography>
                )}
              </Paper>
            ))}

            {/* Tool Calls */}
            {moduleNode.toolCalls.map(({ entry: toolEntry, index: toolIndex }: any) => (
              <Paper
                key={`tool-${index}-${toolIndex}-${toolEntry.timestamp}`}
                elevation={1}
                sx={{
                  p: 0.5,
                  width: '100px',
                  display: 'flex',
                  flexDirection: 'column',
                  alignItems: 'center',
                  cursor: 'pointer',
                  border: selectedEntryIndex === toolIndex ? '1px solid' : 'none',
                  borderColor: selectedEntryIndex === toolIndex ? 'primary.main' : 'transparent',
                  bgcolor: selectedEntryIndex === toolIndex ? 'action.selected' : 'rgba(255, 152, 0, 0.1)',
                  '&:hover': {
                    bgcolor: 'action.hover'
                  }
                }}
                onClick={(e) => {
                  e.stopPropagation();
                  onEntrySelect?.(toolEntry, toolIndex);
                }}
              >
                <Typography variant="caption" sx={{ fontSize: '0.6rem' }}>
                  🔧 {toolEntry.data.name || toolEntry.data.tool_name || 'Tool'}
                </Typography>
                <Typography
                  variant="caption"
                  sx={{
                    fontSize: '0.5rem',
                    color: toolEntry.data.success ? 'success.main' : 'error.main'
                  }}
                >
                  {toolEntry.data.success ? '✓' : '✗'}
                </Typography>
              </Paper>
            ))}

            {/* Child Modules */}
            {moduleNode.children.map((child: any, childIdx: number) => {
              const childKey = `${child.startEntry.data.module_name}_${child.startIndex}`;
              const isChildExpanded = expandedModules.has(childKey);
              const hasChildContent = child.llmCalls.length > 0 || child.toolCalls.length > 0;

              return (
                <Box key={`child-${index}-${childIdx}-${child.startEntry.timestamp}`} sx={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 0.5 }}>
                  <Paper
                    elevation={1}
                    sx={{
                      p: 0.5,
                      width: '100px',
                      display: 'flex',
                      flexDirection: 'column',
                      alignItems: 'center',
                      cursor: 'pointer',
                      border: selectedEntryIndex === child.startIndex ? '1px solid' : (child.startEntry.data.success === false ? '1px solid' : 'none'),
                      borderColor: selectedEntryIndex === child.startIndex ? 'primary.main' : (child.startEntry.data.success === false ? 'error.main' : 'transparent'),
                      bgcolor: selectedEntryIndex === child.startIndex ? 'action.selected' : (child.startEntry.data.success === false ? 'error.light' : 'rgba(96, 125, 139, 0.1)'),
                      '&:hover': {
                        bgcolor: 'action.hover'
                      }
                    }}
                    onClick={(e) => {
                      e.stopPropagation();
                      if (hasChildContent) {
                        // Single click expands/collapses if it has content
                        toggleModule(childKey);
                      } else {
                        // No content, just show details
                        onEntrySelect?.(child.startEntry, child.startIndex);
                      }
                    }}
                    onDoubleClick={(e) => {
                      e.stopPropagation();
                      // Double click always shows details
                      onEntrySelect?.(child.startEntry, child.startIndex);
                    }}
                  >
                    <Typography variant="caption" sx={{ fontSize: '0.6rem' }}>
                      {child.startEntry.data.success === false ? '❌' : '⚙️'} {child.startEntry.data.module_name}
                      {hasChildContent && (isChildExpanded ? ' ▼' : ' ▶')}
                    </Typography>
                    {hasChildContent && (
                      <Typography variant="caption" sx={{ fontSize: '0.5rem', color: 'text.secondary' }}>
                        {child.llmCalls.length > 0 && `${child.llmCalls.length}🤖`}
                        {child.toolCalls.length > 0 && `${child.toolCalls.length}🔧`}
                      </Typography>
                    )}
                  </Paper>

                  {/* Child's LLM and tool calls when expanded */}
                  {isChildExpanded && hasChildContent && (
                    <Box sx={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 0.5 }}>
                      {/* Child's LLM Calls */}
                      {child.llmCalls.map(({ entry: llmEntry, index: llmIndex }: any) => (
                        <Paper
                          key={`child-llm-${childIdx}-${llmIndex}-${llmEntry.timestamp}`}
                          elevation={1}
                          sx={{
                            p: 0.5,
                            width: '90px',
                            display: 'flex',
                            flexDirection: 'column',
                            alignItems: 'center',
                            cursor: 'pointer',
                            bgcolor: 'rgba(156, 39, 176, 0.1)',
                            '&:hover': {
                              bgcolor: 'action.hover'
                            }
                          }}
                          onClick={(e) => {
                            e.stopPropagation();
                            debugLog('Child LLM call clicked:', llmEntry.data);
                            debugLog('Child LLM call module_context:', llmEntry.data.module_context);
                            onEntrySelect?.(llmEntry, llmIndex);
                          }}
                        >
                          <Typography variant="caption" sx={{ fontSize: '0.5rem' }}>
                            🤖 {llmEntry.data.model?.split('/').pop() || 'LLM'}
                          </Typography>
                        </Paper>
                      ))}

                      {/* Child's Tool Calls */}
                      {child.toolCalls.map(({ entry: toolEntry, index: toolIndex }: any) => (
                        <Paper
                          key={`child-tool-${childIdx}-${toolIndex}-${toolEntry.timestamp}`}
                          elevation={1}
                          sx={{
                            p: 0.5,
                            width: '90px',
                            display: 'flex',
                            flexDirection: 'column',
                            alignItems: 'center',
                            cursor: 'pointer',
                            bgcolor: 'rgba(255, 152, 0, 0.1)',
                            '&:hover': {
                              bgcolor: 'action.hover'
                            }
                          }}
                          onClick={(e) => {
                            e.stopPropagation();
                            onEntrySelect?.(toolEntry, toolIndex);
                          }}
                        >
                          <Typography variant="caption" sx={{ fontSize: '0.5rem' }}>
                            🔧 {toolEntry.data.name || toolEntry.data.tool_name || 'Tool'}
                          </Typography>
                        </Paper>
                      ))}
                    </Box>
                  )}
                </Box>
              );
            })}
          </Box>
        )}

        {/* Timeline dot */}
        <Box
          sx={{
            width: '12px',
            height: '12px',
            borderRadius: '50%',
            bgcolor: getEntryColor ? getEntryColor('module_execution') : '#607d8b',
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
  };

  const renderModuleNode = (node: ModuleNode, parentKey: string = '') => {
    const moduleKey = `${parentKey}_${node.startEntry.data.module_name}_${node.startIndex}`;
    const isExpanded = expandedModules.has(moduleKey);
    const hasChildren = node.children.length > 0 || node.llmCalls.length > 0 || node.toolCalls.length > 0;
    const duration = node.endEntry ? node.startEntry.data.duration_ms || 0 : 0;

    return (
      <Box key={`vnode-${parentKey}-${node.startIndex}`} sx={{ mb: 1 }}>
        <Paper
          elevation={2}
          sx={{
            p: 1.5,
            ml: node.depth * 3,
            border: selectedEntryIndex === node.startIndex ? '2px solid' : 'none',
            borderColor: selectedEntryIndex === node.startIndex ? 'primary.main' : 'transparent',
            bgcolor: selectedEntryIndex === node.startIndex ? 'action.selected' : 'background.paper',
            cursor: 'pointer',
            '&:hover': {
              bgcolor: 'action.hover'
            }
          }}
        >
          <Stack direction="row" alignItems="center" spacing={1}>
            {hasChildren && (
              <IconButton
                size="small"
                onClick={(e) => {
                  e.stopPropagation();
                  toggleModule(moduleKey);
                }}
              >
                {isExpanded ? <KeyboardArrowDown /> : <KeyboardArrowRight />}
              </IconButton>
            )}
            {!hasChildren && <Box sx={{ width: 32 }} />}

            <Typography variant="h6">{getEntryIcon('module_execution')}</Typography>

            <Box sx={{ flex: 1 }}>
              <Typography variant="subtitle2" fontWeight="bold">
                {node.startEntry.data.module_name}
              </Typography>
              <Stack direction="row" spacing={1} sx={{ mt: 0.5 }}>
                {node.startEntry.brain_name && (
                  <Chip
                    label={node.startEntry.brain_name}
                    size="small"
                    color="primary"
                    variant="outlined"
                  />
                )}
                {node.llmCalls.length > 0 && (
                  <Chip
                    icon={<Box component="span">{getEntryIcon('llm_call')}</Box>}
                    label={`${node.llmCalls.length} LLM`}
                    size="small"
                  />
                )}
                {node.toolCalls.length > 0 && (
                  <Chip
                    icon={<Box component="span">{getEntryIcon('tool_execution')}</Box>}
                    label={`${node.toolCalls.length} Tools`}
                    size="small"
                  />
                )}
                {duration > 0 && (
                  <Chip
                    label={`${duration}ms`}
                    size="small"
                    variant="outlined"
                  />
                )}
              </Stack>
            </Box>

            <Typography variant="caption" color="text.secondary">
              {format(new Date(node.startEntry.timestamp), 'HH:mm:ss.SSS')}
            </Typography>
          </Stack>
        </Paper>

        <Collapse in={isExpanded}>
          <Box sx={{ ml: 2, mt: 1 }}>
            {/* LLM Calls */}
            {node.llmCalls.map(({ entry, index }) => (
              <Paper
                key={`vnode-llm-${parentKey}-${index}-${entry.timestamp}`}
                elevation={1}
                sx={{
                  p: 1,
                  ml: (node.depth + 1) * 3,
                  mb: 0.5,
                  border: selectedEntryIndex === index ? '2px solid' : 'none',
                  borderColor: selectedEntryIndex === index ? 'primary.main' : 'transparent',
                  bgcolor: selectedEntryIndex === index ? 'action.selected' : 'background.paper',
                  cursor: 'pointer',
                  '&:hover': {
                    bgcolor: 'action.hover'
                  }
                }}
                onClick={() => onEntrySelect?.(entry, index)}
              >
                <Stack direction="row" alignItems="center" spacing={1}>
                  <Typography>{getEntryIcon('llm_call')}</Typography>
                  <Box sx={{ flex: 1 }}>
                    <Typography variant="body2">
                      {entry.data.model || 'Unknown Model'}
                    </Typography>
                    {entry.data.tokens_used && (
                      <Typography variant="caption" color="text.secondary">
                        {entry.data.tokens_used.total || 0} tokens
                      </Typography>
                    )}
                  </Box>
                  <Typography variant="caption" color="text.secondary">
                    {format(new Date(entry.timestamp), 'HH:mm:ss.SSS')}
                  </Typography>
                </Stack>
              </Paper>
            ))}

            {/* Tool Calls */}
            {node.toolCalls.map(({ entry, index }) => (
              <Paper
                key={`vnode-tool-${parentKey}-${index}-${entry.timestamp}`}
                elevation={1}
                sx={{
                  p: 1,
                  ml: (node.depth + 1) * 3,
                  mb: 0.5,
                  border: selectedEntryIndex === index ? '2px solid' : 'none',
                  borderColor: selectedEntryIndex === index ? 'primary.main' : 'transparent',
                  bgcolor: selectedEntryIndex === index ? 'action.selected' : 'background.paper',
                  cursor: 'pointer',
                  '&:hover': {
                    bgcolor: 'action.hover'
                  }
                }}
                onClick={() => onEntrySelect?.(entry, index)}
              >
                <Stack direction="row" alignItems="center" spacing={1}>
                  <Typography>{getEntryIcon('tool_execution')}</Typography>
                  <Box sx={{ flex: 1 }}>
                    <Typography variant="body2">
                      {entry.data.name || entry.data.tool_name || 'Unknown Tool'}
                    </Typography>
                    <Typography variant="caption" color={entry.data.success ? 'success.main' : 'error.main'}>
                      {entry.data.success ? 'Success' : 'Failed'}
                    </Typography>
                  </Box>
                  <Typography variant="caption" color="text.secondary">
                    {format(new Date(entry.timestamp), 'HH:mm:ss.SSS')}
                  </Typography>
                </Stack>
              </Paper>
            ))}

            {/* Child Modules */}
            {node.children.map(child => renderModuleNode(child, moduleKey))}
          </Box>
        </Collapse>
      </Box>
    );
  };

  // Filter to show only session metadata, module executions, and brain transitions at root level
  const rootEntries = entries.filter(entry =>
    entry.entry_type === 'session_metadata' ||
    entry.entry_type === 'brain_transition' ||
    (entry.entry_type === 'module_execution' && entry.data.phase === 'start' &&
     !entries.slice(0, entries.indexOf(entry)).some(e =>
       e.entry_type === 'module_execution' &&
       e.data.phase === 'start' &&
       !entries.slice(entries.indexOf(e), entries.indexOf(entry)).some(end =>
         end.entry_type === 'module_execution' &&
         end.data.phase === 'end' &&
         end.data.module_name === e.data.module_name
       )
     ))
  );

  // Debug output
  debugLog('=== HIERARCHICAL TIMELINE RENDER ===');
  debugLog('Total moduleTree items:', moduleTree.length);
  const executionNodes = moduleTree.filter(node => node.startEntry.entry_type === 'module_execution');
  debugLog('Execution nodes:', executionNodes.length);
  executionNodes.forEach((node, idx) => {
    debugLog(`Execution ${idx}: ${node.startEntry.data?.module_name} (index: ${node.startEntry.data?._debugExecutionIndex})`);
  });

  return (
    <Box sx={{ height: '100%', display: 'flex', flexDirection: 'column' }}>
      <Stack direction="row" justifyContent="space-between" alignItems="center" sx={{ p: 2, pb: 1 }}>
        <Typography variant="h6">
          Hierarchical Timeline ({entries.length} entries, {moduleTree.length} modules)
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
          <Chip
            label="Expand All"
            size="small"
            onClick={() => {
              const allKeys = new Set<string>();
              const addKeys = (nodes: ModuleNode[], parentKey: string = '') => {
                nodes.forEach(node => {
                  const key = `${parentKey}_${node.startEntry.data.module_name}_${node.startIndex}`;
                  allKeys.add(key);
                  addKeys(node.children, key);
                });
              };
              addKeys(moduleTree);
              setExpandedModules(allKeys);
            }}
          />
          <Chip
            label="Collapse All"
            size="small"
            onClick={() => setExpandedModules(new Set())}
          />
        </Stack>
      </Stack>

      {/* Horizontal Timeline */}
      <Box
        ref={timelineRef}
        sx={{
          flex: 1,
          overflow: 'auto', // Allow both horizontal and vertical scrolling
          p: 2,
          pt: 0,
          '&::-webkit-scrollbar': {
            width: '8px',
            height: '8px',
          },
          '&::-webkit-scrollbar-track': {
            backgroundColor: 'rgba(0,0,0,0.1)',
          },
          '&::-webkit-scrollbar-thumb': {
            backgroundColor: 'rgba(0,0,0,0.4)',
            borderRadius: '4px',
          },
          '&::-webkit-scrollbar-thumb:hover': {
            backgroundColor: 'rgba(0,0,0,0.6)',
          }
        }}
      >
        <Box
          sx={{
            display: 'flex',
            alignItems: 'flex-end',
            minWidth: `${Math.max(moduleTree.length * 180, 800)}px`, // Increased width per item
            width: `${moduleTree.length * 180 + 200}px`, // More space for all items
            minHeight: '200px', // Reduced min-height for collapsed state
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

          {/* Create chronologically ordered timeline items */}
          {(() => {
            // Combine all timeline items with their types and timestamps
            const timelineItems: Array<{
              type: 'session_start' | 'module' | 'standalone';
              entry: JournalEntry;
              timestamp: number;
              actualIndex: number;
              moduleNode?: ModuleNode;
            }> = [];

            // Add all root-level nodes to timeline (including session start/end, transitions)
            debugLog('Adding moduleTree items to timeline:', moduleTree.length);
            moduleTree.forEach((moduleNode, idx) => {
              debugLog(`Adding item ${idx}: ${moduleNode.startEntry.entry_type} at ${moduleNode.startEntry.timestamp}`);
              timelineItems.push({
                type: 'module',
                entry: moduleNode.startEntry,
                timestamp: new Date(moduleNode.startEntry.timestamp).getTime(),
                actualIndex: moduleNode.startIndex,
                moduleNode
              });
            });

            // Add standalone entries
            entries.filter(entry =>
              entry.entry_type !== 'hierarchical_journal' &&
              entry.entry_type !== 'session_metadata' &&
              entry.entry_type !== 'module_execution' &&
              entry.entry_type !== 'llm_call' &&
              entry.entry_type !== 'tool_execution'
            ).forEach(entry => {
              timelineItems.push({
                type: 'standalone',
                entry,
                timestamp: new Date(entry.timestamp).getTime(),
                actualIndex: entries.indexOf(entry)
              });
            });

            // Sort by timestamp
            timelineItems.sort((a, b) => a.timestamp - b.timestamp);

            debugLog('Final timeline items for rendering:', timelineItems.length);
            timelineItems.forEach((item, idx) => {
              debugLog(`Rendering item ${idx}: ${item.entry.entry_type} at ${item.entry.timestamp}`);
            });

            // Render sorted items
            debugLog(`=== RENDERING ${timelineItems.length} TIMELINE ITEMS ===`);
            const moduleItems = timelineItems.filter(item => item.type === 'module');
            debugLog(`Found ${moduleItems.length} module items to render`);
            moduleItems.forEach((item, idx) => {
              debugLog(`Module ${idx}: ${item.entry.data?.module_name} (execution index: ${item.entry.data?._debugExecutionIndex})`);
            });

            return timelineItems.map((item, index) => {
              if (item.type === 'module') {
                debugLog(`Rendering module ${index}: ${item.entry.data?.module_name} with debug index ${item.entry.data?._debugExecutionIndex}`);
                return renderHorizontalModuleNode(item.entry, item.actualIndex);
              }

              const isSelected = selectedEntryIndex === item.actualIndex;
              const displayText = item.type === 'session_start' ? 'SESSION START' :
                                 item.entry.entry_type.replace(/_/g, ' ').toUpperCase();

              return (
                <Box
                  key={`standalone-${item.actualIndex}-${item.entry.timestamp}`}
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
                  onClick={() => onEntrySelect?.(item.entry, item.actualIndex)}
                >
                  <Paper
                    elevation={isSelected ? 8 : 2}
                    sx={{
                      p: 1,
                      mb: 1,
                      minHeight: '80px',
                      width: '100px',
                      display: 'flex',
                      flexDirection: 'column',
                      alignItems: 'center',
                      justifyContent: 'center',
                      border: isSelected ? '2px solid' : 'none',
                      borderColor: isSelected ? 'primary.main' : 'transparent',
                      bgcolor: isSelected ? 'action.selected' : 'background.paper',
                    }}
                  >
                    <Typography variant="h6" sx={{ mb: 0.5 }}>
                      {getEntryIcon(item.entry.entry_type)}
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
                      {displayText}
                    </Typography>
                  </Paper>

                  {/* Timeline dot */}
                  <Box
                    sx={{
                      width: '8px',
                      height: '8px',
                      borderRadius: '50%',
                      bgcolor: getEntryColor ? getEntryColor(item.entry.entry_type) : '#757575',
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
                    {format(new Date(item.entry.timestamp), 'HH:mm:ss')}
                  </Typography>
                </Box>
              );
            });
          })()}
        </Box>
      </Box>

      {/* Instructions */}
      <Typography variant="caption" color="text.secondary" sx={{ textAlign: 'center', mt: 1 }}>
        Click modules to expand/collapse • Single click to preview • Double click for details
      </Typography>
    </Box>
  );
};
