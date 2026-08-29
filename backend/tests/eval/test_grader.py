from app.eval.grader import KeywordGrader


def test_full_match_scores_one_and_passes():
    grader = KeywordGrader()
    result = grader.grade(
        actual_summary="Database connection pool exhaustion on checkout-api caused timeouts.",
        actual_remediation="Increase the connection pool size.",
        expected_keywords=["database", "connection pool", "checkout-api", "timeout"],
    )
    assert result.score == 1.0
    assert result.passed is True
    assert result.missing_keywords == []


def test_no_match_scores_zero_and_fails():
    grader = KeywordGrader()
    result = grader.grade(
        actual_summary="Something went wrong somewhere.",
        actual_remediation="Investigate further.",
        expected_keywords=["database", "connection pool", "checkout-api", "timeout"],
    )
    assert result.score == 0.0
    assert result.passed is False
    assert set(result.missing_keywords) == {"database", "connection pool", "checkout-api", "timeout"}


def test_partial_match_below_threshold_fails():
    grader = KeywordGrader(pass_threshold=0.75)
    result = grader.grade(
        actual_summary="There was a database issue on checkout-api.",
        actual_remediation="",
        expected_keywords=["database", "connection pool", "checkout-api", "timeout"],
    )
    # matches "database" and "checkout-api" = 2/4 = 0.5, below 0.75 threshold
    assert result.score == 0.5
    assert result.passed is False


def test_partial_match_meeting_threshold_passes():
    grader = KeywordGrader(pass_threshold=0.5)
    result = grader.grade(
        actual_summary="There was a database issue on checkout-api.",
        actual_remediation="",
        expected_keywords=["database", "connection pool", "checkout-api", "timeout"],
    )
    assert result.score == 0.5
    assert result.passed is True


def test_matching_is_case_insensitive():
    grader = KeywordGrader()
    result = grader.grade(
        actual_summary="DATABASE CONNECTION POOL was exhausted on CHECKOUT-API, causing TIMEOUT errors.",
        actual_remediation="",
        expected_keywords=["database", "connection pool", "checkout-api", "timeout"],
    )
    assert result.score == 1.0


def test_keyword_search_spans_summary_and_remediation():
    grader = KeywordGrader()
    result = grader.grade(
        actual_summary="A fault occurred on checkout-api.",
        actual_remediation="Fix the database connection pool to avoid timeout errors.",
        expected_keywords=["database", "connection pool", "checkout-api", "timeout"],
    )
    assert result.score == 1.0


def test_empty_expected_keywords_scores_zero_not_divide_by_zero():
    grader = KeywordGrader()
    result = grader.grade(actual_summary="anything", actual_remediation="anything", expected_keywords=[])
    assert result.score == 0.0