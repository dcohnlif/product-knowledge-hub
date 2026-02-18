@echo off
REM =============================================================================
REM Product Knowledge Hub - Setup Script (Windows)
REM =============================================================================
REM This script initializes product.yaml from the example template (if needed)
REM and then runs the interactive setup wizard.
REM
REM Usage: setup.bat
REM =============================================================================

setlocal

REM Get the directory where this script is located
set "SCRIPT_DIR=%~dp0"

REM Check if product.yaml exists
if not exist "%SCRIPT_DIR%product.yaml" (
    if exist "%SCRIPT_DIR%product.yaml.example" (
        echo Creating product.yaml from example template...
        copy "%SCRIPT_DIR%product.yaml.example" "%SCRIPT_DIR%product.yaml" >nul
        echo Created product.yaml
        echo.
    ) else (
        echo Error: product.yaml.example not found
        echo Please ensure you have the complete repository.
        exit /b 1
    )
)

REM Run the Python wizard
python "%SCRIPT_DIR%scripts\setup_wizard.py" %*

endlocal
