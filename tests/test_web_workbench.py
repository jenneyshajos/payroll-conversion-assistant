"""The browser half of Component 5.

The screens hold no rules of their own, so these tests check that the rules the
other test files prove are actually reachable through the pages: nothing is
written without a signed-in user, the approve button is unavailable while a
match is undecided, and a release with no approval record is refused.
"""

from __future__ import annotations

import io

import pytest

from conftest import SAMPLES, USER
from payroll_conversion.pipeline import ConversionPipeline
from payroll_conversion.web import create_app


@pytest.fixture
def client(workspace):
    app = create_app(workspace)
    app.config.update(TESTING=True, SECRET_KEY="test-only")
    with app.test_client() as test_client:
        yield test_client


def sign_in(client, user=USER):
    return client.post("/signin", data={"user": user}, follow_redirects=True)


def upload(client, filename):
    with open(SAMPLES / filename, "rb") as handle:
        data = {
            "file": (io.BytesIO(handle.read()), filename),
            "project": "TEST-01",
        }
    return client.post("/upload", data=data, content_type="multipart/form-data",
                       follow_redirects=True)


def test_the_file_list_loads_with_nothing_in_it(client):
    response = client.get("/")
    assert response.status_code == 200
    assert b"Nothing ingested yet" in response.data


def test_upload_is_unavailable_until_someone_signs_in(client):
    response = client.get("/")
    assert b"Sign in first" in response.data

    response = upload(client, "clean_payroll.xlsx")
    assert b"Sign in with your Epiuse email" in response.data


def test_uploading_a_pdf_shows_the_refusal_message(client):
    sign_in(client)
    response = upload(client, "legacy_export.pdf")
    assert b"PDF files are not accepted" in response.data


def test_an_accepted_upload_lands_on_the_review_screen(client, workspace):
    sign_in(client)
    response = upload(client, "messy_legacy_export.csv")

    assert b"Suggested mapping" in response.data
    assert b"Emp Surname" in response.data

    pipe = ConversionPipeline(workspace=workspace)
    assert len(pipe.files()) == 1
    assert pipe.counts(pipe.files()[0].file_id)["total"] == len(pipe.fields)


def test_the_review_screen_never_shows_a_full_account_number(client, workspace):
    sign_in(client)
    upload(client, "messy_legacy_export.csv")

    pipe = ConversionPipeline(workspace=workspace)
    file_id = pipe.files()[0].file_id
    page = client.get(f"/review/{file_id}").data.decode()

    from payroll_conversion.masking import contains_unmasked_secret

    assert not contains_unmasked_secret(page)
    assert "****" in page


def test_approve_stays_disabled_while_matches_are_undecided(client, workspace):
    sign_in(client)
    upload(client, "messy_legacy_export.csv")
    pipe = ConversionPipeline(workspace=workspace)
    file_id = pipe.files()[0].file_id

    page = client.get(f"/review/{file_id}").data.decode()
    assert "still undecided" in page
    assert "disabled" in page

    # And the underlying action refuses too, not only the button.
    response = client.post(f"/review/{file_id}/approve", follow_redirects=True)
    assert b"still undecided" in response.data


def test_release_is_refused_through_the_screen(client, workspace):
    sign_in(client)
    upload(client, "messy_legacy_export.csv")
    pipe = ConversionPipeline(workspace=workspace)
    file_id = pipe.files()[0].file_id

    response = client.post(f"/review/{file_id}/release", follow_redirects=True)
    assert b"Release blocked" in response.data


def test_the_whole_path_works_through_the_screens(client, workspace):
    sign_in(client)
    upload(client, "clean_payroll.xlsx")
    pipe = ConversionPipeline(workspace=workspace)
    file_id = pipe.files()[0].file_id

    for match in pipe.matches(file_id):
        client.post(
            f"/review/{file_id}/decide/{match.match_id}",
            data={"action": "approve"},
            follow_redirects=True,
        )

    response = client.post(f"/review/{file_id}/approve", follow_redirects=True)
    assert b"Approval recorded" in response.data

    response = client.post(f"/review/{file_id}/release", follow_redirects=True)
    assert b"Approved mapping released" in response.data
    assert USER.encode() in response.data


def test_a_correction_through_the_screen_is_recorded(client, workspace):
    sign_in(client)
    upload(client, "messy_legacy_export.csv")
    pipe = ConversionPipeline(workspace=workspace)
    file_id = pipe.files()[0].file_id

    match = next(m for m in pipe.matches(file_id) if m.target_field == "Hire Date")
    client.post(
        f"/review/{file_id}/decide/{match.match_id}",
        data={"action": "correct", "source_column": "Date of Joining"},
        follow_redirects=True,
    )

    updated = next(m for m in pipe.matches(file_id) if m.match_id == match.match_id)
    assert updated.source_column == "Date of Joining"
    assert updated.changed_by == USER


def test_the_log_screen_shows_the_access_trail(client, workspace):
    sign_in(client)
    upload(client, "clean_payroll.xlsx")
    page = client.get("/logs").data.decode()

    assert "Access log" in page
    assert "ingest_accepted" in page
    assert USER in page
