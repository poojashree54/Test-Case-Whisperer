import os

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, field_validator

from app.agent import generate_test_cases, triage_failure

load_dotenv()

# ---------------------------------------------------------------------------
# App setup
# ---------------------------------------------------------------------------

app = FastAPI(
    title="Test Case Whisperer",
    description=(
        "AI-powered API that generates Robot Framework test cases "
        "and triages failing automated tests using Google Gemini."
    ),
    version="2.0.0",
)

# CORS — allow all origins (tighten in production)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------------------
# Request / Response models
# ---------------------------------------------------------------------------

class GenerateTestsRequest(BaseModel):
    requirement: str

    @field_validator("requirement")
    @classmethod
    def requirement_must_not_be_empty(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("'requirement' must not be empty or whitespace.")
        return v


class GenerateTestsResponse(BaseModel):
    reasoning: str
    test_code: str


class TriageFailureRequest(BaseModel):
    log: str
    history: str = ""

    @field_validator("log")
    @classmethod
    def log_must_not_be_empty(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("'log' must not be empty or whitespace.")
        return v


class TriageFailureResponse(BaseModel):
    classification: str
    reasoning: str
    next_action: str


# ---------------------------------------------------------------------------
# Helper — unified error translation
# ---------------------------------------------------------------------------

def _handle_agent_error(exc: Exception) -> HTTPException:
    """
    Translate known agent exceptions into appropriate HTTP status codes.

    - Missing API key → 503 Service Unavailable (config issue, not caller's fault)
    - Any other error → 500 Internal Server Error
    """
    if isinstance(exc, ValueError) and "GEMINI_API_KEY" in str(exc):
        return HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        )
    return HTTPException(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        detail=f"Gemini API error: {exc}",
    )


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@app.get("/", tags=["Health"])
async def health_check():
    """Health check — confirms the service is running."""
    return {"status": "ok", "service": "Test Case Whisperer", "version": "2.0.0"}


@app.post(
    "/generate-tests",
    response_model=GenerateTestsResponse,
    status_code=status.HTTP_200_OK,
    tags=["Test Generation"],
    summary="Generate Robot Framework test cases from a requirement",
)
async def generate_tests_endpoint(request: GenerateTestsRequest):
    """
    Generate Robot Framework test cases for a given plain-language requirement.

    **Request body**
    - `requirement` *(str, required)* — Plain-language description of the
      feature or behaviour to be tested. Must not be empty.

    **Returns**
    - `reasoning` *(str)* — The model's edge-case reasoning that appeared
      before the code block. May be an empty string if the model returned
      code only.
    - `test_code` *(str)* — Clean Robot Framework code with `*** Settings ***`,
      `*** Test Cases ***`, and `*** Keywords ***` sections. Markdown code
      fences are stripped before returning.

    **Error responses**
    - `422` — `requirement` is missing or empty.
    - `503` — `GEMINI_API_KEY` is not configured on the server.
    - `500` — Unexpected error from the Gemini API.
    """
    try:
        output = generate_test_cases(requirement_text=request.requirement)
        return GenerateTestsResponse(
            reasoning=output["reasoning"],
            test_code=output["test_code"],
        )
    except Exception as exc:
        raise _handle_agent_error(exc) from exc


@app.post(
    "/triage-failure",
    response_model=TriageFailureResponse,
    status_code=status.HTTP_200_OK,
    tags=["Failure Triage"],
    summary="Classify a failing test as regression, flaky, or environment issue",
)
async def triage_failure_endpoint(request: TriageFailureRequest):
    """
    Classify a failing automated test and recommend the next diagnostic action.

    **Request body**
    - `log` *(str, required)* — Raw failure log output from the test run.
      Must not be empty.
    - `history` *(str, optional)* — Recent run history (e.g. pass/fail
      pattern, timestamps, CI metadata). Defaults to `""`.

    **Returns**
    - `classification` *(str)* — One of `'real regression'`, `'likely flaky'`,
      or `'environment issue'` (lower-cased). Falls back to `'unknown'` if the
      model does not follow the expected format.
    - `reasoning` *(str)* — Justification citing specific evidence from the log.
    - `next_action` *(str)* — Exactly one recommended next diagnostic step.

    **Error responses**
    - `422` — `log` is missing or empty.
    - `503` — `GEMINI_API_KEY` is not configured on the server.
    - `500` — Unexpected error from the Gemini API.
    """
    try:
        output = triage_failure(log_text=request.log, run_history=request.history)
        return TriageFailureResponse(
            classification=output["classification"],
            reasoning=output["reasoning"],
            next_action=output["next_action"],
        )
    except Exception as exc:
        raise _handle_agent_error(exc) from exc
