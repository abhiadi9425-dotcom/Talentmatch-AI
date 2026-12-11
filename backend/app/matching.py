import re
from dataclasses import dataclass
from os import getenv
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints

MAX_DOCUMENT_CHARS = 20_000
SCORING_VERSIONS = {"contextual": "contextual-v1", "embedding": "minilm-assisted-v2"}
TEXT_WITHOUT_NUL = r"^[^\x00]*$"
Document = Annotated[str, StringConstraints(
    strip_whitespace=True, min_length=1, max_length=MAX_DOCUMENT_CHARS, pattern=TEXT_WITHOUT_NUL,
)]


class EmbeddingUnavailable(RuntimeError):
    pass


# Each canonical skill counts once. Aliases recognize common spelling variants.
SKILLS = {
    "Python": ("python",),
    "FastAPI": ("fastapi",),
    "PostgreSQL": ("postgresql", "postgres"),
    "SQL": ("sql",),
    "JavaScript": ("javascript",),
    "TypeScript": ("typescript",),
    "React": ("react", "react.js", "reactjs"),
    "Node.js": ("node.js", "nodejs"),
    "Docker": ("docker",),
    "Kubernetes": ("kubernetes", "k8s"),
    "Git": ("git",),
    "Pytest": ("pytest",),
    "REST APIs": ("rest api", "rest apis", "restful api", "restful apis"),
    "Scikit-learn": ("scikit-learn", "sklearn"),
    "PyTorch": ("pytorch",),
}

PARAPHRASES = {
    "REST APIs": ("restful endpoints", "rest endpoints", "representational state transfer apis"),
    "Containerization": ("containerization", "containerisation", "packaged apps into containers", "packaged applications into containers"),
    "Container orchestration": ("container orchestration", "orchestrated container deployments"),
    "Automated testing": ("automated testing", "automated test suites", "automated regression tests"),
    "Version control": ("version control", "source control", "source code management"),
}

# These relationships are directional. Generic container experience cannot prove Docker experience.
RELATED_EVIDENCE = {
    "Containerization": ("Docker",),
    "Container orchestration": ("Kubernetes",),
    "Automated testing": ("Pytest",),
    "Version control": ("Git",),
}


def phrase_pattern(phrases: tuple[str, ...]) -> re.Pattern[str]:
    alternatives = [r"\s+".join(map(re.escape, phrase.split())) for phrase in sorted(phrases, key=len, reverse=True)]
    return re.compile(r"(?<!\w)(?:" + "|".join(alternatives) + r")(?!\w)", re.IGNORECASE)


PATTERNS = tuple(
    (skill, phrase_pattern(phrases), semantic)
    for vocabulary, semantic in [(SKILLS, False), (PARAPHRASES, True)]
    for skill, phrases in vocabulary.items()
)

