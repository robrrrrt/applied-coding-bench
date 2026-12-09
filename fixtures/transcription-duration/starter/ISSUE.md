# Transcription duration

transcription(path, backend) calls backend(path) and returns its text with a duration in seconds. Duration means audio length, not backend execution time. The supported input is uncompressed PCM WAV, with arbitrary positive sample rate, channel count and sample width. Use the actual frame count; multichannel samples are not extra duration. Preserve text, including an empty transcript. A zero-frame WAV has duration 0.

Repair the implementation and add regression tests. Keep the public API and existing supported behavior. No third-party Python packages are required.
