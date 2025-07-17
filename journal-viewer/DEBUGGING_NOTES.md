# Journal Truncation Issue - Debugging Notes

## CONFIRMED FACTS:

1. **The journal file is truncated in the core:**
   - Backend reports: Execution 3 has 3 sub-executions
   - Last sub-execution is KnowledgeThinking that outputs `tool_name: create_task`
   - But `tools_called` array is EMPTY - the tool was never executed
   - This is IMPOSSIBLE - if KnowledgeThinking says to call create_task, there must be more execution after

2. **The viewer is working correctly:**
   - Shows exactly what's in the journal file
   - Backend sends all data it has
   - Frontend displays all data it receives

3. **The issue is in mind-swarm-core journal writing:**
   - The journal is being saved/flushed BEFORE the execution completes
   - Execution 3 (KnowledgeBrainExecution) is incomplete
   - Missing: tool execution, subsequent planning/thinking cycles

## WHAT NEEDS TO BE FIXED:
The journal writing logic in mind-swarm-core needs to be fixed to ensure complete executions are written before saving.

## DO NOT WASTE TIME ON:
- Journal viewer code (it's working fine)
- WebSocket issues (data transmission is fine)
- React rendering issues (display is correct)
