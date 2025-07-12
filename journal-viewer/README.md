# M-Brain Journal Viewer

A comprehensive web-based viewer for analyzing M-brain agent execution journals. This tool provides a structured, hierarchical view of agent activities, making it easy to navigate through thousands of log entries and understand agent behavior at any level of detail.

## Features

- **Tree Navigation**: Hierarchical view of agents → sessions → entries
- **Real-time Updates**: WebSocket connection for live journal streaming
- **Multiple Views**:
  - Entry list with expandable details
  - Timeline visualization
  - Summary statistics
  - Raw JSON data
- **Advanced Filtering**:
  - Filter by entry type (brain activation, tool execution, LLM calls, etc.)
  - Filter by brain name
  - Full-text search across all entries
- **Specialized Views**:
  - LLM calls with prompt/response tabs and token usage
  - Memory snapshots with table view and curation details
  - Tool executions with success/failure status
  - Error tracking with stack traces
- **Statistics Dashboard**:
  - Agent type distribution
  - Most active agents
  - Recent activity timeline
  - Session and entry counts

## Architecture

The journal viewer consists of two parts:

1. **Backend (FastAPI)**:
   - Serves journal data from `~/.mind-swarm/journals/`
   - Provides REST API endpoints
   - WebSocket support for real-time updates

2. **Frontend (React + TypeScript)**:
   - Material-UI components for consistent design
   - Tree view for navigation
   - Real-time data updates
   - Responsive layout

## Installation

### Prerequisites
- Python 3.10+ (for backend)
- Node.js 16+ (for frontend)
- Mind-Swarm Core must be installed

### Backend Setup

```bash
cd journal-viewer/backend

# Create virtual environment
python -m venv .venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate

# Install dependencies
pip install fastapi uvicorn websockets

# Start the backend server
python server.py
```

The backend will start on http://localhost:8001

### Frontend Setup

```bash
cd journal-viewer/frontend

# Install dependencies
npm install

# Start the development server
npm start
```

The frontend will start on http://localhost:3000

## Usage

1. **Start both servers** (backend and frontend)
2. **Open browser** to http://localhost:3000
3. **Navigate the agent tree** on the left to select a journal session
4. **Use filters** to find specific entries
5. **Click entries** to expand and see full details
6. **Switch between views** using the tabs

## Journal Entry Types

The viewer recognizes and provides specialized views for:

- **session_metadata**: Agent configuration and setup
- **brain_activation**: When a brain is activated
- **tool_execution**: Tool runs with results
- **llm_call**: Model API calls with prompts/responses
- **memory_snapshot**: Memory state at specific points
- **message_received**: Incoming agent communications
- **agent_thought**: Internal reasoning and planning
- **brain_decision**: Transition decisions between brains
- **context_update**: Changes to agent context
- **task_list_update**: Task management changes
- **error**: Errors and exceptions

## Configuration

### Change Journal Directory

Edit `journal-viewer/backend/server.py`:

```python
# Default location
journal_dir = Path.home() / ".mind-swarm" / "journals"

# Custom location
journal_dir = Path("/path/to/your/journals")
```

### Change Ports

Backend port in `server.py`:
```python
uvicorn.run(app, host="0.0.0.0", port=8001)  # Change 8001
```

Frontend proxy in `package.json`:
```json
"proxy": "http://localhost:8001"  // Match backend port
```

## Development

### Adding New Entry Types

1. Add entry class in `enhanced_journal.py`
2. Add specialized view component in frontend
3. Update `getEntryIcon()` and `renderEntryContent()` in JournalViewer

### Extending the Backend

The backend is built with FastAPI, making it easy to add new endpoints:

```python
@app.get("/api/custom-analysis")
async def custom_analysis():
    # Your analysis code
    return results
```

## Troubleshooting

### No journals appear
- Check journal directory exists: `~/.mind-swarm/journals/`
- Ensure M-brain agents are using `EnhancedMBrainJournal`
- Verify file permissions

### WebSocket connection fails
- Check both servers are running
- Verify no firewall blocking ports
- Check browser console for errors

### Performance issues with large journals
- Use filtering to reduce displayed entries
- Limit initial load with the `limit` parameter
- Consider implementing pagination

## Future Enhancements

- Export functionality (PDF, CSV)
- Advanced analytics and visualizations
- Multi-agent correlation views
- Performance profiling tools
- Search across multiple sessions
- Bookmark and annotation system
