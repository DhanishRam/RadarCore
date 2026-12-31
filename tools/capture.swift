// Optional macOS-only test and export, offline with no screen or camera access.
// swift tools/capture.swift recording.html [frameDirectory clip.gif]
import AppKit
import ImageIO
import JavaScriptCore
import UniformTypeIdentifiers

func fail(_ message: String) -> Never {
    FileHandle.standardError.write(Data(("Replay check failed: " + message + "\n").utf8))
    exit(1)
}

// Exercise the same navigation code as the page, without a browser or a fake DOM.
func checkNavigation(_ page: String) -> Bool {
    func script(_ id: String) -> String {
        guard let begin = page.range(of: "<script id=\"\(id)\""),
              let content = page[begin.upperBound...].firstIndex(of: ">"),
              let end = page[content...].range(of: "</script>") else { fail("Missing \(id)") }
        return String(page[page.index(after: content)..<end.lowerBound])
    }
    guard let js = JSContext() else { fail("JavaScriptCore unavailable") }
    js.exceptionHandler = { _, error in fail(error?.toString() ?? "JavaScript error") }
    js.evaluateScript(script("player"))
    // Parse the view adapter without invoking browser APIs.
    js.evaluateScript("new Function(" + String(decoding: try! JSONEncoder().encode(script("view")), as: UTF8.self) + ")")
    let result = js.evaluateScript("""
    (() => {
        const data = \(script("recording"))
        const player = createPlayer(data)
        const check = (ok, why) => { if (!ok) throw Error(why) }
        const home = data.comparison ? 'comparison' : 'scene'
        if (data.comparison) {
            const {before, after} = data.comparison
            check(player.mode === home, 'Missing interference replay')
            check(player.current.false_tracks === Math.max(...before.map(f => f.false_tracks)),
                  'Expected initial focus on a frame with the most false tracks')
            player.reset()
            check(player.index === 0 && player.delay === 200, 'Comparison reset failed')
            player.play()
            for (let i = 0; i < 40; i++) {
                const pair = player.pair
                check(pair.before.raw === before[i].raw && pair.after.raw === after[i].raw,
                      'Comparison sides fell out of sync')
                check(pair.before.digest === pair.after.digest, 'Input digest mismatch')
                if (i < 39) player.next()
            }
            check(!player.playing, 'Comparison did not stop')
            player.seek(7)
            player.select('scene')
            player.seek(13)
            player.select('comparison')
            check(player.pair.after.raw === after[7].raw, 'Lost paired selection')
            player.select('scene')
            check(player.current.raw === data.frames[13].raw, 'Lost scene selection')
        }
        player.reset()
        player.select('scene')
        check(player.current.raw === data.frames[0].raw, 'Reset failed')
        check(player.delay === 200, 'Expected 50 ms frames at quarter speed')
        player.seek(39)
        check(player.current.raw === data.frames[39].raw, 'Wrong final UART record')
        player.play()
        check(player.index === 0 && player.playing, 'Restart failed')
        for (let i = 1; i < 40; i++) {
            player.next()
            check(player.current.raw === data.frames[i].raw, 'Frame skipped')
        }
        check(!player.playing, 'Did not stop after last frame')
        for (const key of ['truncated','overload','stall']) {
            player.select(key)
            check(player.mode === key && !player.playing, 'Trial selection failed')
            check(player.current.raw === data.faults[key][player.index].raw, 'Wrong event')
            player.seek(0)
            const seen = {rejected:0, dropped:0, watchdog:0}
            for (const event of data.faults[key]) {
                check(player.current.raw === event.raw, 'Missing UART record')
                const name = event.event.toLowerCase().split(' ')[0]
                if (name in seen) seen[name]++
                for (const k in seen) {
                    const field = k === 'watchdog' ? 'watchdogs' : k
                    check(player.counts[k] === (event[field] ?? seen[k]), 'Wrong event count')
                }
                check(player.counts.cancelled === (event.cancelled ?? null), 'Missing cancellations')
                if (event.event === 'Completed' && 'valid' in event) {
                    check(player.eventName(event).includes(event.valid ? 'valid' : 'held'), 'Missing validity')
                }
                player.next()
            }
            player.reset()
            check(player.mode === home && player.index === 0, 'Recording reset failed')
        }
        return data.comparison ? 'paired' : 'scene'
    })()
    """)
    guard let mode = result?.toString(), ["paired", "scene"].contains(mode) else { fail("No JavaScript result") }
    print("JavaScriptCore checks passed")
    return mode == "paired"
}

