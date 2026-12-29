import unittest

from app.agents.rag_router import _build_openai_user_content, rag_router


class RagPromptTests(unittest.TestCase):
    def test_synthesis_prompt_preserves_latex_braces(self):
        system_instruction, _ = rag_router._build_synthesis_prompt(
            unit_code="SCS 3207",
            query="Explain process scheduling.",
            local_chunks=[],
            web_results=[],
        )

        self.assertIn(r"\frac{dy}{dx}", system_instruction)

    def test_synthesis_prompt_supports_flexible_grounding_and_history(self):
        system_instruction, user_content = rag_router._build_synthesis_prompt(
            unit_code="SMA 2114",
            query="Show another example of integration by parts.",
            local_chunks=[],
            web_results=[],
            conversation_history=[
                {"query": "What is integration by parts?", "answer": "Use $\\int u\\,dv = uv - \\int v\\,du$."}
            ],
        )

        self.assertIn("DO NOT refuse to answer", system_instruction)
        self.assertIn("<recent_conversation_history>", user_content)
        self.assertIn("What is integration by parts?", user_content)

    def test_openai_user_content_preserves_image_payload(self):
        payload = _build_openai_user_content("Solve this", "abc123")
        self.assertIsInstance(payload, list)
        self.assertEqual(payload[1]["type"], "image_url")


if __name__ == "__main__":
    unittest.main()
