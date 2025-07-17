# Mind-Swarm Core Cleanup Tracking

## Overview
Removing all project-related functionality and non-M-brain agent implementations from mind-swarm-core, keeping only M-brain agents and subspace functionality.

## Phase 1: Project Infrastructure Removal
- [ ] Delete `src/mind_swarm/services/project_service.py`
- [ ] Delete `src/mind_swarm/schemas/task.py`
- [ ] Delete `src/mind_swarm/services/task_service.py`
- [ ] Delete `src/mind_swarm/utils/project_utils.py`
- [ ] Delete `scripts/export_training_data.py`
- [ ] Update `src/mind_swarm/server/main.py` - Remove ProjectService initialization
- [ ] Update `src/mind_swarm/tools/tool_context.py` - Remove project_service property
- [ ] Update storage classes to remove project references

## Phase 2: Legacy Agent System Removal
- [ ] Delete `src/mind_swarm/agent/agent.py`
- [ ] Delete `src/mind_swarm/agent/ai_execution/ai_loop.py`
- [ ] Delete `src/mind_swarm/agent/ai_execution/ai_loop_factory.py`
- [ ] Delete `src/mind_swarm/agent/ai_execution/ai_loop_manager.py`
- [ ] Delete `src/mind_swarm/agent/creation.py`
- [ ] Delete `src/mind_swarm/agent/lifecycle.py`
- [ ] Delete `src/mind_swarm/agent/resurrection.py`
- [ ] Delete `src/mind_swarm/agent/agent_session.py`
- [ ] Update `src/mind_swarm/services/agents/agent_manager.py` - Remove create_agent() method
- [ ] Evaluate `src/mind_swarm/services/agents/mcp_user_agent.py`

## Phase 3: Dependency Cleanup
- [x] Update imports in affected files (68 files with "project" references)
- [x] Clean memory providers of project references
- [x] Update or remove training data service
- [x] Remove project-related tool utilities
- [x] Fix import errors after legacy agent removal

## Phase 4: External Component Updates
- [x] Clean runtime repository of legacy agent types
- [x] Update documentation (CLAUDE.md)
- [x] Update code maps
- [x] Remove legacy agent_types directory
- [x] Remove tools directory (M-brains use dspy_modules)
- [x] Remove templates directory (M-brains don't use templates)
- [x] Remove project-related scripts and tests
- [x] Update runtime README for M-brain architecture

## Phase 5: Testing & Validation
- [ ] Remove project-related tests
- [ ] Remove legacy agent tests
- [ ] Update test infrastructure
- [ ] Validate M-brain-only functionality

## Files to Delete

### Project Infrastructure (5 files)
1. `src/mind_swarm/services/project_service.py` - Main project service (559 lines)
2. `src/mind_swarm/schemas/task.py` - Task schemas
3. `src/mind_swarm/services/task_service.py` - Task service
4. `src/mind_swarm/utils/project_utils.py` - Project utilities
5. `scripts/export_training_data.py` - Project-dependent script

### Legacy Agent System (8 files)
1. `src/mind_swarm/agent/agent.py` - Legacy Agent class (~1000 lines)
2. `src/mind_swarm/agent/ai_execution/ai_loop.py` - Legacy AI loop
3. `src/mind_swarm/agent/ai_execution/ai_loop_factory.py` - AI loop factory
4. `src/mind_swarm/agent/ai_execution/ai_loop_manager.py` - AI loop manager
5. `src/mind_swarm/agent/creation.py` - Legacy agent creation
6. `src/mind_swarm/agent/lifecycle.py` - Legacy lifecycle management
7. `src/mind_swarm/agent/resurrection.py` - Legacy resurrection
8. `src/mind_swarm/agent/agent_session.py` - Legacy session management

## Files to Update (Major Changes)

### Server & Core (3 files)
1. `src/mind_swarm/server/main.py` - Remove ProjectService initialization
2. `src/mind_swarm/tools/tool_context.py` - Remove project_service property
3. `src/mind_swarm/services/agents/agent_manager.py` - Remove legacy agent methods

### Import Updates Needed (65+ files)
All files in the grep results that reference project services or legacy agents need import cleanup.

## Success Criteria
- [x] Plan created and approved
- [x] No project-related code remains in core
- [x] Only M-brain agents are supported
- [x] Server starts successfully without project services
- [x] Subspace functionality remains intact
- [x] M-brain agent creation works correctly
- [ ] All tests pass with M-brain-only architecture (Phase 5)
- [ ] Runtime repository cleaned (Phase 4)

## Notes
- Taking incremental approach (phase by phase)
- Testing after each major deletion
- Preserving subspace functionality
- Ensuring M-brain agent creation still works

Started: [Current Date]
