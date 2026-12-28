# Platform setup (run once, after `flutter create`)

The Dart code is platform-neutral. Four things need platform configuration that cannot be
generated from the Dart sources. Do them after creating the platform folders:

```bash
cd mobile
flutter create . --platforms=android,ios     # adds android/ and ios/; existing lib/ files are kept
flutter pub get
```

## 1. Allow plain-HTTP LAN connections

The server is reached over `http://192.168.x.x:8765` on your Wi-Fi.

**Android** — `android/app/src/main/AndroidManifest.xml`, inside `<application ...>`:

```xml
<application
    android:usesCleartextTraffic="true"
    ...>
```

This is the simplest route. It only affects what the app will connect to; keep the server on
a trusted network.

**iOS** — `ios/Runner/Info.plist`:

```xml
<key>NSAppTransportSecurity</key>
<dict>
  <key>NSAllowsLocalNetworking</key>
  <true/>
</dict>
<key>NSLocalNetworkUsageDescription</key>
<string>Connects to the YouTube DL server on your Wi-Fi network.</string>
```

`NSAllowsLocalNetworking` covers private IP addresses. `NSLocalNetworkUsageDescription` is
required on iOS 14+; without it the first connection is silently blocked, which looks like a
server problem.

## 2. Receive shared links (Android)

In `AndroidManifest.xml`, inside the main `<activity>`, add an intent filter so the app appears
in the share sheet for text:

```xml
<intent-filter>
  <action android:name="android.intent.action.SEND" />
  <category android:name="android.intent.category.DEFAULT" />
  <data android:mimeType="text/plain" />
</intent-filter>
```

Set `android:launchMode="singleTop"` on the same activity so a share while the app is open
doesn't start a second copy.

## 3. Receive shared links (iOS share extension)

iOS requires a separate Share Extension target, which Xcode creates; it cannot be scripted from
Dart:

1. In Xcode, open `ios/Runner.xcworkspace`, then File → New → Target → **Share Extension**.
2. Enable the **App Groups** capability on both the Runner and the share extension targets, using
   the same group id (for example `group.com.yourname.youtubedlmobile`).
3. Follow the `receive_sharing_intent` plugin's README for the exact `ShareViewController` and
   the matching `Info.plist` activation rule (it accepts URLs and text). The plugin README is
   the source of truth; it changes between releases.
4. Set the plugin's app group id in `Info.plist` under the key the plugin documents.

Until this is done, sharing from other apps works on Android only.

## 4. Signing and builds

- **Android debug APK:** `flutter build apk --debug`
- **Android release:** create an upload keystore (`keytool -genkey ...`), add a `key.properties`
  file, and reference it in `android/app/build.gradle`. Then `flutter build appbundle --release`.
  Do not commit the keystore or `key.properties`.
- **iOS:** requires macOS with Xcode, a Team set in Signing & Capabilities, and an Apple
  Developer account for device installs beyond 7 days (free accounts expire). Then
  `flutter build ipa` or run from Xcode.

## 5. Background behaviour

- **Downloads continue on the server** whether or not the phone is awake. The server keeps
  working through the queue and the app shows the result when it reconnects.
- **Android:** the app polls only while in the foreground. Getting *notifications* when a
  download finishes while the app is closed needs a notification plugin plus, if you want the
  phone itself to keep a long transfer alive, a foreground service. Those are the next
  milestone and are intentionally not in this build.
- **iOS:** the system suspends apps in the background, so the app refreshes when opened.
  Downloads still finish on the server.
