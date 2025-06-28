# Project Type Templates

This directory contains additional template variations for different project types.

## Creating New Templates

To create a new project type template:

1. Copy `project_starter_pack.yaml.j2` from the parent directory
2. Rename it to `{project_type}_starter_pack.yaml.j2`
3. Customize the sections, tags, and content for that project type
4. Update the `create_initial_knowledge_pack` function to use the specific template if needed

## Available Variables

All templates have access to these variables:

- `{{ project_id }}` - The unique project UUID
- `{{ project_name }}` - The human-readable project name
- `{{ project_name_sanitized }}` - Safe version for filenames
- `{{ project_type }}` - The project type (basic, python, web, etc.)
- `{{ created_at }}` - ISO format timestamp
- `{{ created_date }}` - Human-readable date

## Template Features

- Use Jinja2 conditionals for project-type specific content
- Include helpful starter information for each project type
- Add relevant tags and categories
- Provide actionable next steps
