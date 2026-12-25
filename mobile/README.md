# Agri Mind mobile app (Expo SDK 58, React Native, Expo Router)

Farmer app for Android / iOS (and web). Marathi, Hindi, English. Large text, 56 px touch targets, trend shown as
arrow + word + colour, a **Listen** button that reads the price brief aloud (expo-speech), offline cache with ETags.

```bash
npm install
EXPO_PUBLIC_API_URL=http://<your-api>:8000 npx expo start      # dev (Android emulator default: http://10.0.2.2:8000)
EXPO_PUBLIC_DEMO=1 npx expo start --web                        # no server: real 14–19 Dec MSAMB prices + sample forecasts
npm test && npm run typecheck                                  # Jest (19 tests) + strict TypeScript
EXPO_PUBLIC_DEMO=1 npx expo export --platform web --output-dir dist-demo && python3 scripts/relocate-web.py dist-demo dist-pub
```

Screens: onboarding (language → role → markets) · OTP login with consent · Home (latest price, change, arrivals,
7/14/28-day forecast, trend + confidence, alert, Listen) · Markets search · Market detail (1M/1Y/10Y chart with
arrival bars, yellow = main yard didn't report; forecast fan chart; drivers; summary) · Sell/Hold advisor · Alerts · Settings
(language, 7 AM message, channels, push registration, data export, delete account).

Push: `getDevicePushTokenAsync()` gives the native FCM token on Android; the backend sends through FCM HTTP v1.
iOS push needs an APNs key added to the Firebase project. Native modules (notifications, speech) need a development
build (`npx expo run:android` or `npx eas-cli@latest build --profile development`), not Expo Go, for push.
