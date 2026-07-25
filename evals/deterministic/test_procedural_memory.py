"""Procedural memory skills exist and grounding filters invented skills / ids."""

from app.procedural_memory import RESUME_SKILL_NAMES, SKILLS_DIR, load_skill, load_skills
from app.resume_builder import _pick_bullets, ground_skill_groups


def test_resume_skills_exist_and_nonempty():
    for name in RESUME_SKILL_NAMES:
        path = SKILLS_DIR / f"{name}.md"
        assert path.is_file(), path
        body = load_skill(name)
        assert len(body) > 80
    bundled = load_skills()
    for name in RESUME_SKILL_NAMES:
        assert f"### {name}" in bundled


def test_pick_bullets_drops_unknown_ids():
    chunks = [
        {"id": "a", "text": "Built Airflow DAGs."},
        {"id": "b", "text": "Deployed SageMaker endpoints."},
        {"id": "c", "text": "Cut latency 40%."},
    ]
    picked = _pick_bullets(["b", "invented-id", "a", "b"], chunks)
    assert [c["id"] for c in picked] == ["b", "a", "c"]  # top-up to MIN=3


def test_ground_skill_groups_strips_invented_items():
    lexicon = "apache airflow aws mwaa sagemaker python"
    skills = [
        {"category": "MLOps", "items": ["SageMaker", "Teleportation", "Python"]},
        {"category": "EmptyAfterFilter", "items": ["QuantumUI"]},
    ]
    grounded = ground_skill_groups(skills, lexicon)
    assert grounded == [{"category": "MLOps", "items": ["SageMaker", "Python"]}]
