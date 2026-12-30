import Foundation
import IOKit.pwr_mgt

final class DisplaySleepController {
    private var awakeStartHour = 7
    private var awakeEndHour = 23
    private var assertionID: IOPMAssertionID = 0
    private var hasAssertion = false

    func updateHours(start: Int?, end: Int?) {
        if let start = start, (0...23).contains(start) {
            awakeStartHour = start
        }
        if let end = end, (0...23).contains(end) {
            awakeEndHour = end
        }
        updateAssertion()
    }

    func updateAssertion(now: Date = Date()) {
        if isWithinAwakeHours(now: now) {
            guard !hasAssertion else { return }
            var id: IOPMAssertionID = 0
            let status = IOPMAssertionCreateWithName(
                kIOPMAssertionTypePreventUserIdleDisplaySleep as CFString,
                IOPMAssertionLevel(kIOPMAssertionLevelOn),
                "Digital Frame Daytime Display" as CFString,
                &id
            )
            if status == kIOReturnSuccess {
                assertionID = id
                hasAssertion = true
            }
        } else {
            release()
        }
    }

    func release() {
        guard hasAssertion else { return }
        IOPMAssertionRelease(assertionID)
        assertionID = 0
        hasAssertion = false
    }

    private func isWithinAwakeHours(now: Date) -> Bool {
        let hour = Calendar.current.component(.hour, from: now)
        if awakeStartHour == awakeEndHour {
            return true
        }
        if awakeStartHour < awakeEndHour {
            return hour >= awakeStartHour && hour < awakeEndHour
        }
        return hour >= awakeStartHour || hour < awakeEndHour
    }
}
