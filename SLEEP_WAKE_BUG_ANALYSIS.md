# Sleep/Wake Bug Analysis - Newly Created Agents Don't Wake on Mail

## THE BUG
**Problem**: Newly created agents don't wake up when they receive mail without a server restart.

**Test Procedure**:
1. Restart server
2. Delete agent (`rm -rf ~/mind-swarm-test/subspaces/mayor-test-1/home/repo-knowledge-builder`)
3. Auth: `./mind-swarm auth login -u test@example.com -p TestPassword123!`
4. Send message: `./mind-swarm chat mayor@mayor-test-1.local.mind-swarm.ai -m 'can you build knowledge on the tiny_imageformat repo please?'`

**Expected**: Mayor creates repo-knowledge-builder, sends it mail, repo-knowledge-builder wakes and processes mail
**Actual**: Mayor creates repo-knowledge-builder, sends it mail, but repo-knowledge-builder NEVER wakes up

## WHAT WORKS
- Mayor receives mail and wakes up ✅
- Mayor creates repo-knowledge-builder agent successfully ✅
- Mayor sends mail to repo-knowledge-builder ✅
- Agent is created in correct user subspace (not system) ✅
- Security holes fixed - no more fallback to system paths ✅

## WHAT DOESN'T WORK
- Newly created repo-knowledge-builder never wakes when receiving mail ❌
- No `[WAKE]` events in server logs for the new agent ❌

## KEY TECHNICAL DETAILS

### Architecture Overview
- **FQN Format**: Agents stored in lifecycle manager with FQN: `{agent_id}.{subspace_name}`
- **Registry System**: PathManager uses subspace registry to map subspace names to paths
- **Sleep/Wake Manager**: Handles mail-triggered wake events via `handle_mail_wake()`

### Recent Fixes Applied
1. **Fixed executor association** (agent_manager.py:378):
   ```python
   # OLD (BROKEN):
   context = lifecycle_manager.get_agent_context(agent_id)

   # NEW (FIXED):
   context = lifecycle_manager.get_agent_context(fqn_agent_id)
   ```

2. **Removed SubspaceService from registry** - prevents security violations
3. **Fixed all PathManager methods** - use registry instead of user_id parameters
4. **Fixed WebSocket mail delivery** - was broken by changes

### Current Flow Analysis
1. **Agent Creation** (works):
   - Mayor calls `get_or_create_agent("repo_knowledge_builder")`
   - Agent created with FQN: `repo-knowledge-builder.mayor-test-1`
   - Executor instance properly associated with lifecycle context ✅
   - Mailbox registered ✅

2. **Mail Sending** (works):
   - Mayor sends mail to `repo-knowledge-builder@mayor-test-1.local.mind-swarm.ai` ✅

3. **Wake Process** (BROKEN):
   - Sleep/wake manager `handle_mail_wake()` called
   - Should parse email and find lifecycle context
   - Should wake agent and execute
   - **NO [WAKE] LOGS FOUND** ❌

## ROOT CAUSE IDENTIFIED

The bug is NOT in the sleep/wake manager or email parsing. The real issue is a registration gap:

### Server Startup Process (agent_manager.py:148-172)
- `load_existing_agents()` discovers existing agents from filesystem
- Registers their **mailboxes** with the mailbox system
- **DOES NOT** recreate M-Brain lifecycle contexts

### New Agent Creation Process (agent_manager.py:368-374)
- Creates M-Brain lifecycle context with FQN: `agent_id.subspace_name`
- Associates executor with context
- Registers mailbox

### Wake Handler Lookup (mbrain_sleep_wake_manager.py:115-125)
```python
# Try with FQN first (for newly created agents)
fqn_agent_id = f"{agent_id}.{subspace_or_project}"
context = lifecycle_manager.get_agent_context(fqn_agent_id)

# Fallback to simple agent_id for backwards compatibility
if not context:
    context = lifecycle_manager.get_agent_context(agent_id)
```

**The Bug**: After server restart, existing agents have mailboxes registered but NO M-Brain lifecycle contexts. The sleep/wake manager can't find contexts that don't exist.

## FILES TO INVESTIGATE

### Primary Suspects
1. **mbrain_sleep_wake_manager.py:91-136** - `handle_mail_wake()` method
2. **mbrain_lifecycle.py:472-481** - `get_agent_context()` method
3. **mailbox.py** - Mail routing and wake handler registration

### Key Questions
1. Is `handle_mail_wake()` being called at all for the new agent?
2. Is email parsing working correctly? (`repo-knowledge-builder@mayor-test-1.local.mind-swarm.ai`)
3. Is lifecycle context lookup finding the agent? (Should use FQN: `repo-knowledge-builder.mayor-test-1`)
4. Is the executor instance properly stored in the context?

## FIX STRATEGY

The solution is to recreate M-Brain lifecycle contexts for existing agents during server startup.

### Option 1: Modify `load_existing_agents()` (Recommended)
Update `agent_manager.py:134-175` to:
1. Discover existing M-Brain agents
2. Register their mailboxes (already done)
3. **Recreate M-Brain lifecycle contexts with FQN**
4. Load agent sessions and associate executors

### Option 2: Lazy Context Creation
Modify `wake_and_execute_mbrain()` to create missing contexts on-demand, but this adds complexity.

### Key Requirements for Fix:
- Use FQN format: `agent_id.subspace_name` (matches new agent creation)
- Recreate lifecycle contexts during server startup
- Associate executors properly
- Maintain existing mailbox registration

## PREVIOUS FALSE ANALYSIS
❌ **I incorrectly claimed the bug was fixed** - the repo-knowledge-builder agent has logs from CREATION, not from waking up on mail. The bug still exists.

## ENVIRONMENT
- Server: Mind-Swarm Core at `/home/deano/projects/mind-swarm-core`
- User subspace: `~/mind-swarm-test/subspaces/mayor-test-1/`
- CLI: `/home/deano/projects/mind-swarm-cli-ui/mind-swarm`

## NEXT STEPS
1. Clean context and continue investigation
2. Focus on sleep/wake manager mail handling flow
3. Add proper debug logging to trace the issue
4. Test systematically and verify each step
