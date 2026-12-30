import Cocoa

final class FrameInputController {
    private let currentChannelIndex: () -> Int
    private let channelCount: () -> Int
    private let currentChannelType: () -> String?
    private let isShowingLocalApp: () -> Bool
    private let switchToChannel: (Int) -> Void
    private let sendFrameCommand: (String) -> Void
    private let reloadChannels: () -> Void
    private let closeLegend: () -> Void
    private let debugLogKeyCodes = true
    private var keyMonitor: Any?

    var isTextInputFocused = false

    init(
        currentChannelIndex: @escaping () -> Int,
        channelCount: @escaping () -> Int,
        currentChannelType: @escaping () -> String?,
        isShowingLocalApp: @escaping () -> Bool,
        switchToChannel: @escaping (Int) -> Void,
        sendFrameCommand: @escaping (String) -> Void,
        reloadChannels: @escaping () -> Void,
        closeLegend: @escaping () -> Void
    ) {
        self.currentChannelIndex = currentChannelIndex
        self.channelCount = channelCount
        self.currentChannelType = currentChannelType
        self.isShowingLocalApp = isShowingLocalApp
        self.switchToChannel = switchToChannel
        self.sendFrameCommand = sendFrameCommand
        self.reloadChannels = reloadChannels
        self.closeLegend = closeLegend
    }

    func install() {
        keyMonitor = NSEvent.addLocalMonitorForEvents(matching: .keyDown) { [weak self] event in
            guard let self = self else { return event }
            return self.handleKeyDown(event)
        }
    }

    func remove() {
        if let monitor = keyMonitor {
            NSEvent.removeMonitor(monitor)
            keyMonitor = nil
        }
    }

    private func handleKeyDown(_ event: NSEvent) -> NSEvent? {
        let flags = event.modifierFlags.intersection(.deviceIndependentFlagsMask)
        if flags.contains(.command) || flags.contains(.control) || flags.contains(.option) {
            return event
        }

        let keyCode = event.keyCode
        let charsIgnoringModifiers = event.charactersIgnoringModifiers?.lowercased() ?? ""
        let chars = event.characters ?? ""
        let onMapChannel = currentChannelType() == "map"

        if debugLogKeyCodes {
            print(
                "[KeyDebug] keyCode=\(keyCode) chars='\(chars)' " +
                "ignoringMods='\(charsIgnoringModifiers)' map=\(onMapChannel) " +
                "inputFocused=\(isTextInputFocused)"
            )
        }

        if keyCode == 53 {
            if isShowingLocalApp() {
                closeLegend()
            }
            return nil
        }

        if onMapChannel && isTextInputFocused {
            return event
        }

        // Hardware key codes keep keypad channel switching layout-independent.
        let numpadChannelMap: [UInt16: Int] = [
            83: 0,
            84: 1,
            85: 2,
            86: 3,
            87: 4,
            88: 5,
            89: 6,
            91: 7,
            92: 8
        ]
        if let targetIndex = numpadChannelMap[keyCode] {
            if targetIndex < channelCount() {
                switchToChannel(targetIndex)
            }
            return nil
        }

        if keyCode == 69 || keyCode == 124 {
            switchToChannel(currentChannelIndex() + 1)
            return nil
        }
        if keyCode == 78 || keyCode == 123 {
            switchToChannel(currentChannelIndex() - 1)
            return nil
        }

        if charsIgnoringModifiers.count == 1,
           let digit = Int(charsIgnoringModifiers),
           (1...9).contains(digit) {
            let targetIndex = digit - 1
            if targetIndex < channelCount() {
                switchToChannel(targetIndex)
            }
            return nil
        }

        if onMapChannel {
            return event
        }

        // Map keypad keys before the character-based keyboard shortcuts.
        switch keyCode {
        case 82:
            sendFrameCommand("toggleClock")
            return nil
        case 65:
            sendFrameCommand("toggleCaptions")
            return nil
        case 76, 49, 125:
            sendFrameCommand("nextPhoto")
            return nil
        case 75, 126:
            sendFrameCommand("prevPhoto")
            return nil
        case 67:
            sendFrameCommand("togglePause")
            return nil
        case 71:
            sendFrameCommand("togglePureArt")
            return nil
        case 81:
            sendFrameCommand("toggleSeconds")
            return nil
        case 51:
            reloadChannels()
            return nil
        default:
            break
        }

        if chars == "?" {
            sendFrameCommand("toggleLegend")
            return nil
        }

        switch charsIgnoringModifiers {
        case "h":
            sendFrameCommand("toggleClock")
        case "i":
            sendFrameCommand("toggleCaptions")
        case "p":
            sendFrameCommand("togglePause")
        case "z":
            sendFrameCommand("togglePureArt")
        case "s":
            sendFrameCommand("toggleSeconds")
        case "r":
            reloadChannels()
        default:
            break
        }
        return nil
    }
}
