import React, { useState } from 'react';
import {
  Box,
  Dialog,
  DialogContent,
  DialogTitle,
  IconButton,
  Typography,
  Accordion,
  AccordionSummary,
  AccordionDetails,
  Chip,
  Paper,
  Tabs,
  Tab,
  Divider,
} from '@mui/material';
import {
  Close as CloseIcon,
  ExpandMore as ExpandMoreIcon,
} from '@mui/icons-material';
import JsonView from '@uiw/react-json-view';
import { darkTheme } from '@uiw/react-json-view/dark';

interface DetailedEntryViewProps {
  entry: any;
  open: boolean;
  onClose: () => void;
}

interface CollapsibleSectionProps {
  title: string;
  content: string;
  defaultExpanded?: boolean;
}

const CollapsibleSection: React.FC<CollapsibleSectionProps> = ({
  title,
  content,
  defaultExpanded = false
}) => {
  return (
    <Accordion defaultExpanded={defaultExpanded}>
      <AccordionSummary expandIcon={<ExpandMoreIcon />}>
        <Typography variant="subtitle1">{title}</Typography>
      </AccordionSummary>
      <AccordionDetails>
        <Typography
          component="pre"
          sx={{
            fontFamily: 'monospace',
            fontSize: '0.875rem',
            whiteSpace: 'pre-wrap',
            wordBreak: 'break-word',
            margin: 0,
          }}
        >
          {content}
        </Typography>
      </AccordionDetails>
    </Accordion>
  );
};

export const DetailedEntryView: React.FC<DetailedEntryViewProps> = ({
  entry,
  open,
  onClose
}) => {
  const [tab, setTab] = useState(0);

  // Debug logging
  console.log('DetailedEntryView entry:', entry);
  console.log('Entry type:', entry?.entry_type);
  console.log('Entry data:', entry?.data);

  if (!entry) return null;

  const renderLLMCall = () => {
    // The backend nests the actual LLM data, so we need to handle both cases (same as LLMCallView)
    const data = entry.data || entry;
    const llmData = data.model ? data : (data.data || data);

    if (!llmData) {
      return <Typography>No LLM data available</Typography>;
    }

    // Parse prompt to extract sections
    const promptSections: { [key: string]: string } = {};
    const prompt = llmData.prompt || '';

    // Extract sections from prompt using markers like [[ ## section_name ## ]]
    const sectionRegex = /\[\[\s*##\s*([^#]+)\s*##\s*\]\]([\s\S]*?)(?=\[\[\s*##|$)/g;
    let match;

    while ((match = sectionRegex.exec(prompt)) !== null) {
      const sectionName = match[1].trim();
      const sectionContent = match[2].trim();
      promptSections[sectionName] = sectionContent;
    }

    return (
      <Box>
        {/* Header with model and module info */}
        <Box display="flex" gap={1} flexWrap="wrap" sx={{ mb: 2 }}>
          <Chip label={`Model: ${llmData.model || 'unknown'}`} size="small" color="primary" />
          <Chip label={`Module: ${llmData.module_name || llmData.module_context || 'unknown'}`} size="small" />
          {llmData.max_tokens && (
            <Chip label={`Max Tokens: ${llmData.max_tokens}`} size="small" />
          )}
          {llmData.duration_ms && (
            <Chip label={`Duration: ${llmData.duration_ms}ms`} size="small" />
          )}
        </Box>

        {/* Token usage */}
        {llmData.tokens_used && Object.keys(llmData.tokens_used).length > 0 && (
          <Box sx={{ mb: 2 }}>
            <Typography variant="subtitle2" gutterBottom>
              Token Usage
            </Typography>
            <Box display="flex" gap={1}>
              {Object.entries(llmData.tokens_used).map(([key, value]) => (
                <Chip
                  key={key}
                  label={`${key}: ${value}`}
                  size="small"
                  variant="outlined"
                />
              ))}
            </Box>
          </Box>
        )}

        <Tabs value={tab} onChange={(_, v) => setTab(v)} sx={{ mb: 2 }}>
          <Tab label="Prompt" />
          <Tab label="Response" />
          <Tab label="Raw Data" />
        </Tabs>

        {/* Prompt tab with collapsible sections */}
        {tab === 0 && (
          <Box>
            {Object.keys(promptSections).length > 0 ? (
              <>
                {/* Known sections with special handling */}
                {promptSections['static_memory'] && (
                  <CollapsibleSection
                    title="Static Memory"
                    content={promptSections['static_memory']}
                    defaultExpanded={false}
                  />
                )}
                {promptSections['working_memory'] && (
                  <CollapsibleSection
                    title="Working Memory"
                    content={promptSections['working_memory']}
                    defaultExpanded={false}
                  />
                )}
                {/* Other sections */}
                {Object.entries(promptSections).map(([section, content]) => {
                  if (section !== 'static_memory' && section !== 'working_memory') {
                    return (
                      <CollapsibleSection
                        key={section}
                        title={section.replace(/_/g, ' ').replace(/\b\w/g, l => l.toUpperCase())}
                        content={content}
                        defaultExpanded={true}
                      />
                    );
                  }
                  return null;
                })}
              </>
            ) : (
              // Fallback to showing full prompt if no sections found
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
                  {prompt}
                </Typography>
              </Paper>
            )}
          </Box>
        )}

        {/* Response tab */}
        {tab === 1 && (
          <Paper sx={{ p: 2, bgcolor: 'background.default', maxHeight: 600, overflow: 'auto' }}>
            {llmData.error ? (
              <Typography color="error">
                Error: {llmData.error}
              </Typography>
            ) : (
              <Typography
                component="pre"
                sx={{
                  fontFamily: 'monospace',
                  fontSize: '0.875rem',
                  whiteSpace: 'pre-wrap',
                  wordBreak: 'break-word',
                }}
              >
                {llmData.response}
              </Typography>
            )}
          </Paper>
        )}

        {/* Raw data tab */}
        {tab === 2 && (
          <JsonView value={llmData} style={darkTheme} collapsed={1} />
        )}
      </Box>
    );
  };

  const renderDefaultEntry = () => {
    return (
      <Box>
        <Typography variant="body1" gutterBottom>
          Entry Type: {entry.entry_type}
        </Typography>
        {entry.brain_name && (
          <Typography variant="body2" gutterBottom>
            Brain: {entry.brain_name}
          </Typography>
        )}
        <Divider sx={{ my: 2 }} />
        <JsonView value={entry.data || entry} style={darkTheme} collapsed={1} />
      </Box>
    );
  };

  return (
    <Dialog
      open={open}
      onClose={onClose}
      maxWidth="lg"
      fullWidth
      PaperProps={{
        sx: {
          height: '90vh',
          maxHeight: '90vh',
        }
      }}
    >
      <DialogTitle>
        <Box display="flex" justifyContent="space-between" alignItems="center">
          <Typography variant="h6">
            {entry.entry_type === 'llm_call' ? 'LLM Call Details' : 'Entry Details'}
          </Typography>
          <IconButton onClick={onClose} size="small">
            <CloseIcon />
          </IconButton>
        </Box>
      </DialogTitle>
      <DialogContent dividers>
        {entry.entry_type === 'llm_call' ? renderLLMCall() : renderDefaultEntry()}
      </DialogContent>
    </Dialog>
  );
};
