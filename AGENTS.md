# Research Hub development

Local-only personal research software. Never upload user material or deploy without explicit authorization. Default bind is 127.0.0.1. User data MUST live outside this source tree (RESEARCH_HUB_WORKSPACE, default ~/.research-hub/workspace).

Backend: Python 3.10+, FastAPI, SQLAlchemy, SQLite, Alembic. Frontend: React/TypeScript/Vite. Run backend tests with `.venv/Scripts/python -m pytest backend/tests` on Windows or `.venv/bin/python -m pytest backend/tests` on Linux. Frontend: npm test and npm run build from frontend.

Markdown files are authoritative for body content. Immutable revisions are written atomically before committing their pointers in SQLite. Never overwrite existing revisions. Search text is a rebuildable cache. All mutations, exports and backups acquire the workspace FileLock. Use optimistic revision checks on updates. No destructive garbage collection without a separate design and user permission.

Use Alembic for schema upgrades; do not change an existing migration after release. Preserve full revision/review history and soft-deleted nodes. JSON interchange v1 is generated from Pydantic schemas via scripts/generate_protocol.py; regenerate schema and prompt together when models change. Imports use preview + explicit decisions, one transaction, append-only note merge, idempotency receipts. Do not infer semantic equivalence from titles alone.

Tests must use isolated temporary workspaces. Never seed or test against the user's actual data. Browser QA uses a separate temporary workspace. Document incomplete work and verification limits in DEVELOPMENT_STATUS.md. No mandatory paid APIs, remote fonts, analytics, or external content fetching.


## Desktop v0.2

Electron shell lives in desktop/; main process owns a PyInstaller onedir backend. Windows builds use scripts/build_windows.ps1, explicit resource allowlists, and release/. Never package any user workspace, test workspace, database, PDF or backup. Backend resource paths must work under sys._MEIPASS. Browser start.py remains supported.

Keep contextIsolation, sandbox and webSecurity enabled; nodeIntegration disabled. Preload exposes narrow, origin-checked IPC calls only, including cache operations limited to rh-theme, rh-draft-UUID and rh-capture-UUID keys. Desktop UI draft/theme state is workspace-scoped and independent of the random loopback origin. Backend token is launch-scoped, stays out of renderer/argv/logs and protects reads as well as writes. Health must match the launched instance. Bind the socket on port 0 to avoid port-selection races. Parent stdin EOF stops the backend. Only stop processes owned by the current launch.

Before any existing database upgrade, create a complete recoverable backup under the workspace lock; stop on failure. Migration 0002 adds per-attachment reading positions only; interchange v1 and its prompt must stay compatible. Test upgrades against the v0.1.0 Git tag in independent workspaces. No destructive downgrades.

Retain PDF.js and the existing split mode. PDFViewer is its official continuous viewer with text/search layers; do not enable PDF scripting, remote resources or eval. reading_positions persist page, zoom mode and offset in SQLite and travel with backups. Migration 0003 adds SourceAnchor / SourceLink / Annotation / AnnotationRevision / PaperReadingState. PDF selection stores per-page PDF user-space rectangles and an immutable attachment SHA256; validate file integrity before applying old coordinates.

Electron 45 can refuse to run unpacked executables inside this Codex workspace due to AppContainer ACLs. Do not disable the sandbox or weaken directory ACLs; test the NSIS-installed application in the ordinary current-user Programs location. Document that clean Windows 10/11 and restricted custom installation directories need separate validation.

## GitHub synchronization (user-authorized)

Canonical remote: https://github.com/ZzxGeorge/ResearchHub.git, remote name origin, primary branch main. The user has requested timely GitHub synchronization of subsequent improvements in this project. After meaningful authorized changes, run relevant checks, update README / DEVELOPMENT_STATUS as needed, commit explicit source/documentation paths and push the completed commits. Inspect remote changes first; preserve both local and remote work and never force-push. Push relevant version tags when releasing. Report push failures or authentication blockers honestly; do not claim synchronization without verifying the remote commit.

Only application source, public test examples, and documentation belong in Git. Never upload research workspaces, personal papers/notes/ideas, databases, backups, logs or credentials. Publish requested Windows installers as GitHub Release assets, not Git objects; include verification notes and SHA256. No background polling or scheduling is implied by this standing workflow.

## Interactive reading v0.3

Keep semantic relations, original source links and annotations separate. Capture uses existing NodeInput, save_node and append-only merge rules. Never reset vocabulary review states/history when adding context. Both meaning and contextual_meaning blank means no flashcard queue eligibility. Keep reading-summary v1 fully compatible; do not fabricate UUIDs, hashes or geometry in AI export.

Annotation Markdown is authoritative on disk with immutable revision paths; SQLite stores pointers and color/label snapshots. Backups must include current and historical annotation files, even soft-deleted ones, and must still work BEFORE the new tables exist during migration backup. Source/annotation delete is soft; unlink never deletes global knowledge or review logs. Manual node merge must carry forward source links.

