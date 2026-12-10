from unittest import TestCase

from app.matching import MatchInput, score_match


def compare(resume: str, job: str):
    return score_match(MatchInput(resume_text=resume, job_description=job))


class ContextualMatchingTests(TestCase):
    def test_paraphrase_and_learning_have_distinct_evidence(self):
        result = compare(
            "Built RESTful endpoints with Python and Postgres. Still learning Docker.",
            "Build REST APIs with Python, PostgreSQL, and Docker.",
        )
        self.assertEqual(result.score, 0.75)
        evidence = {item.skill: item for item in result.skills}
        self.assertEqual(evidence["REST APIs"].match_type, "semantic")
        self.assertEqual(evidence["REST APIs"].resume_evidence, "RESTful endpoints")
        self.assertEqual(evidence["PostgreSQL"].match_type, "direct")
        self.assertEqual(evidence["Docker"].excluded_reason, "learning")
        self.assertEqual(evidence["Docker"].excluded_resume_context, "Still learning Docker")

    def test_related_evidence_is_directional(self):
        result = compare("Shipped services using Docker and K8s.", "Containerization and container orchestration.")
        self.assertEqual(result.score, 1)
        self.assertEqual([item.matched_skill for item in result.skills], ["Docker", "Kubernetes"])
        self.assertTrue(all(item.match_type == "semantic" for item in result.skills))
        self.assertEqual(compare("Packaged applications into containers.", "Docker.").score, 0)

    def test_negation_scope_and_later_positive_evidence(self):
        result = compare(
            "No experience with Docker or Git, but used Python. Learning SQL. Built reports with SQL.",
            "Docker, Git, Python, SQL, and Pytest. Pytest is not required.",
        )
        self.assertEqual(result.score, 0.4)
        evidence = {item.skill: item for item in result.skills}
        self.assertEqual(evidence["Docker"].excluded_reason, "negated")
        self.assertEqual(evidence["Git"].match_type, "missing")
        self.assertEqual(evidence["SQL"].resume_context, "Built reports with SQL")

    def test_explicit_job_exclusions_and_unrecognized_jobs(self):
        result = compare("Python, Docker, and Kubernetes.", "Python required. Docker and Kubernetes are not required.")
        self.assertEqual([item.skill for item in result.skills], ["Python"])
        self.assertEqual(result.score, 1)
        self.assertIsNone(compare("Python.", "Team player.").score)

    def test_aliases_are_deduplicated_and_word_boundaries_preserved(self):
        result = compare("Postgres, Pythonic style.", "Postgres, PostgreSQL, Python.")
        self.assertEqual(result.job_skill_count, 2)
        self.assertEqual(result.score, 0.5)
