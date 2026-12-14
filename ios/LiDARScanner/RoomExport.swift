import Foundation
import RoomPlan
import simd

extension simd_float4x4 {
    /// Column-major, the order the Mac converter expects.
    var flat: [Float] {
        [columns.0.x, columns.0.y, columns.0.z, columns.0.w,
         columns.1.x, columns.1.y, columns.1.z, columns.1.w,
         columns.2.x, columns.2.y, columns.2.z, columns.2.w,
         columns.3.x, columns.3.y, columns.3.z, columns.3.w]
    }
}

extension RoomGeometry {
    init(_ room: CapturedRoom) {
        func surface(_ s: CapturedRoom.Surface) -> SurfaceRecord {
            var isOpen: Bool? = nil
            if case .door(let open) = s.category { isOpen = open }
            let corners = s.polygonCorners.map { [$0.x, $0.y, $0.z] }
            return SurfaceRecord(id: s.identifier.uuidString,
                                 transform: s.transform.flat,
                                 dimensions: [s.dimensions.x, s.dimensions.y, s.dimensions.z],
                                 polygon: corners.isEmpty ? nil : corners,
                                 isOpen: isOpen,
                                 parent: s.parentIdentifier?.uuidString,
                                 category: nil)
        }
        func object(_ o: CapturedRoom.Object) -> SurfaceRecord {
            SurfaceRecord(id: o.identifier.uuidString,
                          transform: o.transform.flat,
                          dimensions: [o.dimensions.x, o.dimensions.y, o.dimensions.z],
                          polygon: nil, isOpen: nil, parent: nil,
                          category: String(describing: o.category))
        }
        self.init(walls: room.walls.map(surface),
                  doors: room.doors.map(surface),
                  openings: room.openings.map(surface),
                  windows: room.windows.map(surface),
                  floors: room.floors.map(surface),
                  objects: room.objects.map(object))
    }
}

// MARK: - Flat sketch for the tagging screen

struct SketchSegment: Identifiable {
    let id: String
    let a: CGPoint
    let b: CGPoint
}

extension RoomGeometry {
    /// Plan point: x east-ish, y = -z (the same flattening the Mac uses).
    private static func ends(_ s: SurfaceRecord) -> (CGPoint, CGPoint) {
        let m = s.transform
        let cx = m[12], cz = m[14]
        let ax = m[0], az = m[2]
        let half = s.dimensions[0] / 2
        let a = CGPoint(x: CGFloat(cx - ax * half), y: CGFloat(-(cz - az * half)))
        let b = CGPoint(x: CGFloat(cx + ax * half), y: CGFloat(-(cz + az * half)))
        return (a, b)
    }

    var wallSegments: [SketchSegment] {
        walls.map { let (a, b) = Self.ends($0); return SketchSegment(id: $0.id, a: a, b: b) }
    }

    /// Doors first, then openings; the order used for numbering on screen.
    var doorLike: [SurfaceRecord] { doors + openings }

    var doorSegments: [SketchSegment] {
        doorLike.map { let (a, b) = Self.ends($0); return SketchSegment(id: $0.id, a: a, b: b) }
    }

    func isOpening(_ id: String) -> Bool { openings.contains { $0.id == id } }
}