Capture drafts / reading layout use separate paper_reading_states, never overwrite per-attachment positions. Use the latest client note body when inserting quotes; preserve optimistic note revisions, drafts and native workspace-scoped caches. Source resolve verifies attachment ownership, existence and actual SHA256. No PDF scripts, eval, OCR or remote AI service.

Additional checks: backend/tests/test_reading.py; frontend/tests/reading.test.tsx and pdf-geometry.test.ts. UI QA must use generated public fixtures and an isolated workspace. Test installed Electron in standard Programs directory; do not weaken the sandbox for QA. Document browser checks separately from actual Electron checks.

## Reading workflow v0.4 (supersedes standalone vocabulary UI)

The user's 2026-11-29 request retires standalone vocabulary and flashcards. English is Annotation.category=english; important yellow highlighting and note excerpts share one capture flow. Do not reintroduce vocabulary navigation, cards, creation APIs or review queues. Keep the legacy vocabulary kind/metadata in interchange v1 and archive tables for compatibility; imports convert vocabulary entries to paper English notes without inventing PDF geometry.

Migration 0004 soft-deletes existing vocabulary nodes only after the standard automatic complete backup, preserving files, revisions, relations and SM-2 history. Never physically purge user data. Normalize legacy vocabulary/note drafts from DB and native cache without losing text. Reset retired-word-only anchor references when creating a fresh English highlight and revalidate the PDF hash.

Mathematics and algorithms have global Nodes (scope_paper_id NULL) plus independent per-paper Nodes (scope_paper_id paper UUID). Reuse existing save_node / revisions / metadata. Global collection lists exclude local scope by default; global search may include both with scope labels. Parent-paper trash hides its local knowledge; restore makes it accessible again. Scope ownership is not a removable semantic relation. Cross-paper append or destructive cross-scope merge is rejected. Publishing to global copies/appends while retaining the local original and optimistic versions.

Keep annotation categories independent from customizable colors and labels; provenance must distinguish paper/personal/AI/external. Important-note capture records the source/highlight atomically and inserts into the latest client note draft. Existing global math/algorithm data and links are retained; copying to local scope is explicit.

Additional acceptance: backend/tests/test_v040_upgrade.py verifies actual v0.3 backups/archives. Current tests: backend 38, frontend 17, desktop policy 3. Tests use public isolated data; actual authorized word cleanup is a separate upgrade after verification. Never seed or experiment in the user's workspace.

## Annotation windows v0.4.1 (supersedes summary insertion)

Every PDF highlight has its own authoritative Annotation Markdown window. New highlights NEVER append quotes or explanations to the paper summary, even for important notes. Preserve existing summary content and historical excerpts; do not automatically split or delete them. Normalize old capture drafts with add_to_note=false while retaining text and structured fields. Clicking the same anchor must recover its pending draft instead of replacing it.

Hub libraries project the same Annotation records: mathematics / algorithm / idea / question to the corresponding libraries; important / conclusion / custom to Reading Notes. English stays paper-only. Never duplicate annotation bodies into a second Node just for listing. Retain pre-existing global/scoped Nodes and links, including old capture-created long notes. Source labels and filters use actual paper UUIDs; no title-based inference. Parent-paper and annotation soft deletion hide projections without deleting Markdown or revisions.

Markdown editor panes scroll independently with overscroll containment. Ctrl+left-click navigation uses actual parser source ranges, including math/code blocks, and must not overwrite text or scroll the outer page. This version keeps schema 0004 and interchange v1 unchanged. Additional checks: backend/tests/test_reading_library.py, frontend/tests/editor-navigation.test.tsx, frontend/tests/knowledge-library.test.tsx. Current totals: backend 42, frontend 25, desktop policy 3. Browser and installed Electron checks remain separate; use isolated public fixtures only.

## Paper folders v0.4.2

Virtual paper folders are many-to-many memberships, never copied Nodes, PDFs or Markdown. Migration 0005 adds PaperFolder / PaperFolderMembership / PaperFolderState only, after the standard complete recoverable backup. Reading-summary v1 stays unchanged. Full JSON and ZIP include active/archived folders, memberships and independent per-folder order. Accept backup schema 0005 as well as all earlier releases.

All mutations use the workspace lock and one transaction. Folder metadata/order use optimistic folder versions; replacing a paper's memberships uses its independent folder-state version and must not bump/rewrite Node Markdown versions. Preserve memberships in archived folders when replacing active selections. Folder delete is soft; paper trash temporarily hides memberships from lists/counts. Manual paper merge carries missing memberships forward while retaining the source's links for restoration. Never infer membership from titles.

UI: flat folder sidebar, all/unfiled filters, multi-checkbox assignment on paper cards/table/detail, and per-folder up/down reading order. Existing search and metadata filters remain available. Additional tests: backend/tests/test_paper_folders.py and frontend/tests/folders.test.tsx. Current totals: backend 49, frontend 29, desktop policy 3; browser and native checks use public isolated fixtures.
