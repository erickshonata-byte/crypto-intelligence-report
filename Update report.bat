@echo off
cd /d "%~dp0"
set PYTHONIOENCODING=utf8
echo Downloading data...
python pipeline\fetch.py
echo Running the model...
python -W ignore pipeline\analyze.py || goto err
python -W ignore pipeline\alpha.py || goto err
python -W ignore pipeline\cycle.py || goto err
python -W ignore pipeline\signals.py || goto err
python -W ignore pipeline\economy.py || goto err
python -W ignore pipeline\events.py || goto err
python -W ignore pipeline\track.py || goto err
echo Reading big wallets...
python pipeline\wallets.py || echo Wallet data was not updated. The last copy is used.
python pipeline\build.py || goto err
start "" index.html
exit /b
:err
echo Something failed. The old report was not changed.
pause
