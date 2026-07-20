import os
from jinja2 import Environment, FileSystemLoader, select_autoescape

class PromptBuilder:
    """Render the Jinja2 prompt for test generation.

    The template resides in ``backend/app/prompts/test_generation.jinja2``.
    ``build_prompt`` receives the Stage‑3 structured JSON and a list of
    categories that should be covered. It returns a deterministic prompt string
    suitable for the LLM.
    """

    def __init__(self, template_name: str = "test_generation.jinja2"):
        # Resolve the absolute path to the prompts directory relative to this file
        base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "../../..", "prompts"))
        self.env = Environment(
            loader=FileSystemLoader(base_dir),
            autoescape=select_autoescape(["html", "xml"]),
            trim_blocks=True,
            lstrip_blocks=True,
        )
        self.template = self.env.get_template(template_name)

    def build_prompt(self, stage3_payload: dict, categories: list[str]) -> str:
        """Render the prompt.

        Args:
            stage3_payload: Structured Code Understanding JSON from Stage 3.
            categories: List of category names that the LLM must address.
        """
        return self.template.render(payload=stage3_payload, categories=categories)
