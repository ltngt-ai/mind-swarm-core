import React, { useState } from 'react';
import {
  Box,
  Typography,
  Paper,
  Chip,
  Grid,
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TableRow,
  Collapse,
  IconButton,
} from '@mui/material';
import ExpandMoreIcon from '@mui/icons-material/ExpandMore';
import ExpandLessIcon from '@mui/icons-material/ExpandLess';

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

interface MemoryViewProps {
  data: any;
}

export const MemoryView: React.FC<MemoryViewProps> = ({ data }) => {
  const [expandedRows, setExpandedRows] = useState<Set<number>>(new Set());

  const toggleRow = (index: number) => {
    const newExpanded = new Set(expandedRows);
    if (newExpanded.has(index)) {
      newExpanded.delete(index);
    } else {
      newExpanded.add(index);
    }
    setExpandedRows(newExpanded);
  };

  return (
    <Box>
      <Grid container spacing={2} sx={{ mb: 2 }}>
        <Grid item xs={12}>
          <Box display="flex" gap={1} alignItems="center">
            <Chip
              label={`Type: ${data.memory_type}`}
              size="small"
              color="primary"
            />
            <Chip
              label={`Tokens: ${data.total_tokens}`}
              size="small"
              color={data.total_tokens > 1000 ? 'warning' : 'default'}
            />
            <Chip
              label={`Entries: ${data.memory_entries?.length || 0}`}
              size="small"
            />
            {data.curation_applied && (
              <Chip
                label="Curated"
                size="small"
                color="success"
              />
            )}
          </Box>
        </Grid>
      </Grid>

      {data.curation_summary && (
        <Paper sx={{ p: 2, mb: 2, bgcolor: 'background.default' }}>
          <Typography variant="subtitle2" gutterBottom>
            Curation Summary
          </Typography>
          <Typography variant="body2">
            {data.curation_summary}
          </Typography>
        </Paper>
      )}

      {data.memory_entries && data.memory_entries.length > 0 && (
        <TableContainer component={Paper}>
          <Table size="small">
            <TableHead>
              <TableRow>
                <TableCell width={40}></TableCell>
                <TableCell>Type</TableCell>
                <TableCell>Summary</TableCell>
                <TableCell align="right">Tokens</TableCell>
                <TableCell align="right">Priority</TableCell>
              </TableRow>
            </TableHead>
            <TableBody>
              {data.memory_entries.map((entry: any, index: number) => (
                <React.Fragment key={index}>
                  <TableRow hover>
                    <TableCell>
                      <IconButton
                        size="small"
                        onClick={() => toggleRow(index)}
                      >
                        {expandedRows.has(index) ? <ExpandLessIcon /> : <ExpandMoreIcon />}
                      </IconButton>
                    </TableCell>
                    <TableCell>
                      <Chip
                        label={entry.type || 'unknown'}
                        size="small"
                        variant="outlined"
                      />
                    </TableCell>
                    <TableCell>
                      <Typography variant="body2" noWrap sx={{ maxWidth: 300 }}>
                        {entry.summary || entry.content || 'No summary'}
                      </Typography>
                    </TableCell>
                    <TableCell align="right">
                      {entry.tokens || 0}
                    </TableCell>
                    <TableCell align="right">
                      {entry.priority !== undefined ? (
                        <Chip
                          label={entry.priority.toFixed(2)}
                          size="small"
                          color={entry.priority > 0.7 ? 'success' : 'default'}
                        />
                      ) : '-'}
                    </TableCell>
                  </TableRow>
                  <TableRow>
                    <TableCell colSpan={5} sx={{ py: 0 }}>
                      <Collapse in={expandedRows.has(index)}>
                        <Box sx={{ p: 2 }}>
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
                              {JSON.stringify(cleanupJsonForDisplay(entry), null, 2)}
                            </Typography>
                          </Paper>
                        </Box>
                      </Collapse>
                    </TableCell>
                  </TableRow>
                </React.Fragment>
              ))}
            </TableBody>
          </Table>
        </TableContainer>
      )}
    </Box>
  );
};
