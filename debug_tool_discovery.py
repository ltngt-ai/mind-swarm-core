#!/usr/bin/env python3
"""Debug script to check tool discovery process."""

import os
import sys
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).parent / "src"))

from mindswarm.core.logging import setup_logging  # noqa: E402
from mindswarm.runtime.loader import RuntimeLoader  # noqa: E402


def main() -> None:
    # Setup logging
    setup_logging()

    # Get runtime path - default to ../mindswarm-runtime
    runtime_path_str = os.environ.get("MINDSWARM_RUNTIME_PATH", "../mindswarm-runtime")
    runtime_path = Path(runtime_path_str).resolve()

    print(f"Using runtime path: {runtime_path}")
    print(f"Runtime path exists: {runtime_path.exists()}")

    if not runtime_path.exists():
        print("ERROR: Runtime path does not exist!")
        return

    # Check tools directory
    tools_dir = runtime_path / "tools"
    print(f"Tools directory: {tools_dir}")
    print(f"Tools directory exists: {tools_dir.exists()}")

    if tools_dir.exists():
        print("Tool subdirectories:")
        for subdir in tools_dir.iterdir():
            if subdir.is_dir():
                print(f"  - {subdir.name}")
                yaml_files = list(subdir.glob("*.yaml"))
                py_files = list(subdir.glob("*.py"))
                print(f"    YAML files: {len(yaml_files)}")
                print(f"    Python files: {len(py_files)}")

    # Initialize runtime loader
    runtime_loader = RuntimeLoader([runtime_path])

    # Discover tools
    print("\n=== Discovering Tools ===")
    discovered = runtime_loader.discover_runtime_data()

    print(f"Discovered {len(discovered['tools'])} tools:")
    for i, tool in enumerate(discovered["tools"][:5]):  # Show first 5
        print(f"Tool {i+1}:")
        print(f"  Name: {tool.get('name', 'UNKNOWN')}")
        print(f"  Source: {tool.get('_source_path', 'UNKNOWN')}")
        print(f"  Has implementation: {tool.get('_has_implementation', False)}")
        print(f"  Python path: {tool.get('_python_path', 'NONE')}")
        print(f"  Component type: {tool.get('_component_type', 'UNKNOWN')}")
        print()

    # Load tools
    print("\n=== Loading Tools ===")
    loaded_tools = runtime_loader.load_tools()

    print(f"Loaded {len(loaded_tools)} tools:")
    for tool_name, loaded_component in list(loaded_tools.items())[:5]:  # Show first 5
        print(f"Tool: {tool_name}")
        print(f"  Type: {loaded_component.type}")
        print(f"  Path: {loaded_component.path}")
        print(f"  Has module: {loaded_component.module is not None}")
        print(
            f"  Validation: {loaded_component.validation.valid if loaded_component.validation else 'None'}"
        )
        print()


if __name__ == "__main__":
    main()
