"""Compare contextual, original embedding, and tuned embedding policies."""

import argparse
import json
from pathlib import Path

from app.embedding import add_embedding_evidence
from app.matching import MatchInput, score_contextual, score_match


def original_embedding(documents: MatchInput):
    return add_embedding_evidence(
        score_contextual(documents), documents.resume_text, threshold=0.45, filter_adjacent=False,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=("tuning", "held-out", "acceptance"), default="held-out")
    args = parser.parse_args()
    directory = Path(__file__).parent
    expanded = json.loads((directory / "expanded_matches.json").read_text())
    original = json.loads((directory / "synthetic_matches.json").read_text())
    acceptance = json.loads((directory / "acceptance_matches.json").read_text())
    all_cases = original + expanded + acceptance
    if len({case["id"] for case in all_cases}) != len(all_cases):
        raise ValueError("Evaluation case IDs must be unique across fixtures.")
    for case in all_cases:
        if not set(case["supported"]).issubset(case["skills"]):
            raise ValueError(f"Supported evidence must refer to a labeled job skill in {case['id']}.")

    cases = [case for case in expanded if case["split"] == args.split]
    if args.split == "tuning":
        cases = original + cases
    if args.split == "acceptance":
        cases = acceptance
    print(f"{args.split}: {len(cases)} labeled pairs")
    methods = (
        ("contextual", "contextual", score_match),
        ("embedding v1", "embedding", original_embedding),
        ("embedding v2", "embedding", score_match),
    )
    for name, method, score in methods:
        tp = fp = fn = exact = 0
        absolute_error = 0.0
        scored = 0
        unscored = 0
        print()
        print(name)
        for case in cases:
            result = score(MatchInput(resume_text=case["resume"], job_description=case["job"], method=method))
            expected = set(case["supported"])
            skills = set(case["skills"])
            actual = {item.skill for item in result.skills if item.match_type != "missing"}
            assert {item.skill for item in result.skills} == skills, f"Job skill extraction drift in case {case['id']}"
            if not skills:
                assert result.score is None
                unscored += 1
                continue
            missed, extra = expected - actual, actual - expected
            tp += len(actual & expected)
            fp += len(extra)
            fn += len(missed)
            exact += actual == expected
            absolute_error += abs(result.score - len(expected) / len(skills))
            scored += 1
            if missed or extra:
                print(f"  {case['id']}  missed={sorted(missed)}  extra={sorted(extra)}")
        precision = tp / (tp + fp) if tp + fp else 0
        recall = tp / (tp + fn) if tp + fn else 0
        f1 = 2 * tp / (2 * tp + fp + fn) if tp else 0
        print(f"  TP={tp} FP={fp} FN={fn}")
        print(f"  Precision={precision:.3f} Recall={recall:.3f} F1={f1:.3f}")
        print(f"  Exact pairs={exact}/{scored} Coverage MAE={absolute_error / scored:.3f} Unscored={unscored}")


if __name__ == "__main__":
    main()
