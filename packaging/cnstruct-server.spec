# PyInstaller spec for the CNSTRUCT API sidecar.
#
# Builds a standalone executable (onefile) from api/sidecar.py that the Tauri
# desktop app spawns. Bundles the engine, web renderers (shapes/diagram/pdf),
# matplotlib, and reportlab — no Python install needed on the target machine.
#
# Build:  .venv/bin/pyinstaller packaging/cnstruct-server.spec --clean --noconfirm
# Output: dist/cnstruct-server

from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_submodules

ROOT = Path(SPECPATH).parent  # packaging/ -> repo root  # noqa: F821

# ── Data files ───────────────────────────────────────────────────────────────
# Preserve the repo-relative static/ layout. web/shapes.py and web/diagram_gen.py
# resolve assets via Path(__file__).parent.parent / "static", so static/ must sit
# one level above web/ inside the bundle (i.e. at the bundle root).
datas = [(str(ROOT / "static"), "static")]
datas += collect_data_files("matplotlib")
datas += collect_data_files("reportlab")

# ── Hidden imports ───────────────────────────────────────────────────────────
# uvicorn / vistadetail are imported dynamically (workers, rule registry), and
# web.pdf_gen is imported lazily inside a route, so static analysis misses it.
hiddenimports = []
hiddenimports += collect_submodules("uvicorn")
hiddenimports += collect_submodules("vistadetail")
hiddenimports += collect_submodules("reportlab")
hiddenimports += collect_submodules("openpyxl")
# Only the Streamlit-free web modules the sidecar actually uses. Listing them
# explicitly (instead of collect_submodules("web")) keeps Streamlit out.
hiddenimports += ["web.shapes", "web.diagram_gen", "web.pdf_gen", "web.exporters", "web.assistant"]
# 3D isometric views — imported lazily via web.iso_dispatch inside the /api/diagram
# route, so static analysis misses them. None of these import Streamlit.
hiddenimports += ["web.iso_dispatch", "web.iso_common", "web.l_headwall_iso",
                  "web.box_culvert_iso", "web.junction_iso", "web.inlet_iso",
                  "web.wingwall_iso"]
hiddenimports += ["api.serializers", "api.history", "api.assistant"]
hiddenimports += collect_submodules("anthropic")
hiddenimports += ["et_xmlfile"]
hiddenimports += ["anyio", "click", "h11", "websockets"]

a = Analysis(  # noqa: F821
    [str(ROOT / "api" / "sidecar.py")],
    pathex=[str(ROOT)],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    runtime_hooks=[],
    # Keep the bundle lean and avoid pulling Streamlit/GUI toolkits via the
    # broader web package.
    # web.assistant is needed (assistant context prompt); it lazily imports
    # streamlit inside a try/except, so excluding streamlit alone is enough.
    excludes=["streamlit", "tkinter", "PyQt5", "PyQt6", "PySide2", "PySide6",
              "IPython", "pytest", "web.history"],
    noarchive=False,
)

pyz = PYZ(a.pure)  # noqa: F821

# One-dir build (exclude_binaries=True + COLLECT): the executable and its
# libraries/data sit unpacked in a folder, so there's no slow extraction to a
# temp dir on every launch (unlike one-file).
exe = EXE(  # noqa: F821
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="cnstruct-server",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=True,
    disable_windowed_traceback=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

coll = COLLECT(  # noqa: F821
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="cnstruct-server",
)
