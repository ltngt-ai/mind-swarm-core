# Mind-Swarm Core Cleanup - Iteration 2

## Overview
Second iteration to remove remaining legacy code and simplify the structure for M-brain-only architecture.

## Tasks

### 1. Remove Template System (M-brains don't use templates)
- [ ] Delete `src/mind_swarm/agent/template_engine.py`
- [ ] Delete `src/mind_swarm/agent/template_registry.py`
- [ ] Delete `src/mind_swarm/agent/agent_dynamic_prompt.py`
- [ ] Delete `src/mind_swarm/agent/dynamic_prompt_provider.py`
- [ ] Remove template references from runtime components
- [ ] Remove template discovery/loading from runtime loader

### 2. Simplify Tool System (Remove legacy tool loading)
- [ ] Remove legacy tool loading code from `tools_loader.py`
- [ ] Remove tool registry complexity for non-M-brain tools
- [ ] Update tool context to remove project references
- [ ] Remove BaseTool references (M-brains use dict-based tools)

### 3. Rename Directories
- [ ] Rename `mbrain_agent_types` to `agent_types` in runtime
- [ ] Rename `dspy_modules/mbrain_modules` to just `mbrain_modules` in runtime
- [ ] Update all references in core to match new paths

### 4. Remove Legacy Agent Infrastructure
- [ ] Delete `src/mind_swarm/agent/registry.py` (legacy agent registry)
- [ ] Delete `src/mind_swarm/agent/unified_registry.py` (legacy unified registry)
- [ ] Delete `src/mind_swarm/agent/prompt_loader.py` (legacy prompt system)
- [ ] Delete `src/mind_swarm/agent/enhancement.py` (legacy enhancement system)
- [ ] Delete `src/mind_swarm/agent/config.py` (if not used by M-brains)

### 5. Clean Runtime Components
- [ ] Remove template validation from validator
- [ ] Remove template discovery from discovery
- [ ] Remove template loading from loader
- [ ] Remove template hot reload from hot reload system

### 6. Update Documentation
- [ ] Remove references to templates
- [ ] Remove references to legacy tools
- [ ] Update paths for renamed directories

## Files to Search and Clean
- All files with "template" references
- All files with "BaseTool" references
- All files with legacy "agent_types" references
- All files with "project" references (change to "subspace")

## Success Criteria
- No template system remains
- Tool system simplified for M-brain-only use
- Directory structure matches M-brain architecture
- All legacy agent infrastructure removed
- Hot reload works only for M-brain components
