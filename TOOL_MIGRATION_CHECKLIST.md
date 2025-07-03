# Mind-Swarm Tools Migration Checklist

This checklist tracks the migration of 77 tools from mindswarm-core-private to mindswarm-runtime.

## Migration Status Overview
- **Total Tools**: 77
- **Migrated**: 4
- **In Progress**: 0
- **Remaining**: 73

## Priority 1 - Critical (15 tools)
*Basic agent operation and communication - required for any agent to function*

### Communication (2 tools)
- [x] `communication/check_mail.py` - Check incoming mail messages ✅
- [x] `communication/send_mail.py` - Send mail messages to other agents ✅

### Agent Management (5 tools)
- [ ] `agent/create_agent.py` - Create new agents
- [ ] `agent/get_agent_status.py` - Get agent status information
- [ ] `agent/list_agent_types.py` - List available agent types
- [ ] `agent/list_agents.py` - List all agents in the system
- [ ] `agent/terminate_agent.py` - Terminate an agent

### Basic File Operations (4 tools)
- [ ] `readonly_filesystem/get_file_content.py` - Read file contents
- [ ] `readonly_filesystem/list_directory.py` - List directory contents
- [ ] `readonly_filesystem/search_files.py` - Search for files
- [ ] `write_filesystem/write_file.py` - Write content to files

### Code Execution (1 tool)
- [ ] `code_execution/execute_command.py` - Execute system commands

### Self Management (1 tool)
- [ ] `self_management/complete_purpose.py` - Mark agent purpose as complete

### Advanced Communication (2 tools)
- [x] `advanced_communication/list_mailboxes.py` - List available mailboxes ✅
- [x] `advanced_communication/reply_mail.py` - Reply to mail messages ✅

## Priority 2 - Core (27 tools)
*Project/task management, Git operations, essential workflows*

### Project Management (5 tools)
- [ ] `project_creation/create_project.py` - Create new projects
- [ ] `project_creation/import_project.py` - Import existing projects
- [ ] `project_management/create_task.py` - Create tasks
- [ ] `project_management/list_project_tasks.py` - List project tasks
- [ ] `ui/list_projects.py` - List all projects

### Task Management (2 tools)
- [ ] `task_management/get_task_info.py` - Get task information
- [ ] `task_management/update_task_status.py` - Update task status

### Git Operations (14 tools)
- [ ] `git/git_init.py` - Initialize git repository
- [ ] `git/git_status.py` - Check git status
- [ ] `git/git_add.py` - Stage files for commit
- [ ] `git/git_commit.py` - Commit changes
- [ ] `git/git_diff.py` - Show differences
- [ ] `git/git_log.py` - Show commit history
- [ ] `git/git_branch.py` - Manage branches
- [ ] `git/git_checkout.py` - Switch branches
- [ ] `git/git_merge.py` - Merge branches
- [ ] `git/git_stash.py` - Stash changes
- [ ] `git/git_worktree_add.py` - Add git worktree
- [ ] `git/git_worktree_list.py` - List git worktrees
- [ ] `git/git_worktree_remove.py` - Remove git worktree
- [ ] `git/git_worktree_prune.py` - Prune git worktrees

### Context Management (5 tools)
- [ ] `context_management/get_context_stats.py` - Get context statistics
- [ ] `context_management/compact_context.py` - Compact agent context
- [ ] `context_management/pause_agent.py` - Pause agent execution
- [ ] `context_management/resume_agent.py` - Resume agent execution
- [ ] `context_management/set_context_policy.py` - Set context management policy

### File Search (1 tool)
- [ ] `readonly_filesystem/find_pattern.py` - Find patterns in files

## Priority 3 - Important (23 tools)
*GitHub integration, analysis tools, UI tools, auth*

### GitHub Integration (9 tools)
- [ ] `github/repository/get_repository.py` - Get repository information
- [ ] `github/issues/create_issue.py` - Create GitHub issue
- [ ] `github/issues/list_issues.py` - List GitHub issues
- [ ] `github/issues/update_issue.py` - Update GitHub issue
- [ ] `github/pull_requests/create_pull_request.py` - Create pull request
- [ ] `github/pull_requests/list_pull_requests.py` - List pull requests
- [ ] `github/pull_requests/merge_pull_request.py` - Merge pull request
- [ ] `github/pull_requests/update_pull_request.py` - Update pull request

### Analysis Tools (4 tools)
- [ ] `analysis/get_project_structure.py` - Get project structure overview
- [ ] `analysis/analyze_dependencies.py` - Analyze project dependencies
- [ ] `analysis/analyze_languages.py` - Analyze programming languages used
- [ ] `analysis/find_similar_code.py` - Find similar code patterns

### Auth Management (7 tools)
- [ ] `auth/register_user.py` - Register new user
- [ ] `auth/validate_user_credentials.py` - Validate user credentials
- [ ] `auth/create_user_session.py` - Create user session
- [ ] `auth/validate_session_token.py` - Validate session token
- [ ] `auth/refresh_auth_token.py` - Refresh authentication token
- [ ] `auth/invalidate_session.py` - Invalidate user session
- [ ] `auth/record_failed_attempt.py` - Record failed login attempt

### UI Tools (2 tools)
- [ ] `ui/delete_project.py` - Delete a project
- [ ] `ui/detach_project.py` - Detach a project

### CLI Tools (1 tool)
- [ ] `cli/log_viewer.py` - View agent logs

## Priority 4 - Advanced (12 tools)
*Knowledge packs, scheduling, specialized tools*

### Scheduling (3 tools)
- [ ] `scheduling/schedule_wakeup.py` - Schedule agent wakeup
- [ ] `scheduling/list_scheduled_wakeups.py` - List scheduled wakeups
- [ ] `scheduling/cancel_scheduled_wakeup.py` - Cancel scheduled wakeup

### Knowledge Management (2 tools)
- [ ] `knowledge/list_knowledge_packs.py` - List available knowledge packs
- [ ] `knowledge/explore_knowledge_pack.py` - Explore knowledge pack contents

### AI Model Management (2 tools)
- [ ] `ai/list_available_models.py` - List available AI models
- [ ] `ai/get_model_capabilities.py` - Get AI model capabilities

### Team Management (2 tools)
- [ ] `team/assign_task_team.py` - Assign task to team
- [ ] `team/get_team_context.py` - Get team context information

### Janitor/Cleanup (4 tools)
- [ ] `janitor/list_agents_for_cleanup.py` - List agents for cleanup
- [ ] `janitor/get_agent_lifecycle_state.py` - Get agent lifecycle state
- [ ] `janitor/update_agent_lifecycle_state.py` - Update agent lifecycle state
- [ ] `janitor/delete_agent_safely.py` - Safely delete agent

## Infrastructure Files to Migrate
These support files need to be migrated alongside the tools:

- [ ] `yaml_tool_mixin.py` - YAML tool configuration mixin
- [ ] `filesystem_utils.py` - Filesystem utilities
- [ ] `mailbox_utils.py` - Mailbox utilities
- [ ] `base_github_tool.py` - Base class for GitHub tools
- [ ] `project_creation_utils.py` - Project creation utilities

## Migration Process
1. Start with Priority 1 tools to establish basic agent functionality
2. Migrate supporting infrastructure files as needed
3. Move to Priority 2 to enable core workflows and Git operations
4. Add Priority 3 for full GitHub integration and user management
5. Complete with Priority 4 for advanced features

## Notes
- Each tool should be migrated with its YAML definition
- Test each tool after migration
- Update imports to use new paths
- Ensure tools work with the runtime loading system
