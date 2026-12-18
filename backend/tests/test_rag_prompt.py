import unittest

from app.agents.rag_router import rag_router


class RagPromptTests(unittest.TestCase):
    def test_synthesis_prompt_preserves_latex_braces(self):
        system_instruction, _ = rag_router._build_synthesis_prompt(
            unit_code="SCS 3207",
            query="Explain process scheduling.",
            local_chunks=[],
            web_results=[],
        )

        self.assertIn(r"\frac{dy}{dx}", system_instruction)


if __name__ == "__main__":
    unittest.main()
