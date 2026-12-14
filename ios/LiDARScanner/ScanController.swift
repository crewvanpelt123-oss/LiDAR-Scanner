import ARKit
import RoomPlan
import SwiftUI

/// A finished, processed room waiting to be tagged.
struct FinishedRoom: Identifiable {
    let id = UUID()
    let room: CapturedRoom
    let geometry: RoomGeometry
}

/// Runs RoomPlan for one visit to one floor. Every room scanned during the visit shares one
/// AR session, so all of them land in the same coordinate frame and line up with each other.
final class ScanController: NSObject, ObservableObject, RoomCaptureViewDelegate {
    enum Phase: Equatable {
        case ready, scanning, processing
        case failed(String)
    }

    @Published var phase: Phase = .ready
    @Published var finished: FinishedRoom?

    let compass = Compass()
    let arSession = ARSession()
    private(set) var session: ScanSessionInfo
    private var sampler: Timer?

    lazy var captureView: RoomCaptureView = {
        let v = RoomCaptureView(frame: .zero, arSession: arSession)
        v.delegate = self
        return v
    }()

    init(floorID: String) {
        session = ScanSessionInfo(id: UUID().uuidString, floor: floorID, startedAt: Date(), compass: [])
        super.init()
    }

    // RoomCaptureViewDelegate inherits NSCoding; this controller is never archived.
    required init?(coder: NSCoder) { return nil }
    func encode(with coder: NSCoder) {}

    // MARK: Lifecycle

    func appear() {
        compass.start()
        sampler?.invalidate()
        sampler = Timer.scheduledTimer(withTimeInterval: 1.0, repeats: true) { [weak self] _ in self?.sampleCompass() }
    }

    func disappear() {
        sampler?.invalidate()
        sampler = nil
        compass.stop()
        if phase == .scanning { captureView.captureSession.stop() }
        arSession.pause()
    }

    func startRoom() {
        finished = nil
        phase = .scanning
        captureView.captureSession.run(configuration: RoomCaptureSession.Configuration())
    }

    func finishRoom() {
        phase = .processing
        // Keep the AR session running so the next room shares this one's coordinates.
        captureView.captureSession.stop(pauseARSession: false)
    }

    // MARK: Compass

    /// Pairs the compass heading with the AR camera's direction, once a second.
    private func sampleCompass() {
        guard let h = compass.heading, let cam = arSession.currentFrame?.camera.transform else { return }
        guard session.compass.count < 900 else { return }
        session.compass.append(CompassSample(t: Date().timeIntervalSince1970, heading: h,
                                             accuracy: compass.accuracy, camera: cam.flat))
    }

    // MARK: RoomCaptureViewDelegate

    func captureView(shouldPresent roomDataForProcessing: CapturedRoomData, error: Error?) -> Bool {
        if let error {
            DispatchQueue.main.async { self.phase = .failed(error.localizedDescription) }
            return false
        }
        Task {
            do {
                let room = try await RoomBuilder(options: [.beautifyObjects]).capturedRoom(from: roomDataForProcessing)
                await MainActor.run {
                    self.finished = FinishedRoom(room: room, geometry: RoomGeometry(room))
                    self.phase = .ready
                }
            } catch {
                await MainActor.run { self.phase = .failed(error.localizedDescription) }
            }
        }
        return false   // we show our own tagging screen instead of RoomPlan's result view
    }

    func captureView(didPresent processedResult: CapturedRoom, error: Error?) {}
}

struct CaptureViewContainer: UIViewRepresentable {
    let controller: ScanController
    func makeUIView(context: Context) -> RoomCaptureView { controller.captureView }
    func updateUIView(_ uiView: RoomCaptureView, context: Context) {}
}
