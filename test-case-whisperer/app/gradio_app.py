"""
Gradio Blocks interface for Test Case Whisperer.

Two tabs:
  1. Generate Test Case  — calls generate_test_cases()
  2. Triage Failure      — calls triage_failure()

Each tab has a gr.File upload (inside an accordion) as an alternative to
its primary textbox(es).  When a file is uploaded its text content is used
instead of the textbox value.

Run with:
    python -m app.gradio_app
or:
    python app/gradio_app.py
"""

from __future__ import annotations

import pathlib
import tempfile

import gradio as gr
from dotenv import load_dotenv

from app.agent import generate_test_cases, triage_failure

load_dotenv()

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _read_file(file_path: str | None) -> str:
    """Read UTF-8 text from an uploaded temp file; returns '' if nothing uploaded."""
    if not file_path:
        return ""
    try:
        return pathlib.Path(file_path).read_text(encoding="utf-8")
    except Exception as exc:
        return f"⚠️ Could not read file: {exc}"


def _resolve_input(textbox_value: str, file_path: str | None) -> str:
    """File content wins over textbox when a file was uploaded."""
    file_content = _read_file(file_path)
    return file_content if file_content.strip() else textbox_value


def _write_robot_file(test_code: str) -> str | None:
    """
    Write test_code to a named temp .robot file and return its path.
    Returns None when test_code is empty.
    """
    if not test_code.strip():
        return None
    with tempfile.NamedTemporaryFile(
        mode="w",
        suffix=".robot",
        prefix="test_case_whisperer_",
        delete=False,
        encoding="utf-8",
    ) as tmp:
        tmp.write(test_code)
        return tmp.name


# ---------------------------------------------------------------------------
# Tab 1 handler
# ---------------------------------------------------------------------------

def run_generate(
    requirement: str,
    req_file: str | None,
) -> tuple[str, str, str | None]:
    """
    Generate Robot Framework test cases.

    File content overrides the textbox when a file is uploaded.

    Returns:
        (reasoning, test_code, robot_file_path)
    """
    text = _resolve_input(requirement, req_file)
    if not text.strip():
        return "⚠️ Please enter a requirement or upload a file before submitting.", "", None
    try:
        result = generate_test_cases(requirement_text=text)
        robot_path = _write_robot_file(result["test_code"])
        return result["reasoning"], result["test_code"], robot_path
    except ValueError as exc:
        return f"⚠️ Configuration error: {exc}", "", None
    except Exception as exc:
        return f"❌ Unexpected error: {exc}", "", None


# ---------------------------------------------------------------------------
# Tab 2 handler
# ---------------------------------------------------------------------------

def run_triage(
    log: str,
    log_file: str | None,
    history: str,
) -> tuple[str, str, str]:
    """
    Triage a failing test log.

    File content overrides the log textbox when a file is uploaded.

    Returns:
        (classification, reasoning, next_action)
    """
    resolved_log = _resolve_input(log, log_file)
    if not resolved_log.strip():
        return "", "⚠️ Please enter a failure log or upload a log file before submitting.", ""
    try:
        result = triage_failure(log_text=resolved_log, run_history=history)
        return result["classification"], result["reasoning"], result["next_action"]
    except ValueError as exc:
        return "", f"⚠️ Configuration error: {exc}", ""
    except Exception as exc:
        return "", f"❌ Unexpected error: {exc}", ""


# ---------------------------------------------------------------------------
# UI
# ---------------------------------------------------------------------------

TITLE = "🧪 Test Case Whisperer"
DESCRIPTION = (
    "An AI-powered QA assistant powered by **Google Gemini**. "
    "Generate Robot Framework test cases from a plain-language requirement, "
    "or triage a failing test log to pinpoint the root cause."
)

