"""What a valid AI answer looks like.

A language model produces text. Even with a JSON schema imposed, the service
re-validates everything on the server with Pydantic before storing it: the
model output is treated like any untrusted user input.
"""

from typing import Annotated, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    ValidationInfo,
    field_validator,
)

Line = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]


class ClassificationResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    category: str
    priority: Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"]
    justification: str = Field(min_length=1, max_length=600)
    # Self-assessed by the model: displayed as an indication, never trusted.
    confidence: Literal["LOW", "MEDIUM", "HIGH"]

    @field_validator("category")
    @classmethod
    def category_must_exist(cls, value: str, info: ValidationInfo) -> str:
        allowed = (info.context or {}).get("categories")
        if allowed is not None and value not in allowed:
            raise ValueError(f"unknown category {value!r}")
        return value


class SummaryResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    summary: str = Field(min_length=1, max_length=800)
    problem: str = Field(min_length=1, max_length=400)
    actions_done: list[Line] = Field(default_factory=list, max_length=10)
    actions_remaining: list[Line] = Field(default_factory=list, max_length=10)
    missing_information: list[Line] = Field(default_factory=list, max_length=10)


def classification_schema(categories: list[str]) -> dict:
    """JSON schema sent to the model, with the real category names as an enum."""
    schema = ClassificationResult.model_json_schema()
    schema["properties"]["category"]["enum"] = categories
    return schema


def summary_schema() -> dict:
    return SummaryResult.model_json_schema()
