from agents.coach import COACH_TOOL_SCHEMA, validate_proposal


def test_coach_schema_accepts_punt_and_field_goal():
    enum_values = COACH_TOOL_SCHEMA["parameters"]["properties"]["play_type"]["enum"]

    assert "punt" in enum_values
    assert "field_goal" in enum_values
    assert validate_proposal(
        {
            "play_type": "punt",
            "formation": "special_teams",
            "rationale": "Pin opponent deep.",
            "confidence": 0.6,
        }
    )["play_type"] == "punt"
