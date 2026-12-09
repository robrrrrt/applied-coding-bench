# Disk image mount ownership

mount_image(dmg) mounts an updater's downloaded disk image read-only and returns its mount path as a Path. The mount point must be an existing directory named mount immediately beside the downloaded DMG, so the updater owns cleanup. Use the macOS diskutil image attach interface. eject_image(mountpoint) ejects the image and returns only after mounted contents are gone. Propagate command failures. Paths may contain spaces. Tests create a real tiny image and read a marker inside it; do not operate on any image outside the provided temporary directory.

Repair the implementation and add regression tests. Keep the public API and existing supported behavior. No third-party Python packages are required.
