@echo off
rem Puts an icon for AI Model Trim on your desktop.
set "MC_HOME=%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -Command "$h=$env:MC_HOME.TrimEnd('\'); $s=(New-Object -ComObject WScript.Shell).CreateShortcut([IO.Path]::Combine([Environment]::GetFolderPath('Desktop'),'AI Model Trim.lnk')); $s.TargetPath=[IO.Path]::Combine($h,'start.bat'); $s.WorkingDirectory=$h; $s.IconLocation=[IO.Path]::Combine($h,'app\web\logo.ico'); $s.WindowStyle=7; $s.Save()"
if errorlevel 1 (echo The icon could not be made.) else (echo Done. Look on your desktop for AI Model Trim.)
pause
