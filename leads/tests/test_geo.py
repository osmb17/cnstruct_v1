"""ZIP geography: lookup, distance, and resolving where a lead actually is.

The vendored dataset is real (GeoNames via the `zipcodes` package), so the
reference distances below are checked against it rather than against numbers
written by hand.
"""
import math

import pytest

from leads import geo

TERRITORY = ("Santa Barbara", "San Luis Obispo", "Ventura")
SB = "93101"            # Santa Barbara
GOLETA = "93117"


# -- ZIP lookup -------------------------------------------------------------------

@pytest.mark.parametrize("raw,expected", [
    ("93101", "93101"), (" 93101 ", "93101"), ("93101-1234", "93101"),
])
def test_normalize_zip_accepts_real_shapes(raw, expected):
    assert geo.normalize_zip(raw) == expected


@pytest.mark.parametrize("raw", ["", "   ", "9310", "931011", "abcde", "93 101", None, "0"])
def test_normalize_zip_rejects_everything_else(raw):
    with pytest.raises(ValueError):
        geo.normalize_zip(raw)


def test_unknown_zip_is_its_own_error_not_a_guess():
    """A well-formed ZIP that is not in the dataset must fail loudly: the
    dashboard turns this into a 422, never a silent fallback to a default."""
    with pytest.raises(geo.UnknownZip):
        geo.zip_record("10001")            # New York: real ZIP, not in the CA file


def test_origin_label_names_the_place_the_estimator_typed():
    o = geo.origin("93101")
    assert o.zip == "93101" and "Santa Barbara" in o.label


# -- distance ---------------------------------------------------------------------

def test_haversine_matches_known_separation():
    """Santa Barbara to Goleta is about 9 miles; allow a mile of slack for
    where each ZIP's centroid falls."""
    d = geo.haversine_miles(geo.zip_point(SB), geo.zip_point(GOLETA))
    assert 8.0 <= d <= 11.0


def test_haversine_is_symmetric_and_zero_on_itself():
    a, b = geo.zip_point(SB), geo.zip_point("93030")
    assert geo.haversine_miles(a, a) == 0
    assert math.isclose(geo.haversine_miles(a, b), geo.haversine_miles(b, a))


def test_oxnard_is_inside_60_miles_and_san_francisco_is_not():
    sb = geo.zip_point(SB)
    assert geo.haversine_miles(sb, geo.zip_point("93030")) < 60      # Oxnard
    assert geo.haversine_miles(sb, geo.zip_point("94103")) > 250     # San Francisco


# -- place matching ---------------------------------------------------------------

@pytest.mark.parametrize("text,expect", [
    ("Bridge repair in Oxnard", "Oxnard, Ventura County"),
    ("Thousand Oaks civic center slab repair", "Thousand Oaks, Ventura County"),
    ("Pavement rehabilitation in Lompoc", "Lompoc, Santa Barbara County"),
])
def test_city_named_in_the_listing_is_the_location(text, expect):
    label, _point, _matched = geo.find_place(text, TERRITORY)
    assert label == expect


def test_street_name_is_not_a_town():
    """'Hollister Avenue in Goleta' is in Goleta; Hollister is 200 miles away
    in San Benito County, and matching it would put the lead in the wrong place."""
    label, _p, _m = geo.find_place("Bridge replacement on Hollister Avenue in Goleta", TERRITORY)
    assert label == "Goleta, Santa Barbara County"


def test_generic_place_words_never_match():
    """There is a real town called Boulevard, CA; in a scope description the
    word is part of a road name."""
    assert geo.find_place("Oxnard Boulevard storm drain improvements", TERRITORY) is None


def test_territory_city_wins_over_a_distant_namesake():
    label, _p, _m = geo.find_place("Culvert work in Ventura and in Shasta Lake", TERRITORY)
    assert label.endswith("Ventura County")


def test_no_place_named_means_unknown():
    assert geo.find_place("Construct retaining wall at postmile 12.4", TERRITORY) is None


# -- locate ----------------------------------------------------------------------

def test_locate_prefers_the_listing_over_the_agency():
    loc = geo.locate("Storm drain repair in Carpinteria", agency_place="Oxnard",
                     agency_label="City of Oxnard")
    assert loc.basis == "listing_place" and loc.is_project_site
    assert "Carpinteria" in loc.label


