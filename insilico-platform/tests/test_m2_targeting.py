from m2_pathway.targeting import Candidate, rank_candidates, split_by_structure, structure_score


def test_no_structure_scores_zero():
    assert structure_score(None, 1.8, True) == 0.0


def test_cocrystal_ligand_raises_structure_score():
    assert structure_score("2AM9", 1.8, True) > structure_score("2AM9", 1.8, False)


def test_resolution_matters():
    assert structure_score("1ABC", 1.5, False) > structure_score("1ABC", 3.2, False)


def test_structureless_target_is_split_out_even_if_important():
    cands = [
        Candidate(gene="IMPORTANT", centrality=1.0, literature_count=500, disease_assoc=1.0,
                  applicability=1.0),
        Candidate(gene="DOCKABLE", centrality=0.3, literature_count=10, disease_assoc=0.3,
                  pdb_id="2AM9", resolution=1.8, has_cocrystal_ligand=True, applicability=0.5),
    ]
    ranked = rank_candidates(cands)
    dockable, no_structure = split_by_structure(ranked)
    assert [c.gene for c in dockable] == ["DOCKABLE"]
    assert [c.gene for c in no_structure] == ["IMPORTANT"]


def test_literature_count_saturates():
    a = rank_candidates([Candidate(gene="A", literature_count=100)])[0]
    b = rank_candidates([Candidate(gene="B", literature_count=120)])[0]
    assert abs(a.total - b.total) < 0.01
