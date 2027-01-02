@echo off
rem Lance run.sh depuis Windows, avec le bash de Git (celui du PATH est souvent celui de WSL).
setlocal
set "GITBASH="
for %%G in (git.exe) do if not "%%~$PATH:G"=="" for %%B in ("%%~dp$PATH:G..\bin\bash.exe") do if exist "%%~fB" set "GITBASH=%%~fB"
if not defined GITBASH if exist "%ProgramFiles%\Git\bin\bash.exe" set "GITBASH=%ProgramFiles%\Git\bin\bash.exe"
if not defined GITBASH (
  echo Git pour Windows est necessaire : https://git-scm.com/download/win
  exit /b 1
)
"%GITBASH%" "%~dp0run.sh" %*
