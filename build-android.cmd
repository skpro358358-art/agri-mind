@echo off
REM Builds the Agri Mind Android app (APK) on Expo's free build service. Needs Node.js (nodejs.org, LTS) and an
REM Expo account (expo.dev). You sign in yourself; the build runs in Expo's cloud and gives a download link.
cd /d "%~dp0mobile"
where node >nul 2>nul || (echo Node.js is not installed. Install the LTS version from https://nodejs.org and run this again. & pause & exit /b 1)
echo == Installing the app's packages (first time: a few minutes)
call npm ci --no-audit --no-fund || (echo npm install failed & pause & exit /b 1)
echo.
echo == Sign in to your Expo account (skip if already signed in)
call npx --yes eas-cli@latest whoami >nul 2>nul || call npx --yes eas-cli@latest login
echo.
echo == Starting the Android build (profile "laptop": the app asks for the server address on first launch)
echo    Answer Y if asked to create a project or generate an Android keystore.
call npx --yes eas-cli@latest build --platform android --profile laptop
echo.
echo When it finishes, open the link it shows on your phone (or scan the QR code) to download and install the APK.
pause
