# Templates Code Map

## Overview
This directory contains Jinja2 templates used throughout MindSwarm for generating dynamic content.

## Directory Structure

### /static/
Static prompt templates for agents and system components.

- `shared/` - Shared templates used across multiple agents
  - `tool_usage.j2` - Template for displaying tools to agents
  - `memory_context.j2` - Template for agent memory context
- `agents/` - Agent-specific prompt templates
  - `agent_base.j2` - Base template for all agents
  - Various agent type templates

### /knowledge_packs/
Templates for generating knowledge pack content.

- `project_starter_pack.yaml.j2` - Main template for initial project knowledge packs
- `project_types/` - Additional templates for specific project types
  - `README.md` - Documentation on creating new templates
  - `*.yaml.j2.example` - Example templates for new project types

## Key Templates

### project_starter_pack.yaml.j2
The main template for creating initial project documentation when a new project is created. Features:
- Dynamic content based on project type (basic, python, web, documentation)
- Automatic tagging with project ID for easy filtering
- Project-specific tips and next steps
- Extensible structure for additional sections

**Template Variables:**
- `project_id` - Unique project UUID
- `project_name` - Human-readable project name
- `project_name_sanitized` - Filename-safe version
- `project_type` - Type of project template
- `created_at` - ISO timestamp
- `created_date` - Human-readable date

### tool_usage.j2
Formats tool listings for agent prompts with:
- Visual separators between tools
- Category organization
- Tool instructions and examples
- Quick reference section

## Adding New Templates

### For Knowledge Packs
1. Copy existing template or example
2. Place in appropriate directory
3. Customize sections and content
4. Update any code that loads templates

### For Agent Prompts
1. Add to `/static/agents/` or `/static/shared/`
2. Reference in agent configuration
3. Use consistent variable naming

## Template Best Practices
- Use clear variable names
- Include comments for complex logic
- Provide default values where sensible
- Keep templates focused and modular
- Test with various input scenarios