// Encode measured SVG frames with ImageIO. The first and last frames dwell
// longer so both the initial acquisition and the final solution can be read.
func encode(directory: URL, output: URL, paired: Bool) throws {
    let frames = try FileManager.default.contentsOfDirectory(at: directory, includingPropertiesForKeys: nil)
        .filter { $0.pathExtension == "svg" }.sorted { $0.path < $1.path }
    let mapCount = paired ? 80 : 40
    guard (4...5).contains(frames.count - mapCount) else { fail("Expected \(mapCount) frames and 4 or 5 fault slides") }
    let bytes = NSMutableData()
    guard let movie = CGImageDestinationCreateWithData(bytes, UTType.gif.identifier as CFString,
                                                        frames.count, nil) else { fail("ImageIO unavailable") }
    CGImageDestinationSetProperties(movie, [
        kCGImagePropertyGIFDictionary: [kCGImagePropertyGIFLoopCount: 0]
    ] as CFDictionary)
    for (index, frame) in frames.enumerated() {
        autoreleasepool {
            guard let ns = NSImage(contentsOf: frame),
                  let cg = ns.cgImage(forProposedRect: nil, context: nil, hints: nil),
                  cg.width == 1400 && cg.height == 718 else { fail("Cannot render \(frame.lastPathComponent)") }
            let seconds = index >= mapCount ? 2.6 : index % 40 == 39 ? 1.6 : index % 40 == 0 ? 0.8 : 0.2
            CGImageDestinationAddImage(movie, cg, [
                kCGImagePropertyGIFDictionary: [kCGImagePropertyGIFDelayTime: seconds]
            ] as CFDictionary)
        }
    }
    guard CGImageDestinationFinalize(movie) else { fail("ImageIO failed to encode frames") }
    var encoded = bytes as Data
    // ImageIO sometimes marks animations as GIF87a even with GIF89a graphic
    // control extensions for per-frame delays. Declare the required revision.
    if encoded.starts(with: "GIF87a".utf8) {
        encoded.replaceSubrange(0..<6, with: "GIF89a".utf8)
    }
    guard let readback = CGImageSourceCreateWithData(encoded as CFData, nil),
          CGImageSourceGetCount(readback) == frames.count,
          CGImageSourceCreateImageAtIndex(readback, frames.count-1, nil) != nil
    else { fail("Incomplete GIF") }
    for (index, expected) in [(0, 0.8), (1, 0.2), (39, 1.6), (mapCount-1, 1.6), (mapCount, 2.6)] {
        guard let metadata = CGImageSourceCopyPropertiesAtIndex(readback, index, nil) as? [String: Any],
              let gif = metadata[kCGImagePropertyGIFDictionary as String] as? [String: Any],
              let seconds = gif[kCGImagePropertyGIFDelayTime as String] as? Double,
              abs(seconds - expected) < 0.001 else { fail("Incorrect frame duration") }
    }
    try encoded.write(to: output, options: .atomic)
    print("Exported \(frames.count) frames to \(output.lastPathComponent)")
}

let args = CommandLine.arguments
guard args.count == 2 || args.count == 4 else { fail("Usage: capture.swift replay.html [frameDirectory clip.gif]") }
do {
    let paired = checkNavigation(try String(contentsOfFile: args[1], encoding: .utf8))
    if args.count == 4 {
        try encode(directory: URL(fileURLWithPath: args[2]), output: URL(fileURLWithPath: args[3]), paired: paired)
    }
} catch { fail(error.localizedDescription) }
