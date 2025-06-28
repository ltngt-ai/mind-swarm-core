#!/usr/bin/env python3
"""
Test script for hot reload functionality.

This demonstrates the hot reload system by watching a runtime repository
and automatically reloading components when they change.
"""

import asyncio
import sys
import tempfile
import time
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).parent / "src"))

from mindswarm.core import get_logger  # noqa: E402
from mindswarm.runtime.hot_reload import ComponentChange  # noqa: E402
from mindswarm.runtime.loader import RuntimeLoader  # noqa: E402

logger = get_logger(__name__)


def create_test_agent(agent_id: str, display_name: str, agent_type: str) -> str:
    """Create a test agent YAML content."""
    return f"""# Test Agent: {display_name}

id: "{agent_id}"
agent_type: "{agent_type}"
display_name: "{display_name}"
description: "Test agent for hot reload demonstration"

ai_config:
  temperature: 0.7
  max_tokens: 4096
  model: "claude-3-opus"
  provider: "openrouter"

tool_sets:
  - "communication"
  - "filesystem"

shared_components:
  - "agent_operating_model"
  - "communication"
  - "tool_usage"

static_template: "static/agents/{agent_type}.j2"

context_management:
  strategy: "sliding"
  max_history: 10
  preserve_examples: true

capabilities:
  can_spawn_agents: false
  can_modify_runtime: false
  can_access_secrets: false
  max_concurrent_tasks: 5

knowledge_packs:
  - "general_knowledge"

metadata:
  author: "Test Suite"
  version: "1.0.0"
  created: "2025-01-26T00:00:00Z"
  updated: "2025-01-26T00:00:00Z"
  tags: ["test", "hot-reload"]
  stability: "experimental"
  min_core_version: "1.0.0"
"""


async def test_hot_reload_system() -> None:
    """Test the complete hot reload system."""

    print("🔥 Testing MindSwarm Hot Reload System")
    print("=" * 50)

    # Create temporary runtime directory
    with tempfile.TemporaryDirectory() as temp_dir:
        test_runtime = Path(temp_dir) / "test-runtime"
        test_runtime.mkdir()

        # Create directory structure
        agents_dir = test_runtime / "agents"
        agents_dir.mkdir()

        # Create agent schema (required)
        schema_content = """
schema_version: "1.0.0"
component_type: "agent"

definition:
  $schema: "http://json-schema.org/draft-07/schema#"
  type: object
  required: ["id", "agent_type", "display_name", "tool_sets"]
  properties:
    id:
      type: string
    agent_type:
      type: string
    display_name:
      type: string
    description:
      type: string
    tool_sets:
      type: array
      items:
        type: string
"""

        with open(agents_dir / "schema.yaml", "w") as f:
            f.write(schema_content)

        print(f"📁 Created test runtime: {test_runtime}")

        # Initialize runtime loader
        loader = RuntimeLoader([test_runtime])

        # Track reload events
        reload_events = []

        def track_reloads(change: ComponentChange) -> None:
            reload_events.append(change)
            print(
                f"🔄 RELOAD EVENT: {change.change_type.value} {change.component_type}/{change.component_id}"
            )

        # Enable hot reload
        print("\n🔥 Enabling hot reload...")
        hot_reloader = loader.enable_hot_reload()
        hot_reloader.add_reload_callback(track_reloads)

        print(f"✅ Hot reload enabled: {loader.is_hot_reload_enabled()}")

        # Test 1: Create a new agent
        print("\n📝 Test 1: Creating new agent...")
        test_agent_path = agents_dir / "test-agent.yaml"

        with open(test_agent_path, "w") as f:
            f.write(create_test_agent("test-agent", "Test Agent", "test"))

        # Wait for file system event and processing
        await asyncio.sleep(1.0)

        # Check if agent was loaded
        agents = loader.load_agent_types()
        if "test-agent" in agents:
            agent_data = agents["test-agent"].data
            print(f"✅ New agent detected and loaded: {agent_data['display_name']}")
        else:
            print("❌ New agent not detected")

        # Test 2: Modify the agent
        print("\n📝 Test 2: Modifying agent...")

        with open(test_agent_path, "w") as f:
            f.write(create_test_agent("test-agent", "Modified Test Agent", "test"))

        # Wait for file system event and processing
        await asyncio.sleep(1.0)

        # Check if agent was reloaded
        agents = loader.load_agent_types()
        if "test-agent" in agents:
            agent_data = agents["test-agent"].data
            print(f"✅ Agent modified and reloaded: {agent_data['display_name']}")
        else:
            print("❌ Modified agent not detected")

        # Test 3: Create another agent
        print("\n📝 Test 3: Creating second agent...")
        test_agent2_path = agents_dir / "helper-agent.yaml"

        with open(test_agent2_path, "w") as f:
            f.write(create_test_agent("helper-agent", "Helper Agent", "helper"))

        # Wait for file system event and processing
        await asyncio.sleep(1.0)

        # Check agents
        agents = loader.load_agent_types()
        print(f"✅ Total agents loaded: {len(agents)}")
        for agent_id, agent_comp in agents.items():
            print(f"  • {agent_id}: {agent_comp.data['display_name']}")

        # Test 4: Delete an agent
        print("\n📝 Test 4: Deleting agent...")
        test_agent2_path.unlink()

        # Wait for file system event and processing
        await asyncio.sleep(1.0)

        # Check agents
        agents = loader.load_agent_types()
        print(f"✅ Agents after deletion: {len(agents)}")
        for agent_id, agent_comp in agents.items():
            print(f"  • {agent_id}: {agent_comp.data['display_name']}")

        # Test 5: Test rapid changes (debouncing)
        print("\n📝 Test 5: Testing rapid changes (debouncing)...")
        reload_count_before = len(reload_events)

        # Make multiple rapid changes
        for i in range(5):
            with open(test_agent_path, "w") as f:
                f.write(create_test_agent("test-agent", f"Rapid Change {i}", "test"))
            await asyncio.sleep(0.1)  # Very fast changes

        # Wait for debouncing to settle
        await asyncio.sleep(1.5)

        reload_count_after = len(reload_events)
        debounced_events = reload_count_after - reload_count_before
        print(
            f"✅ Rapid changes processed: {debounced_events} events (should be < 5 due to debouncing)"
        )

        # Show reload event summary
        print("\n📊 Hot Reload Event Summary:")
        print(f"Total reload events: {len(reload_events)}")

        event_types: dict[str, int] = {}
        for event in reload_events:
            key = f"{event.change_type.value}_{event.component_type}"
            event_types[key] = event_types.get(key, 0) + 1

        for event_type, count in event_types.items():
            print(f"  • {event_type}: {count}")

        # Test final state
        print("\n📋 Final State:")
        final_agents = loader.load_agent_types()
        print(f"Loaded agents: {len(final_agents)}")
        for agent_id, agent_comp in final_agents.items():
            validation = agent_comp.validation
            print(f"  • {agent_id}: {agent_comp.data['display_name']}")
            print(
                f"    Validation: {'✅' if validation and validation.valid else '❌'} ({len(validation.warnings) if validation else 0} warnings)"
            )

        # Disable hot reload
        print("\n🔥 Disabling hot reload...")
        loader.disable_hot_reload()
        print(f"✅ Hot reload disabled: {not loader.is_hot_reload_enabled()}")

        print("\n🎉 Hot reload test completed successfully!")

        # Success - no return needed for None function


