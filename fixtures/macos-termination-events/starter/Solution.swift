import AppKit
import Carbon
enum QuitPolicy {
    static func shouldTerminate(explicit: Bool, event: NSAppleEventDescriptor?) -> Bool {
        return explicit
    }
}
