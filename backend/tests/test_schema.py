import pytest
from drf_spectacular.generators import SchemaGenerator


@pytest.mark.django_db
def test_statistics_schema_matches_pagination_and_optional_read_auth():
    schema = SchemaGenerator().get_schema(request=None, public=True)
    for name in ["standings", "players", "referees"]:
        operation = schema["paths"][f"/api/v1/statistics/{name}/"]["get"]
        reference = operation["responses"]["200"]["content"]["application/json"]["schema"]["$ref"]
        component = schema["components"]["schemas"][reference.rsplit("/", 1)[-1]]
        assert {"count", "next", "previous", "results"} <= component["properties"].keys()
        assert "page" in {p["name"] for p in operation["parameters"]}
        assert {} in operation["security"]
    assert {} not in schema["paths"]["/api/v1/teams/"]["post"]["security"]


@pytest.mark.django_db
def test_small_integer_contract_is_portable(staff, game):
    match, _ = game
    response = staff.patch(f"/api/v1/matches/{match.pk}/", {"home_score": 32768})
    assert response.status_code == 400
    schema = SchemaGenerator().get_schema(request=None, public=True)
    assert schema["components"]["schemas"]["Match"]["properties"]["home_score"]["maximum"] == 32767
