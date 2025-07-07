# Training Data Collection for DSPy Optimization

Mind-Swarm now includes automatic training data collection for agent decision-making, particularly focused on the Project Foreman agent. This data can be used to optimize agent behaviors using DSPy.

## Overview

The training data collection system automatically captures:
- Decision context (what information was available)
- Reasoning process (why the agent made specific choices)
- Actions taken (which tools were used with what parameters)
- Outcomes (success/failure and quality metrics)

## How It Works

### Automatic Collection

Training data collection is **enabled by default** for Project Foreman agents. When a foreman agent uses tools, the system automatically:

1. Captures the input context and arguments
2. Records any reasoning from the agent's monologue
3. Logs the tool execution and results
4. Tracks outcomes when tasks are completed

### Data Storage

Training data is stored in project-specific directories:
```
<project_path>/.mind_swarm/training_data/
├── project_foreman_decisions.jsonl
└── task_outcomes.jsonl
```

### Decision Types

The system tracks different types of decisions:
- `task_creation` - Breaking down requests into tasks
- `task_assignment` - Assigning tasks to agents
- `task_monitoring` - Checking task progress
- `task_reassignment` - Moving tasks between agents
- `communication` - Agent communication decisions
- `general_tool_use` - Other tool usage

## Enabling/Disabling Collection

### Per-Project Control

```python
from mind_swarm.services.training_data_service import get_training_data_service

service = get_training_data_service()

# Disable for a specific project
service.disable_for_project("project_id")

# Re-enable for a project
service.enable_for_project("project_id")
```

### Global Control

Training data collection can be disabled globally by setting:
```python
service._enabled = False
```

## Exporting Training Data

Use the export script to prepare data for DSPy optimization:

```bash
# Export with default settings (quality >= 0.8)
python scripts/export_training_data.py <project_id>

# Export with custom quality threshold
python scripts/export_training_data.py <project_id> --min-quality 0.6

# Export to specific file
python scripts/export_training_data.py <project_id> -o my_training_data.json
```

## Data Format

Exported data follows this format:
```json
{
  "context": {
    "tool_name": "assign_task",
    "tool_args": {...},
    "agent_context": {...}
  },
  "reasoning": "I am assigning this task to engineer-42 because...",
  "action": {
    "tool": "assign_task",
    "output": {...}
  },
  "outcome": "success",
  "quality_score": 0.9
}
```

## Integration with DSPy

The exported data can be used to train DSPy models:

```python
import dspy
from pathlib import Path
import json

# Load training data
with open("foreman_training_data.json") as f:
    training_data = json.load(f)

# Convert to DSPy examples
examples = []
for item in training_data:
    example = dspy.Example(
        context=item["context"],
        reasoning=item["reasoning"],
        action=item["action"]["tool"],
        quality=item["quality_score"]
    )
    examples.append(example)

# Use for optimization
# ... DSPy optimization code ...
```

## Best Practices

1. **Let data accumulate**: Allow the foreman to make 50-100 decisions before exporting
2. **Review quality scores**: Only high-quality decisions (score >= 0.8) should be used for training
3. **Provide feedback**: Update decision outcomes with quality scores for better training data
4. **Clean old data**: Periodically archive old training data to keep files manageable

## Privacy and Security

- Training data may contain sensitive project information
- Data is stored locally within project directories
- No data is sent externally unless explicitly exported
- Consider sanitizing data before sharing or using for training

## Troubleshooting

### No data being collected
- Ensure training data service is registered and enabled
- Check that agents have `agent_type` in their context
- Verify project paths are accessible

### Missing reasoning
- Encourage agents to use monologue before tool use
- Update agent prompts to include reasoning instructions
- Check the reasoning extraction logic matches your agent's output format

### Low quality scores
- Implement outcome tracking for completed tasks
- Provide feedback on task completion quality
- Adjust quality thresholds based on your needs
