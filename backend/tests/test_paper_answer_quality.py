import unittest

from app.services.paper_answer_quality import parse_answer_items


class PaperAnswerQualityTests(unittest.TestCase):
    def test_parses_fenced_json_and_preserves_original_question(self):
        source = "QUESTION 1 (8 marks): Evaluate the integral of x exp(2x) dx."
        response = """```json
        [{"question":"Question 1: Evaluate the integral of x exp(2x) dx. (8 marks)",
          "detailed_answer":"Use integration by parts.\\n\\nThe result is ..."}]
        ```"""

        items = parse_answer_items(response, source)

        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["question"], "Question 1: Evaluate the integral of x exp(2x) dx. (8 marks)")
        self.assertIn("integration by parts", items[0]["detailed_answer"])

    def test_rejects_answer_without_its_question(self):
        with self.assertRaisesRegex(ValueError, "missing its original question"):
            parse_answer_items(
                '[{"detailed_answer":"A generated answer."}]',
                "QUESTION 1: Explain operating-system scheduling.",
            )

    def test_rejects_questions_not_present_in_uploaded_paper(self):
        with self.assertRaisesRegex(ValueError, "does not match a question"):
            parse_answer_items(
                '[{"question":"Explain database normalization.","detailed_answer":"A generated answer."}]',
                "QUESTION 1: Explain operating-system scheduling.",
            )

    def test_rejects_empty_or_invalid_generation(self):
        for response in ("[]", "not JSON"):
            with self.subTest(response=response):
                with self.assertRaises(ValueError):
                    parse_answer_items(response, "QUESTION 1: Explain scheduling.")


if __name__ == "__main__":
    unittest.main()
