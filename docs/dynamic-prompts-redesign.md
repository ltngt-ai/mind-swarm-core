# Dynamic Prompts System Redesign

## Current State Analysis

### Issues with Current System
1. **Complex and fragile**: 450+ lines of code in `_generate_dynamic_prompt()`
2. **Missing templates**: Security agents reference non-existent templates
3. **Low adoption**: Only 5/20 agent types have dynamic templates configured
4. **Synchronous/async mismatch**: Callback system has known issues
5. **Silent failures**: Template rendering errors fallback to None

### Essential Information by Agent Category

Based on analysis of existing templates and user requirements, here's what different agent types need in their dynamic prompts:

#### 1. All Agents (Base Information)
- Current timestamp
- Unread message count with visual indicator
- Context usage (tokens used/max, percentage)
- Estimated cost

#### 2. Council Members (Minister, Speaker, Scribe, Foreman)
- **Project Goals**: Current project objectives and progress
- **Council Members**: List of other council members with their roles and contact info
- **Project Statistics**: Total agents, active agents, completion status
- **Strategic Decisions Pending**: Items requiring council attention

#### 3. Team Members (Code Engineers, Reviewers, Test Engineers)
- **Current Task**: Name, description, and status
- **Task Manager**: Direct contact to task manager
- **Team Members**: Fellow agents working on same task with their specialties
- **Project Manager**: Contact for escalations

#### 4. UI Agents
- **User Email**: Primary user they're interacting with
- **Send Mail Reminder**: "Always use send_mail to communicate with users"
- **Active Session Info**: Session duration, last user activity
- **User Preferences**: Any stored preferences or context

#### 5. Project Managers
- **User Contact**: Primary user email
- **Team Status**: List of all agents with their current tasks
- **Project Metrics**: Tasks completed, in progress, blocked
- **Resource Usage**: Token consumption, costs by agent

#### 6. Security Agents
- **Security Alerts**: Any pending security issues
- **Monitored Agents**: Agents under security review
- **Policy Violations**: Recent policy violations detected
- **System Health**: Security-relevant metrics

#### 7. Knowledge/Library Agents
- **Recent Queries**: Last 5 knowledge requests
- **Popular Topics**: Most accessed knowledge areas
- **Knowledge Gaps**: Areas lacking documentation
- **Update Queue**: Pending knowledge updates

## Proposed Simplified Design

### Core Principles
1. **Template-based**: Use existing Jinja2 template system
2. **Per-agent-type**: Each agent type gets a focused template
3. **Minimal data gathering**: Only fetch what's displayed
4. **Fail gracefully**: Missing data shows as "N/A", not error
5. **Hot-reloadable**: Templates can be updated without restart

### Implementation Approach

1. **Simplify data gathering**:
   - Create focused data provider methods for each category
   - Only fetch data that will be displayed
   - Cache frequently used data (e.g., team members)

2. **Template structure**:
   ```
   templates/dynamic/
   ├── base.j2              # Minimal base with timestamp/unread
   ├── council_member.j2    # Extends base, adds goals/members
   ├── team_member.j2       # Extends base, adds task/team
   ├── ui_agent.j2          # Extends base, adds user/reminder
   ├── project_manager.j2   # Extends base, adds team overview
   ├── security_agent.j2    # Extends base, adds security info
   └── knowledge_agent.j2   # Extends base, adds query info
   ```

3. **Agent type mapping**:
   - Map each agent type to appropriate template
   - Use sensible defaults (base.j2) for unmapped types
   - Allow override via agent type YAML

4. **Data providers**:
   - `get_council_data()`: Goals, member list
   - `get_team_data()`: Task info, team members
   - `get_ui_data()`: User email, session info
   - `get_security_data()`: Alerts, violations
   - `get_knowledge_data()`: Recent queries, topics

### Benefits
1. **Simpler**: Each template focuses on specific needs
2. **Maintainable**: Clear separation of concerns
3. **Extensible**: Easy to add new agent types
4. **Reliable**: Graceful handling of missing data
5. **Performant**: Only fetch displayed data

## Tag-Based System Design

### Why Tags?
The initial design mapped agent types directly to templates, but this creates an anti-pattern:
- Adding new agent types requires modifying core code
- No flexibility for variations within agent types
- Violates open-closed principle

### Tag-Based Solution
1. **Agent types define tags**: Each agent type YAML can specify `dynamic_prompt_tags`
2. **Tags map to templates**: A configuration file maps tags to templates
3. **Priority-based matching**: First matching tag determines the template
4. **Extensible**: New agent types just need appropriate tags

### Example Agent Configuration
```yaml
agent_type: ui
# ... other config ...
dynamic_prompt_tags:
  - user_facing  # This tag maps to ui_agent.j2 template

agent_type: project_minister
# ... other config ...
tags:
  - project_council  # Regular tags
dynamic_prompt_tags:
  - council  # Specific tag for dynamic prompts
```

### Tag Mapping Configuration
The `tag_mapping.yaml` file defines which tags use which templates:
```yaml
tag_mappings:
  - tag: council
    template: council_member.j2
  - tag: user_facing
    template: ui_agent.j2
  - tag: team_member
    template: team_member.j2
  # etc...
```

### Benefits of Tag Approach
1. **No core code changes**: Add new agent types without touching the provider
2. **Flexible**: Agents can choose their dynamic prompt style via tags
3. **Opt-in**: Agents without tags don't get dynamic prompts
4. **Multiple tags**: Agents can have fallback options
5. **Clear separation**: Runtime configuration vs code

## Implementation Status

### Completed
1. ✅ Created simplified template hierarchy:
   - `base.j2` - Minimal status for all agents
   - `council_member.j2` - For minister, speaker, scribe, foreman
   - `team_member.j2` - For engineers and team workers
   - `ui_agent.j2` - For UI agents with user interaction
   - `project_manager.j2` - For project oversight roles
   - `security_agent.j2` - For security specialists
   - `knowledge_agent.j2` - For librarians and archivists

2. ✅ Created `template_mapping.yaml` configuration:
   - Maps agent types to templates automatically
   - No need for dynamic_template in agent YAMLs
   - Supports template categories for easier management

3. ✅ Implemented `DynamicPromptProvider` class:
   - Focused data gathering methods per category
   - Automatic template selection based on agent type
   - Graceful error handling with sensible defaults

4. ✅ Created `generate_dynamic_prompt_v2` function:
   - Drop-in replacement for the complex method
   - Uses the new provider and mapping system
   - Maintains compatibility with narrative logging

5. ✅ Cleaned up agent type YAMLs:
   - Removed dynamic_template fields
   - System now uses automatic mapping

### Integration Steps

To integrate the new system:

1. Replace `Agent._generate_dynamic_prompt` with:
   ```python
   from mind_swarm.agent.agent_dynamic_prompt_v2 import generate_dynamic_prompt_v2

   async def _generate_dynamic_prompt(self) -> str | None:
       return await generate_dynamic_prompt_v2(self)
   ```

2. The new system will:
   - Automatically select templates based on agent type
   - Only gather data that's actually displayed
   - Fail gracefully with None instead of complex fallbacks
   - Log less verbosely while maintaining narrative logs

### Next Steps

1. Add data provider implementations for:
   - Project goals (council members)
   - Task information (team members)
   - Security alerts (security agents)
   - Knowledge queries (library agents)

2. Test with various agent types to ensure templates render correctly

3. Monitor performance improvements from simplified data gathering
