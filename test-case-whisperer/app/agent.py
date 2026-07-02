import os
import re

from google import genai
from google.genai import types as genai_types
from dotenv import load_dotenv

from app.prompts import (
    SYSTEM_PROMPT_TEST_GENERATION,
    SYSTEM_PROMPT_COVERAGE_ANALYSIS,
)

load_dotenv()

# ──────────────────────────────────────────────────────────────────────────────
# Standalone function — Robot Framework test case generation
# ──────────────────────────────────────────────────────────────────────────────

_ROBOT_FRAMEWORK_SYSTEM_PROMPT = (
    "You are a senior QA automation engineer. Given a requirement, produce "
    "Robot Framework test cases covering happy path, edge cases, and negative "
    "scenarios. Use *** Settings ***, *** Test Cases ***, *** Keywords *** "
    "sections. Briefly explain your edge-case reasoning before the code block."
)

# Matches an opening code fence for robotframework (case-insensitive) or a
# bare fence, then captures everything up to the closing fence.
_CODE_FENCE_RE = re.compile(
    r"```(?:robotframework|robot)?\s*\n(.*?)\n```",
    re.IGNORECASE | re.DOTALL,
)


def _strip_code_fences(raw: str) -> tuple[str, str]:
    """
    Split the raw Gemini response into reasoning text and clean Robot Framework code.

    Strategy:
    1. Find the FIRST code fence block in ``raw``.
    2. Everything before that fence is the reasoning.
    3. The captured group inside the fence is the test code (stripped of
       leading/trailing blank lines).
    4. If no fence is found, treat the whole response as test_code with an
       empty reasoning string — graceful fallback.

    Returns:
        (reasoning, test_code) as a 2-tuple of strings.
    """
    match = _CODE_FENCE_RE.search(raw)
    if match:
        reasoning = raw[: match.start()].strip()
        test_code = match.group(1).strip()
    else:
        # No fences found — return the full text as code, nothing as reasoning.
        reasoning = ""
        test_code = raw.strip()
    return reasoning, test_code


def generate_test_cases(requirement_text: str) -> dict[str, str]:
    """
    Generate Robot Framework test cases for the given requirement.

    Reads ``GEMINI_API_KEY`` from the environment (via .env or system env vars).
    Uses a senior-QA system prompt to produce test cases that cover:
    - Happy path
    - Edge cases  (with brief reasoning explained before the code block)
    - Negative / failure scenarios

    The output follows the standard Robot Framework structure:
    ``*** Settings ***``, ``*** Test Cases ***``, ``*** Keywords ***``.

    Args:
        requirement_text: Plain-language description of the feature or
                          behaviour to be tested.

    Returns:
        A dict with two keys:
        - ``"reasoning"`` — the model's edge-case reasoning text that
          appeared *before* the code block (may be empty string if the
          model returned code only).
        - ``"test_code"`` — the Robot Framework code with all markdown
          code fences (```robotframework / ```) stripped and
          leading/trailing whitespace removed.

    Raises:
        ValueError: If ``GEMINI_API_KEY`` is not set in the environment.
        google.genai.errors.APIError: On API errors.
    """
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise ValueError(
            "GEMINI_API_KEY is not set. "
            "Add it to your .env file or set it as an environment variable."
        )

    client = genai.Client(api_key=api_key)
    response = client.models.generate_content(
        model="gemini-2.5-flash",
        contents=requirement_text,
        config=genai_types.GenerateContentConfig(
            system_instruction=_ROBOT_FRAMEWORK_SYSTEM_PROMPT,
        ),
    )
    reasoning, test_code = _strip_code_fences(response.text)
    return {"reasoning": reasoning, "test_code": test_code}

# ──────────────────────────────────────────────────────────────────────────────
# Standalone function — Test failure triage
# ──────────────────────────────────────────────────────────────────────────────

_TRIAGE_SYSTEM_PROMPT = (
    "You are triaging a failing automated test. Given the failure log and "
    "recent run history, classify the failure as 'real regression', "
    "'likely flaky', or 'environment issue', and justify it with specific "
    "evidence from the log. End with exactly ONE recommended next diagnostic "
    "action.\n\n"
    "You MUST structure your entire response using exactly these three labelled "
    "sections, in this order, with no extra headings:\n"
    "CLASSIFICATION: <one of: real regression | likely flaky | environment issue>\n"
    "REASONING: <your justification citing specific evidence from the log>\n"
    "NEXT ACTION: <exactly one concrete diagnostic step>"
)


# Parses the three labelled sections enforced by _TRIAGE_SYSTEM_PROMPT.
# Each label runs until the next label or end-of-string.
_TRIAGE_SECTION_RE = re.compile(
    r"CLASSIFICATION:\s*(?P<classification>.+?)\s*"
    r"REASONING:\s*(?P<reasoning>.+?)\s*"
    r"NEXT ACTION:\s*(?P<next_action>.+)$",
    re.IGNORECASE | re.DOTALL,
)

# Valid classification tokens (lower-cased for comparison).
_VALID_CLASSIFICATIONS = frozenset(
    {"real regression", "likely flaky", "environment issue"}
)


