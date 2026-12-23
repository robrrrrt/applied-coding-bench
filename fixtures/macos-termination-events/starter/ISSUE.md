# macOS termination events

The menu-bar app treats Dock Quit as hide/cancel, but currently blocks system logout and shutdown too. Implement QuitPolicy.shouldTerminate(explicit:event:) in Swift. An explicit in-app quit returns true. Otherwise allow only a core quit-application AppleEvent carrying a documented system quit reason (quit-all, shutdown, restart or real logout), supplied as either an attribute or a parameter. Ordinary Dock/AppleScript quit, a missing event, unrelated event classes/IDs and unknown reasons return false. The grader constructs real NSAppleEventDescriptor values with the installed macOS SDK; it does not log out the guest or automate the Dock.

Repair the implementation and add regression tests. Keep the public API and existing supported behavior. Put the policy implementation in `Solution.swift`, which is compiled with a separate test application driver.
