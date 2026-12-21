@echo off
rem INSTALAR-ESTUDIO.bat - instala o Estudio de Videos COMPLETO a partir da sua chave (EV-...).
rem So usa programas que ja vem no Windows (curl, tar, certutil). Sem PowerShell, sem administrador.
rem O Python vem do pacote OFICIAL da Python Software Foundation (nuget.org) e e conferido pelo SHA256.
rem Todo o resto (o Estudio, bibliotecas, Node, ffmpeg) quem baixa e o instalador\instalar_estudio.py.
setlocal
rem 21/12: aberto pelo Hermes (Git Bash) o PATH traz o tar/curl do MSYS, que nao entende C:\. Usa sempre os do Windows.
set "PATH=%SystemRoot%\System32;%SystemRoot%;%SystemRoot%\System32\Wbem;%PATH%"
chcp 65001 >nul
title Instalar Estudio de Videos
cd /d "%~dp0"
if not defined ESTUDIO_DESTINO set "ESTUDIO_DESTINO=%USERPROFILE%\Estudio-de-Videos"
set "PYDIR=%ESTUDIO_DESTINO%\runtime\python"
set "PY=%PYDIR%\python.exe"
set "PY_URL=https://www.nuget.org/api/v2/package/python/3.12.10"
set "PY_SHA=0eb85c2dfccccf1b17352de4c397f69194035b7d37149eacc16f1147d93de3b8"

echo.
echo  ==========================================================
echo     ESTUDIO DE VIDEOS - instalacao
echo     Pasta: %ESTUDIO_DESTINO%
echo     Pode rodar de novo quando quiser: so baixa o que faltar.
echo  ==========================================================
echo.

if exist "%PY%" goto :tem_python
where curl.exe >nul 2>nul || goto :windows_velho
where tar.exe >nul 2>nul || goto :windows_velho
echo  [1/2] Baixando o Python oficial (14 MB)...
if not exist "%ESTUDIO_DESTINO%\runtime" mkdir "%ESTUDIO_DESTINO%\runtime"
set "NUP=%TEMP%\estudio-python-3.12.10.zip"
curl.exe -fL --retry 4 --retry-delay 3 -o "%NUP%" "%PY_URL%"
if errorlevel 1 goto :sem_internet
certutil -hashfile "%NUP%" SHA256 | findstr /i /c:"%PY_SHA%" >nul
if errorlevel 1 goto :arquivo_ruim
set "TMPPY=%ESTUDIO_DESTINO%\runtime\_python_tmp"
if exist "%TMPPY%" rmdir /s /q "%TMPPY%"
mkdir "%TMPPY%"
tar.exe -xf "%NUP%" -C "%TMPPY%" "tools/*"
if errorlevel 1 goto :arquivo_ruim
move "%TMPPY%\tools" "%PYDIR%" >nul
rmdir /s /q "%TMPPY%"
del "%NUP%" >nul 2>nul
if not exist "%PY%" goto :arquivo_ruim

:tem_python
echo  [2/2] Baixando e montando o Estudio...
"%PY%" -I -X utf8 "%~dp0instalador\instalar_estudio.py" --destino "%ESTUDIO_DESTINO%" %*
if errorlevel 1 goto :falhou
exit /b 0

:windows_velho
echo  Este Windows nao tem o curl/tar (Windows 10 de antes de 2018). Atualize o Windows e rode de novo.
goto :falhou
:sem_internet
echo  Nao consegui baixar o Python. Confira a internet e rode de novo.
goto :falhou
:arquivo_ruim
echo  O Python baixado veio com defeito (internet instavel ou algo no meio do caminho). Rode de novo.
if defined NUP del "%NUP%" >nul 2>nul
goto :falhou
:falhou
echo.
echo  A instalacao NAO terminou. Tire uma foto desta janela e mande para o suporte.
if not defined ESTUDIO_SEM_PAUSA pause
exit /b 1
