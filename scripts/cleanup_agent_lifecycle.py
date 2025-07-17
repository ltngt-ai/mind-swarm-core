#!/usr/bin/env python3
"""
Clean up M-Brain lifecycle contexts to resolve conflicts.

This script removes any existing lifecycle contexts for the test user agent
to ensure a clean state for testing.
"""

import sys
from pathlib import Path

# Add the src directory to Python path so we can import mind_swarm modules
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from mind_swarm.agent.mbrain.mbrain_lifecycle import get_lifecycle_manager


def cleanup_agent_lifecycle():
    """Clean up M-Brain lifecycle contexts."""
    lifecycle_manager = get_lifecycle_manager()
    
    # List all existing contexts
    all_contexts = lifecycle_manager.list_agents()
    print(f"📋 Found {len(all_contexts)} M-Brain agents in lifecycle manager:")
    
    for context in all_contexts:
        print(f"  - {context.agent_id} ({context.current_state.value})")
    
    # Clean up test user agent if it exists
    test_agent_id = "user-ea7c88b1-test"
    context = lifecycle_manager.get_agent_context(test_agent_id)
    
    if context:
        print(f"🧹 Cleaning up test agent: {test_agent_id}")
        try:
            # Remove from contexts manually (this is for testing cleanup)
            if test_agent_id in lifecycle_manager._contexts:
                del lifecycle_manager._contexts[test_agent_id]
                print(f"✅ Removed {test_agent_id} from lifecycle manager")
            else:
                print(f"❌ {test_agent_id} not found in lifecycle contexts")
        except Exception as e:
            print(f"❌ Error cleaning up {test_agent_id}: {e}")
    else:
        print(f"ℹ️  No lifecycle context found for {test_agent_id}")
    
    # List contexts after cleanup
    remaining_contexts = lifecycle_manager.list_agents()
    print(f"📋 Remaining M-Brain agents: {len(remaining_contexts)}")
    
    for context in remaining_contexts:
        print(f"  - {context.agent_id} ({context.current_state.value})")


if __name__ == "__main__":
    cleanup_agent_lifecycle()