def test_locate_falls_back_to_the_agency_but_says_so():
    loc = geo.locate("Annual slurry seal program", agency_place="Oxnard",
                     agency_label="City of Oxnard")
    assert loc.basis == "agency_place" and not loc.is_project_site
    assert "City of Oxnard is based in" in loc.evidence
    assert "may be anywhere in its jurisdiction" in loc.precision_note


def test_a_county_is_never_turned_into_a_coordinate():
    """Caltrans publishes a county, not a point. Santa Barbara County alone is
    over 100 miles wide, so a centroid would invent precision."""
    assert geo.locate("Bridge rail upgrade, Santa Barbara County route 166") is None


def test_locate_without_any_evidence_is_none():
    assert geo.locate("Construct maintenance station.") is None


def test_unusable_agency_place_does_not_invent_a_location():
    assert geo.locate("Annual paving", agency_place="Nowhereville") is None


# -- radius helper ---------------------------------------------------------------

@pytest.mark.parametrize("distance,radius,expected", [
    (10.0, 60, True), (90.0, 60, False), (60.0, 60, True),
    (None, 60, None),           # unknown location: undecided, never "outside"
    (None, None, True), (90.0, None, True),
])
def test_within_treats_unknown_distance_as_undecided(distance, radius, expected):
    assert geo.within(distance, radius) is expected


# -- distance math, checked against exact references ------------------------------

def test_one_degree_of_latitude_is_the_sphere_value():
    """On a sphere of this radius a degree of latitude is circumference/360.
    Anchors the radius constant and the formula at once."""
    d = geo.haversine_miles(geo.Point(34.0, -119.0), geo.Point(35.0, -119.0))
    assert d == pytest.approx(2 * math.pi * geo.EARTH_RADIUS_MI / 360, abs=1e-3)


def test_one_degree_of_longitude_shrinks_by_the_cosine_of_the_latitude():
    d = geo.haversine_miles(geo.Point(34.0, -119.0), geo.Point(34.0, -118.0))
    expected = 2 * math.pi * geo.EARTH_RADIUS_MI / 360 * math.cos(math.radians(34.0))
    assert d == pytest.approx(expected, abs=1e-3)


@pytest.mark.parametrize("a,b", [
    ((34.4197, -119.7078), (34.4296, -119.8612)),       # Santa Barbara - Goleta
    ((34.4197, -119.7078), (37.7749, -122.4194)),       # Santa Barbara - San Francisco
])
def test_haversine_agrees_with_the_spherical_law_of_cosines(a, b):
    """An independent great-circle formula: agreement rules out an algebra slip
    in the haversine implementation."""
    pa, pb = geo.Point(*a), geo.Point(*b)
    la, lb, dlon = math.radians(pa.lat), math.radians(pb.lat), math.radians(pb.lon - pa.lon)
    cosine = geo.EARTH_RADIUS_MI * math.acos(
        min(1.0, math.sin(la) * math.sin(lb) + math.cos(la) * math.cos(lb) * math.cos(dlon)))
    assert geo.haversine_miles(pa, pb) == pytest.approx(cosine, abs=1e-3)


def test_antipodal_points_do_not_overflow_the_arcsine():
    """The min(1.0, h) clamp: without it floating point can push asin past 1."""
    d = geo.haversine_miles(geo.Point(0.0, 0.0), geo.Point(0.0, 180.0))
    assert d == pytest.approx(math.pi * geo.EARTH_RADIUS_MI, abs=1e-6)


def test_vendored_dataset_puts_local_zips_where_they_belong():
    """Two independently-known local separations, as a guard on the data file
    (not just the formula): a swapped lat/lon column would fail these."""
    sb = geo.zip_point("93101")
    assert geo.haversine_miles(sb, geo.zip_point("93117")) == pytest.approx(8.8, abs=1.0)   # Goleta
    assert geo.haversine_miles(sb, geo.zip_point("93013")) == pytest.approx(10.9, abs=1.0)  # Carpinteria
    rec = geo.zip_record("93013")
    assert rec.city == "Carpinteria" and rec.county == "Santa Barbara"
