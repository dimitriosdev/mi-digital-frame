import Cocoa
import WebKit
import IOKit.pwr_mgt

// MARK: - Models

private struct HealthResponse: Decodable {
    let status: String
    let slideshowIntervalSec: Int?
    let awakeStartHour: Int?
    let awakeEndHour: Int?

    enum CodingKeys: String, CodingKey {
        case status
        case slideshowIntervalSec = "slideshow_interval_sec"
        case awakeStartHour = "awake_start_hour"
        case awakeEndHour = "awake_end_hour"
    }
}

private struct FrameChannel: Decodable {
    let id: String
    let name: String
    let type: String
    let url: String?
}

// Breaks WKUserContentController retain cycle
private final class WeakScriptMessageHandler: NSObject, WKScriptMessageHandler {
    private weak var target: WKScriptMessageHandler?

    init(_ target: WKScriptMessageHandler) {
        self.target = target
        super.init()
    }

    func userContentController(
        _ userContentController: WKUserContentController,
        didReceive message: WKScriptMessage
    ) {
        target?.userContentController(userContentController, didReceive: message)
    }
}

// MARK: - AppDelegate

final class AppDelegate: NSObject, NSApplicationDelegate, WKNavigationDelegate, WKUIDelegate, WKScriptMessageHandler {

    // Set to true while checking your Bluetooth numpad's raw keyCode values in Xcode's console.
    private let debugLogKeyCodes = true

    private let defaultServerURL = "http://localhost:8080"
    private let lastChannelIDKey = "DigitalFrameLastChannelID"
    private let textFocusHandlerName = "frameTextInputFocus"
    private let healthRetryInterval: TimeInterval = 3.0
    private let sleepCheckInterval: TimeInterval = 60.0
    private let healthRefreshEveryChecks = 5 // Refresh awake hours every ~5 minutes

    private var serverBaseURL: String = "http://localhost:8080"
    private var window: NSWindow!
    private var containerView: NSView!
    private var webView: WKWebView!

    // Native waiting screen (shown before first boot or if returning to a dead server)
    private var statusOverlay: NSView!
    private var statusTitleLabel: NSTextField!
    private var statusSubLabel: NSTextField!

    // Native 2-second pill (used when switching to/from map channels)
    private var pillContainer: NSView!
    private var pillLabel: NSTextField!
    private var pillHideWorkItem: DispatchWorkItem?

    // Channel & navigation state
    private var channels: [FrameChannel] = []
    private var currentChannelIndex: Int = 0
    private var isShowingLocalApp: Bool = false
    private var hasBooted: Bool = false
    private var isWebTextInputFocused: Bool = false
    private var isRetryingHealth: Bool = false

    // Power management (daytime-only display sleep prevention)
    private var awakeStartHour: Int = 7
    private var awakeEndHour: Int = 23
    private var sleepAssertionID: IOPMAssertionID = 0
    private var hasSleepAssertion: Bool = false
    private var sleepCheckCounter: Int = 0

    // Timers & monitors
    private var healthRetryTimer: Timer?
    private var sleepCheckTimer: Timer?
    private var keyMonitor: Any?

    // MARK: - Lifecycle

    func applicationDidFinishLaunching(_ notification: Notification) {
        loadServerBaseURL()
        buildMenu()
        buildWindow()
        buildWebView()
        buildStatusOverlay()
        buildFeedbackPill()
        installKeyMonitor()
        observeSystemWake()

        window.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)

        DispatchQueue.main.async { [weak self] in
            guard let self = self else { return }
            self.window.toggleFullScreen(nil)
        }

