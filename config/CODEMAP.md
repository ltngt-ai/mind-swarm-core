# Configuration Directory - Code Map

## Overview
Hierarchical YAML configuration system for MindSwarm. Configurations cascade from defaults through environment-specific settings to runtime overrides.

## Structure

### config.yaml
Main configuration file with system defaults:
```yaml
server:
  host: localhost
  port: 8000
    
ai_providers:
  openrouter:
    default_model: openai/gpt-3.5-turbo
    base_url: https://openrouter.ai/api/v1
    
```

### environments/
Environment-specific overrides:
- `development.yaml` - Local development settings
- `test.yaml` - Test environment configuration  
- `production.yaml` - Production settings

## Configuration Loading

### Hierarchy
1. Load base `config.yaml`
2. Merge environment config (based on `MINDSWARM_ENV`)
3. Apply agent-specific settings
4. Apply runtime overrides

### Environment Selection
```bash
# Development (default)
MINDSWARM_ENV=development ./run_server.sh

# Production
MINDSWARM_ENV=production ./run_server.sh

# Test
MINDSWARM_ENV=test pytest
```

## Key Configurations

### Server Settings
- Host and port bindings
- WebSocket configuration
- CORS settings
- Logging levels

### AI Provider Settings
- Provider selection (OpenRouter, etc.)
- Model selection
- API keys (via environment variables)
- Rate limiting

## Best Practices

### Security
- Never commit secrets to config files
- Use environment variables for sensitive data
- Different keys for each environment

### Organization
- Group related settings together
- Use meaningful names
- Document non-obvious settings

### Overrides
- Minimize production overrides
- Test with production config locally
- Version control all configs