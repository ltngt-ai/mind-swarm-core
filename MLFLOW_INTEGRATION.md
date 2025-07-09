# MLflow DSPy Integration for M-Brain Agents

## Summary

We've successfully integrated MLflow tracking into the M-Brain architecture to provide visibility into DSPy pipeline execution. This integration helps developers understand:

1. **How DSPy pipelines execute** - See each module's input/output
2. **Brain coordination patterns** - Track how Knowledge and Doer brains interact
3. **Performance metrics** - Monitor response times, token usage, and accuracy
4. **Debugging support** - Trace through complex multi-brain interactions

## What Was Implemented

### 1. MLflow Integration Module (`mlflow_integration.py`)
- `MLflowDSPyTracker` class for managing MLflow tracking
- Graceful handling when MLflow is not installed
- Context managers for tracking brain executions
- Artifact logging for plans and analysis

### 2. Enhanced BrainDSPyAILoop
- Automatic MLflow tracking during pipeline execution
- Logs metrics: response length, tool calls, finish reason
- Tracks brain-specific experiments (e.g., `DSPy_MBrain/agent-123/knowledge`)

### 3. Configuration Support
- Environment variables for enabling/disabling MLflow
- Configurable tracking URI, experiment prefix, and autologging
- Settings integrated into `MindSwarmSettings`

### 4. Documentation
- Comprehensive guide in `docs/mlflow-dspy-tracking.md`
- Example script demonstrating usage
- Troubleshooting and best practices

## How to Use

### Quick Start

1. **Install MLflow**:
   ```bash
   pip install mlflow>=2.20
   ```

2. **Start MLflow UI**:
   ```bash
   mlflow ui --port 5000
   ```

3. **Enable in Mind-Swarm**:
   ```bash
   export MIND_SWARM_MLFLOW_ENABLED=true
   export MIND_SWARM_MLFLOW_TRACKING_URI=http://localhost:5000
   ```

4. **Run Mind-Swarm** - MLflow will automatically track M-Brain executions

### What You'll See

In the MLflow UI (http://localhost:5000):

- **Experiments**: Organized by agent/brain (e.g., `DSPy_MBrain/ui-agent/knowledge`)
- **Runs**: Each brain execution with parameters and metrics
- **Traces**: Detailed DSPy pipeline execution showing each module
- **Artifacts**: Saved plans, analysis, and other outputs

### Example Output

When a Knowledge brain processes a request:
```
Parameters:
- agent_id: ui-agent-123
- brain_role: knowledge
- request_preview: "Help me understand REST API design..."

Metrics:
- response_length: 1534
- tool_calls_made: 0
- pipeline_modules: 5

Artifacts:
- action_plan.txt: Detailed plan for the Doer brain
```

## Benefits

1. **Debugging**: See exactly what each brain is thinking
2. **Optimization**: Identify slow modules or inefficient pipelines
3. **Experimentation**: Compare different pipeline configurations
4. **Production Monitoring**: Track performance over time

## Next Steps

1. **Custom Metrics**: Add domain-specific metrics for your use case
2. **Remote Tracking**: Configure MLflow server for team collaboration
3. **Integration with CI/CD**: Track experiments across deployments
4. **Advanced Pipelines**: Use insights to optimize brain pipelines

The integration is designed to be zero-overhead when disabled and provide rich insights when enabled, making it suitable for both development and production use.
