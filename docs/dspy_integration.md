# DSPy Integration for Mind-Swarm

This document describes the DSPy integration architecture for Mind-Swarm, enabling systematic optimization of agent prompts and multi-agent coordination.

## Overview

DSPy (Declarative Self-improving Python) is a framework that treats prompts as programs that can be optimized rather than hand-crafted strings. The Mind-Swarm DSPy integration provides:

- **Automatic prompt optimization** for all agent types
- **Multi-agent coordination optimization**
- **Systematic performance improvements** through data-driven optimization
- **Hot-reload compatibility** for continuous improvement

## Architecture

### Core Components

```
src/mind_swarm/dspy_integration/
├── core/
│   ├── base.py          # Base classes (DSPyModule, DSPySignature)
│   ├── config.py        # Configuration management
│   └── metrics.py       # Evaluation metrics
├── adapters/
│   └── openrouter.py    # OpenRouter adapter for DSPy
├── modules/
│   ├── agent.py         # Generic optimized agent
│   ├── prompt_engine.py # Prompt generation engine
│   └── project_foreman.py # Project foreman specific module
├── optimizers/
│   └── agent_optimizer.py # Agent optimization logic
└── utils/
    └── ...              # Utility functions
```

### Key Classes

#### DSPyModule
Base class for all DSPy modules in Mind-Swarm:
```python
class MyModule(DSPyModule):
    def build_module(self) -> dspy.Module:
        # Build DSPy module structure
        pass
```

#### DSPySignature
Defines input/output specifications:
```python
signature = DSPySignature(
    input_fields={"task": "Task description"},
    output_fields={"plan": "Action plan"}
)
```

#### MindSwarmMetric
Composite metric for evaluating optimizations:
- Task completion quality (40%)
- Context relevance (30%)
- Coordination efficiency (30%)

## Usage

### Basic Setup

1. **Configure DSPy with OpenRouter:**
```python
from mind_swarm.dspy_integration.adapters.openrouter import OpenRouterAdapter

adapter = OpenRouterAdapter()
adapter.configure(
    api_key="your-openrouter-key",
    model="google/gemini-2.0-flash-001"
)
```

2. **Create an optimized agent module:**
```python
from mind_swarm.dspy_integration.modules.agent import OptimizedAgent

agent = OptimizedAgent(agent_type="project_foreman")
```

3. **Generate optimized prompts:**
```python
prompt = agent.get_optimized_prompt(
    task_description="Plan the authentication system",
    context={"project_id": "webapp-001"},
    available_tools=["create_task", "send_mail"]
)
```

### Optimization Process

1. **Create training examples:**
```python
examples = [
    dspy.Example(
        task_description="Implement user auth",
        context="Web app project",
        expected_actions="1. Design schema\n2. Implement JWT"
    ).with_inputs("task_description", "context")
]
```

2. **Run optimization:**
```python
from mind_swarm.dspy_integration.optimizers.agent_optimizer import AgentOptimizer

optimizer = AgentOptimizer()
optimized_module = optimizer.optimize_agent(
    agent_module=agent,
    training_examples=examples
)
```

3. **Save and deploy:**
```python
optimized_module.save("/path/to/optimized_agent.pkl")
```

### Integration with Existing Mind-Swarm

The DSPy integration is designed to work seamlessly with the existing Mind-Swarm architecture:

1. **Hot-Reload Support:**
   - Optimized modules can be hot-reloaded without restarting
   - Place optimized modules in runtime directories
   - System automatically picks up changes

2. **Backward Compatibility:**
   - Falls back to traditional templates if optimization fails
   - Gradual migration path from static to optimized prompts

3. **Multi-Agent Coordination:**
   - Optimize agent handoffs and communication patterns
   - Improve task distribution based on agent capabilities

## Configuration

### Environment Variables

```bash
# Required
OPENROUTER_API_KEY=your-key

# Optional
DSPY_MODEL_NAME=google/gemini-2.0-flash-001
DSPY_OPTIMIZATION_CACHE_DIR=/tmp/mindswarm/dspy_cache
DSPY_ENABLE_HOT_RELOAD=true
```

### Configuration File

```python
from mind_swarm.dspy_integration.core.config import DSPyConfig

config = DSPyConfig(
    model_name="google/gemini-2.0-flash-001",
    optimization_timeout=1200,  # 20 minutes
    max_optimization_trials=20,
    enable_hot_reload=True
)
```

## Optimization Strategies

### 1. Individual Agent Optimization

