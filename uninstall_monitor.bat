@echo off
:: CafeSentinel - Uninstall / Cleanup Script
:: Removes the WATCHDOG (CafeSentinelMonitor) from Task Scheduler.
:: This stops the service from starting automatically at logon.
:: Run this file as Administrator!

echo ==================================================
echo   CafeSentinel Monitor - Uninstallation
echo ==================================================

:: Check for Admin rights
net session >nul 2>&1
if %errorLevel% == 0 (
    echo [OK] Admin rights confirmed.
) else (
    echo [ERROR] Please Right-Click and "Run as Administrator"
    pause
    exit
)

set "TASK_NAME=CafeSentinelMonitor"

echo.
echo Removing Task Scheduler Entry...
echo Task Name: %TASK_NAME%

:: Delete Task
:: /tn = Task Name
:: /f = Force delete (no confirmation prompt)
schtasks /delete /tn "%TASK_NAME%" /f

if %errorLevel% == 0 (
    echo.
    echo [SUCCESS] Uninstallation Complete!
    echo The Watchdog Service has been removed from startup.
    echo Note: This script only removes the auto-start trigger.
    echo You can now manually delete the CafeSentinel folder if you wish.
) else (
    echo.
    echo [FAILED] Could not delete task.
    echo It may not exist, or you might not have Admin rights.
)

echo.
pause
