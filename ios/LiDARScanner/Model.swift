import Foundation

// The building record saved as building.json in each scan bundle.
// The Mac converter (mac/kairos/convert.py) reads exactly these fields; see docs/bundle-format.md.

struct Building: Codable, Identifiable, Hashable {
    var format = "lidar-scanner/1"
    var id: String
    var school: String
    var building: String
    var fictional: Bool
    var createdAt: Date
    var floors: [FloorInfo]
    var sessions: [ScanSessionInfo]
    var rooms: [RoomRecord]
    var stairLinks: [StairLink]

    var title: String { building.isEmpty ? school : "\(school), \(building)" }

    func rooms(on floorID: String) -> [RoomRecord] { rooms.filter { $0.floor == floorID } }

    static func == (a: Building, b: Building) -> Bool { a.id == b.id }
    func hash(into h: inout Hasher) { h.combine(id) }
}

struct FloorInfo: Codable, Identifiable, Hashable {
    var id: String          // "F1", "F2", ...
    var level: Int
    var name: String
}

/// One run of the AR session. Rooms scanned in the same session share one coordinate frame.
/// If the app is closed and reopened, a new session starts.
struct ScanSessionInfo: Codable, Identifiable {
    var id: String
    var floor: String
    var startedAt: Date
    var compass: [CompassSample]
}

/// The phone's compass heading paired with where the AR camera was pointing at the same moment.
struct CompassSample: Codable {
    var t: Double                 // seconds since 1970
    var heading: Double           // degrees clockwise from magnetic north, for the back camera
    var accuracy: Int             // -1 uncalibrated, 0 low, 1 medium, 2 high
    var camera: [Float]           // AR camera transform, 16 floats, column-major
}

struct DoorTag: Codable, Hashable {
    var lockable: Bool = false
    var exterior: Bool = false
}

struct RoomRecord: Codable, Identifiable, Hashable {
    var id: String
    var floor: String
    var session: String
    var file: String              // "rooms/<id>.json"
    var number: String
    var name: String
    var type: String              // one of RoomType.rawValue
    var doors: [String: DoorTag]  // keyed by the door's RoomPlan identifier
    var scannedAt: Date

    var label: String {
        if !number.isEmpty { return "Room \(number)" }
        if !name.isEmpty { return name }
        return RoomType(rawValue: type)?.label ?? "Room"
    }
}

struct StairLink: Codable, Identifiable, Hashable {
    var lower: String             // stair room id on the lower floor
    var upper: String             // the same stairwell on the floor above
    var id: String { lower + ">" + upper }
}

/// Room types, exactly the Kairos campus types.
enum RoomType: String, CaseIterable, Identifiable {
    case classroom, corridor, stair, restroom, admin, entry, library, cafeteria, gym, service, other
    var id: String { rawValue }
    var label: String {
        switch self {
        case .classroom: return "Classroom"
        case .corridor: return "Hallway"
        case .stair: return "Stairwell"
        case .restroom: return "Restroom"
        case .admin: return "Office"
        case .entry: return "Entry / lobby"
        case .library: return "Library"
        case .cafeteria: return "Cafeteria"
        case .gym: return "Gym"
        case .service: return "Service / storage"
        case .other: return "Other"
        }
    }
}

// MARK: - Room geometry (rooms/<id>.json)

/// A wall, door, opening, window, floor or object, as plain numbers the Mac can read.
struct SurfaceRecord: Codable {
    var id: String
    var transform: [Float]        // 16 floats, column-major, RoomPlan world space (metres, y up)
    var dimensions: [Float]       // width, height, depth
    var polygon: [[Float]]?       // outline corners in the surface's own space, when RoomPlan gives them
    var isOpen: Bool?             // doors only
    var parent: String?           // the wall a door or window sits in
    var category: String?         // objects only, e.g. "stairs", "table"
}

struct RoomGeometry: Codable {
    var format = "lidar-scanner-room/1"
    var walls: [SurfaceRecord]
    var doors: [SurfaceRecord]
    var openings: [SurfaceRecord]
    var windows: [SurfaceRecord]
    var floors: [SurfaceRecord]
    var objects: [SurfaceRecord]
}
