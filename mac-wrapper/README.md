# Mac Swift Wrapper (Xcode 14.2 / macOS 12.0+)

Lightweight native fullscreen `WKWebView` wrapper for your Mac and 55-inch Samsung TV.

## Files Included
* `main.swift` — Launches AppKit without a storyboard.
* `AppDelegate.swift` — App lifecycle, fullscreen `WKWebView`, channel navigation, and keyboard event coordination.
* `FrameModels.swift` — Decodable health and channel API responses.
* `FrameAPIClient.swift` — Health and channel requests.
* `DisplaySleepController.swift` — Daytime-only display sleep assertion (`IOPMAssertionCreateWithName`).
* `FrameInputController.swift` — Global key monitoring, shortcut mapping, and map text-input pass-through.
* `Info.plist` — Enables `NSAllowsLocalNetworking` for `http://localhost:8080`, targets macOS `12.0`, and sets `DigitalFramePort` (`8080`).
* `DigitalFrame.entitlements` — Enables App Sandbox with **Outgoing Connections (Client)**.

## Setup Steps in Xcode 14.2
1. Open **Xcode 14.2** and choose **File → New → Project → macOS → App**.
   * Product Name: `DigitalFrame`
   * Language: **Swift**
   * Interface: **Storyboard**
   * Save it inside `digital-frame/mac-wrapper/`.
2. In your target's **General** tab:
   * Set **Minimum Deployments** to **macOS 12.0**.
   * Clear the **Main Interface** text box (leave it empty).
3. Delete Xcode's default `AppDelegate.swift`, `ViewController.swift`, and `Main.storyboard` (Move to Trash).
4. Add `main.swift`, `AppDelegate.swift`, `FrameModels.swift`, `FrameAPIClient.swift`, `DisplaySleepController.swift`, and `FrameInputController.swift` to the project target (ensure each target checkbox is ticked).
5. In **Build Settings**, search for **Info.plist File** and point it to `Info.plist`.
6. In **Signing & Capabilities**, enable **App Sandbox** and check **Outgoing Connections (Client)** (or point Code Signing Entitlements to `DigitalFrame.entitlements`).
7. Make sure `./start_frame.sh` is running, then click **Run**.

## Checking Your Bluetooth Numpad Key Codes
`debugLogKeyCodes` starts as `true` in `FrameInputController.swift`.
1. While the app is running from Xcode, press each button on your Bluetooth numpad (`0–9`, `.`, `+`, `-`, `*`, `/`, `Enter`, and `Clear`/`=`/`Backspace` if present).
2. Watch the Xcode console for `[KeyDebug] keyCode=...` lines to confirm your numpad's firmware matches.
3. Once verified, change `private let debugLogKeyCodes = true` to `false` in `FrameInputController.swift` and rebuild.

## Notes
* **Changing the port:** Edit `DigitalFramePort` in `Info.plist` to match `config.json`.
* **Sleep assertion:** If App Sandbox ever blocks `IOPMAssertionCreateWithName` on your Monterey setup, disable App Sandbox in **Signing & Capabilities**.
* **Map channels:** Open your Zoom Earth and Google Earth links once and accept their cookie banners—`WKWebsiteDataStore.default()` remembers them automatically.