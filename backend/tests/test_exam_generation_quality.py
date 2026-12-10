import unittest

from app.services.exam_generation_quality import (
    classify_assessment_document,
    find_duplicate_question_pairs,
    is_cat_assessment,
    question_similarity,
    select_assessment_documents,
    validate_exam_data,
)


class ExamGenerationQualityTests(unittest.TestCase):
    def test_selects_cat_samples_without_treating_assignments_as_exam_papers(self):
        documents = [
            {"id": "cat", "title": "CSC 101 CAT II 2024", "category": "exam"},
            {"id": "assignment", "title": "Programming Assignment", "category": "exam"},
            {"id": "final", "title": "Final Examination 2023", "category": "exam"},
        ]

        selected = select_assessment_documents(documents, requested_cat=True)

        self.assertEqual([(document["id"], kind) for document, kind in selected], [("cat", "cat")])
        self.assertIsNone(classify_assessment_document(documents[1]))
        self.assertTrue(is_cat_assessment("Continuous Assessment Test I"))

    def test_uses_final_exam_samples_for_final_papers(self):
        documents = [
            {"id": "cat", "title": "CAT I", "category": "exam"},
            {"id": "final", "title": "Final Examination", "category": "exam"},
        ]

        selected = select_assessment_documents(documents, requested_cat=False)

        self.assertEqual([(document["id"], kind) for document, kind in selected], [("final", "exam")])

    def test_detects_near_duplicate_question_wording(self):
        self.assertGreaterEqual(
            question_similarity(
                "Explain the causes of the French Revolution in detail.",
                "Explain the causes of the French Revolution in detail",
            ),
            0.88,
        )
        self.assertLess(
            question_similarity("Compare fiscal and monetary policy.", "Derive the binomial theorem."),
            0.88,
        )

    def test_reports_duplicate_paper_questions_and_history_repeats(self):
        exam_data = {
            "questions": [
                {
                    "question_number": "QUESTION ONE",
                    "stem": "",
                    "sub_questions": [{"text": "Explain the causes of the French Revolution in detail.", "marks": 5}],
                },
                {
                    "question_number": "QUESTION TWO",
                    "stem": "",
                    "sub_questions": [{"text": "Explain the causes of the French Revolution in detail", "marks": 5}],
                },
            ]
        }

        duplicates = find_duplicate_question_pairs(
            exam_data,
            ["Explain the causes of the French Revolution in detail."],
        )

        self.assertEqual(len(duplicates), 3)

    def test_validates_question_mark_totals_and_requested_answers(self):
        exam_data = {
            "unit_code": "HIS 101",
            "time_allowed": "1 hour",
            "instructions": "Answer all questions.",
            "total_marks": 5,
            "questions": [
                {
                    "question_number": "QUESTION ONE",
                    "total_marks": 5,
                    "is_compulsory": True,
                    "sub_questions": [
                        {"text": "Explain a historical cause.", "marks": 5, "model_answer": "A complete answer."}
                    ],
                }
            ],
        }

        self.assertEqual(
            validate_exam_data(exam_data, "HIS 101", include_answers=True, expected_total_marks=5),
            [],
        )
        exam_data["questions"][0]["total_marks"] = 10
        self.assertTrue(validate_exam_data(exam_data, "HIS 101", include_answers=True))
        self.assertIn(
            "QUESTION ONE sub-question marks must add up to its total_marks.",
            validate_exam_data(exam_data, "HIS 101", include_answers=False),
        )


if __name__ == "__main__":
    unittest.main()
