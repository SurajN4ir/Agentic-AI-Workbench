"""Reproducible citation-grounding evaluation (supported vs unsupported).

Proves the validator CAN return is_valid=True for a genuinely supported
answer and MUST return False for uncited/fabricated claims — without any
weakening of validation rules.
"""
from app.agent.citation_validator import CitationValidator

TOOL_RESULTS = [{
    "tool_name": "rag_search",
    "status": "success",
    "data": {"results": [{
        "source": "turbine_manual.txt",
        "section": "Bearing limits",
        "content": ("The maximum continuous bearing temperature is 185.0 °C. "
                    "If this limit is exceeded, immediate emergency shutdown is required within 2 hours."),
    }]},
}]


def test_fully_supported_answer_is_verified():
    v = CitationValidator()
    answer = ("The maximum continuous bearing temperature is 185.0 °C [Source: turbine_manual.txt]. "
              "If this limit is exceeded, immediate emergency shutdown is required within 2 hours [Source: turbine_manual.txt].")
    result = v.validate(answer, TOOL_RESULTS)
    assert result.is_valid, result.details
    assert result.ungrounded_citations == []


def test_uncited_numeric_claim_invalidates():
    v = CitationValidator()
    answer = ("The maximum continuous bearing temperature is 185.0 °C [Source: turbine_manual.txt]. "
              "The bearing was replaced last Tuesday after 900 operating hours.")
    result = v.validate(answer, TOOL_RESULTS)
    assert not result.is_valid


def test_fabricated_number_invalidates():
    v = CitationValidator()
    answer = "The maximum continuous bearing temperature is 999.0 °C [Source: turbine_manual.txt]."
    result = v.validate(answer, TOOL_RESULTS)
    assert not result.is_valid


def test_fabricated_source_invalidates():
    v = CitationValidator()
    answer = "The maximum continuous bearing temperature is 185.0 °C [Source: invented_manual.pdf]."
    result = v.validate(answer, TOOL_RESULTS)
    assert not result.is_valid
