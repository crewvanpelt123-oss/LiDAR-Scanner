import RoomPlan
import SwiftUI

struct ScanScreen: View {
    @EnvironmentObject private var store: Store
    @Environment(\.dismiss) private var dismiss
    let buildingID: String
    let floor: FloorInfo
    @StateObject private var controller: ScanController
    @State private var saveError: String?

    init(buildingID: String, floor: FloorInfo) {
        self.buildingID = buildingID
        self.floor = floor
        _controller = StateObject(wrappedValue: ScanController(floorID: floor.id))
    }

    private var building: Building? { store.building(buildingID) }
    private var roomsOnFloor: [RoomRecord] { building?.rooms(on: floor.id) ?? [] }

    var body: some View {
        ZStack {
            CaptureViewContainer(controller: controller).ignoresSafeArea()
            VStack(spacing: 12) {
                header
                Spacer()
                if controller.phase == .ready && roomsOnFloor.isEmpty {
                    tips
                }
                controls
            }
            .padding()
        }
        .onAppear { controller.appear() }
        .onDisappear { controller.disappear() }
        .sheet(item: $controller.finished) { f in
            NavigationStack {
                RoomTagView(geometry: f.geometry,
                            tags: RoomTags.suggested(for: f.geometry, after: roomsOnFloor.last),
                            isNew: true,
                            onSave: { tags in save(f, tags) },
                            onDiscard: { controller.finished = nil })
            }
            .interactiveDismissDisabled()
        }
        .alert("Couldn't save the room", isPresented: Binding(get: { saveError != nil }, set: { if !$0 { saveError = nil } })) {
            Button("OK", role: .cancel) {}
        } message: { Text(saveError ?? "") }
    }

    private var header: some View {
        HStack(alignment: .top) {
            VStack(alignment: .leading, spacing: 2) {
                Text(floor.name).font(.headline)
                Text("\(roomsOnFloor.count) room\(roomsOnFloor.count == 1 ? "" : "s") saved on this floor")
                    .font(.caption)
            }
            Spacer()
            CompassBadge(compass: controller.compass)
        }
        .padding(10)
        .background(.ultraThinMaterial, in: RoundedRectangle(cornerRadius: 12))
    }

    private var tips: some View {
        VStack(alignment: .leading, spacing: 6) {
            Text("Scanning tips").font(.subheadline.bold())
            Text("• One room per scan: a classroom, or 30 to 40 ft of hallway that overlaps the last piece a little.")
            Text("• Walk slowly along the walls and point at every wall, door and window.")
            Text("• Start each scan near the door you came in, so it overlaps the room before.")
        }
        .font(.caption)
        .padding(10)
        .background(.ultraThinMaterial, in: RoundedRectangle(cornerRadius: 12))
    }

    @ViewBuilder private var controls: some View {
        switch controller.phase {
        case .ready:
            HStack {
                Button { finishFloor() } label: { Text("Finish floor").frame(maxWidth: .infinity) }
                    .buttonStyle(.bordered)
                Button { controller.startRoom() } label: {
                    Text(roomsOnFloor.isEmpty ? "Scan a room" : "Scan next room").frame(maxWidth: .infinity)
                }
                .buttonStyle(.borderedProminent)
            }
            .controlSize(.large)
        case .scanning:
            Button { controller.finishRoom() } label: { Text("Done with this room").frame(maxWidth: .infinity) }
                .buttonStyle(.borderedProminent)
                .controlSize(.large)
        case .processing:
            HStack(spacing: 8) {
                ProgressView()
                Text("Building the room…")
            }
            .padding(12)
            .background(.ultraThinMaterial, in: Capsule())
        case .failed(let message):
            VStack(spacing: 8) {
                Text("Scan failed: \(message)").font(.caption).multilineTextAlignment(.center)
                Button("Try this room again") { controller.startRoom() }
                    .buttonStyle(.borderedProminent)
            }
            .padding(12)
            .background(.ultraThinMaterial, in: RoundedRectangle(cornerRadius: 12))
        }
    }

    private func save(_ f: FinishedRoom, _ tags: RoomTags) {
        guard let b = store.building(buildingID) else { return }
        let id = UUID().uuidString
        let record = RoomRecord(id: id, floor: floor.id, session: controller.session.id, file: "rooms/\(id).json",
                                number: tags.number, name: tags.name, type: tags.type.rawValue,
                                doors: tags.doors, scannedAt: Date())
        do {
            _ = try store.addRoom(f.room, record: record, session: controller.session, to: b)
            controller.finished = nil
        } catch {
            saveError = error.localizedDescription
        }
    }

    private func finishFloor() {
        // Keep the latest compass readings for this visit if any room was saved in it.
        if var b = store.building(buildingID), b.sessions.contains(where: { $0.id == controller.session.id }) {
            store.upsert(controller.session, in: &b)
            store.save(b)
        }
        dismiss()
    }
}

struct CompassBadge: View {
    @ObservedObject var compass: Compass

    var body: some View {
        VStack(spacing: 2) {
            if let h = compass.heading {
                Image(systemName: "location.north.line.fill")
                    .rotationEffect(.degrees(-h))
                    .font(.title3)
                Text("\(Compass.cardinal(h)) \(Int(h.rounded()))°").font(.caption.monospacedDigit().bold())
                if compass.accuracy < 1 {
                    Text("Wave phone in a figure 8").font(.caption2)
                }
            } else {
                Image(systemName: "location.slash").font(.title3)
                Text("Hold phone upright").font(.caption2)
            }
        }
        .frame(minWidth: 90)
    }
}
