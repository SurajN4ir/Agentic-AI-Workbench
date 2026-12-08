"""
tests/test_agent/test_citation_validator_golden.py
==================================================
Tests verifying multi-source synthesis + math_eval grounding in CitationValidator
without weakening rejection of fabricated numbers or fabricated sources.
"""

from app.agent.citation_validator import CitationValidator


def test_multi_source_and_math_eval_grounding():
    validator = CitationValidator()
    tool_results = [
        {
            "tool_name": "rag_search",
            "status": "success",
            "data": {
                "results": [
                    {
                        "source": "turbine_manual_t04.txt",
                        "page": 1,
                        "content": "Turbine Unit T-04 Bearing 2 mandatory trip limit is 115 C.",
                    },
                    {
                        "source": "turbine_sensor_readings.csv",
                        "page": None,
                        "content": "2026-12-07T10:00:00Z, unit T-04, Bearing 2 temperature 118.4 C, vibration 8.6",
                    },
                ]
            },
        },
        {
            "tool_name": "math_eval",
            "status": "success",
            "output": "3.40000000000001",
        },
    ]

    valid_resp = (
        "Bearing 2 reached 118.4 C against the 115 C mandatory trip limit, "
        "an exceedance of 3.4 C [Source: turbine_manual_t04.txt] [Source: turbine_sensor_readings.csv]."
    )
    res_ok = validator.validate(valid_resp, tool_results)
    assert res_ok.is_valid is True
    assert "turbine_manual_t04.txt" in res_ok.verified_citations
    assert "turbine_sensor_readings.csv" in res_ok.verified_citations

    # Fabricated number (999 C) must still be rejected
    bad_num_resp = (
        "Bearing 2 reached 999 C against the 115 C mandatory trip limit "
        "[Source: turbine_manual_t04.txt] [Source: turbine_sensor_readings.csv]."
    )
    res_bad_num = validator.validate(bad_num_resp, tool_results)
    assert res_bad_num.is_valid is False
    assert res_bad_num.ungrounded_citations

    # Fabricated source must still be rejected
    bad_src_resp = (
        "Bearing 2 mandatory trip limit is 115 C [Source: nonexistent_manual.pdf]."
    )
    res_bad_src = validator.validate(bad_src_resp, tool_results)
    assert res_bad_src.is_valid is False
    assert res_bad_src.ungrounded_citations