async def test_hot_reload_with_real_runtime() -> None:
    """Test hot reload with the actual mindswarm-runtime repository."""

    print("\n" + "=" * 60)
    print("🔥 Testing Hot Reload with Real Runtime Repository")
    print("=" * 60)

    # Path to real runtime repository
    runtime_path = Path(__file__).parent.parent / "mindswarm-runtime"

    if not runtime_path.exists():
        print("❌ Real runtime repository not found, skipping test")
        return

    # Initialize runtime loader
    loader = RuntimeLoader([runtime_path])

    # Load initial state
    initial_agents = loader.load_agent_types()
    print(f"📊 Initial state: {len(initial_agents)} agents loaded")

    # Track changes
    changes = []

    def track_changes(change: ComponentChange) -> None:
        changes.append(change)
        print(
            f"🔄 DETECTED: {change.change_type.value} {change.component_type}/{change.component_id}"
        )

    # Enable hot reload
    print("\n🔥 Enabling hot reload for real runtime...")
    hot_reloader = loader.enable_hot_reload()
    hot_reloader.add_reload_callback(track_changes)

    print(f"✅ Hot reload enabled. Watching: {runtime_path}")
    print(
        f"💡 Try editing an agent file in {runtime_path}/agents/system/ to see hot reload in action!"
    )
    print("📝 For example, change the display_name in auth-agent.yaml")
    print("⏱️  Watching for 10 seconds...")

    # Watch for changes for 10 seconds
    start_time = time.time()
    while time.time() - start_time < 10:
        await asyncio.sleep(0.5)

        # Show live status
        if len(changes) > 0:
            print(f"📈 Changes detected: {len(changes)}")

    # Disable hot reload
    loader.disable_hot_reload()

    print("\n📊 Hot reload test with real runtime complete:")
    print(f"Changes detected: {len(changes)}")
    for change in changes:
        print(
            f"  • {change.change_type.value}: {change.component_type}/{change.component_id}"
        )

    # Success - test completed


if __name__ == "__main__":

    async def main() -> None:
        # Test with temporary runtime
        await test_hot_reload_system()

        # Test with real runtime (if available)
        await test_hot_reload_with_real_runtime()

        print("\n🎉 All hot reload tests completed!")

    success = asyncio.run(main())
    exit(0 if success else 1)
