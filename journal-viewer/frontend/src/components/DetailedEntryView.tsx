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
        <Paper
          sx={{
            p: 2,
            bgcolor: 'grey.900',
            overflow: 'auto',
            maxHeight: '400px',
          }}
        >
          <Typography
            component="div"
            sx={{
              fontFamily: 'monospace',
              fontSize: '0.875rem',
              whiteSpace: 'pre-wrap',
              wordBreak: 'break-word',
              color: 'text.primary',
            }}
          >
            {(() => {
              // Handle escape sequences step by step
              let cleaned = content
                .replace(/\\\\n/g, '\n')  // Double escaped newlines
                .replace(/\\n/g, '\n')    // Single escaped newlines
                .replace(/\\\\"/g, '"')   // Double escaped quotes
                .replace(/\\"/g, '"');    // Single escaped quotes

              // If it looks like JSON, try to parse and format it
              if (cleaned.trim().startsWith('[') || cleaned.trim().startsWith('{')) {
                try {
                  const parsed = JSON.parse(cleaned);

                  // Special handling for tools array - clean up descriptions
                  if (Array.isArray(parsed) && parsed.length > 0 && parsed[0].name) {
                    const cleanedTools = parsed.map(tool => {
                      if (tool.description && tool.parameters) {
                        // Remove the Args/Returns section from description, keep just the main description
                        const descLines = tool.description.split('\n');
                        const mainDesc = descLines[0]; // First line is usually the main description

                        return {
                          ...tool,
                          description: mainDesc,
                          // Keep parameters as-is since they're structured
                        };
                      }
                      return tool;
                    });
                    return JSON.stringify(cleanedTools, null, 2);
                  }


                  return JSON.stringify(parsed, null, 2);
                } catch (e) {
                  console.log('JSON parse failed:', e, 'Content:', cleaned.substring(0, 200));
                  // If parsing fails, return the cleaned version
                  return cleaned;
                }
              }

              return cleaned;
            })()}
          </Typography>
        </Paper>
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


  if (!entry) return null;

  const renderLLMCall = () => {
    // The backend nests the actual LLM data, so we need to handle both cases (same as LLMCallView)
    const data = entry.data || entry;
    const llmData = data.model ? data : (data.data || data);

    if (!llmData) {
      return <Typography>No LLM data available</Typography>;
    }

    // Helper function to parse sections from text
    const parseSections = (text: string): { [key: string]: string } => {
      const sections: { [key: string]: string } = {};

      // First, check if there's a "Respond with" instruction block and split the text
      const respondMatch = text.match(/^([\s\S]*?)(Respond with the corresponding output fields[\s\S]*)$/);
      let textToParse = text;
      let instructionsText = '';

      if (respondMatch) {
        textToParse = respondMatch[1];
        instructionsText = respondMatch[2].trim();
      }

      // Extract sections using markers like [[ ## section_name ## ]]
      const sectionRegex = /\[\[\s*##\s*([^#]+)\s*##\s*\]\]/g;
      let match;
      let lastIndex = 0;
      let lastSectionName = '';

      while ((match = sectionRegex.exec(textToParse)) !== null) {
        // If we have a previous section, capture its content
        if (lastSectionName) {
          const content = textToParse.substring(lastIndex, match.index).trim();
          sections[lastSectionName] = content;
        }

        lastSectionName = match[1].trim();
        lastIndex = match.index + match[0].length;
      }

      // Handle the last section from the main text
      if (lastSectionName) {
        sections[lastSectionName] = textToParse.substring(lastIndex).trim();
      }

      // Add instructions as a separate section if found
      if (instructionsText) {
        sections['Instructions'] = instructionsText;
      }

      return sections;
    };

    // Parse prompt sections
    const prompt = llmData.prompt || '';
    const promptSections = parseSections(prompt);

    // Check if this is a system/user prompt format
    const systemMatch = prompt.match(/\[system\]:\s*([\s\S]*?)(?=\[user\]:|$)/);
    const userMatch = prompt.match(/\[user\]:\s*([\s\S]*?)$/);

    if (systemMatch && userMatch) {
      // Extract the system instructions part
      const systemContent = systemMatch[1].trim();

      // Check if there's a "Respond with" instruction at the end
      const respondMatch = systemContent.match(/([\s\S]*?)(Respond with[\s\S]*)/);
      if (respondMatch) {
        promptSections['_system_prompt'] = respondMatch[1].trim();
        promptSections['_instructions'] = respondMatch[2].trim();
      } else {
        promptSections['_system_prompt'] = systemContent;
      }

      // Parse sections from user part
      const userSections = parseSections(userMatch[1]);
      Object.assign(promptSections, userSections);
    }

    // Parse response sections
    const response = llmData.response || '';
    const responseSections = parseSections(response);

    // Debug log to see what sections we found
    console.log('Found prompt sections:', Object.keys(promptSections));
    console.log('Found response sections:', Object.keys(responseSections));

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
        {llmData.tokens && Object.keys(llmData.tokens).length > 0 && (
          <Box sx={{ mb: 2 }}>
            <Typography variant="subtitle2" gutterBottom>
              Token Usage
            </Typography>
            <Box display="flex" gap={1}>
              {Object.entries(llmData.tokens).map(([key, value]) => (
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
                {/* System prompt if present */}
                {promptSections['_system_prompt'] && (
                  <CollapsibleSection
                    title="System Prompt"
                    content={promptSections['_system_prompt']}
                    defaultExpanded={false}
                  />
                )}

                {/* Instructions if present */}
                {promptSections['_instructions'] && (
                  <CollapsibleSection
                    title="Instructions"
                    content={promptSections['_instructions']}
                    defaultExpanded={false}
                  />
                )}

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
                  // Skip special sections that are already handled above
                  if (section === 'static_memory' || section === 'working_memory' || section === 'completed' || section === '_system_prompt' || section === '_instructions') {
                    return null;
                  }

                  // Skip empty content
                  if (!content || content.trim() === '') {
                    return null;
                  }

                  return (
                    <CollapsibleSection
                      key={section}
                      title={section.replace(/_/g, ' ').replace(/\b\w/g, l => l.toUpperCase())}
                      content={content}
                      defaultExpanded={true}
                    />
                  );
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
          <Box>
            {llmData.error ? (
              <Paper sx={{ p: 2, bgcolor: 'background.default' }}>
                <Typography color="error">
                  Error: {llmData.error}
                </Typography>
              </Paper>
            ) : (
              <>
                {Object.keys(responseSections).length > 0 ? (
                  // Show sections if found
                  Object.entries(responseSections).map(([section, content]) => {
                    // Skip completed marker
                    if (section === 'completed' || !content || content.trim() === '') {
                      return null;
                    }

                    return (
                      <CollapsibleSection
                        key={section}
                        title={section.replace(/_/g, ' ').replace(/\b\w/g, l => l.toUpperCase())}
                        content={content}
                        defaultExpanded={true}
                      />
                    );
                  })
                ) : (
                  // Fallback to showing full response if no sections found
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
                      {response}
                    </Typography>
                  </Paper>
                )}
              </>
            )}
          </Box>
        )}

        {/* Raw data tab */}
        {tab === 2 && (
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
              {JSON.stringify(cleanupJsonForDisplay(llmData), null, 2)}
            </Typography>
          </Paper>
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
            {JSON.stringify(cleanupJsonForDisplay(entry.data || entry), null, 2)}
          </Typography>
        </Paper>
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
