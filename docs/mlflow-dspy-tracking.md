# MLflow DSPy Tracking for M-Brain Agents

This guide explains how to enable MLflow tracking for M-Brain agents to visualize and understand DSPy pipeline execution.

## Overview

MLflow integration provides visibility into:
- DSPy pipeline execution traces
- Brain coordination patterns
- Module-level performance metrics
- Request/response artifacts
- Token usage and model calls

## Setup

### 1. Install MLflow

```bash
pip install mlflow>=2.20
```

### 2. Start MLflow UI

```bash
mlflow ui --port 5000
```

Then open http://localhost:5000 in your browser.

### 3. Enable MLflow in Mind-Swarm

Set the following environment variables:

```bash
export MIND_SWARM_MLFLOW_ENABLED=true
export MIND_SWARM_MLFLOW_TRACKING_URI=http://localhost:5000
export MIND_SWARM_MLFLOW_EXPERIMENT_PREFIX=MBrain
export MIND_SWARM_MLFLOW_AUTO_LOG=true
```

Or in your `.env` file:

```env
MIND_SWARM_MLFLOW_ENABLED=true
MIND_SWARM_MLFLOW_TRACKING_URI=http://localhost:5000
MIND_SWARM_MLFLOW_EXPERIMENT_PREFIX=MBrain
MIND_SWARM_MLFLOW_AUTO_LOG=true
```

## Configuration Options

| Environment Variable | Default | Description |
|---------------------|---------|-------------|
| `MIND_SWARM_MLFLOW_ENABLED` | `false` | Enable/disable MLflow tracking |
| `MIND_SWARM_MLFLOW_TRACKING_URI` | `file:./mlruns` | MLflow tracking server URI |
| `MIND_SWARM_MLFLOW_EXPERIMENT_PREFIX` | `DSPy_MBrain` | Prefix for experiment names |
| `MIND_SWARM_MLFLOW_AUTO_LOG` | `true` | Enable automatic DSPy logging |

## Understanding the Traces

### Experiment Structure

Experiments are organized by agent and brain:
```
DSPy_MBrain/
├── agent-123/
│   ├── knowledge/   # Knowledge brain traces
│   └── doer/        # Doer brain traces
└── agent-456/
    ├── knowledge/
    └── doer/
```

### Tracked Metrics

Each brain execution tracks:
- **request_preview**: First 200 characters of the request
- **tools_count**: Number of tools available to the brain
- **pipeline_modules**: Number of modules in the pipeline
- **response_length**: Length of the generated response
- **tool_calls_made**: Number of tool calls executed
- **finish_reason**: How the execution completed

### DSPy Pipeline Traces

With `mlflow_auto_log` enabled, you'll see:
- Each DSPy module execution
- Prompts sent to the model
- Model responses
- Signature optimizations
- Chain of thought reasoning

## Example Usage

### Running the Demo

```bash
cd examples
python mlflow_mbrain_demo.py
```

This will:
1. Start MLflow UI if not running
2. Create a demo M-Brain agent
3. Process several test requests
4. Log all executions to MLflow

### Programmatic Usage

```python
from mind_swarm.agent.mbrain import get_mlflow_tracker

# Get the tracker
tracker = get_mlflow_tracker()

if tracker:
    # Track a brain execution
    with tracker.track_brain_execution(
        agent_id="my-agent",
        brain_role="knowledge",
        request="Analyze this request",
        metadata={"custom": "value"}
    ) as run:
        # Your brain processing here
        pass

    # Log metrics
    tracker.log_pipeline_metrics({
        "accuracy": 0.95,
        "latency_ms": 1234,
    })

    # Log artifacts
    tracker.log_brain_artifacts(
        agent_id="my-agent",
        brain_role="knowledge",
        artifacts={
            "analysis": "Detailed analysis...",
            "plan": "Action plan...",
        }
    )
```

## Viewing Results

1. Open MLflow UI: http://localhost:5000
2. Select the experiment (e.g., `DSPy_MBrain/agent-123/knowledge`)
3. Click on a run to see:
   - Parameters (agent_id, brain_role, request_preview)
   - Metrics (response metrics, performance)
   - Artifacts (plans, analysis, etc.)
   - Traces (DSPy execution details)

## Best Practices

1. **Use meaningful agent IDs**: Makes it easier to find specific experiments
2. **Log key artifacts**: Save important intermediate results (plans, analysis)
3. **Track custom metrics**: Add domain-specific metrics for your use case
4. **Regular cleanup**: MLflow data can grow large; periodically clean old runs

## Troubleshooting

### MLflow not logging

1. Check MLflow is installed: `pip show mlflow`
2. Verify environment variables are set
3. Check MLflow UI is accessible
4. Look for errors in Mind-Swarm logs

### Missing traces

1. Ensure `MIND_SWARM_MLFLOW_AUTO_LOG=true`
2. Check the agent is using M-Brain architecture
3. Verify DSPy autolog is enabled

### Performance impact

MLflow tracking has minimal overhead, but if needed:
1. Disable auto-logging: `MIND_SWARM_MLFLOW_AUTO_LOG=false`
2. Use selective tracking for specific agents
3. Run MLflow server on a separate machine

## Advanced Configuration

### Custom Tracking URI

For production, use a remote MLflow server:

```bash
export MIND_SWARM_MLFLOW_TRACKING_URI=https://mlflow.company.com
```

### S3 Artifact Storage

Configure MLflow to use S3 for artifacts:

```bash
export MLFLOW_S3_ENDPOINT_URL=https://s3.amazonaws.com
export AWS_ACCESS_KEY_ID=your-key
export AWS_SECRET_ACCESS_KEY=your-secret
```

### Database Backend

For production, use PostgreSQL instead of file storage:

```bash
mlflow server \
    --backend-store-uri postgresql://user:password@host/db \
    --default-artifact-root s3://bucket/path \
    --host 0.0.0.0
```

## Integration with Narrative Logs

MLflow complements the narrative logging system:
- **Narrative logs**: Human-readable story of agent actions
- **MLflow traces**: Technical details of DSPy execution

Both can be used together for complete observability.
