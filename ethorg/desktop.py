"""Native NiceGUI desktop application for CSV selection and submission."""

import argparse
import json
import logging
import sqlite3
import sys
from pathlib import Path

from nicegui import app, events, run, ui

from .config import AppConfig, ensure_key_file
from .importing import ImportFailure
from .selftest import run_self_test
from .theme import setup_theme
from .uploads import MAX_FILE_BYTES, MAX_FILES, MAX_TOTAL_BYTES, UploadBatch

logger = logging.getLogger(__name__)


def register_page(
    config: AppConfig, palette: dict[str, str], startup_error: str | None = None
):
    @ui.page("/")
    def index():
        ui.colors(**palette)
        batch = UploadBatch()

        def update_actions():
            submit.set_enabled(bool(batch.files) and startup_error is None)
            clear.set_enabled(bool(batch.files))
            count.set_text(
                f"{len(batch.files)} file"
                + ("" if len(batch.files) == 1 else "s")
                + " selected"
            )

        def remove_file(name):
            logger.info("Removing queued upload")
            batch.remove(name)
            queue.refresh()
            update_actions()

        def clear_files():
            logger.info("Clearing upload queue")
            batch.clear()
            queue.refresh()
            update_actions()

        @ui.refreshable
        def queue():
            if not batch.files:
                ui.label("Your selected files will appear here.").classes(
                    "muted text-sm py-5"
                )
                return
            for position, item in enumerate(batch.files, 1):
                with ui.row().classes("file-row w-full items-center"):
                    ui.label(f"{position:02}").classes("workflow-number")
                    with ui.column().classes("flex-1").style("gap: 2px; min-width: 0"):
                        ui.label(item.name).classes("file-name text-sm font-medium")
                        ui.label(f"{len(item.content) / 1024:.1f} KB · CSV").classes(
                            "muted text-xs"
                        )
                    ui.button(
                        icon="close", on_click=lambda name=item.name: remove_file(name)
                    ).props('flat round size=sm aria-label="Remove file"').tooltip(
                        f"Remove {item.name}"
                    )

        async def receive_files(event: events.MultiUploadEventArguments):
            logger.info("Receiving selected CSV files")
            try:
                for file in event.files:
                    batch.add(file.name, await file.read())
            except ImportFailure as error:
                ui.notify(str(error), type="negative")
            finally:
                uploader.reset()
                queue.refresh()
                update_actions()

        def reject_files():
            logger.info("Rejecting unsupported upload selection")
            ui.notify(
                "Choose CSV files up to 10 MB each (10 files and 50 MB per batch).",
                type="negative",
            )

        async def submit_files():
            logger.info("Starting import of %d selected files", len(batch.files))
            submit.disable()
            clear.disable()
            uploader.disable()
            submit.props("loading")
            result_panel.set_visibility(False)
            try:
                result = await run.io_bound(batch.submit, config)
                batch.clear()
                queue.refresh()
                result_title.set_text(
                    f"{result.inserted_records} new records · {result.updated_records} updated"
                    if result.updated_records
                    else f"{result.inserted_records} records imported"
                    if result.inserted_records
                    else "No new records"
                )
                result_detail.set_text(
                    f"{result.duplicate_records} duplicate rows skipped · {result.skipped_files} repeated files skipped. "
                    "Source copies are archived locally."
                )
                result_panel.set_visibility(True)
                ui.notify("Import complete", type="positive")
            except ImportFailure as error:
                ui.notify(str(error), type="negative", timeout=0, close_button=True)
            except (OSError, sqlite3.Error):
                ui.notify(
                    "Import could not finish. Check the configured key file, database and archive access, then retry.",
                    type="negative",
                    timeout=0,
                    close_button=True,
                )
            finally:
                submit.props(remove="loading")
                uploader.enable()
                update_actions()

        with ui.column().classes("workspace w-full max-w-6xl mx-auto").style("gap: 0"):
            with ui.row().classes("masthead w-full items-center justify-between"):
                with ui.row().classes("items-center").style("gap: 18px"):
                    ui.label("EthORG").classes("wordmark")
                    ui.label("Revenue imports").classes("eyebrow masthead-caption")
                with ui.row().classes("items-center text-sm muted").style("gap: 8px"):
                    ui.icon("folder_open", size="18px")
                    ui.label("Local archive")
            with ui.column().classes("hero").style("gap: 12px"):
                ui.label("SERVICE REVENUE").classes("eyebrow")
                ui.label("A clear start for every file.").classes("headline")
                ui.label(
                    "Upload your CSV exports, review the selection, and submit them together."
                ).classes("muted text-base max-w-xl")
            with ui.element("div").classes("import-layout w-full"):
                with (
                    ui.column()
                    .classes("upload-panel w-full")
                    .style("gap: 0; min-width: 0")
                ):
                    with ui.row().classes("w-full justify-between items-center mb-5"):
                        ui.label("Import service files").classes(
                            "text-lg font-semibold"
                        )
                        ui.label("CSV only").classes("eyebrow")
                    uploader = (
                        ui.upload(
                            label="Drop CSV files here or choose files",
                            multiple=True,
                            auto_upload=True,
                            max_file_size=MAX_FILE_BYTES,
                            max_total_size=MAX_TOTAL_BYTES,
                            max_files=MAX_FILES,
                            on_multi_upload=receive_files,
                            on_begin_upload=lambda: submit.disable(),
                            on_rejected=reject_files,
                        )
                        .props("accept=.csv hide-upload-btn flat")
                        .classes("dropzone")
                        .mark("csv-upload")
                    )
                    ui.label("Up to 10 files · 10 MB each · 50 MB total").classes(
                        "muted text-xs mt-3"
                    )
                    with ui.row().classes("w-full justify-between items-center mt-8"):
                        count = ui.label("0 files selected").classes(
                            "text-sm font-medium"
                        )
                        clear = (
                            ui.button("Clear selection", on_click=clear_files)
                            .props("flat no-caps size=sm")
                            .mark("clear-files")
                        )
                        clear.disable()
                    queue()
                    with ui.row().classes(
                        "action-row w-full items-center justify-between"
                    ):
                        ui.label("Nothing is imported until you submit.").classes(
                            "muted text-xs"
                        )
                        submit = (
                            ui.button(
                                "Submit import",
                                icon="arrow_forward",
                                on_click=submit_files,
                            )
                            .props("unelevated no-caps")
                            .classes("submit-button")
                            .mark("submit-import")
                        )
                        submit.disable()
                    with (
                        ui.column()
                        .classes("result w-full")
                        .props("role=status aria-live=polite")
                        .style("gap: 5px") as result_panel
                    ):
                        result_title = ui.label().classes("font-semibold")
                        result_detail = ui.label().classes("text-sm")
                    result_panel.set_visibility(False)
                    if startup_error:
                        uploader.disable()
                        result_title.set_text("Your data needs attention")
                        result_detail.set_text(startup_error)
                        result_panel.set_visibility(True)
                with ui.column().classes("w-full").style("gap: 0; min-width: 0"):
                    ui.label("A SIMPLE WORKFLOW").classes("eyebrow mb-2")
                    for number, title, detail in [
                        (
                            "01",
                            "Choose your exports",
                            "Select files from older to newer snapshots. Files are processed in the order shown.",
                        ),
                        (
                            "02",
                            "Review the queue",
                            "Remove anything you do not want to import before submitting.",
                        ),
                        (
                            "03",
                            "Submit together",
                            "The whole batch is checked. A validation error keeps records from being partially imported.",
                        ),
                    ]:
                        with (
                            ui.column()
                            .classes("workflow-note w-full")
                            .style("gap: 7px")
                        ):
                            ui.label(number).classes("workflow-number")
                            ui.label(title).classes("font-semibold text-sm")
                            ui.label(detail).classes("muted text-sm")
                    ui.label(
                        "Repeated rows are skipped, even in updated exports. Changed rates update the existing record."
                    ).classes("muted text-xs mt-6")
            ui.label(
                "Every imported file keeps an original local archive copy."
            ).classes("footnote muted text-xs w-full")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=None)
    parser.add_argument(
        "--self-test",
        type=Path,
        metavar="REPORT",
        help="Check the bundled runtime using temporary synthetic data and exit",
    )
    parser.add_argument(
        "--smoke-desktop",
        type=Path,
        metavar="REPORT",
        help="Open a native test window, record its loaded event and close",
    )
    parser.add_argument(
        "--headless",
        action="store_true",
        help="Start the local backend without a window for automated checks",
    )
    args = parser.parse_args(argv)
    if args.self_test:
        run_self_test(args.self_test)
        return
    if args.smoke_desktop:
        if args.headless:
            parser.error("--smoke-desktop requires a native window")

        def loaded():
            args.smoke_desktop.parent.mkdir(parents=True, exist_ok=True)
            args.smoke_desktop.write_text(
                json.dumps({"status": "ok", "native_window_loaded": True}),
                encoding="utf-8",
            )
            app.shutdown()

        app.native.on("loaded", loaded)
    config = AppConfig.from_env()
    error = None
    if getattr(sys, "frozen", False):
        try:
            ensure_key_file(config)
        except ImportFailure as failure:
            error = str(failure)
        except OSError:
            error = "Cannot create private application storage. Check your account's folder access."
    register_page(config, setup_theme(), error)
    ui.run(
        host="127.0.0.1",
        port=args.port,
        title="EthORG · Revenue imports",
        native=not args.headless,
        window_size=None if args.headless else (1180, 900),
        reload=False,
        show=False,
        dark=False,
    )


if __name__ == "__main__":
    main()
