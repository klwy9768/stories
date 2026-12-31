# Stories — Flutter client

Android client for the Stories backend. See the [root README](../README.md) for architecture,
features, and deployment.

## Build

```bash
flutter pub get

# 1) signing: create a keystore, then copy and fill android/key.properties
keytool -genkeypair -v -keystore ~/stories-release.jks -keyalg RSA -keysize 2048 -validity 10000 -alias stories
cp android/key.properties.example android/key.properties
#    (without key.properties the release build falls back to debug signing — local testing only)
# 2) API base / access token are injected at build time (never commit secrets)

flutter build apk --release \
  --dart-define=API_BASE=https://example.com \
  --dart-define=STORIES_APP_TOKEN=<your-app-token>
```

Output: `build/app/outputs/flutter-apk/app-release.apk`

## Tests

```bash
flutter pub get
flutter analyze --no-fatal-infos --no-fatal-warnings
flutter test
```

## Demo mode

Build with sample data and no backend connection (the samples are short fictional chats from `lib/demo_data.dart`; no token or real user data is involved):

```bash
flutter build apk --release \
  --dart-define=DEMO=true \
  --dart-define=API_BASE=http://127.0.0.1:9
```