        showStatusOverlay(
            title: "Connecting to Digital Frame...",
            subtitle: "Make sure ./start_frame.sh is running on your Mac. Retrying every 3 seconds."
        )
        startSleepTimer()
        attemptInitialBoot()
    }

    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool {
        return true
    }

    func applicationWillTerminate(_ notification: Notification) {
        healthRetryTimer?.invalidate()
        sleepCheckTimer?.invalidate()
        pillHideWorkItem?.cancel()

        if let monitor = keyMonitor {
            NSEvent.removeMonitor(monitor)
            keyMonitor = nil
        }

        NSWorkspace.shared.notificationCenter.removeObserver(self)
        webView?.configuration.userContentController.removeScriptMessageHandler(forName: textFocusHandlerName)
        releaseSleepAssertion()
        NSCursor.setHiddenUntilMouseMoves(false)
    }

    // MARK: - Configuration & UI Setup

    private func loadServerBaseURL() {
        var raw = defaultServerURL
        if let customURL = Bundle.main.object(forInfoDictionaryKey: "DigitalFrameServerURL") as? String {
            let trimmed = customURL.trimmingCharacters(in: .whitespacesAndNewlines)
            if !trimmed.isEmpty {
                raw = trimmed
            }
        } else if let customPort = Bundle.main.object(forInfoDictionaryKey: "DigitalFramePort") as? Int,
                  customPort >= 1 && customPort <= 65535 {
            raw = "http://localhost:\(customPort)"
        }

        while raw.hasSuffix("/") {
            raw.removeLast()
        }
        serverBaseURL = raw
    }

    private func buildMenu() {
        let mainMenu = NSMenu()

        // App menu (keeps Cmd+Q working cleanly)
        let appMenuItem = NSMenuItem()
        let appMenu = NSMenu()
        appMenu.addItem(
            withTitle: "Quit Digital Frame",
            action: #selector(NSApplication.terminate(_:)),
            keyEquivalent: "q"
        )
        appMenuItem.submenu = appMenu
        mainMenu.addItem(appMenuItem)

        // Edit menu (keeps Cmd+C / Cmd+V / Cmd+A working in map search fields)
        let editMenuItem = NSMenuItem()
        let editMenu = NSMenu(title: "Edit")
        editMenu.addItem(withTitle: "Cut", action: #selector(NSText.cut(_:)), keyEquivalent: "x")
        editMenu.addItem(withTitle: "Copy", action: #selector(NSText.copy(_:)), keyEquivalent: "c")
        editMenu.addItem(withTitle: "Paste", action: #selector(NSText.paste(_:)), keyEquivalent: "v")
        editMenu.addItem(withTitle: "Select All", action: #selector(NSText.selectAll(_:)), keyEquivalent: "a")
        editMenuItem.submenu = editMenu
        mainMenu.addItem(editMenuItem)

        // View menu (optional manual escape hatch)
        let viewMenuItem = NSMenuItem()
        let viewMenu = NSMenu(title: "View")
        let fullScreenItem = NSMenuItem(
            title: "Toggle Full Screen",
            action: #selector(NSWindow.toggleFullScreen(_:)),
            keyEquivalent: "f"
        )
        fullScreenItem.keyEquivalentModifierMask = [.command, .control]
        viewMenu.addItem(fullScreenItem)
        viewMenuItem.submenu = viewMenu
        mainMenu.addItem(viewMenuItem)

        NSApp.mainMenu = mainMenu
    }

    private func buildWindow() {
        let initialRect = NSScreen.main?.frame ?? NSRect(x: 0, y: 0, width: 1280, height: 720)
        window = NSWindow(
            contentRect: initialRect,
            styleMask: [.titled, .closable, .miniaturizable, .resizable, .fullSizeContentView],
            backing: .buffered,
            defer: false
        )
        window.title = "Digital Frame"
        window.titleVisibility = .hidden
        window.titlebarAppearsTransparent = true
        window.backgroundColor = .black
        window.collectionBehavior = [.fullScreenPrimary]
        window.isReleasedWhenClosed = false

        containerView = NSView(frame: initialRect)
        containerView.wantsLayer = true
        containerView.layer?.backgroundColor = NSColor.black.cgColor
        window.contentView = containerView
    }

    private func buildWebView() {
        let config = WKWebViewConfiguration()
        // Persist Zoom Earth / Google Earth cookies & consent banners across launches
        config.websiteDataStore = WKWebsiteDataStore.default()
        config.defaultWebpagePreferences.allowsContentJavaScript = true

        // Track text input focus (including Shadow DOM) so map search boxes accept typed keys
        let focusScriptSource = """
        (function () {
          function isEditable(el) {
            if (!el) return false;
            var tag = (el.tagName || '').toUpperCase();
            if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT') return true;
            if (el.isContentEditable) return true;
            return false;
          }
          function post(state) {
            try {
              if (window.webkit && window.webkit.messageHandlers && window.webkit.messageHandlers.\(textFocusHandlerName)) {
                window.webkit.messageHandlers.\(textFocusHandlerName).postMessage(state);
              }
            } catch (e) {}
          }
          document.addEventListener('focusin', function (e) {
            var target = (e.composedPath && e.composedPath().length) ? e.composedPath()[0] : e.target;
            if (isEditable(target)) post(true);
          }, true);
          document.addEventListener('focusout', function (e) {
            var target = (e.composedPath && e.composedPath().length) ? e.composedPath()[0] : e.target;
            if (isEditable(target)) {
              setTimeout(function () {
                post(isEditable(document.activeElement));
              }, 0);
            }
          }, true);
        })();
        """
        let focusScript = WKUserScript(
            source: focusScriptSource,
            injectionTime: .atDocumentStart,
            forMainFrameOnly: false
        )
        config.userContentController.addUserScript(focusScript)
        config.userContentController.add(WeakScriptMessageHandler(self), name: textFocusHandlerName)

        webView = WKWebView(frame: containerView.bounds, configuration: config)
        webView.translatesAutoresizingMaskIntoConstraints = false
        webView.navigationDelegate = self
        webView.uiDelegate = self
        webView.allowsBackForwardNavigationGestures = false
        webView.underPageBackgroundColor = .black

        containerView.addSubview(webView)
        NSLayoutConstraint.activate([
            webView.topAnchor.constraint(equalTo: containerView.topAnchor),
            webView.bottomAnchor.constraint(equalTo: containerView.bottomAnchor),
            webView.leadingAnchor.constraint(equalTo: containerView.leadingAnchor),
            webView.trailingAnchor.constraint(equalTo: containerView.trailingAnchor)
        ])
    }

    private func buildStatusOverlay() {
        statusOverlay = NSView()
        statusOverlay.translatesAutoresizingMaskIntoConstraints = false
        statusOverlay.wantsLayer = true
        statusOverlay.layer?.backgroundColor = NSColor.black.cgColor
        statusOverlay.isHidden = true

        let stack = NSStackView()
        stack.orientation = .vertical
        stack.alignment = .centerX
        stack.spacing = 12
        stack.translatesAutoresizingMaskIntoConstraints = false

        statusTitleLabel = NSTextField(labelWithString: "")
        statusTitleLabel.font = NSFont.systemFont(ofSize: 28, weight: .medium)
        statusTitleLabel.textColor = NSColor.white.withAlphaComponent(0.92)
        statusTitleLabel.alignment = .center

        statusSubLabel = NSTextField(labelWithString: "")
        statusSubLabel.font = NSFont.systemFont(ofSize: 16, weight: .regular)
        statusSubLabel.textColor = NSColor.white.withAlphaComponent(0.58)
        statusSubLabel.alignment = .center
        statusSubLabel.maximumNumberOfLines = 3
        statusSubLabel.preferredMaxLayoutWidth = 640

        stack.addArrangedSubview(statusTitleLabel)
        stack.addArrangedSubview(statusSubLabel)
        statusOverlay.addSubview(stack)
        containerView.addSubview(statusOverlay)

        NSLayoutConstraint.activate([
            statusOverlay.topAnchor.constraint(equalTo: containerView.topAnchor),
            statusOverlay.bottomAnchor.constraint(equalTo: containerView.bottomAnchor),
            statusOverlay.leadingAnchor.constraint(equalTo: containerView.leadingAnchor),
            statusOverlay.trailingAnchor.constraint(equalTo: containerView.trailingAnchor),
            stack.centerXAnchor.constraint(equalTo: statusOverlay.centerXAnchor),
            stack.centerYAnchor.constraint(equalTo: statusOverlay.centerYAnchor)
        ])
    }

    private func buildFeedbackPill() {
        pillContainer = NSView()
        pillContainer.translatesAutoresizingMaskIntoConstraints = false
        pillContainer.wantsLayer = true
        pillContainer.layer?.backgroundColor = NSColor(white: 0.08, alpha: 0.84).cgColor
        pillContainer.layer?.cornerRadius = 24
        pillContainer.layer?.borderWidth = 1
        pillContainer.layer?.borderColor = NSColor.white.withAlphaComponent(0.16).cgColor
        pillContainer.alphaValue = 0
        pillContainer.isHidden = true

        pillLabel = NSTextField(labelWithString: "")
        pillLabel.translatesAutoresizingMaskIntoConstraints = false
        pillLabel.font = NSFont.systemFont(ofSize: 20, weight: .medium)
        pillLabel.textColor = NSColor.white.withAlphaComponent(0.95)
        pillLabel.alignment = .center

        pillContainer.addSubview(pillLabel)
        containerView.addSubview(pillContainer)

        NSLayoutConstraint.activate([
            pillContainer.topAnchor.constraint(equalTo: containerView.topAnchor, constant: 44),
            pillContainer.centerXAnchor.constraint(equalTo: containerView.centerXAnchor),
            pillLabel.topAnchor.constraint(equalTo: pillContainer.topAnchor, constant: 12),
            pillLabel.bottomAnchor.constraint(equalTo: pillContainer.bottomAnchor, constant: -12),
            pillLabel.leadingAnchor.constraint(equalTo: pillContainer.leadingAnchor, constant: 28),
            pillLabel.trailingAnchor.constraint(equalTo: pillContainer.trailingAnchor, constant: -28)
        ])
    }

    private func showStatusOverlay(title: String, subtitle: String) {
        statusTitleLabel.stringValue = title
        statusSubLabel.stringValue = subtitle
        statusOverlay.isHidden = false
        NSCursor.setHiddenUntilMouseMoves(false)
    }

    private func hideStatusOverlay() {
        statusOverlay.isHidden = true
    }

    private func showNativePill(_ text: String) {
        guard !text.isEmpty else { return }
        pillHideWorkItem?.cancel()
        pillLabel.stringValue = text
        pillContainer.isHidden = false

        NSAnimationContext.runAnimationGroup { ctx in
            ctx.duration = 0.18
            pillContainer.animator().alphaValue = 1
        }

        let work = DispatchWorkItem { [weak self] in
            guard let self = self else { return }
            NSAnimationContext.runAnimationGroup({ ctx in
                ctx.duration = 0.22
                self.pillContainer.animator().alphaValue = 0
            }, completionHandler: { [weak self] in
                self?.pillContainer.isHidden = true
            })
        }
        pillHideWorkItem = work
        DispatchQueue.main.asyncAfter(deadline: .now() + 2.0, execute: work)
    }

    // MARK: - Server Health & Channel Loading

    private func fetchHealth(completion: @escaping (HealthResponse?) -> Void) {
        guard let url = URL(string: "\(serverBaseURL)/api/health") else {
            completion(nil)
            return
        }
        var request = URLRequest(url: url, cachePolicy: .reloadIgnoringLocalCacheData, timeoutInterval: 4.0)
        request.httpMethod = "GET"

        URLSession.shared.dataTask(with: request) { data, response, error in
            guard error == nil,
                  let http = response as? HTTPURLResponse,
                  http.statusCode == 200,
                  let data = data,
                  let decoded = try? JSONDecoder().decode(HealthResponse.self, from: data),
                  decoded.status == "ok" else {
                DispatchQueue.main.async { completion(nil) }
                return
            }
            DispatchQueue.main.async { completion(decoded) }
        }.resume()
    }

    private func fetchChannels(completion: @escaping ([FrameChannel]?) -> Void) {
        guard let url = URL(string: "\(serverBaseURL)/api/channels") else {
            completion(nil)
            return
        }
        var request = URLRequest(url: url, cachePolicy: .reloadIgnoringLocalCacheData, timeoutInterval: 6.0)
        request.httpMethod = "GET"

        URLSession.shared.dataTask(with: request) { data, response, error in
            guard error == nil,
                  let http = response as? HTTPURLResponse,
                  http.statusCode == 200,
                  let data = data,
                  let decoded = try? JSONDecoder().decode([FrameChannel].self, from: data) else {
                DispatchQueue.main.async { completion(nil) }
                return
            }
            DispatchQueue.main.async { completion(decoded) }
        }.resume()
    }

    private func attemptInitialBoot() {
        fetchHealth { [weak self] health in
            guard let self = self else { return }
            guard let health = health else {
                self.scheduleHealthRetry()
                return
            }

            self.applyHealthSettings(health)
            self.fetchChannels { [weak self] fetched in
                guard let self = self else { return }
                guard let fetched = fetched, !fetched.isEmpty else {
                    self.showStatusOverlay(
                        title: "No channels found",
                        subtitle: "Check ~/WallpaperChannels and config.json, then wait a moment."
                    )
                    self.scheduleHealthRetry()
                    return
                }

                self.stopHealthRetry()
                self.channels = fetched
                self.hasBooted = true
                self.hideStatusOverlay()

                let savedID = UserDefaults.standard.string(forKey: self.lastChannelIDKey)
                let startIndex = fetched.firstIndex(where: { $0.id == savedID }) ?? 0
                self.switchToChannel(index: startIndex, forceLoad: true, showMapPill: false)
            }
        }
    }

    private func scheduleHealthRetry() {
        guard !isRetryingHealth else { return }
        isRetryingHealth = true
        healthRetryTimer?.invalidate()
        healthRetryTimer = Timer.scheduledTimer(withTimeInterval: healthRetryInterval, repeats: true) { [weak self] _ in
            guard let self = self else { return }
            self.attemptInitialBoot()
        }
    }

    private func stopHealthRetry() {
        isRetryingHealth = false
        healthRetryTimer?.invalidate()
        healthRetryTimer = nil
    }

    private func applyHealthSettings(_ health: HealthResponse) {
        if let start = health.awakeStartHour, (0...23).contains(start) {
            awakeStartHour = start
        }
        if let end = health.awakeEndHour, (0...23).contains(end) {
            awakeEndHour = end
        }
        updateSleepAssertion()
    }

    // MARK: - Daytime-Only Sleep Prevention

    private func observeSystemWake() {
        NSWorkspace.shared.notificationCenter.addObserver(
            self,
            selector: #selector(handleSystemDidWake),
            name: NSWorkspace.didWakeNotification,
            object: nil
        )
    }

    @objc private func handleSystemDidWake() {
        updateSleepAssertion()
        refreshHealthInBackground()
    }

    private func startSleepTimer() {
        sleepCheckTimer?.invalidate()
        updateSleepAssertion()
        sleepCheckTimer = Timer.scheduledTimer(withTimeInterval: sleepCheckInterval, repeats: true) { [weak self] _ in
            guard let self = self else { return }
            self.updateSleepAssertion()
            self.sleepCheckCounter += 1
            if self.sleepCheckCounter >= self.healthRefreshEveryChecks {
                self.sleepCheckCounter = 0
                self.refreshHealthInBackground()
            }
        }
    }

    private func refreshHealthInBackground() {
        fetchHealth { [weak self] health in
            guard let self = self, let health = health else { return }
            self.applyHealthSettings(health)
        }
    }

    private func isWithinAwakeHours(now: Date = Date()) -> Bool {
        let hour = Calendar.current.component(.hour, from: now)
        if awakeStartHour == awakeEndHour {
            return true
        }
        if awakeStartHour < awakeEndHour {
            return hour >= awakeStartHour && hour < awakeEndHour
        }
        // Supports overnight windows (e.g. 22:00 to 06:00)
        return hour >= awakeStartHour || hour < awakeEndHour
    }

    private func updateSleepAssertion() {
        if isWithinAwakeHours() {
            if !hasSleepAssertion {
                var id: IOPMAssertionID = 0
                let status = IOPMAssertionCreateWithName(
                    kIOPMAssertionTypePreventUserIdleDisplaySleep as CFString,
                    IOPMAssertionLevel(kIOPMAssertionLevelOn),
                    "Digital Frame Daytime Display" as CFString,
                    &id
                )
                if status == kIOReturnSuccess {
                    sleepAssertionID = id
                    hasSleepAssertion = true
                }
            }
        } else {
            releaseSleepAssertion()
        }
    }

    private func releaseSleepAssertion() {
        guard hasSleepAssertion else { return }
        IOPMAssertionRelease(sleepAssertionID)
        sleepAssertionID = 0
        hasSleepAssertion = false
    }

    // MARK: - Channel Switching & JS Bridge

    private var currentChannel: FrameChannel? {
        guard !channels.isEmpty, currentChannelIndex >= 0, currentChannelIndex < channels.count else {
            return nil
        }
        return channels[currentChannelIndex]
    }

    private func switchToChannel(index: Int, forceLoad: Bool = false, showMapPill: Bool = true) {
        guard !channels.isEmpty else { return }
        let count = channels.count
        let wrapped = ((index % count) + count) % count
        let target = channels[wrapped]

        currentChannelIndex = wrapped
        UserDefaults.standard.set(target.id, forKey: lastChannelIDKey)
        isWebTextInputFocused = false

        if target.type == "map" {
            guard let rawURL = target.url, let url = URL(string: rawURL) else {
                showNativePill("Missing URL: \(target.name)")
                return
            }
            isShowingLocalApp = false
            NSCursor.setHiddenUntilMouseMoves(false)
            webView.load(URLRequest(url: url))
            if showMapPill {
                showNativePill(target.name)
            }
        } else {
            let wasShowingMap = !isShowingLocalApp
            NSCursor.setHiddenUntilMouseMoves(true)

            if forceLoad || wasShowingMap {
                isShowingLocalApp = true
                guard let url = URL(string: "\(serverBaseURL)/#ch=\(wrapped)") else { return }
                webView.load(URLRequest(url: url, cachePolicy: .reloadIgnoringLocalCacheData))
                if showMapPill && wasShowingMap {
                    showNativePill(target.name)
                }
            } else {
                sendFrameCommand("ch:\(wrapped)")
            }
        }
    }

    private func sendFrameCommand(_ command: String) {
        guard isShowingLocalApp else { return }
        let escaped = command
            .replacingOccurrences(of: "\\", with: "\\\\")
            .replacingOccurrences(of: "'", with: "\\'")
        webView.evaluateJavaScript("window.frameCommand('\(escaped)')", completionHandler: nil)
    }

    private func reloadChannelsAndApp() {
        let previousID = currentChannel?.id
        fetchHealth { [weak self] health in
            guard let self = self else { return }
            if let health = health {
                self.applyHealthSettings(health)
            }
            self.fetchChannels { [weak self] fetched in
                guard let self = self else { return }
                guard let fetched = fetched, !fetched.isEmpty else {
                    self.showNativePill("Server Offline")
                    return
                }
                self.channels = fetched
                if let prev = previousID, let idx = fetched.firstIndex(where: { $0.id == prev }) {
                    self.currentChannelIndex = idx
                } else {
                    self.currentChannelIndex = min(self.currentChannelIndex, fetched.count - 1)
                }

                if self.isShowingLocalApp {
                    self.sendFrameCommand("reload")
                } else {
                    self.switchToChannel(index: self.currentChannelIndex, forceLoad: true, showMapPill: true)
                }
            }
        }
    }

    // MARK: - Keyboard & Bluetooth Numpad Handling

    private func installKeyMonitor() {
        keyMonitor = NSEvent.addLocalMonitorForEvents(matching: .keyDown) { [weak self] event in
            guard let self = self else { return event }
            return self.handleKeyDown(event)
        }
    }

    private func handleKeyDown(_ event: NSEvent) -> NSEvent? {
        let flags = event.modifierFlags.intersection(.deviceIndependentFlagsMask)

        // Let Cmd, Ctrl, and Alt shortcuts pass straight through to macOS (Cmd+Q, Cmd+C, Ctrl+Cmd+F, etc.)
        if flags.contains(.command) || flags.contains(.control) || flags.contains(.option) {
            return event
        }

        let kc = event.keyCode
        let charsIgnoring = event.charactersIgnoringModifiers?.lowercased() ?? ""
        let chars = event.characters ?? ""
        let onMapChannel = (currentChannel?.type == "map")

        if debugLogKeyCodes {
            print("[KeyDebug] keyCode=\(kc) chars='\(chars)' ignoringMods='\(charsIgnoring)' map=\(onMapChannel) inputFocused=\(isWebTextInputFocused)")
        }

        // Swallow Escape so accidental presses never exit fullscreen; close legend if open
        if kc == 53 {
            if isShowingLocalApp {
                let js = "var el = document.getElementById('legend-overlay'); if (el && el.classList.contains('is-visible')) { window.frameCommand('toggleLegend'); }"
                webView.evaluateJavaScript(js, completionHandler: nil)
            }
            return nil
        }

        // If user is typing inside a map search bar, pass all non-Escape keys straight through
        if onMapChannel && isWebTextInputFocused {
            return event
        }

        // Numpad hardware keyCodes for 1-9 (layout-independent)
        let numpadChannelMap: [UInt16: Int] = [
            83: 0, // 1
            84: 1, // 2
            85: 2, // 3
            86: 3, // 4
            87: 4, // 5
            88: 5, // 6
            89: 6, // 7
            91: 7, // 8 (note: keyCode 90 is unused on Mac keypads)
            92: 8  // 9
        ]
        if let targetIdx = numpadChannelMap[kc] {
            if targetIdx < channels.count {
                switchToChannel(index: targetIdx)
            }
            return nil
        }

        // Channel switching: Numpad + (69) / - (78) and Arrow Right (124) / Left (123)
        if kc == 69 || kc == 124 {
            switchToChannel(index: currentChannelIndex + 1)
            return nil
        }
        if kc == 78 || kc == 123 {
            switchToChannel(index: currentChannelIndex - 1)
            return nil
        }

        // Top-row digits 1-9
        if charsIgnoring.count == 1, let digit = Int(charsIgnoring), (1...9).contains(digit) {
            let targetIdx = digit - 1
            if targetIdx < channels.count {
                switchToChannel(index: targetIdx)
            }
            return nil
        }

        // On live map channels, leave every other key to Zoom Earth / Google Earth
        if onMapChannel {
            return event
        }

        // Photo & Clock controls (hardware numpad keyCodes first for Swiss layout compatibility)
        switch kc {
        case 82: // Numpad 0 -> Toggle Clock
            sendFrameCommand("toggleClock")
            return nil
        case 65: // Numpad Decimal ('.' or Swiss ',') -> Toggle Captions
            sendFrameCommand("toggleCaptions")
            return nil
        case 76, 49, 125: // Numpad Enter, Space, Arrow Down -> Next Photo
            sendFrameCommand("nextPhoto")
            return nil
        case 75, 126: // Numpad /, Arrow Up -> Previous Photo
            sendFrameCommand("prevPhoto")
            return nil
        case 67: // Numpad * -> Pause / Resume
            sendFrameCommand("togglePause")
            return nil
        case 71: // Numpad Clear -> Pure Art / Restore
            sendFrameCommand("togglePureArt")
            return nil
        case 81: // Numpad = -> Toggle Seconds
            sendFrameCommand("toggleSeconds")
            return nil
        case 51: // Backspace -> Reload Frame
            reloadChannelsAndApp()
            return nil
        default:
            break
        }

        // Shortcut Legend ('?' works on Swiss Shift+' and US Shift+/)
        if chars == "?" {
            sendFrameCommand("toggleLegend")
            return nil
        }

        // Mac keyboard letter shortcuts (matches physical label on Swiss & US layouts)
        switch charsIgnoring {
        case "h":
            sendFrameCommand("toggleClock")
            return nil
        case "i":
            sendFrameCommand("toggleCaptions")
            return nil
        case "p":
            sendFrameCommand("togglePause")
            return nil
        case "z":
            sendFrameCommand("togglePureArt")
            return nil
        case "s":
            sendFrameCommand("toggleSeconds")
            return nil
        case "r":
            reloadChannelsAndApp()
            return nil
        default:
            return nil // Ignore stray unmapped keys on photo/clock channels
        }
    }

    // MARK: - WKScriptMessageHandler

    func userContentController(
        _ userContentController: WKUserContentController,
        didReceive message: WKScriptMessage
    ) {
        if message.name == textFocusHandlerName, let focused = message.body as? Bool {
            isWebTextInputFocused = focused
        }
    }

    // MARK: - WKNavigationDelegate & WKUIDelegate

    func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
        window.makeFirstResponder(webView)
        if isShowingLocalApp {
            hideStatusOverlay()
            NSCursor.setHiddenUntilMouseMoves(true)
        }
    }

    func webView(
        _ webView: WKWebView,
        didFailProvisionalNavigation navigation: WKNavigation!,
        withError error: Error
    ) {
        let nsError = error as NSError
        if nsError.domain == NSURLErrorDomain && nsError.code == NSURLErrorCancelled {
            return
        }

        if isShowingLocalApp {
            showStatusOverlay(
                title: "Server unreachable",
                subtitle: "Start ./start_frame.sh on your Mac. Retrying automatically every 3 seconds."
            )
            scheduleHealthRetry()
        } else {
            showNativePill("Map failed to load")
        }
    }

    func webView(
        _ webView: WKWebView,
        createWebViewWith configuration: WKWebViewConfiguration,
        for navigationAction: WKNavigationAction,
        windowFeatures: WKWindowFeatures
    ) -> WKWebView? {
        // Block stray target="_blank" popups from hijacking the fullscreen TV display
        return nil
    }
}
