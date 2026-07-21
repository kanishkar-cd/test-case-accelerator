import json
from unittest.mock import Mock

import pytest

from app.agents.test_generation.test_generation_agent import (
    TestGenerationAgent as GenerationAgent,
    TestGenerationError as GenerationError,
)
from app.schemas.test_case import TestCaseBatch as CaseBatch


def _case(**overrides):
    value = {
        "id": "TC-1",
        "title": "Create a record",
        "description": "A normal path",
        "category": "integration",
        "priority": "high",
        "severity": "major",
        "steps": ["Submit request"],
        "expected_results": ["Record is created"],
    }
    value.update(overrides)
    return value


def test_prompt_builder_loads_packaged_template() -> None:
    agent = GenerationAgent(client=Mock())
    prompt = agent._prompt_builder.build_prompt(
        {"project_summary": "Example"}, ["functional"]
    )

    assert '"test_cases"' in prompt
    assert "Example" in prompt


def test_generation_uses_json_object_and_preserves_classification() -> None:
    provider = Mock()
    provider.generate_structured.return_value = CaseBatch.model_validate(
        {"test_cases": [_case()]}
    )

    result = GenerationAgent(client=provider).generate({"architecture": "API"})

    request = provider.generate_structured.call_args.kwargs
    assert request["response_model"] is CaseBatch
    assert result["generated_test_cases"][0]["category"] == "integration"
    assert result["generated_test_cases"][0]["priority"] == "high"
    assert result["generated_test_cases"][0]["severity"] == "major"


def test_parser_accepts_legacy_array_and_rejects_malformed_object() -> None:
    agent = GenerationAgent(client=Mock())

    assert agent._parse_llm_output(json.dumps([_case()]))[0].id == "TC-1"
    with pytest.raises(GenerationError):
        agent._parse_llm_output('{"unexpected": []}')


def test_deduplication_normalizes_title_and_steps() -> None:
    provider = Mock()
    provider.generate_structured.return_value = CaseBatch.model_validate(
        {
            "test_cases": [
                _case(),
                _case(
                    id="TC-2",
                    title="  CREATE   A RECORD ",
                    steps=[" submit REQUEST "],
                ),
            ]
        }
    )

    result = GenerationAgent(client=provider).generate({})

    assert result["total_generated"] == 2
    assert result["total_after_deduplication"] == 1
