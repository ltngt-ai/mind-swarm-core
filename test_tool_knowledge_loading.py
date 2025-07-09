#!/usr/bin/env python3
"""Test that tool knowledge packs are being loaded correctly."""

import asyncio
import sys
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).parent / "src"))

from mind_swarm.core.logging import get_logger
from mind_swarm.runtime.loader import RuntimeLoader
from mind_swarm.services.knowledge_pack_service import KnowledgePackService
from mind_swarm.tools import ToolRegistry

logger = get_logger(__name__)


async def test_tool_knowledge_loading():
    """Test the tool knowledge pack loading."""

    # Initialize services
    runtime_paths = [Path.home() / "projects" / "mind-swarm-runtime"]
    runtime_loader = RuntimeLoader(runtime_paths)

    # Load tools
    tools = runtime_loader.load_tools()
    logger.info(f"Loaded {len(tools)} tools")

    # Register tools
    tool_registry = ToolRegistry()
    for tool_name, tool_dict in tools.items():
        tool_registry.register_tool(tool_dict)

    # Get knowledge pack service
    knowledge_service = KnowledgePackService()

    # Test loading tool knowledge packs for specific tool sets
    tool_sets = ["communication", "memory", "knowledge"]
    logger.info(f"\nTesting tool knowledge loading for tool_sets: {tool_sets}")

    # Get all registered tools
    all_tools = tool_registry.get_all_tools()

    loaded_tool_packs = []
    for tool_name, tool_dict in all_tools.items():
        tool_set = tool_dict.get("_tool_set", "general")

        # Check if this tool's set is in our allowed tool_sets
        if tool_set in tool_sets:
            # Check if this tool has a knowledge pack
            tool_pack_id = tool_dict.get("knowledge_pack")
            if tool_pack_id:
                logger.info(f"\nTool: {tool_name} (set: {tool_set})")
                logger.info(f"  Knowledge pack ID: {tool_pack_id}")

                # Try to load the pack
                pack = knowledge_service.get_knowledge_pack(tool_pack_id)
                if pack:
                    logger.info(f"  ✅ Pack loaded: {pack.name}")
                    content = pack.to_prompt_content()
                    logger.info(f"  Content preview: {content[:200]}...")
                    loaded_tool_packs.append((tool_name, tool_pack_id))
                else:
                    logger.error(f"  ❌ Pack not found: {tool_pack_id}")

    logger.info(f"\n\nSummary: Loaded {len(loaded_tool_packs)} tool knowledge packs")
    for tool_name, pack_id in loaded_tool_packs:
        logger.info(f"  - {tool_name}: {pack_id}")


if __name__ == "__main__":
    asyncio.run(test_tool_knowledge_loading())
