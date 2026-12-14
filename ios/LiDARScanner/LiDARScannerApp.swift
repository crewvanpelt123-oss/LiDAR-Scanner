import SwiftUI

@main
struct LiDARScannerApp: App {
    @StateObject private var store = Store()

    var body: some Scene {
        WindowGroup {
            BuildingListView()
                .environmentObject(store)
        }
    }
}