PASSAGE_BREAK = re.compile(r"[.!?](?=\s|$)|[;\n]+|\b(?:but|however|whereas|although|while)\b", re.IGNORECASE)
CLAUSE_BREAK = re.compile(
    PASSAGE_BREAK.pattern + r"|(?:,\s*(?:and\s+)?|\band\s+)(?=used\b|built\b|implemented\b|worked\b|developed\b|deployed\b)",
    re.IGNORECASE,
)
NEGATIVE_PREFIX = re.compile(
    r"\b(?:no|without|never|lack(?:s|ed|ing)?|not(?!\s+only\b)|"
    r"haven['’]t|hasn['’]t|hadn['’]t|didn['’]t|don['’]t|doesn['’]t)\b",
    re.IGNORECASE,
)
LEARNING_PREFIX = re.compile(
    r"\b(?:learning|studying|beginner in|interested in|plan(?:s|ning)? to learn|"
    r"want(?:s)? to learn|looking to learn|will learn)\b",
    re.IGNORECASE,
)
EXCLUDED_SUFFIX = re.compile(
    r"^(?:(?:\s*,\s*(?:and\s+|or\s+)?|\s+(?:and|or)\s+)[\w.-]+)*"
    r"\s*:?\s*(?:experience\s*)?(?:(?:is|are)\s+)?(?:not required|not needed|not necessary|"
    r"not used|not in use|out of scope|no experience)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class Mention:
    phrase: str
    context: str
    semantic: bool
    status: Literal["supported", "negated", "learning"]


class MatchInput(BaseModel):
    resume_text: Document
    job_description: Document
    method: Literal["contextual", "embedding"] = Field(default="contextual", exclude_if=lambda value: value == "contextual")


class SkillEvidence(BaseModel):
    skill: str
    job_evidence: str
    job_context: str
    resume_evidence: str | None
    resume_context: str | None
    match_type: Literal["direct", "semantic", "embedding", "missing"]
    matched_skill: str | None
    excluded_resume_context: str | None
    excluded_reason: Literal["negated", "learning"] | None
    similarity: float | None = Field(default=None, exclude_if=lambda value: value is None)
    similarity_threshold: float | None = Field(default=None, exclude_if=lambda value: value is None)


class MatchResult(BaseModel):
    score: float | None
    matched_count: int
    job_skill_count: int
    skills: list[SkillEvidence]
    contextual_score: float | None = Field(default=None, exclude_if=lambda value: value is None)


def document_clauses(document: str, *, keep_coordinated_actions: bool = False) -> list[str]:
    # Collapse wrapped PDF lines while preserving sentence and list boundaries.
    document = re.sub(r"(?<![.!?;\n])\r?\n(?=[ \t]*[a-z])", " ", document)
    return (PASSAGE_BREAK if keep_coordinated_actions else CLAUSE_BREAK).split(document)


def extract_skills(document: str, *, resume: bool) -> tuple[dict[str, Mention], dict[str, Mention]]:
    supported: dict[str, Mention] = {}
    excluded: dict[str, Mention] = {}
    for clause in document_clauses(document):
        for skill, pattern, semantic in PATTERNS:
            for match in pattern.finditer(clause):
                prefix = clause[:match.start()]
                suffix = clause[match.end():]
                status = "supported"
                if NEGATIVE_PREFIX.search(prefix) or EXCLUDED_SUFFIX.match(suffix):
                    status = "negated"
                elif resume and LEARNING_PREFIX.search(prefix):
                    status = "learning"
                context = clause[max(0, match.start() - 110):match.end() + 110].strip()
                mention = Mention(match.group(), context, semantic, status)
                if status != "supported":
                    excluded.setdefault(skill, mention)
                elif skill not in supported or (supported[skill].semantic and not semantic):
                    supported[skill] = mention
    return supported, excluded


def score_contextual(documents: MatchInput) -> MatchResult:
    job_skills, _ = extract_skills(documents.job_description, resume=False)
    resume_skills, excluded = extract_skills(documents.resume_text, resume=True)
    evidence = []
    for skill, job in job_skills.items():
        matched_skill = next(
            (concept for concept in (skill, *RELATED_EVIDENCE.get(skill, ())) if concept in resume_skills),
            None,
        )
        resume = resume_skills.get(matched_skill) if matched_skill else None
        rejected = next(
            (excluded[concept] for concept in (skill, *RELATED_EVIDENCE.get(skill, ())) if concept in excluded),
            None,
        ) if resume is None else None
        match_type = "missing"
        if resume is not None:
            match_type = "semantic" if matched_skill != skill or job.semantic or resume.semantic else "direct"
        evidence.append(SkillEvidence(
            skill=skill,
            job_evidence=job.phrase,
            job_context=job.context,
            resume_evidence=resume.phrase if resume else None,
            resume_context=resume.context if resume else None,
            match_type=match_type,
            matched_skill=matched_skill,
            excluded_resume_context=rejected.context if rejected else None,
            excluded_reason=rejected.status if rejected and rejected.status != "supported" else None,
        ))
    matched_count = sum(item.match_type != "missing" for item in evidence)
    return MatchResult(
        score=matched_count / len(job_skills) if job_skills else None,
        matched_count=matched_count,
        job_skill_count=len(job_skills),
        skills=evidence,
    )


def score_match(documents: MatchInput) -> MatchResult:
    contextual = score_contextual(documents)
    if documents.method == "contextual":
        return contextual

    if getenv("TALENTMATCH_LOW_MEMORY") == "1":
        raise EmbeddingUnavailable("Embedding matching exceeds the low-memory profile.")

    from app.embedding import add_embedding_evidence

    return add_embedding_evidence(contextual, documents.resume_text)
