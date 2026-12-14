import Foundation
import RoomPlan

/// Keeps every building on the phone, one folder each:
///
///     Documents/Buildings/<id>.lidarscan/
///         building.json
///         rooms/<room id>.json        geometry the Mac converts
///         raw/<room id>.json          RoomPlan's own data, as backup
///         raw/<room id>.usdz          3D model, as backup
///
/// Everything is written to disk as soon as a room is saved, so a crash or a dead
/// battery loses at most the room being scanned.
final class Store: ObservableObject {
    @Published private(set) var buildings: [Building] = []

    private let fm = FileManager.default
    private let encoder: JSONEncoder = {
        let e = JSONEncoder()
        e.outputFormatting = [.prettyPrinted, .sortedKeys]
        e.dateEncodingStrategy = .iso8601
        return e
    }()
    private let decoder: JSONDecoder = {
        let d = JSONDecoder()
        d.dateDecodingStrategy = .iso8601
        return d
    }()

    var root: URL {
        fm.urls(for: .documentDirectory, in: .userDomainMask)[0].appendingPathComponent("Buildings", isDirectory: true)
    }

    init() { reload() }

    func folder(for b: Building) -> URL { root.appendingPathComponent("\(b.id).lidarscan", isDirectory: true) }

    func reload() {
        try? fm.createDirectory(at: root, withIntermediateDirectories: true)
        let dirs = (try? fm.contentsOfDirectory(at: root, includingPropertiesForKeys: nil)) ?? []
        buildings = dirs.compactMap { dir in
            guard let data = try? Data(contentsOf: dir.appendingPathComponent("building.json")) else { return nil }
            return try? decoder.decode(Building.self, from: data)
        }.sorted { $0.createdAt > $1.createdAt }
    }

    func building(_ id: String) -> Building? { buildings.first { $0.id == id } }

    @discardableResult
    func create(school: String, building: String, fictional: Bool, floors: Int) -> Building {
        let b = Building(id: UUID().uuidString, school: school, building: building, fictional: fictional,
                         createdAt: Date(),
                         floors: (1...max(1, floors)).map { FloorInfo(id: "F\($0)", level: $0, name: Self.floorName($0)) },
                         sessions: [], rooms: [], stairLinks: [])
        save(b)
        return b
    }

    static func floorName(_ level: Int) -> String {
        switch level {
        case 1: return "First floor"
        case 2: return "Second floor"
        case 3: return "Third floor"
        case 4: return "Fourth floor"
        default: return "Floor \(level)"
        }
    }

    func save(_ b: Building) {
        let dir = folder(for: b)
        do {
            try fm.createDirectory(at: dir.appendingPathComponent("rooms"), withIntermediateDirectories: true)
            try fm.createDirectory(at: dir.appendingPathComponent("raw"), withIntermediateDirectories: true)
            try encoder.encode(b).write(to: dir.appendingPathComponent("building.json"), options: .atomic)
        } catch {
            print("Saving building failed: \(error)")
        }
        if let i = buildings.firstIndex(where: { $0.id == b.id }) {
            buildings[i] = b
        } else {
            buildings.insert(b, at: 0)
        }
    }

    func delete(_ b: Building) {
        try? fm.removeItem(at: folder(for: b))
        buildings.removeAll { $0.id == b.id }
    }

    /// Writes the room's files, then adds it to the building. Returns the updated building.
    func addRoom(_ room: CapturedRoom, record: RoomRecord, session: ScanSessionInfo, to b: Building) throws -> Building {
        let dir = folder(for: b)
        try fm.createDirectory(at: dir.appendingPathComponent("rooms"), withIntermediateDirectories: true)
        try fm.createDirectory(at: dir.appendingPathComponent("raw"), withIntermediateDirectories: true)
        try encoder.encode(RoomGeometry(room)).write(to: dir.appendingPathComponent(record.file), options: .atomic)
        // Backups: never let these stop a save.
        if let raw = try? JSONEncoder().encode(room) {
            try? raw.write(to: dir.appendingPathComponent("raw/\(record.id).json"), options: .atomic)
        }
        try? room.export(to: dir.appendingPathComponent("raw/\(record.id).usdz"))

        var nb = b
        nb.rooms.append(record)
        upsert(session, in: &nb)
        save(nb)
        return nb
    }

    func upsert(_ session: ScanSessionInfo, in b: inout Building) {
        if let i = b.sessions.firstIndex(where: { $0.id == session.id }) {
            b.sessions[i] = session
        } else {
            b.sessions.append(session)
        }
    }

    func geometry(of r: RoomRecord, in b: Building) -> RoomGeometry? {
        guard let data = try? Data(contentsOf: folder(for: b).appendingPathComponent(r.file)) else { return nil }
        return try? decoder.decode(RoomGeometry.self, from: data)
    }

    func updateRoom(_ r: RoomRecord, in b: Building) {
        var nb = b
        if let i = nb.rooms.firstIndex(where: { $0.id == r.id }) { nb.rooms[i] = r }
        save(nb)
    }

    func deleteRoom(_ r: RoomRecord, in b: Building) {
        var nb = b
        nb.rooms.removeAll { $0.id == r.id }
        nb.stairLinks.removeAll { $0.lower == r.id || $0.upper == r.id }
        let dir = folder(for: b)
        try? fm.removeItem(at: dir.appendingPathComponent(r.file))
        try? fm.removeItem(at: dir.appendingPathComponent("raw/\(r.id).json"))
        try? fm.removeItem(at: dir.appendingPathComponent("raw/\(r.id).usdz"))
        save(nb)
    }

    /// Zips the building's folder for AirDrop. The Mac converter reads the zip directly.
    func exportZip(_ b: Building) throws -> URL {
        let src = folder(for: b)
        let safe = b.title.components(separatedBy: CharacterSet.alphanumerics.inverted)
            .filter { !$0.isEmpty }.joined(separator: "-")
        let dest = fm.temporaryDirectory.appendingPathComponent("\(safe.isEmpty ? "Building" : safe).lidarscan.zip")
        try? fm.removeItem(at: dest)
        var coordError: NSError?
        var copyError: Error?
        NSFileCoordinator().coordinate(readingItemAt: src, options: [.forUploading], error: &coordError) { zipURL in
            do { try self.fm.copyItem(at: zipURL, to: dest) } catch { copyError = error }
        }
        if let e = coordError ?? copyError { throw e }
        return dest
    }
}
