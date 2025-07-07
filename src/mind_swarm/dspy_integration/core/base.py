"""Base classes for DSPy integration with Mind-Swarm."""

from abc import ABC, abstractmethod
from typing import Any

import dspy
from pydantic import BaseModel, Field


class DSPySignature(BaseModel):
    """Base class for DSPy signatures in Mind-Swarm.

    This wraps DSPy's signature concept with Pydantic validation
    for better integration with Mind-Swarm's type system.
    """

    input_fields: dict[str, str] = Field(
        default_factory=dict, description="Input fields and their descriptions"
    )
    output_fields: dict[str, str] = Field(
        default_factory=dict, description="Output fields and their descriptions"
    )

    def to_dspy_signature(self) -> str:
        """Convert to DSPy signature string format."""
        inputs = ", ".join(self.input_fields.keys())
        outputs = ", ".join(self.output_fields.keys())
        return f"{inputs} -> {outputs}"

    def get_field_descriptions(self) -> dict[str, str]:
        """Get all field descriptions for documentation."""
        return {**self.input_fields, **self.output_fields}


class DSPyModule(ABC):
    """Base class for all DSPy modules in Mind-Swarm.

    This provides a consistent interface for DSPy modules that integrate
    with Mind-Swarm's agent system.
    """

    def __init__(self, signature: DSPySignature | None = None):
        """Initialize the DSPy module.

        Args:
            signature: Optional DSPySignature for the module
        """
        self.signature = signature
        self._dspy_module: dspy.Module | None = None
        self._compiled = False

    @abstractmethod
    def build_module(self) -> dspy.Module:
        """Build the underlying DSPy module.

        This method should be implemented by subclasses to create
        the actual DSPy module structure.

        Returns:
            The constructed DSPy module
        """
        pass

    def compile(
        self,
        optimizer: dspy.teleprompt.Teleprompter,
        trainset: list[dspy.Example],
        **kwargs: Any,
    ) -> None:
        """Compile the module using a DSPy optimizer.

        Args:
            optimizer: The DSPy optimizer to use
            trainset: Training examples for optimization
            **kwargs: Additional arguments for the optimizer
        """
        if self._dspy_module is None:
            self._dspy_module = self.build_module()

        self._dspy_module = optimizer.compile(
            self._dspy_module, trainset=trainset, **kwargs
        )
        self._compiled = True

    def forward(self, **kwargs: Any) -> Any:
        """Execute the module with the given inputs.

        Args:
            **kwargs: Input arguments matching the signature

        Returns:
            Module output
        """
        if self._dspy_module is None:
            self._dspy_module = self.build_module()

        return self._dspy_module(**kwargs)

    def save(self, path: str) -> None:
        """Save the compiled module to disk.

        Args:
            path: Path to save the module
        """
        if not self._compiled:
            raise ValueError("Module must be compiled before saving")

        import pickle

        with open(path, "wb") as f:
            pickle.dump(self._dspy_module, f)

    @classmethod
    def load(cls, path: str) -> "DSPyModule":
        """Load a compiled module from disk.

        Args:
            path: Path to load the module from

        Returns:
            Loaded DSPyModule instance
        """
        import pickle

        instance = cls()
        with open(path, "rb") as f:
            instance._dspy_module = pickle.load(f)
        instance._compiled = True
        return instance

    @property
    def is_compiled(self) -> bool:
        """Check if the module has been compiled."""
        return self._compiled

    def get_traces(self) -> list[dict[str, Any]]:
        """Get execution traces for debugging and analysis."""
        if self._dspy_module is not None and hasattr(self._dspy_module, "get_traces"):
            return self._dspy_module.get_traces()  # type: ignore
        return []
