import time

from app.pipeline.contradiction import heuristic_verdict
from app.pipeline.extract import extract_offline
from app.pipeline.merge import apply_extraction, normalise
from app.schemas import Extraction, SessionMeta, SessionSnapshot
from app.store.sessions import LiveSession


def _live():
    meta = SessionMeta(id="sess_unit", title="Unit", workspace_id="ws_unit", created_by="t", created_at=time.time())
    return LiveSession(SessionSnapshot(meta=meta))


def test_offline_extractor_finds_decisions_actions_questions():
    ext = extract_offline([
        ("Sarah", "We decided to use PKCE for the mobile login flow."),
        ("Sarah", "Dev, can you benchmark Redis token lookup latency by Friday?"),
        ("Priya", "Who owns the security sign-off for token rotation?"),
        ("Dev", "The OAuth2 Migration blocks the Mobile Release."),
    ])
    types = {n.type for n in ext.nodes}
    assert "decision" in types and "question" in types
    act = ext.action_items[0]
    assert act.owner == "Dev" and act.deadline and act.deadline.lower() == "friday"
    assert any(e.relation == "blocks" for e in ext.edges)


def test_offline_extractor_ignores_pronoun_owners():
    ext = extract_offline([("A", "It will be fine. This will take a while.")])
    assert ext.action_items == []


def test_normalise():
    assert normalise("The Redis Token Store") == normalise("redis token stores")
    assert normalise("PostgreSQL") == normalise("Postgres")


def test_dedup_merges_variants_and_bumps_mentions():
    live = _live()
    d1 = apply_extraction(live, Extraction.model_validate({"nodes": [{"label": "Redis Token Store", "type": "system"}]}), 5)
    d2 = apply_extraction(live, Extraction.model_validate({"nodes": [{"label": "the redis token store", "type": "system"}]}), 9)
    assert len(d1.added_nodes) == 1 and not d2.added_nodes
    assert len(live.snap.nodes) == 1 and live.snap.nodes[0].mentions == 2
    assert d2.updated_nodes[0].id == d1.added_nodes[0].id


def test_edges_dedup_and_no_self_loops():
    live = _live()
    ext = Extraction.model_validate({
        "nodes": [{"label": "A Service"}, {"label": "B Service"}],
        "edges": [{"source": "A Service", "target": "B Service", "relation": "depends_on"},
                  {"source": "A Service", "target": "B Service", "relation": "depends_on"},
                  {"source": "A Service", "target": "A Service", "relation": "blocks"}],
    })
    diff = apply_extraction(live, ext, 1)
    assert len(diff.added_edges) == 1


def test_llm_output_coercion():
    ext = Extraction.model_validate({"nodes": [{"label": "X", "type": "Topic"}], "edges": [{"source": "X", "target": "Y", "relation": "Depends On"}]})
    assert ext.nodes[0].type == "concept"
    assert ext.edges[0].relation == "depends_on"


def test_contradiction_heuristics():
    assert heuristic_verdict("Mobile launch date set for October 15.",
                             "Mobile Launch Freeze: Launch frozen until November 1 pending security sign-off.").contradicts
    v = heuristic_verdict("Raise the API rate limit to 1000 rpm per client.", "API Rate Limit: fixed at 500 rpm per client.")
    assert v.contradicts and v.severity == "medium"
    # Sharing only a month name is not a shared subject.
    assert not heuristic_verdict("Mobile launch date set for October 15.", "Penetration test scheduled for October 20.").contradicts
    assert not heuristic_verdict("Use PKCE for mobile login.", "Postgres is the primary database.").contradicts
