"""Use local sentence embeddings to find evidence for uncovered broad skills."""

import re
from functools import cache
from pathlib import Path
from threading import Lock

import numpy as np
from fastembed import TextEmbedding
from huggingface_hub import snapshot_download
from onnxruntime import disable_telemetry_events

from app.matching import EmbeddingUnavailable, LEARNING_PREFIX, NEGATIVE_PREFIX, MatchResult, document_clauses

MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"
MODEL_REPO = "Qdrant/all-MiniLM-L6-v2-onnx"
MODEL_REVISION = "d13954661f83248295ba75c1ed411eef3b7b936e"
MODEL_CACHE = Path(__file__).resolve().parents[2] / ".models"
MODEL_FILES = ["model.onnx", "config.json", "tokenizer.json", "tokenizer_config.json", "special_tokens_map.json"]
COSINE_THRESHOLD = 0.45
MODEL_LOCK = Lock()

# Keep vendor-specific skills on the contextual path. Similar technology is not evidence of a tool.
SKILL_ANCHORS = {
    "REST APIs": "Designed RESTful HTTP endpoints for reading, creating, and updating resources.",
    "Containerization": "Packaged applications as container images and ran them in isolated containers.",
    "Container orchestration": "Managed scheduling, scaling, and rollouts of container deployments across a cluster.",
    "Automated testing": "Wrote scripts that automatically run tests to catch regressions and assert expected behavior.",
    "Version control": "Tracked source code changes, maintained branches, merged changes, and managed commit history.",
}

# Preserve the actor when splitting coordinated actions, then reject passages
# that only describe observation, someone else's work, or adjacent tasks.
ADJACENT_EVIDENCE = re.compile(
    r"^(?:i\s+)?(?:observed|watched|attended|read|sat\s+in\s+on|investigated\s+failures|"
    r"manually\s+(?:tested|checked|ran))\b|"
    r"^(?:the|a|another|our)\s+(?:[\w-]+\s+){0,2}(?:team|colleague|teammate|engineer)\b|"
    r"\bworked\s+with\s+(?:(?:a|the|our)\s+)?(?:team|colleague|teammate|engineer)\s+(?:who|that|responsible\s+for)\b|"
    r"^(?:i\s+)?(?:reviewed|updated|designed|prepared|wrote|maintained)\s+"
    r"(?:(?!(?:and|or|that|to|with|for)\b)[\w-]+\s+){0,3}"
    r"(?:documentation|references?|guides?|slide\s+decks?|manuals?)\b",
    re.IGNORECASE,
)


def load_model(*, local_only: bool) -> TextEmbedding:
    snapshot = snapshot_download(
        MODEL_REPO, revision=MODEL_REVISION, cache_dir=MODEL_CACHE,
        allow_patterns=MODEL_FILES, local_files_only=local_only,
    )
    disable_telemetry_events()
    return TextEmbedding(MODEL_NAME, specific_model_path=snapshot, threads=2, local_files_only=True)


@cache
def _local_model() -> TextEmbedding:
    return load_model(local_only=True)


def similarity_matrix(skills: list[str], clauses: list[str]) -> np.ndarray:
    try:
        with MODEL_LOCK:
            passages = [SKILL_ANCHORS[skill] for skill in skills] + clauses
            vectors = np.asarray(list(_local_model().embed(passages, batch_size=32)))
    except Exception as error:
        raise EmbeddingUnavailable("The local embedding model is unavailable.") from error
    # FastEmbed's selected MiniLM implementation returns unit-normalized vectors.
    return vectors[:len(skills)] @ vectors[len(skills):].T


def eligible_clauses(resume_text: str, *, filter_adjacent: bool = False) -> list[str]:
    return [
        clause
        for passage in document_clauses(resume_text, keep_coordinated_actions=filter_adjacent)
        if 8 <= len(clause := passage.strip()) <= 360
        and not NEGATIVE_PREFIX.search(clause)
        and not LEARNING_PREFIX.search(clause)
        and not (filter_adjacent and ADJACENT_EVIDENCE.search(clause))
    ][:120]


def add_embedding_evidence(
    contextual: MatchResult, resume_text: str, *, threshold: float = COSINE_THRESHOLD, filter_adjacent: bool = True,
) -> MatchResult:
    targets = [
        item for item in contextual.skills
        if item.match_type == "missing" and item.excluded_reason is None and item.skill in SKILL_ANCHORS
    ]
    clauses = eligible_clauses(resume_text, filter_adjacent=filter_adjacent)
    if not targets or not clauses:
        return contextual.model_copy(update={"contextual_score": contextual.score})

    similarities = similarity_matrix([item.skill for item in targets], clauses)
    additions = {}
    for item, scores in zip(targets, similarities, strict=True):
        best = int(scores.argmax())
        similarity = round(float(scores[best]), 4)
        if similarity >= threshold:
            additions[item.skill] = item.model_copy(update={
                "match_type": "embedding",
                "resume_evidence": clauses[best],
                "resume_context": clauses[best],
                "similarity": similarity,
                "similarity_threshold": threshold,
            })

    matched_count = contextual.matched_count + len(additions)
    return contextual.model_copy(update={
        "score": matched_count / contextual.job_skill_count,
        "contextual_score": contextual.score,
        "matched_count": matched_count,
        "skills": [additions.get(item.skill, item) for item in contextual.skills],
    })


if __name__ == "__main__":
    model = load_model(local_only=False)
    next(model.embed(["Synthetic model installation check"]))
    print("Local MiniLM model ready.")
