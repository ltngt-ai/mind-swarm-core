#!/usr/bin/env python3
"""Export training data collected by Mind-Swarm for DSPy optimization."""

import argparse
import json
from pathlib import Path

from mind_swarm.services.training_data_service import get_training_data_service


def export_foreman_training_data(
    project_id: str, output_path: Path, min_quality_score: float = 0.8
) -> int:
    """Export Project Foreman training data.

    Args:
        project_id: ID of the project to export data from
        output_path: Where to save the exported data
        min_quality_score: Minimum quality score for examples

    Returns:
        Number of examples exported
    """
    training_service = get_training_data_service()

    # Export training examples
    import asyncio

    examples = asyncio.run(
        training_service.export_training_examples(
            project_id=project_id,
            agent_type="project_foreman",
            min_quality_score=min_quality_score,
        )
    )

    if not examples:
        print(f"No training examples found for project {project_id}")
        return 0

    # Save to file
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w") as f:
        json.dump(examples, f, indent=2)

    print(f"Exported {len(examples)} training examples to {output_path}")

    # Print summary statistics
    decision_types: dict[str, int] = {}
    for example in examples:
        decision_type = example.get("context", {}).get("decision_type", "unknown")
        decision_types[decision_type] = decision_types.get(decision_type, 0) + 1

    print("\nDecision type breakdown:")
    for dtype, count in sorted(decision_types.items()):
        print(f"  {dtype}: {count}")

    return len(examples)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Export Mind-Swarm training data for DSPy optimization"
    )
    parser.add_argument("project_id", help="ID of the project to export data from")
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        default=Path("foreman_training_data.json"),
        help="Output file path (default: foreman_training_data.json)",
    )
    parser.add_argument(
        "--min-quality",
        type=float,
        default=0.8,
        help="Minimum quality score for examples (default: 0.8)",
    )

    args = parser.parse_args()

    # Export the data
    count = export_foreman_training_data(
        project_id=args.project_id,
        output_path=args.output,
        min_quality_score=args.min_quality,
    )

    if count > 0:
        print("\nData ready for DSPy optimization!")
        print("You can now use this data to train improved decision-making models.")
    else:
        print("\nNo data exported. Make sure:")
        print("1. Training data collection is enabled for the project")
        print("2. The Project Foreman has made decisions with outcomes")
        print("3. The decisions have quality scores >= min_quality")


if __name__ == "__main__":
    main()
