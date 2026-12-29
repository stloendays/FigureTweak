# Build dist\Figure-Best\Figure-Best.exe (a folder, no console window) and dist\Figure-Best-windows.zip.
#   pwsh -File build.ps1 [-Python <python with pyinstaller and pillow>]
# A folder build starts at once and leaves nothing behind; a one-file build unpacked about 40 MB into %TEMP% on every
# start and left that copy there whenever the program was ended by force.
# CI (.github/workflows/release.yml) runs the same command on windows-latest.
param([string]$Python = "python")
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
$src = "figuretweak"
$data = "figure_tweak.html", "figure_hub.html", "figure_hub_inject.js", "flow_template.html", "flow_studio.html",
        "flow_core.css", "flow_core.js", "tweak.py", "figure_papers.json", "figure_hub.ico" |
    ForEach-Object { "--add-data"; "$src\$_;." }
$data += "--add-data", "$src\templates;templates"          # chart templates, their sample data and thumbnails
& $Python -m PyInstaller --noconfirm --clean --onedir --windowed --name Figure-Best `
    --icon "$src\figure_hub.ico" --paths $src @data `
    --exclude-module numpy --exclude-module matplotlib --exclude-module pandas --exclude-module tkinter.tix `
    --exclude-module unittest --exclude-module pydoc_data --exclude-module lib2to3 `
    "$src\figure_hub.py"
if ($LASTEXITCODE) { exit $LASTEXITCODE }
Compress-Archive -Path dist\Figure-Best -DestinationPath dist\Figure-Best-windows.zip -Force
Get-ChildItem dist\Figure-Best -Recurse | Measure-Object Length -Sum |
    Select-Object @{n = "folder MB"; e = { [math]::Round($_.Sum / 1MB, 1) } }