with gr.Blocks(title=TITLE) as demo:

    gr.Markdown(f"# {TITLE}")
    gr.Markdown(DESCRIPTION)

    with gr.Tabs():

        # ── Tab 1: Generate Test Case ──────────────────────────────────────
        with gr.TabItem("🧬 Generate Test Case", elem_classes="tab-label"):

            gr.Markdown(
                "Describe the feature or behaviour you want tested. "
                "The AI will produce Robot Framework test cases covering "
                "**happy path**, **edge cases**, and **negative scenarios**."
            )

            # Primary input — requirement textbox
            gen_requirement = gr.Textbox(
                label="Requirement",
                placeholder=(
                    "e.g. A user can log in with a valid email and password. "
                    "Invalid credentials must be rejected with a clear error message."
                ),
                lines=6,
                max_lines=20,
            )

            # Optional file upload — kept in accordion so it never overlaps the button
            with gr.Accordion("📄 Or upload a requirement file (.txt / .md / .rst)", open=False):
                gen_file = gr.File(
                    label="Requirement file",
                    file_types=[".txt", ".md", ".rst"],
                )
                gr.Markdown(
                    "<small style='color:#94a3b8;'>"
                    "File content overrides the textbox above when provided."
                    "</small>"
                )

            gen_submit = gr.Button("✨ Generate Tests", variant="primary", size="lg")

            # ── Outputs ────────────────────────────────────────────────────

            gr.Markdown("### 💡 Edge-Case Reasoning", elem_classes="output-label")
            # No value= so errors are always immediately visible
            gen_reasoning = gr.Markdown(
                label="Reasoning",
                value="",
                visible=True,
            )

            gr.Markdown("### 🤖 Robot Framework Test Code", elem_classes="output-label")
            gen_test_code = gr.Code(
                label="Test Code",
                language=None,
                lines=28,
                interactive=False,
            )

            gr.Markdown("### ⬇️ Download", elem_classes="output-label")
            gen_download = gr.File(
                label="Download generated .robot file",
                interactive=False,
                visible=True,
            )

            gen_submit.click(
                fn=run_generate,
                inputs=[gen_requirement, gen_file],
                outputs=[gen_reasoning, gen_test_code, gen_download],
                api_name="generate_tests",
            )

            # Examples reference only the textbox (no file column)
            # so gr.Examples stays fully compatible across Gradio versions.
            gr.Examples(
                examples=[
                    [
                        "A user can log in with a valid email and password. "
                        "After 5 consecutive failed login attempts the account is locked for 15 minutes. "
                        "A locked account must show a specific error message and reject further attempts "
                        "even with the correct password.",
                    ],
                    [
                        "A registered user can request a password reset by entering their email. "
                        "They receive a reset link valid for 24 hours. "
                        "Using an expired or already-used link must show an error. "
                        "The new password must meet complexity rules (min 8 chars, 1 uppercase, 1 digit).",
                    ],
                    [
                        "An authenticated user can upload a profile photo via POST /api/users/avatar. "
                        "Accepted formats: JPEG, PNG, WEBP. Maximum file size: 5 MB. "
                        "Uploads exceeding the size limit or using unsupported formats must return 400. "
                        "A successful upload must return the new image URL in the response body.",
                    ],
                ],
                inputs=[gen_requirement],   # textbox only — keeps Examples stable
                label="📋 Example Requirements — click any row to pre-fill",
            )

        # ── Tab 2: Triage Failure ──────────────────────────────────────────
        with gr.TabItem("🔍 Triage Failure", elem_classes="tab-label"):

            gr.Markdown(
                "Paste a failing test log and (optionally) the recent run history. "
                "The AI will classify the failure and recommend the next diagnostic step."
            )

            with gr.Row():
                with gr.Column(scale=2):
                    triage_log = gr.Textbox(
                        label="Failure Log",
                        placeholder=(
                            "Paste the raw test failure log output here…\n\n"
                            "e.g. FAIL: Login test timed out after 30s.\n"
                            "     ConnectionError: Failed to establish connection to api.example.com"
                        ),
                        lines=10,
                        max_lines=30,
                    )
                with gr.Column(scale=1):
                    triage_history = gr.Textbox(
                        label="Recent Run History (optional)",
                        placeholder=(
                            "e.g. Pass, Pass, Fail, Pass, Fail, Fail\n\n"
                            "or: Last 5 runs on main: ✅ ✅ ❌ ✅ ❌"
                        ),
                        lines=10,
                        max_lines=30,
                    )

            # Optional log file upload — in accordion so it never blocks the button
            with gr.Accordion("📄 Or upload a log file (.txt / .log / .out / .xml)", open=False):
                triage_log_file = gr.File(
                    label="Log file",
                    file_types=[".txt", ".log", ".out", ".xml"],
                )
                gr.Markdown(
                    "<small style='color:#94a3b8;'>"
                    "File content overrides the Failure Log textbox when provided."
                    "</small>"
                )

            triage_submit = gr.Button("🔬 Triage Failure", variant="primary", size="lg")

            # ── Outputs ────────────────────────────────────────────────────

            with gr.Row():
                with gr.Column(scale=1):
                    gr.Markdown("### 🏷️ Classification", elem_classes="output-label")
                    triage_classification = gr.Textbox(
                        label="Classification",
                        interactive=False,
                        placeholder="real regression | likely flaky | environment issue",
                        elem_classes="badge",
                    )
                with gr.Column(scale=3):
                    gr.Markdown("### ➡️ Recommended Next Action", elem_classes="output-label")
                    triage_next_action = gr.Textbox(
                        label="Next Action",
                        interactive=False,
                        lines=3,
                    )

            gr.Markdown("### 📋 Reasoning", elem_classes="output-label")
            # No value= so errors are always immediately visible
            triage_reasoning = gr.Markdown(
                label="Reasoning",
                value="",
            )

            triage_submit.click(
                fn=run_triage,
                inputs=[triage_log, triage_log_file, triage_history],
                outputs=[triage_classification, triage_reasoning, triage_next_action],
                api_name="triage_failure",
            )

            # Examples reference textbox + history only (no file column)
            gr.Examples(
                examples=[
                    [
                        "FAIL: CheckoutTest.test_payment_flow\n"
                        "ConnectionError: HTTPSConnectionPool(host='payments.example.com', port=443): "
                        "Max retries exceeded with url: /v1/charge\n"
                        "urllib3.exceptions.NewConnectionError: Failed to establish a new connection: "
                        "[Errno 11001] getaddrinfo failed\n"
                        "Duration: 30.02s (timeout threshold: 30s)",
                        "Pass, Pass, Fail, Pass, Fail, Fail — last 6 runs on main branch",
                    ],
                    [
                        "FAIL: UserAuthTest.test_login_valid_credentials\n"
                        "AssertionError: Expected HTTP 200, got 500\n"
                        "Traceback (most recent call last):\n"
                        "  File \"AuthService.java\", line 142, in authenticate\n"
                        "java.lang.NullPointerException: Cannot invoke method getUser() "
                        "on null object reference\n"
                        "Caused by: missing database migration for column 'last_login_at'",
                        "Pass, Pass, Pass, Fail, Fail, Fail — broke after PR #834 merged 2h ago",
                    ],
                    [
                        "ERROR: TestSuite setup failed — could not start dependent service.\n"
                        "Error response from daemon: driver failed programming external connectivity: "
                        "Bind for 0.0.0.0:5432 failed: port is already allocated.\n"
                        "docker: Error response from daemon: port is already allocated: 5432/tcp.\n"
                        "WARN: Previous test run container not cleaned up.",
                        "Fail, Fail, Fail, Fail — all runs today on CI runner node-07; "
                        "passes locally and on node-03",
                    ],
                ],
                inputs=[triage_log, triage_history],   # textbox only — keeps Examples stable
                label="📋 Example Failure Logs — click any row to pre-fill",
            )

    gr.Markdown(
        "<div style='text-align:center; color:#94a3b8; font-size:0.8rem; margin-top:1rem;'>"
        "Test Case Whisperer · Powered by Google Gemini"
        "</div>"
    )


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    demo.launch(
        server_port=7860,
        share=False,
        theme=gr.themes.Soft(
            primary_hue="violet",
            secondary_hue="indigo",
            neutral_hue="zinc",
            font=[gr.themes.GoogleFont("Inter"), "ui-sans-serif", "sans-serif"],
        ),
        css="""
            /* ── Layout ─────────────────────────────────── */
            .tab-label { font-weight: 600; font-size: 1rem; }
            .output-label { font-weight: 600; color: #6d28d9; margin-top: 0.5rem; }
            .badge { font-size: 1.1rem; font-weight: 700; }
            footer { display: none !important; }

            /* ── Textbox text always readable ────────────── */
            /* Targets every textarea rendered by Gradio */
            textarea,
            .gr-textbox textarea,
            [data-testid='textbox'] textarea {
                color: #1e293b !important;
                background-color: #ffffff !important;
                caret-color: #6d28d9 !important;
            }

            /* Placeholder text should be lighter than actual content */
            textarea::placeholder {
                color: #94a3b8 !important;
                opacity: 1 !important;
            }
        """,
    )
