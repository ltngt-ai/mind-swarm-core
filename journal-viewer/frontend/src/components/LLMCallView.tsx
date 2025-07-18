import React, { useState } from 'react';
import {
  Box,
  Typography,
  Paper,
  Tabs,
  Tab,
  Chip,
  Grid,
} from '@mui/material';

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

interface LLMCallViewProps {
  data: any;
}

export const LLMCallView: React.FC<LLMCallViewProps> = ({ data }) => {
  console.log('LLMCallView received data:', data);

  // The backend nests the actual LLM data, so we need to handle both cases
  const llmData = data.model ? data : (data.data || data);

  const [tab, setTab] = useState(0);

  return (
    <Box>
      <Grid container spacing={2} sx={{ mb: 2 }}>
        <Grid item xs={12}>
          <Box display="flex" gap={1} flexWrap="wrap">
            <Chip label={`Model: ${llmData.model}`} size="small" color="primary" />
            <Chip label={`Module: ${llmData.module_name || llmData.module_context}`} size="small" />
            {llmData.max_tokens && (
              <Chip label={`Max Tokens: ${llmData.max_tokens}`} size="small" />
            )}
            {llmData.duration_ms && (
              <Chip label={`Duration: ${llmData.duration_ms}ms`} size="small" />
            )}
          </Box>
        </Grid>
      </Grid>

      {llmData.tokens_used && Object.keys(llmData.tokens_used).length > 0 && (
        <>
          <Typography variant="subtitle2" gutterBottom>
            Token Usage
          </Typography>
          <Box display="flex" gap={1} sx={{ mb: 2 }}>
            {Object.entries(llmData.tokens_used).map(([key, value]) => (
              <Chip
                key={key}
                label={`${key}: ${value}`}
                size="small"
                variant="outlined"
              />
            ))}
          </Box>
        </>
      )}

      <Tabs value={tab} onChange={(_, v) => setTab(v)} sx={{ mb: 2 }}>
        <Tab label="Prompt" />
        <Tab label="Response" />
        <Tab label="Raw Data" />
      </Tabs>

      {tab === 0 && (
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
            {llmData.prompt}
          </Typography>
        </Paper>
      )}

      {tab === 1 && (
        <Paper sx={{ p: 2, bgcolor: 'background.default', maxHeight: 400, overflow: 'auto' }}>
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
            {JSON.stringify(cleanupJsonForDisplay(data), null, 2)}
          </Typography>
        </Paper>
      )}
    </Box>
  );
};