Optimize each agent type separately:
```python
# Optimize project_foreman
foreman_module = ProjectForemanModule()
optimized_foreman = optimizer.optimize_agent(
    foreman_module,
    foreman_training_examples
)

# Optimize code_engineer
engineer_module = CodeEngineerModule()
optimized_engineer = optimizer.optimize_agent(
    engineer_module,
    engineer_training_examples
)
```

### 2. Multi-Agent Workflow Optimization

Optimize entire workflows:
```python
workflow = MultiAgentWorkflow([
    foreman_module,
    engineer_module,
    reviewer_module
])
optimized_workflow = optimizer.optimize_workflow(
    workflow,
    workflow_examples
)
```

### 3. Continuous Optimization

Set up periodic re-optimization:
```python
scheduler = OptimizationScheduler(
    schedule="daily",
    min_new_examples=50
)
scheduler.add_module(agent_module)
scheduler.start()
```

## Metrics and Evaluation

### Built-in Metrics

1. **TaskCompletionMetric**: Evaluates if tasks are completed correctly
2. **ContextRelevanceMetric**: Measures context utilization
3. **CoordinationEfficiencyMetric**: Assesses multi-agent coordination

### Custom Metrics

Create custom metrics for specific needs:
```python
class DomainSpecificMetric(BaseMetric):
    def evaluate(self, example, prediction, trace=None):
        # Custom evaluation logic
        score = calculate_domain_score(prediction)
        return MetricResult(score=score)
```

## Best Practices

### 1. Training Data Quality
- Provide diverse, high-quality examples
- Include both positive and negative examples
- Cover edge cases and failure modes

### 2. Incremental Optimization
- Start with one agent type
- Validate improvements before expanding
- Monitor performance metrics

### 3. Cost Management
- Use cost estimation before optimization
- Start with fewer trials for testing
- Cache optimization results

### 4. Testing
- Always test optimized modules before deployment
- Compare against baseline performance
- Use A/B testing in production

## Example: Optimizing Project Foreman

```python
# 1. Setup
from mind_swarm.dspy_integration.adapters.openrouter import OpenRouterAdapter
from mind_swarm.dspy_integration.modules.project_foreman import ProjectForemanModule
from mind_swarm.dspy_integration.optimizers.agent_optimizer import AgentOptimizer

# 2. Configure
adapter = OpenRouterAdapter()
adapter.configure()

# 3. Create module
foreman = ProjectForemanModule()

# 4. Create training data
examples = create_foreman_training_examples()  # Your examples

# 5. Optimize
optimizer = AgentOptimizer()
optimized_foreman = optimizer.optimize_agent(
    foreman,
    examples,
    validation_split=0.2
)

# 6. Evaluate
results = optimizer.evaluate_optimization(
    original_module=foreman,
    optimized_module=optimized_foreman,
    test_examples=test_examples
)

print(f"Improvement: {results['summary']['improvement_percentage']:.1f}%")

# 7. Deploy
optimized_foreman.save("runtime/optimized/project_foreman.pkl")
```

## Troubleshooting

### Common Issues

1. **Import Error for dspy.OpenAI**
   - DSPy uses `dspy.OpenAI` not `from dspy import OpenAI`
   - Update imports accordingly

2. **Optimization Timeout**
   - Reduce number of trials
   - Use smaller training sets
   - Increase timeout in config

3. **Memory Issues**
   - Use batch optimization
   - Reduce model context length
   - Enable caching

### Debug Mode

Enable detailed logging:
```python
import logging
logging.getLogger("mind_swarm.dspy_integration").setLevel(logging.DEBUG)
```

## Future Enhancements

1. **Automatic Example Generation**
   - Generate training examples from agent execution logs
   - Use successful task completions as positive examples

2. **Multi-Model Optimization**
   - Optimize for multiple models simultaneously
   - Select best model per agent type

3. **Federated Optimization**
   - Share optimization results across Mind-Swarm instances
   - Privacy-preserving optimization

4. **Real-time Adaptation**
   - Adjust prompts based on live performance
   - Online learning from user feedback

## Resources

- [DSPy Documentation](https://github.com/stanfordnlp/dspy)
- [OpenRouter API](https://openrouter.ai/docs)
- [Mind-Swarm Architecture](../README.md)

## Contributing

When contributing to the DSPy integration:

1. Add tests for new modules
2. Document optimization strategies
3. Share successful prompt optimizations
4. Report performance improvements

## License

Same as Mind-Swarm core project.
