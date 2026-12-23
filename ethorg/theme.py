"""Theme contract for the local revenue-import workspace."""

from nicegui import ui


def setup_theme():
    ui.add_head_html(
        """
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700&family=Fraunces:opsz,wght@9..144,400;9..144,500&display=swap" rel="stylesheet">
""",
        shared=True,
    )
    ui.add_css(
        """
:root { --paper: #f5f3ec; --surface: #fffdf7; --ink: #22332f; --muted-ink: #63716b; --rule: #d9ddd3; --soft-green: #e7eee6; --body-font: 'DM Sans', sans-serif; --display-font: 'Fraunces', Georgia, serif; }
body { background: var(--paper); color: var(--ink); font-family: var(--body-font); }
.nicegui-content { padding: 0; }
.workspace { padding: 0 clamp(20px, 5vw, 72px) 48px; }
.masthead { min-height: 94px; border-bottom: 1px solid var(--rule); gap: 16px; }
.wordmark { font-family: var(--display-font); font-size: 28px; letter-spacing: -.04em; }
.eyebrow { font-size: 11px; letter-spacing: .15em; text-transform: uppercase; font-weight: 600; color: var(--muted-ink); }
.hero { margin: 54px 0 32px; }
.headline { font-family: var(--display-font); font-size: clamp(36px, 5vw, 54px); line-height: 1.1; letter-spacing: -.04em; }
.muted { color: var(--muted-ink); }
.import-layout { display: grid; grid-template-columns: minmax(0, 1fr) 250px; gap: clamp(28px, 5vw, 64px); align-items: start; }
.upload-panel { background: var(--surface); border: 1px solid var(--rule); border-radius: 8px; padding: clamp(20px, 3vw, 32px); }
.dropzone { width: 100%; min-height: 175px; box-shadow: none; border: 1px dashed var(--rule); border-radius: 6px; background: var(--paper); }
.dropzone .q-uploader__header { color: var(--ink); background: transparent; box-shadow: none; padding: 20px 14px; }
.dropzone .q-uploader__list { min-height: 70px; padding: 0 20px 16px; }
.file-row { border-bottom: 1px solid var(--rule); padding: 14px 0; flex-wrap: nowrap; gap: 12px; }
.file-name { overflow-wrap: anywhere; min-width: 0; }
.action-row { border-top: 1px solid var(--rule); padding-top: 24px; margin-top: 24px; gap: 12px; }
.q-btn { border-radius: 5px; font-weight: 600; letter-spacing: 0; }
.submit-button { min-height: 46px; padding-inline: 24px; }
.result { background: var(--soft-green); border-radius: 6px; padding: 18px 20px; margin-top: 20px; }
.workflow-note { padding: 18px 0; border-bottom: 1px solid var(--rule); }
.workflow-number { color: var(--muted-ink); font-size: 12px; }
.footnote { border-top: 1px solid var(--rule); padding-top: 20px; margin-top: 40px; }
@media(max-width: 760px) { .import-layout { grid-template-columns: minmax(0, 1fr); } .hero { margin-top: 34px; } .masthead { min-height: 78px; } .masthead-caption { display: none; } .action-row { align-items: stretch; } .submit-button { width: 100%; } }
""",
        shared=True,
    )
    return {
        "primary": "#214d45",
        "secondary": "#303f43",
        "accent": "#af6529",
        "positive": "#214d45",
        "negative": "#9c3530",
    }
