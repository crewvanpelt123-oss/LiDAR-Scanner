import CoreMotion
import Foundation

/// Live compass heading for the direction the back camera faces, while the phone is held
/// upright to scan. Uses Core Motion's magnetic-north frame, so it needs no location permission.
final class Compass: ObservableObject {
    @Published private(set) var heading: Double?      // degrees clockwise from magnetic north
    @Published private(set) var accuracy: Int = -1    // -1 uncalibrated, 0 low, 1 medium, 2 high

    private let motion = CMMotionManager()

    var isAvailable: Bool {
        motion.isDeviceMotionAvailable &&
            CMMotionManager.availableAttitudeReferenceFrames().contains(.xMagneticNorthZVertical)
    }

    func start() {
        guard isAvailable, !motion.isDeviceMotionActive else { return }
        motion.deviceMotionUpdateInterval = 0.1
        motion.startDeviceMotionUpdates(using: .xMagneticNorthZVertical, to: .main) { [weak self] m, _ in
            guard let self, let m else { return }
            // The rotation matrix's third row is the phone's z axis (out of the screen) in the
            // reference frame, where x is magnetic north, y is west and z is up. The back camera
            // looks the opposite way, so its north part is -m31 and its east part is +m32.
            let r = m.attitude.rotationMatrix
            let north = -r.m31
            let east = r.m32
            guard hypot(north, east) > 0.3 else { return }   // phone flat: no useful heading
            var h = atan2(east, north) * 180 / .pi
            if h < 0 { h += 360 }
            self.heading = h
            self.accuracy = Int(m.magneticField.accuracy.rawValue)
        }
    }

    func stop() { motion.stopDeviceMotionUpdates() }

    static func cardinal(_ h: Double) -> String {
        let names = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"]
        return names[Int((h + 22.5).truncatingRemainder(dividingBy: 360) / 45)]
    }
}
