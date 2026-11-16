"""Component 5 — Human Review Workbench (browser).

A small Flask app over the same ConversionPipeline the CLI uses. The screens
hold no rules of their own: every refusal shown here comes from the Mapping
Store or the Gate. That separation is Section 7.1's readability argument made
concrete, and it is why the tests exercise the pipeline rather than the pages.

The sign-in box is a name field, not authentication. This prototype runs on a
developer's machine with synthetic files. Section "Known limitations" in the
README says what a deployed version would need instead.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Optional

from flask import Flask, flash, redirect, render_template, request, session, url_for
from werkzeug.utils import secure_filename

from ..models import ConversionError, MatchStatus
from ..pipeline import DEFAULT_WORKSPACE, ConversionPipeline

UPLOAD_DIR_NAME = "uploads"


def create_app(workspace: Path | str = DEFAULT_WORKSPACE) -> Flask:
    app = Flask(__name__)
    # Only signs the session cookie that remembers the reviewer's name.
    app.secret_key = os.environ.get("PCA_SECRET_KEY", os.urandom(24).hex())
    app.config["WORKSPACE"] = Path(workspace)
    app.config["MAX_CONTENT_LENGTH"] = 32 * 1024 * 1024

    def pipeline() -> ConversionPipeline:
        return ConversionPipeline(workspace=app.config["WORKSPACE"])

    def current_user() -> Optional[str]:
        return session.get("user")

    def require_user() -> Optional[str]:
        user = current_user()
        if not user:
            flash("Sign in with your Epiuse email before changing anything.", "error")
        return user

    @app.context_processor
    def inject_user():
        return {"current_user": current_user()}

    # ------------------------------------------------------------- sign in

    @app.post("/signin")
    def signin():
        name = (request.form.get("user") or "").strip()
        if not name:
            flash("Enter your Epiuse email.", "error")
        else:
            session["user"] = name
            flash(f"Signed in as {name}.", "ok")
        return redirect(request.referrer or url_for("index"))

    @app.post("/signout")
    def signout():
        session.pop("user", None)
        return redirect(url_for("index"))

    # --------------------------------------------------------------- files

    @app.get("/")
    def index():
        pipe = pipeline()
        rows = []
        for record in pipe.files():
            rows.append(
                {
                    "record": record,
                    "counts": pipe.counts(record.file_id),
                    "approval": pipe.gate.approval_record(record.file_id),
                }
            )
        return render_template("index.html", rows=rows, template_name=pipe.template_name)

    @app.post("/upload")
    def upload():
        user = require_user()
        if not user:
            return redirect(url_for("index"))

        uploaded = request.files.get("file")
        if not uploaded or not uploaded.filename:
            flash("Choose a file first.", "error")
            return redirect(url_for("index"))

        pipe = pipeline()
        upload_dir = pipe.store.workspace / UPLOAD_DIR_NAME
        upload_dir.mkdir(parents=True, exist_ok=True)
        staged = upload_dir / secure_filename(uploaded.filename)
        uploaded.save(staged)

        project = (request.form.get("project") or "UNASSIGNED").strip()
        try:
            record = pipe.ingest(staged, user, project)
        except ConversionError as error:
            flash(str(error), "error")
            return redirect(url_for("index"))
        finally:
            staged.unlink(missing_ok=True)

        pipe.match(record.file_id, actor=user)
        flash(
            f"Accepted {record.original_name}: {len(record.columns)} columns, "
            f"{record.row_count} rows. Every template field now has a suggestion.",
            "ok",
        )
        return redirect(url_for("review", file_id=record.file_id))

    # -------------------------------------------------------------- review

    @app.get("/review/<file_id>")
    def review(file_id: str):
        pipe = pipeline()
        user = current_user()
        try:
            record = pipe.store.load_record(file_id, actor=user)
        except FileNotFoundError:
            flash(f"No file {file_id} in this workspace.", "error")
            return redirect(url_for("index"))

        samples = pipe.column_samples(file_id, actor=user)
        matches = pipe.matches(file_id)
        return render_template(
            "review.html",
            record=record,
            matches=matches,
            samples=samples,
            headers=list(samples.keys()),
            counts=pipe.counts(file_id),
            can_approve=pipe.can_approve(file_id),
            approval=pipe.gate.approval_record(file_id),
            fields={f.name: f for f in pipe.fields},
        )

    @app.post("/review/<file_id>/decide/<match_id>")
    def decide(file_id: str, match_id: str):
        user = require_user()
        if not user:
            return redirect(url_for("review", file_id=file_id))

        pipe = pipeline()
        action = request.form.get("action")
        try:
            if action == "approve":
                pipe.approve_match(file_id, match_id, user)
            elif action == "correct":
                column = (request.form.get("source_column") or "").strip()
                if not column:
                    flash("Pick the column this field should come from.", "error")
                    return redirect(url_for("review", file_id=file_id))
                pipe.approve_match(file_id, match_id, user, source_column=column)
            elif action == "reject":
                pipe.reject_match(file_id, match_id, user, note=request.form.get("note"))
            else:
                flash("Unknown action.", "error")
        except Exception as error:  # surfaced to the reviewer, not swallowed
            flash(str(error), "error")
        return redirect(url_for("review", file_id=file_id) + f"#match-{match_id}")

    @app.post("/review/<file_id>/approve")
    def approve(file_id: str):
        user = require_user()
        if not user:
            return redirect(url_for("review", file_id=file_id))
        try:
            record = pipeline().approve_mapping(file_id, user)
            flash(
                f"Approval recorded for {record.approved_count} matches by {record.approver}.",
                "ok",
            )
        except ConversionError as error:
            flash(str(error), "error")
        return redirect(url_for("review", file_id=file_id))

    @app.post("/review/<file_id>/release")
    def release(file_id: str):
        pipe = pipeline()
        try:
            released = pipe.release(file_id, requested_by=current_user())
        except ConversionError as error:
            flash(f"{error}", "error")
            return redirect(url_for("review", file_id=file_id))
        return render_template("released.html", released=released)

    # ----------------------------------------------------------------- logs

    @app.get("/logs")
    def logs():
        pipe = pipeline()
        return render_template(
            "logs.html",
            audit=list(reversed(pipe.store.audit.entries())),
            outbound=list(reversed(pipe.store.outbound.entries())),
        )

    return app


def main() -> int:
    import argparse

    parser = argparse.ArgumentParser(description="Human Review Workbench.")
    parser.add_argument("--workspace", default=str(DEFAULT_WORKSPACE))
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=5000)
    args = parser.parse_args()

    app = create_app(args.workspace)
    print(f"\n  Human Review Workbench on http://{args.host}:{args.port}")
    print(f"  Workspace: {Path(args.workspace).resolve()}\n")
    app.run(host=args.host, port=args.port, debug=False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
