from experiments.draft.draft.box_culvert import build

def test_d80_regions_are_separate_and_table_driven():
    g=build('Box Culvert', {'span_ft':'8','height_ft':6,'max_earth_cover_ft':'10'})
    assert g.barrels == 1 and {n for n,_ in g.regions} == {'invert','roof','wall-0','wall-1'}
    assert g.width_in == g.span_in + 2*g.wall_in

def test_d81_has_independent_center_wall_and_two_clear_spans():
    g=build('Double Box Culvert', {'span_ft':'8','height_ft':6,'max_earth_cover_ft':'10'})
    assert g.barrels == 2 and {n for n,_ in g.regions} == {'invert','roof','wall-0','wall-1','wall-2'}
    assert g.width_in == 2*g.span_in + 3*g.wall_in
