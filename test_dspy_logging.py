#!/usr/bin/env python3
"""
Test script to verify DSPy logging integration is working.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "src"))

import json
import tempfile

# Mock the missing dependencies for testing
import unittest.mock as mock
from pathlib import Path

with mock.patch("structlog.get_logger"), mock.patch(
    "mind_swarm.core.logging.get_logger"
), mock.patch("dspy.LM"), mock.patch("dspy.settings"):
    from mind_swarm.agent.mbrain.mbrain_hierarchical_logger import (
        MBrainHierarchicalLogger,
    )

    def test_dspy_integration():
        """Test that DSPy logging wrapper integrates correctly with hierarchical logger."""

        # Create temp directory for journal
        with tempfile.TemporaryDirectory() as temp_dir:
            journal_dir = Path(temp_dir)

            # Create hierarchical logger
            logger = MBrainHierarchicalLogger(
                project_id="test_project",
                agent_id="test_agent",
                agent_email="test@test.com",
                agent_type="test",
                journal_dir=journal_dir,
            )

            # Test 1: Check if add_llm_call method exists
            print("Test 1: Checking if add_llm_call method exists...")
            has_method = hasattr(logger, "add_llm_call")
            print(f"  ✓ add_llm_call method exists: {has_method}")

            if not has_method:
                print("  ❌ FAILURE: add_llm_call method missing!")
                return False

            # Test 2: Test if we can start a module and get exec_id
            print("\nTest 2: Testing module execution tracking...")
            exec_id = logger.start_module("test_brain", "TestModule", {"input": "test"})
            print(f"  ✓ start_module returned exec_id: {exec_id}")

            if not exec_id:
                print("  ❌ FAILURE: start_module didn't return exec_id!")
                return False

            # Test 3: Test add_llm_call method directly
            print("\nTest 3: Testing add_llm_call method...")
            try:
                logger.add_llm_call(
                    exec_id=exec_id,
                    model="test-model",
                    prompt="Test prompt",
                    response="Test response",
                    tokens={"prompt": 10, "completion": 15, "total": 25},
                    temperature=0.7,
                    duration_ms=100,
                )
                print("  ✓ add_llm_call executed without error")
            except Exception as e:
                print(f"  ❌ FAILURE: add_llm_call failed with error: {e}")
                return False

            # Test 4: End module and check journal
            print("\nTest 4: Testing module completion and journal output...")
            logger.end_module({"response": "test output"}, success=True)
            logger.close()

            # Check if journal file was created and has content
            journal_files = list(journal_dir.glob("*.journal"))
            if not journal_files:
                print("  ❌ FAILURE: No journal file created!")
                return False

            journal_file = journal_files[0]
            print(f"  ✓ Journal file created: {journal_file.name}")

            # Read and parse journal content
            try:
                with open(journal_file) as f:
                    content = f.read().strip()

                # Parse as JSON
                journal_data = json.loads(content)
                print("  ✓ Journal file is valid JSON")

                # Check for LLM calls in the data
                executions = journal_data.get("executions", [])
                if not executions:
                    print("  ❌ FAILURE: No executions found in journal!")
                    return False

                # Look for LLM calls in the execution
                execution = executions[0]
                llm_calls = execution.get("llm_calls", [])

                print(f"  ✓ Found {len(llm_calls)} LLM calls in journal")

                if len(llm_calls) == 0:
                    print("  ❌ FAILURE: No LLM calls recorded in journal!")
                    return False

                # Check LLM call content
                llm_call = llm_calls[0]
                expected_fields = [
                    "model",
                    "prompt",
                    "response",
                    "tokens",
                    "temperature",
                ]
                for field in expected_fields:
                    if field not in llm_call:
                        print(f"  ❌ FAILURE: Missing field '{field}' in LLM call!")
                        return False

                print("  ✓ LLM call has all expected fields")

                # Check token count in summary
                summary = journal_data.get("summary", {})
                total_llm_calls = summary.get("total_llm_calls", 0)
                total_tokens = summary.get("total_tokens", 0)

                print(
                    f"  ✓ Summary shows {total_llm_calls} LLM calls, {total_tokens} tokens"
                )

                if total_llm_calls == 0:
                    print("  ❌ FAILURE: Summary shows 0 LLM calls!")
                    return False

                if total_tokens == 0:
                    print("  ❌ FAILURE: Summary shows 0 tokens!")
                    return False

            except json.JSONDecodeError as e:
                print(f"  ❌ FAILURE: Journal file is not valid JSON: {e}")
                return False
            except Exception as e:
                print(f"  ❌ FAILURE: Error reading journal: {e}")
                return False

            print(
                "\n🎉 ALL TESTS PASSED! DSPy logging integration is working correctly."
            )
            return True


if __name__ == "__main__":
    success = test_dspy_integration()
    exit(0 if success else 1)
