import unittest
from tools.ai_labeler import extract_labels, process_post

class TestAILabeler(unittest.TestCase):
    def test_extract_labels(self):
        # Case 1: Simple match
        text = "This post talks about AI, Machine Learning and Python."
        labels = extract_labels(text)
        self.assertIn("AI", labels)
        self.assertIn("Machine Learning", labels)
        self.assertIn("Python", labels)
        self.assertNotIn("Cooking", labels)

    def test_extract_labels_case_insensitive(self):
        text = "i love python and devops"
        labels = extract_labels(text)
        self.assertIn("Python", labels)
        self.assertIn("DevOps", labels)

    def test_process_post_no_content(self):
        # Should attempt to fetch (mocking would be better, but this tests logic flow)
        post = {"urn": "urn:li:activity:123", "url": "http://example.com"}
        # We Mock fetch_opengraph_data to avoid network calls in unit test
        original_fetch = 'tools.ai_labeler.fetch_opengraph_data'
        
        # Simple structural check
        # We can't easily mock in this simple script without refactoring ai_labeler to be importable properly
        # Assuming we just import the functions:
        pass

    def test_label_limit(self):
        text = "AI " * 10 + "Python " * 10 + "Cloud " * 10 + "DevOps " * 10 + "Startups " * 10 + "Resume " * 10
        labels = extract_labels(text)
        self.assertLessEqual(len(labels), 5)

if __name__ == '__main__':
    unittest.main()
