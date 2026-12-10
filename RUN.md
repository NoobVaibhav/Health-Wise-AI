# Run HealthWise AI locally

The Android app is Capacitor: its web UI is bundled into the APK. The mobile app calls the FastAPI server directly; the web dev server proxies `/api` to FastAPI.

## Backend (Windows / PowerShell)

Docker isn't available in this setup, and the local PostgreSQL service doesn't accept the project credentials, so the running setup uses SQLite. Tables and supported schema updates are applied at backend startup.

```powershell
Set-Location D:\project\helth_wise_AI\backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

Check `http://localhost:8000/docs`. For a new environment, create `.venv` and install `requirements.txt` first. The local `backend/.env` has `OTP_DEMO_MODE=true`; this is for development only.

## Web

```powershell
Set-Location D:\project\helth_wise_AI\frontend
npm.cmd install
npm.cmd run dev -- --host 0.0.0.0
```

Open `http://localhost:5173` on the computer. On a phone browser, use `http://<computer-LAN-IP>:5173`.

## Android app on a physical phone

Build the APK with the computer's current Wi-Fi IPv4 address as `VITE_API_URL` (replace the sample address when the network changes):

```powershell
$env:VITE_API_URL = 'http://10.61.110.11:8000'
Set-Location D:\project\helth_wise_AI\frontend
npm.cmd run build
npx.cmd cap sync android
Set-Location .\android
.\gradlew.bat assembleDebug
```

The APK is at `frontend\android\app\build\outputs\apk\debug\app-debug.apk`. `VITE_API_URL` is embedded during the build, so update that one environment-variable line and rebuild after your LAN IP changes. For an Android emulator instead, set it to `http://10.0.2.2:8000`.

To download the APK to a phone over Wi-Fi, serve only the debug APK folder:

```powershell
Set-Location D:\project\helth_wise_AI
python -m http.server 8765 --bind 0.0.0.0 --directory frontend\android\app\build\outputs\apk\debug
```

On the phone, open `http://<computer-LAN-IP>:8765/app-debug.apk`, download it, then allow installation when Android prompts. Stop the file server after installation.

## Windows Firewall (run PowerShell as Administrator once)

The Android app needs inbound TCP **8000** (FastAPI). Port **5173** is only needed to use the web app in the phone browser; **8765** is only needed to download the APK. This rule limits access to the local subnet:

```powershell
New-NetFirewallRule -DisplayName 'HealthWise local Wi-Fi' -Direction Inbound -Action Allow -Protocol TCP -LocalPort 5173,8000,8765 -RemoteAddress LocalSubnet -Profile Public
```

## Find the computer's LAN IP

- Windows PowerShell: `Get-NetIPAddress -AddressFamily IPv4 | Where-Object { $_.InterfaceAlias -eq 'Wi-Fi' -and $_.IPAddress -notlike '169.254.*' } | Select-Object -ExpandProperty IPAddress`
- macOS: `ipconfig getifaddr en0`
- Linux: `hostname -I`

Use the phone and computer on the same non-guest Wi-Fi. The backend must listen on `0.0.0.0`. Keep `http://localhost` in `CORS_ORIGINS` for the Capacitor Android WebView; if using the web app from the phone, also allow `http://<computer-LAN-IP>:5173`. Restart FastAPI after changing backend `.env`.

## Development OTP

There is no SMS provider. With `OTP_DEMO_MODE=true`, the app clearly labels the one-time code as development-only and the backend logs it with a `DEV MODE OTP` label. Use this only locally; set it to `false` outside development.

## Troubleshooting

| Symptom | Check |
|---|---|
| Connection refused | Start FastAPI on `0.0.0.0:8000`; verify `http://<LAN-IP>:8000/api/health`. |
| CORS error | Keep `http://localhost` in backend `CORS_ORIGINS` for the APK; add the phone browser origin if using port 5173, then restart FastAPI. |
| Network request failed | Rebuild with the current LAN IP in `VITE_API_URL`; confirm the phone is on the same Wi-Fi and the firewall rule allows TCP 8000. |
| OTP not arriving | SMS is not configured. In development, use the code shown in the app or the backend console; verify `OTP_DEMO_MODE=true`. |
| Expo can't connect | This app is Capacitor, not Expo. Build/install the Android APK and use the physical-phone `VITE_API_URL` above. |
