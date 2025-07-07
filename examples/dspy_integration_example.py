#!/usr/bin/env python3
"""Example of using DSPy integration with Mind-Swarm.

This example demonstrates how to:
1. Configure DSPy with OpenRouter
2. Create and optimize a project foreman agent
3. Generate optimized prompts for tasks
"""

import os
import sys
from pathlib import Path

# Add src to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

# isort: off
import dspy  # noqa: E402

from mind_swarm.dspy_integration.adapters.openrouter import (  # noqa: E402
    OpenRouterAdapter,
)
from mind_swarm.dspy_integration.core.metrics import MindSwarmMetric  # noqa: E402
from mind_swarm.dspy_integration.modules.project_foreman import (  # noqa: E402
    ProjectForemanModule,
)

# isort: on

# from mind_swarm.dspy_integration.optimizers.agent_optimizer import AgentOptimizer  # noqa: E501


def create_example_training_data() -> list[dspy.Example]:
    """Create example training data for optimization."""
    examples = []

    # Example 1: Simple web app project
    examples.append(
        dspy.Example(
            project_context="Project ID: webapp-001\nDescription: Build a user dashboard\nCurrent Phase: Planning",
            task_requirements="Design and implement user authentication system",
            available_resources="- code_engineer: Python, FastAPI, PostgreSQL\n- ui_designer: React, TypeScript",
            timeline="2 weeks",
            constraints="Must integrate with existing SSO system",
            # Expected outputs
            task_analysis="Authentication system requires secure token handling, database integration, and SSO compatibility",
            resource_allocation="Assign code_engineer for backend implementation, ui_designer for login UI",
            action_plan="1. Design auth schema\n2. Implement JWT tokens\n3. Create login UI\n4. Integrate SSO\n5. Test security",
            risk_assessment="Main risk: SSO integration complexity. Mitigation: Early prototype with SSO provider",
            success_criteria="Secure login working with SSO, <200ms auth time, comprehensive test coverage",
        ).with_inputs(
            "project_context",
            "task_requirements",
            "available_resources",
            "timeline",
            "constraints",
        )
    )

    # Example 2: API migration project
    examples.append(
        dspy.Example(
            project_context="Project ID: api-migration\nDescription: Migrate legacy API to microservices\nCurrent Phase: Implementation",
            task_requirements="Refactor monolithic payment service into microservice",
            available_resources="- code_engineer: Python, Docker, Kubernetes\n- code_reviewer: Architecture, Testing\n- devops_engineer: CI/CD, Monitoring",
            timeline="3 weeks",
            constraints="Zero downtime requirement, maintain backward compatibility",
            # Expected outputs
            task_analysis="Payment service extraction requires careful state management, API versioning, and gradual migration strategy",
            resource_allocation="code_engineer leads implementation, code_reviewer ensures quality, devops_engineer handles deployment",
            action_plan="1. Extract payment logic\n2. Create service interface\n3. Implement API gateway\n4. Set up canary deployment\n5. Monitor and rollback plan",
            risk_assessment="Risk: Data inconsistency during migration. Mitigation: Implement dual-write pattern with reconciliation",
            success_criteria="Microservice handling 100% traffic, <50ms latency increase, zero payment failures",
        ).with_inputs(
            "project_context",
            "task_requirements",
            "available_resources",
            "timeline",
            "constraints",
        )
    )

    return examples


def main() -> None:
    """Run the DSPy integration example."""
    print("Mind-Swarm DSPy Integration Example")
    print("=" * 50)

    # Check for API key
    if not os.getenv("OPENROUTER_API_KEY"):
        print("Error: Please set OPENROUTER_API_KEY environment variable")
        return

    # 1. Configure DSPy with OpenRouter
    print("\n1. Configuring DSPy with OpenRouter...")
    adapter = OpenRouterAdapter()
    adapter.configure(
        model="google/gemini-2.0-flash-001", temperature=0.7, max_tokens=2048
    )

    # Test connection
    if adapter.test_connection():
        print("✓ Successfully connected to OpenRouter")
    else:
        print("✗ Failed to connect to OpenRouter")
        return

    # 2. Create project foreman module
    print("\n2. Creating Project Foreman module...")
    foreman_module = ProjectForemanModule()

    # 3. Create training examples
    print("\n3. Creating training examples...")
    training_examples = create_example_training_data()
    print(f"✓ Created {len(training_examples)} training examples")

    # 4. Create optimizer
    print("\n4. Setting up optimization...")
    # AgentOptimizer will be used in the commented optimization section below

    # Estimate optimization cost
    cost_estimate = adapter.estimate_optimization_cost(
        num_examples=len(training_examples),
        num_trials=5,  # Reduced for example
        avg_input_tokens=300,
        avg_output_tokens=400,
    )
    print(f"Estimated optimization cost: ${cost_estimate['estimated_total_cost_usd']}")

    # 5. Run optimization (commented out to avoid costs in example)
    print("\n5. Optimization (simulated - uncomment to run actual optimization)")
    """
    # Uncomment to run actual optimization
    optimized_foreman = optimizer.optimize_agent(
        foreman_module,
        training_examples,
        validation_examples=None
    )

    # Save optimized module
    optimized_foreman.save("optimized_project_foreman.pkl")
    print("✓ Optimization complete and saved")
    """

    # 6. Use the module (unoptimized version for demo)
    print("\n6. Testing Project Foreman module...")

    test_project = {
        "project_id": "test-project-001",
        "description": "Build a recommendation engine",
        "current_phase": "Planning",
        "team": [
            {
                "agent_type": "code_engineer",
                "skills": ["Python", "Machine Learning", "PostgreSQL"],
            },
            {
                "agent_type": "data_scientist",
                "skills": ["Statistics", "TensorFlow", "Data Analysis"],
            },
        ],
    }

    test_task = {
        "description": "Design and implement collaborative filtering algorithm",
        "timeline": "1 week",
        "constraints": "Must handle 1M users with <100ms response time",
    }

    print("\nGenerating optimized prompt for task...")
    prompt = foreman_module.generate_foreman_prompt(test_project, test_task)
    print("\nGenerated Prompt:")
    print("-" * 50)
    print(prompt)
    print("-" * 50)

    # 7. Show how to evaluate optimization results
    print("\n7. Evaluation example (with mock data)...")

    # Create metric
    metric = MindSwarmMetric()

    # Mock evaluation
    mock_prediction = dspy.dotdict(
        {
            "task_analysis": "Collaborative filtering requires user-item matrix factorization",
            "resource_allocation": "Assign data_scientist for algorithm, code_engineer for implementation",
            "action_plan": "1. Research algorithms\n2. Prototype\n3. Optimize\n4. Deploy",
            "risk_assessment": "Scalability risk. Mitigation: Use approximate algorithms",
            "success_criteria": "Accurate recommendations with <100ms latency",
        }
    )

    # Evaluate
    score = metric(training_examples[0], mock_prediction)
    print(f"Metric score: {score:.2f}")

    print("\n✓ Example completed successfully!")
    print("\nNext steps:")
    print("1. Add more training examples for better optimization")
    print("2. Run actual optimization (uncomment section 5)")
    print("3. Integrate optimized modules with Mind-Swarm agents")
    print("4. Set up hot-reload for continuous improvement")


if __name__ == "__main__":
    main()
