import Foundation

struct HealthResponse: Decodable {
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

struct FrameChannel: Decodable {
    let id: String
    let name: String
    let type: String
    let url: String?
}
