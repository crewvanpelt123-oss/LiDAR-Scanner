import RoomPlan
import SwiftUI

struct BuildingListView: View {
    @EnvironmentObject private var store: Store
    @State private var showNew = false
    @State private var toDelete: Building?

    var body: some View {
        NavigationStack {
            List {
                if !RoomCaptureSession.isSupported {
                    Text("This device has no LiDAR scanner, so it can't scan rooms.")
                        .foregroundStyle(.red)
                }
                if store.buildings.isEmpty {
                    Text("No buildings yet. Tap + to start one.").foregroundStyle(.secondary)
                }
                ForEach(store.buildings) { b in
                    NavigationLink(value: b.id) {
                        VStack(alignment: .leading) {
                            Text(b.title).font(.headline)
                            Text("\(b.floors.count) floor\(b.floors.count == 1 ? "" : "s"), \(b.rooms.count) rooms"
                                 + (b.fictional ? ", test site" : ""))
                                .font(.caption).foregroundStyle(.secondary)
                        }
                    }
                    .swipeActions {
                        Button("Delete", role: .destructive) { toDelete = b }
                    }
                }
            }
            .navigationTitle("LiDAR Scanner")
            .navigationDestination(for: String.self) { BuildingDetailView(buildingID: $0) }
            .toolbar {
                Button { showNew = true } label: { Image(systemName: "plus") }
            }
            .sheet(isPresented: $showNew) { NewBuildingView() }
            .confirmationDialog("Delete \(toDelete?.title ?? "")? Its scans are removed from this phone.",
                                isPresented: Binding(get: { toDelete != nil }, set: { if !$0 { toDelete = nil } }),
                                titleVisibility: .visible) {
                Button("Delete", role: .destructive) {
                    if let b = toDelete { store.delete(b) }
                    toDelete = nil
                }
            }
        }
    }
}

struct NewBuildingView: View {
    @EnvironmentObject private var store: Store
    @Environment(\.dismiss) private var dismiss
    @State private var school = ""
    @State private var building = ""
    @State private var floors = 1
    @State private var fictional = true

    var body: some View {
        NavigationStack {
            Form {
                Section("Building") {
                    TextField("School or site name", text: $school)
                    TextField("Building (e.g. Main building)", text: $building)
                    Stepper("Floors: \(floors)", value: $floors, in: 1...8)
                }
                Section {
                    Toggle("Test site", isOn: $fictional)
                } footer: {
                    Text("Leave this on for your house or any practice building. Turn it off only for a real school.")
                }
            }
            .navigationTitle("New building")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) { Button("Cancel") { dismiss() } }
                ToolbarItem(placement: .confirmationAction) {
                    Button("Create") {
                        store.create(school: school.trimmingCharacters(in: .whitespaces),
                                     building: building.trimmingCharacters(in: .whitespaces),
                                     fictional: fictional, floors: floors)
                        dismiss()
                    }
                    .disabled(school.trimmingCharacters(in: .whitespaces).isEmpty)
                }
            }
        }
    }
}

struct BuildingDetailView: View {
    @EnvironmentObject private var store: Store
    let buildingID: String
    @State private var scanningFloor: FloorInfo?
    @State private var editing: RoomRecord?
    @State private var showStairs = false
    @State private var shareURL: URL?
    @State private var exportError: String?

    private var building: Building? { store.building(buildingID) }

    var body: some View {
        Group {
            if let b = building {
                List {
                    ForEach(b.floors) { f in
                        floorSection(f, in: b)
                    }
                    if b.floors.count > 1 {
                        Section {
                            ForEach(b.stairLinks) { link in
                                Text("\(label(link.lower, in: b)) ↕ \(label(link.upper, in: b))")
                            }
                            .onDelete { idx in
                                var nb = b
                                nb.stairLinks.remove(atOffsets: idx)
                                store.save(nb)
                            }
                            Button("Link a stairwell between floors") { showStairs = true }
                        } header: {
                            Text("Stairwells")
                        } footer: {
                            Text("Link each stairwell to the same stairwell on the floor above. The Mac uses these to stack the floors.")
                        }
                    }
                    Section {
                        Button {
                            export(b)
                        } label: {
                            Label("Send to Mac", systemImage: "square.and.arrow.up")
                        }
                        .disabled(b.rooms.isEmpty)
                    } footer: {
                        Text("Makes one .zip with every scan and tag. AirDrop it to your Mac, then run convert.py on it.")
                    }
                }
                .navigationTitle(b.title)
                .toolbar {
                    Button("Add floor") {
                        var nb = b
                        let level = (nb.floors.map(\.level).max() ?? 0) + 1
                        nb.floors.append(FloorInfo(id: "F\(level)", level: level, name: Store.floorName(level)))
                        store.save(nb)
                    }
                }
                .fullScreenCover(item: $scanningFloor) { f in
                    ScanScreen(buildingID: b.id, floor: f)
                }
                .sheet(item: $editing) { r in
                    NavigationStack {
                        if let g = store.geometry(of: r, in: b) {
                            RoomTagView(geometry: g, tags: RoomTags(r), isNew: false,
                                        onSave: { t in
                                            var nr = r
                                            nr.number = t.number
                                            nr.name = t.name
                                            nr.type = t.type.rawValue
                                            nr.doors = t.doors
                                            store.updateRoom(nr, in: b)
                                            editing = nil
                                        },
                                        onDiscard: { editing = nil })
                        } else {
                            Text("This room's scan file is missing.")
                        }
                    }
                }
                .sheet(isPresented: $showStairs) { StairLinkView(building: b) }
                .sheet(item: Binding(get: { shareURL.map(ShareItem.init) }, set: { shareURL = $0?.url })) { item in
                    ActivityView(items: [item.url])
                }
                .alert("Export failed", isPresented: Binding(get: { exportError != nil }, set: { if !$0 { exportError = nil } })) {
                    Button("OK", role: .cancel) {}
                } message: { Text(exportError ?? "") }
            } else {
                Text("Building not found.")
            }
        }
    }

