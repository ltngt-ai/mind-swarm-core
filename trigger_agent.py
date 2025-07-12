#!/usr/bin/env python3
"""
Script to trigger an M-brain agent execution for testing DSPy logging.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "src"))

import json

# Use subprocess to trigger via the Mind-Swarm server instead
import time


def trigger_agent_execution():
    """Trigger agent execution by sending mail through the system."""

    # For now, let's just wait for a new journal file to appear
    # The user can trigger an agent manually via the UI or other means

    print("Monitoring for new journal files...")

    import glob
    import os

    journal_dir = os.path.expanduser("~/.mind-swarm/journals")
    existing_files = set(glob.glob(f"{journal_dir}/*.journal"))

    print(f"Currently tracking {len(existing_files)} journal files")
    print(
        "Please trigger an M-brain agent execution (via UI or mail) and I'll check the debug output..."
    )

    # Monitor for new files for 60 seconds
    for i in range(60):
        time.sleep(1)
        current_files = set(glob.glob(f"{journal_dir}/*.journal"))
        new_files = current_files - existing_files

        if new_files:
            new_file = list(new_files)[0]
            print(f"\n✅ New journal file detected: {new_file}")

            # Read and analyze the new journal
            with open(new_file) as f:
                content = f.read()

            try:
                journal_data = json.loads(content)
                summary = journal_data.get("summary", {})
                llm_calls = summary.get("total_llm_calls", 0)
                tokens = summary.get("total_tokens", 0)

                print("📊 Journal Summary:")
                print(f"   - Total LLM calls: {llm_calls}")
                print(f"   - Total tokens: {tokens}")

                # Check executions for LLM calls
                executions = journal_data.get("executions", [])
                for i, exec in enumerate(executions):
                    module_name = exec.get("module_name", "Unknown")
                    llm_calls_in_exec = exec.get("llm_calls", [])
                    print(
                        f"   - Execution {i+1} ({module_name}): {len(llm_calls_in_exec)} LLM calls"
                    )

                if llm_calls > 0:
                    print("\n🎉 SUCCESS: LLM calls are being captured!")
                    return True
                else:
                    print("\n❌ FAILURE: Still no LLM calls captured")
                    return False

            except json.JSONDecodeError:
                print("❌ Error: Journal file is not valid JSON")
                return False

        if i % 10 == 0:
            print(f"⏳ Waiting... ({60-i}s remaining)")

    print("\n⏰ Timeout: No new agent execution detected")
    return False


if __name__ == "__main__":
    success = trigger_agent_execution()
    exit(0 if success else 1)
