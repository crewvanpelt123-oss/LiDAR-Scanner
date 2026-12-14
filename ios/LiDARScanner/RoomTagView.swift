import SwiftUI

struct RoomTags {
    var number = ""
    var name = ""
    var type: RoomType = .classroom
    var doors: [String: DoorTag] = [:]

    /// Starting values for a new room: a stair if RoomPlan saw stairs, otherwise the same type as
    /// the room before, and the next room number after it.
    static func suggested(for g: RoomGeometry, after previous: RoomRecord?) -> RoomTags {
        var t = RoomTags()
        if g.objects.contains(where: { $0.category == "stairs" }) {
            t.type = .stair
        } else if let p = previous, let pt = RoomType(rawValue: p.type) {
            t.type = pt
            if pt != .corridor, let n = Int(p.number) { t.number = String(n + 1) }
        }
        for d in g.doorLike { t.doors[d.id] = DoorTag(lockable: t.type == .classroom && !g.isOpening(d.id), exterior: false) }
        return t
    }

    init() {}

    init(_ r: RoomRecord) {
        number = r.number
        name = r.name
        type = RoomType(rawValue: r.type) ?? .other
        doors = r.doors
    }
}

struct RoomTagView: View {
    let geometry: RoomGeometry
    @State var tags: RoomTags
    let isNew: Bool
    let onSave: (RoomTags) -> Void
    let onDiscard: () -> Void
    @State private var confirmDiscard = false

    var body: some View {
        Form {
            Section("Room") {
                TextField("Room number (as posted at the door)", text: $tags.number)
                    .keyboardType(.numbersAndPunctuation)
                    .textInputAutocapitalization(.characters)
                TextField("Name (optional, e.g. Main office)", text: $tags.name)
                Picker("Type", selection: $tags.type) {
                    ForEach(RoomType.allCases) { Text($0.label).tag($0) }
                }
            }

            Section {
                RoomSketch(geometry: geometry)
                    .frame(height: 240)
                    .listRowInsets(EdgeInsets(top: 8, leading: 8, bottom: 8, trailing: 8))
            } header: {
                Text("What was scanned")
            } footer: {
                Text("Doors are numbered in orange to match the list below.")
            }

            Section {
                if geometry.doorLike.isEmpty {
                    Text("No doors were found. If the room has a door, rescan and point at it for a moment.")
                        .font(.callout).foregroundStyle(.secondary)
                }
                ForEach(Array(geometry.doorLike.enumerated()), id: \.element.id) { i, d in
                    DoorRow(index: i + 1, door: d, isOpening: geometry.isOpening(d.id),
                            tag: Binding(get: { tags.doors[d.id] ?? DoorTag() },
                                         set: { tags.doors[d.id] = $0 }))
                }
            } header: {
                Text("Doors")
            } footer: {
                Text("\"Locks from inside\" means someone in this room can lock it without stepping into the hall. "
                     + "Mark doors to the outside as exits.")
            }
        }
        .navigationTitle(isNew ? "Tag this room" : "Edit room")
        .navigationBarTitleDisplayMode(.inline)
        .toolbar {
            ToolbarItem(placement: .confirmationAction) {
                Button("Save") { onSave(tags) }
            }
            ToolbarItem(placement: .cancellationAction) {
                Button(isNew ? "Rescan" : "Cancel", role: .destructive) {
                    if isNew { confirmDiscard = true } else { onDiscard() }
                }
            }
        }
        .confirmationDialog("Throw away this scan?", isPresented: $confirmDiscard, titleVisibility: .visible) {
            Button("Throw away and rescan", role: .destructive) { onDiscard() }
        }
    }
}

private struct DoorRow: View {
    let index: Int
    let door: SurfaceRecord
    let isOpening: Bool
    @Binding var tag: DoorTag

    private var widthText: String {
        let feet = Double(door.dimensions[0]) * 3.28084
        return String(format: "%.1f ft wide", feet)
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            HStack {
                Text("\(isOpening ? "Opening" : "Door") \(index)").bold()
                Spacer()
                Text(widthText).font(.caption).foregroundStyle(.secondary)
            }
            if !isOpening {
                Toggle("Locks from inside", isOn: $tag.lockable)
            }
            Toggle("Exit to outside", isOn: $tag.exterior)
        }
        .padding(.vertical, 2)
    }
}

/// Top-down sketch of the scanned walls with numbered doors.
struct RoomSketch: View {
    let geometry: RoomGeometry

    var body: some View {
        Canvas { ctx, size in
            let walls = geometry.wallSegments
            let doors = geometry.doorSegments
            let pts = (walls + doors).flatMap { [$0.a, $0.b] }
            guard let minX = pts.map(\.x).min(), let maxX = pts.map(\.x).max(),
                  let minY = pts.map(\.y).min(), let maxY = pts.map(\.y).max() else {
                ctx.draw(Text("No walls found").foregroundColor(.secondary), at: CGPoint(x: size.width / 2, y: size.height / 2))
                return
            }
            let pad: CGFloat = 24
            let scale = min((size.width - 2 * pad) / max(maxX - minX, 0.5), (size.height - 2 * pad) / max(maxY - minY, 0.5))
            let ox = (size.width - (maxX - minX) * scale) / 2
            let oy = (size.height - (maxY - minY) * scale) / 2
            func screen(_ p: CGPoint) -> CGPoint {
                CGPoint(x: ox + (p.x - minX) * scale, y: size.height - (oy + (p.y - minY) * scale))
            }
            for w in walls {
                var path = Path()
                path.move(to: screen(w.a))
                path.addLine(to: screen(w.b))
                ctx.stroke(path, with: .color(.primary), style: StrokeStyle(lineWidth: 3, lineCap: .round))
            }
            for (i, d) in doors.enumerated() {
                var path = Path()
                path.move(to: screen(d.a))
                path.addLine(to: screen(d.b))
                ctx.stroke(path, with: .color(.orange), style: StrokeStyle(lineWidth: 7, lineCap: .round))
                let mid = screen(CGPoint(x: (d.a.x + d.b.x) / 2, y: (d.a.y + d.b.y) / 2))
                ctx.fill(Path(ellipseIn: CGRect(x: mid.x - 10, y: mid.y - 10, width: 20, height: 20)), with: .color(.orange))
                ctx.draw(Text("\(i + 1)").font(.caption.bold()).foregroundColor(.white), at: mid)
            }
        }
    }
}