    private func floorSection(_ f: FloorInfo, in b: Building) -> some View {
        Section(f.name) {
            ForEach(b.rooms(on: f.id)) { r in
                Button { editing = r } label: {
                    HStack {
                        VStack(alignment: .leading) {
                            Text(r.label).foregroundStyle(.primary)
                            Text("\(RoomType(rawValue: r.type)?.label ?? r.type), \(r.doors.count) door\(r.doors.count == 1 ? "" : "s")")
                                .font(.caption).foregroundStyle(.secondary)
                        }
                        Spacer()
                        if r.number.isEmpty && r.type != RoomType.corridor.rawValue && r.type != RoomType.stair.rawValue {
                            Image(systemName: "exclamationmark.circle").foregroundStyle(.orange)
                        }
                    }
                }
            }
            .onDelete { idx in
                let rooms = b.rooms(on: f.id)
                for i in idx { store.deleteRoom(rooms[i], in: store.building(b.id) ?? b) }
            }
            Button {
                scanningFloor = f
            } label: {
                Label("Scan rooms on the \(f.name.lowercased())", systemImage: "viewfinder")
            }
        }
    }

    private func label(_ roomID: String, in b: Building) -> String {
        guard let r = b.rooms.first(where: { $0.id == roomID }) else { return "missing room" }
        let floor = b.floors.first { $0.id == r.floor }?.name ?? r.floor
        return "\(r.label) (\(floor))"
    }

    private func export(_ b: Building) {
        do { shareURL = try store.exportZip(b) } catch { exportError = error.localizedDescription }
    }
}

struct StairLinkView: View {
    @EnvironmentObject private var store: Store
    @Environment(\.dismiss) private var dismiss
    let building: Building
    @State private var lower = ""
    @State private var upper = ""

    private func stairs(on level: Int) -> [RoomRecord] {
        guard let f = building.floors.first(where: { $0.level == level }) else { return [] }
        return building.rooms(on: f.id).filter { $0.type == RoomType.stair.rawValue }
    }

    private var lowerFloor: Int? {
        building.rooms.first { $0.id == lower }.flatMap { r in building.floors.first { $0.id == r.floor }?.level }
    }

    var body: some View {
        NavigationStack {
            Form {
                Section {
                    Picker("Lower floor", selection: $lower) {
                        Text("Choose").tag("")
                        ForEach(building.floors.dropLast()) { f in
                            ForEach(stairs(on: f.level)) { r in Text("\(r.label), \(f.name)").tag(r.id) }
                        }
                    }
                    Picker("Floor above", selection: $upper) {
                        Text("Choose").tag("")
                        if let lv = lowerFloor {
                            ForEach(stairs(on: lv + 1)) { r in Text(r.label).tag(r.id) }
                        }
                    }
                    .disabled(lowerFloor == nil)
                } footer: {
                    Text("Only rooms tagged as Stairwell are listed. Tag a room as Stairwell by tapping it in the building's room list.")
                }
            }
            .navigationTitle("Link stairwell")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) { Button("Cancel") { dismiss() } }
                ToolbarItem(placement: .confirmationAction) {
                    Button("Link") {
                        if var b = store.building(building.id) {
                            b.stairLinks.append(StairLink(lower: lower, upper: upper))
                            store.save(b)
                        }
                        dismiss()
                    }
                    .disabled(lower.isEmpty || upper.isEmpty)
                }
            }
        }
    }
}

struct ShareItem: Identifiable {
    let url: URL
    var id: String { url.path }
}

struct ActivityView: UIViewControllerRepresentable {
    let items: [Any]
    func makeUIViewController(context: Context) -> UIActivityViewController {
        UIActivityViewController(activityItems: items, applicationActivities: nil)
    }
    func updateUIViewController(_ vc: UIActivityViewController, context: Context) {}
}
