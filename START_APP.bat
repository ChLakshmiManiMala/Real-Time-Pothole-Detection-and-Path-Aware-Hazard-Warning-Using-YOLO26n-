@echo off 
chcp 65001 >nul 
title Pothole Detector 
color 0A 
echo. 
echo  ========================================== 
echo    POTHOLE DETECTOR - Starting. 
echo    Open browser at: http://127.0.0.1:5000 
echo  ========================================== 
echo. 
cd /d "C:\Users\sunhi\Desktop\Pothole Detection\" 
"python" app.py 
pause 