def _parse_triage_response(raw: str) -> dict[str, str]:
    """
    Extract ``classification``, ``reasoning``, and ``next_action`` from the
    model's labelled response.

    If the model does not follow the expected format exactly, the entire raw
    text is placed in ``reasoning`` and the other fields receive safe sentinel
    values, so callers always receive a well-formed dict.

    Returns:
        Dict with keys ``'classification'``, ``'reasoning'``, ``'next_action'``.
    """
    match = _TRIAGE_SECTION_RE.search(raw)
    if match:
        classification = match.group("classification").strip().lower()
        # Normalise to a known token; keep raw value if unrecognised.
        if classification not in _VALID_CLASSIFICATIONS:
            classification = match.group("classification").strip()
        return {
            "classification": classification,
            "reasoning": match.group("reasoning").strip(),
            "next_action": match.group("next_action").strip(),
        }
    # Fallback: model ignored the format — surface the full response.
    return {
        "classification": "unknown",
        "reasoning": raw.strip(),
        "next_action": "",
    }


def triage_failure(log_text: str, run_history: str = "") -> dict[str, str]:
    """
    Classify a failing automated test and recommend the next diagnostic action.

    Reads ``GEMINI_API_KEY`` from the environment (via .env or system env vars).
    Sends the failure log — and optionally the recent run history — to Gemini
    using a triage-specialist system prompt.

    The model will:
    - Classify the failure as one of:
        * ``'real regression'``
        * ``'likely flaky'``
        * ``'environment issue'``
    - Justify the classification with specific evidence from the log.
    - End with exactly ONE recommended next diagnostic action.

    Args:
        log_text:    The raw failure log output from the test run.
        run_history: Optional string describing recent run history
                     (e.g. pass/fail pattern, timestamps, CI metadata).
                     Defaults to an empty string when not available.

    Returns:
        A dict with three keys:
        - ``"classification"`` — one of ``'real regression'``,
          ``'likely flaky'``, or ``'environment issue'`` (lower-cased).
          Falls back to ``'unknown'`` if the model ignored the format.
        - ``"reasoning"`` — justification citing specific evidence from
          the log.
        - ``"next_action"`` — the single recommended next diagnostic step.

    Raises:
        ValueError: If ``GEMINI_API_KEY`` is not set in the environment.
        google.generativeai.types.GenerationException: On API errors.
    """
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise ValueError(
            "GEMINI_API_KEY is not set. "
            "Add it to your .env file or set it as an environment variable."
        )

    # Build a structured user message so both inputs are clearly labelled.
    user_message_parts = [f"## Failure Log\n\n{log_text}"]
    if run_history.strip():
        user_message_parts.append(f"## Recent Run History\n\n{run_history}")
    user_message = "\n\n".join(user_message_parts)

    client = genai.Client(api_key=api_key)
    response = client.models.generate_content(
        model="gemini-2.5-flash",
        contents=user_message,
        config=genai_types.GenerateContentConfig(
            system_instruction=_TRIAGE_SYSTEM_PROMPT,
        ),
    )
    return _parse_triage_response(response.text)


class TestCaseAgent:
    """
    Core agent that interfaces with Google Gemini to generate
    test cases and analyze code coverage.
    """

    def __init__(self, api_key: str, model_name: str = "gemini-2.5-flash"):
        self._api_key = api_key
        self._model_name = model_name
        self._client = genai.Client(api_key=api_key)

    def _build_test_generation_prompt(
        self,
        code: str,
        language: str,
        framework: str | None,
        additional_context: str | None,
    ) -> str:
        """Build the full prompt for test case generation."""
        framework_note = f"Use the **{framework}** testing framework." if framework else ""
        context_note = f"\n\nAdditional context:\n{additional_context}" if additional_context else ""

        return (
            f"{SYSTEM_PROMPT_TEST_GENERATION}\n\n"
            f"Language: {language}\n"
            f"{framework_note}\n"
            f"Code to test:\n```{language}\n{code}\n```"
            f"{context_note}"
        )

    def _build_coverage_analysis_prompt(self, code: str, language: str) -> str:
        """Build the full prompt for coverage analysis."""
        return (
            f"{SYSTEM_PROMPT_COVERAGE_ANALYSIS}\n\n"
            f"Language: {language}\n"
            f"Code to analyze:\n```{language}\n{code}\n```"
        )

    async def generate_test_cases(
        self,
        code: str,
        language: str = "python",
        framework: str | None = None,
        additional_context: str | None = None,
    ) -> str:
        """
        Generate comprehensive test cases for the given code.

        Args:
            code: Source code to generate tests for.
            language: Programming language of the source code.
            framework: Optional testing framework to use.
            additional_context: Any extra hints or requirements.

        Returns:
            A string containing the generated test cases.
        """
        prompt = self._build_test_generation_prompt(
            code=code,
            language=language,
            framework=framework,
            additional_context=additional_context,
        )
        response = self._client.models.generate_content(
            model=self._model_name,
            contents=prompt,
        )
        return response.text

    async def analyze_coverage(self, code: str, language: str = "python") -> str:
        """
        Analyze potential test coverage gaps in the given code.

        Args:
            code: Source code to analyze.
            language: Programming language of the source code.

        Returns:
            A string containing the coverage analysis report.
        """
        prompt = self._build_coverage_analysis_prompt(code=code, language=language)
        response = self._client.models.generate_content(
            model=self._model_name,
            contents=prompt,
        )
        return response.text
