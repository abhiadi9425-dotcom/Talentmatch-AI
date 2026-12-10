from unittest import TestCase
from unittest.mock import patch

import numpy as np

from app.embedding import COSINE_THRESHOLD, add_embedding_evidence, eligible_clauses
from app.matching import MatchInput, MatchResult, score_contextual


class EmbeddingEvidenceTests(TestCase):
    def test_coordinated_actions_keep_third_party_subject(self):
        resume = "The platform team scaled and deployed container workloads. I wrote Python scripts."
        self.assertIn("deployed container workloads", eligible_clauses(resume, filter_adjacent=False))
        self.assertEqual(eligible_clauses(resume, filter_adjacent=True), ["I wrote Python scripts"])

    def test_owned_work_is_kept_when_adjacent_passages_are_removed(self):
        resume = (
            "Reviewed deployment documentation for portable application images. "
            "Built reproducible images and deployed them in isolated environments."
        )
        documents = MatchInput(resume_text=resume, job_description="Containerization and Docker.")
        contextual = score_contextual(documents)
        owned_passage = "Built reproducible images and deployed them in isolated environments"
        with patch("app.embedding.similarity_matrix", return_value=np.array([[0.61]])) as compare:
            result = add_embedding_evidence(contextual, resume)
        compare.assert_called_once_with(["Containerization"], [owned_passage])
        evidence = {entry.skill: entry for entry in result.skills}
        self.assertEqual(result.score, 0.5)
        self.assertEqual(evidence["Containerization"].resume_evidence, owned_passage)
        self.assertEqual(evidence["Containerization"].similarity_threshold, COSINE_THRESHOLD)
        self.assertEqual(evidence["Docker"].match_type, "missing")

    def test_previously_saved_evidence_without_cutoff_round_trips(self):
        documents = MatchInput(resume_text="Wrote Python scripts.", job_description="Python.")
        old_snapshot = score_contextual(documents).model_dump(mode="json")
        old_snapshot["skills"][0].update(match_type="embedding", similarity=0.62)
        self.assertEqual(MatchResult.model_validate(old_snapshot).model_dump(mode="json"), old_snapshot)
