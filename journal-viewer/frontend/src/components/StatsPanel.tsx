import React from 'react';
import {
  Box,
  Typography,
  Paper,
  Grid,
  Card,
  CardContent,
  List,
  ListItem,
  ListItemText,
  Chip,
} from '@mui/material';
import {
  PieChart,
  Pie,
  Cell,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
} from 'recharts';
import { format } from 'date-fns';
import { AgentSummary } from '../App';

interface StatsPanelProps {
  stats: any;
  agents: AgentSummary[];
}

export const StatsPanel: React.FC<StatsPanelProps> = ({ stats, agents }) => {
  // Calculate agent type distribution
  const agentTypes = agents.reduce((acc, agent) => {
    const type = agent.agent_type || 'unknown';
    acc[type] = (acc[type] || 0) + 1;
    return acc;
  }, {} as Record<string, number>);

  const typeData = Object.entries(agentTypes).map(([name, value]) => ({ name, value }));

  // Calculate entries by agent
  const entryData = agents
    .sort((a, b) => b.total_entries - a.total_entries)
    .slice(0, 10)
    .map(agent => ({
      name: agent.agent_email || agent.agent_id,
      entries: agent.total_entries,
      sessions: agent.session_count,
    }));

  // Recent activity
  const recentAgents = agents
    .filter(a => a.last_active)
    .sort((a, b) => new Date(b.last_active!).getTime() - new Date(a.last_active!).getTime())
    .slice(0, 5);

  const COLORS = ['#0088FE', '#00C49F', '#FFBB28', '#FF8042', '#8884d8'];

  return (
    <Box p={3}>
      <Typography variant="h5" gutterBottom>
        Journal Statistics
      </Typography>

      <Grid container spacing={3}>
        {/* Overview Cards */}
        <Grid item xs={12}>
          <Grid container spacing={2}>
            <Grid item xs={3}>
              <Card>
                <CardContent>
                  <Typography color="text.secondary" gutterBottom>
                    Total Agents
                  </Typography>
                  <Typography variant="h4">
                    {stats?.total_agents || 0}
                  </Typography>
                </CardContent>
              </Card>
            </Grid>
            <Grid item xs={3}>
              <Card>
                <CardContent>
                  <Typography color="text.secondary" gutterBottom>
                    Total Sessions
                  </Typography>
                  <Typography variant="h4">
                    {stats?.total_sessions || 0}
                  </Typography>
                </CardContent>
              </Card>
            </Grid>
            <Grid item xs={3}>
              <Card>
                <CardContent>
                  <Typography color="text.secondary" gutterBottom>
                    Total Entries
                  </Typography>
                  <Typography variant="h4">
                    {stats?.total_entries || 0}
                  </Typography>
                </CardContent>
              </Card>
            </Grid>
            <Grid item xs={3}>
              <Card>
                <CardContent>
                  <Typography color="text.secondary" gutterBottom>
                    Avg Entries/Session
                  </Typography>
                  <Typography variant="h4">
                    {stats?.total_sessions ?
                      Math.round(stats.total_entries / stats.total_sessions) : 0}
                  </Typography>
                </CardContent>
              </Card>
            </Grid>
          </Grid>
        </Grid>

        {/* Agent Type Distribution */}
        <Grid item xs={6}>
          <Paper sx={{ p: 2 }}>
            <Typography variant="h6" gutterBottom>
              Agent Types
            </Typography>
            <ResponsiveContainer width="100%" height={300}>
              <PieChart>
                <Pie
                  data={typeData}
                  cx="50%"
                  cy="50%"
                  labelLine={false}
                  label={({ name, percent }) => `${name} (${(percent * 100).toFixed(0)}%)`}
                  outerRadius={80}
                  fill="#8884d8"
                  dataKey="value"
                >
                  {typeData.map((entry, index) => (
                    <Cell key={`cell-${index}`} fill={COLORS[index % COLORS.length]} />
                  ))}
                </Pie>
                <Tooltip />
              </PieChart>
            </ResponsiveContainer>
          </Paper>
        </Grid>

        {/* Top Agents by Entries */}
        <Grid item xs={6}>
          <Paper sx={{ p: 2 }}>
            <Typography variant="h6" gutterBottom>
              Most Active Agents
            </Typography>
            <ResponsiveContainer width="100%" height={300}>
              <BarChart data={entryData} layout="vertical">
                <CartesianGrid strokeDasharray="3 3" />
                <XAxis type="number" />
                <YAxis dataKey="name" type="category" width={150} />
                <Tooltip />
                <Bar dataKey="entries" fill="#8884d8" />
              </BarChart>
            </ResponsiveContainer>
          </Paper>
        </Grid>

        {/* Recent Activity */}
        <Grid item xs={12}>
          <Paper sx={{ p: 2 }}>
            <Typography variant="h6" gutterBottom>
              Recent Activity
            </Typography>
            <List>
              {recentAgents.map((agent) => (
                <ListItem key={`${agent.project_id}:${agent.agent_id}`}>
                  <ListItemText
                    primary={agent.agent_email || agent.agent_id}
                    secondary={
                      <Box display="flex" gap={1} alignItems="center">
                        <Typography variant="caption">
                          Last active: {agent.last_active && format(new Date(agent.last_active), 'PPpp')}
                        </Typography>
                        {agent.agent_type && (
                          <Chip label={agent.agent_type} size="small" />
                        )}
                        <Chip label={`${agent.session_count} sessions`} size="small" variant="outlined" />
                        <Chip label={`${agent.total_entries} entries`} size="small" variant="outlined" />
                      </Box>
                    }
                  />
                </ListItem>
              ))}
            </List>
          </Paper>
        </Grid>

        {/* Journal Directory Info */}
        <Grid item xs={12}>
          <Paper sx={{ p: 2 }}>
            <Typography variant="body2" color="text.secondary">
              Journal Directory: {stats?.journal_directory}
            </Typography>
          </Paper>
        </Grid>
      </Grid>
    </Box>
  );
};
