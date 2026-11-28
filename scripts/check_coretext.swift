import Foundation
import CoreText

let directory = URL(fileURLWithPath: CommandLine.arguments[1], isDirectory: true)
let files = try FileManager.default.contentsOfDirectory(at: directory, includingPropertiesForKeys: nil).filter { $0.pathExtension == "ttf" }.sorted { $0.lastPathComponent < $1.lastPathComponent }
var results = [[String: Any]]()
for file in files {
    var error: Unmanaged<CFError>?
    guard CTFontManagerRegisterFontsForURL(file as CFURL, .process, &error) else {
        fatalError("Process-only registration failed: \(file.lastPathComponent): \(String(describing: error?.takeRetainedValue()))")
    }
    guard let descriptors = CTFontManagerCreateFontDescriptorsFromURL(file as CFURL) as? [CTFontDescriptor], let descriptor = descriptors.first else {
        fatalError("No font descriptor: \(file.lastPathComponent)")
    }
    let font = CTFontCreateWithFontDescriptor(descriptor, 1000, nil)
    let family = CTFontCopyFamilyName(font) as String
    let postscript = CTFontCopyPostScriptName(font) as String
    let expectedFamily = file.lastPathComponent.contains("Mono") ? "Hampe Mono" : "Hampe Sans"
    precondition(family == expectedFamily, "Wrong CoreText family: \(family)")
    precondition(postscript == file.deletingPathExtension().lastPathComponent, "Wrong PostScript name")
    let text = Array("Hampe 中文0123456789，。！？".utf16)
    var glyphs = [CGGlyph](repeating: 0, count: text.count)
    precondition(CTFontGetGlyphsForCharacters(font, text, &glyphs, text.count), "CoreText missing glyphs")
    precondition(glyphs.allSatisfy { $0 != 0 }, "CoreText returned .notdef")
    let gridText = Array("AB中文".utf16)
    var gridGlyphs = [CGGlyph](repeating: 0, count: gridText.count)
    _ = CTFontGetGlyphsForCharacters(font, gridText, &gridGlyphs, gridText.count)
    var advances = [CGSize](repeating: .zero, count: gridText.count)
    _ = CTFontGetAdvancesForGlyphs(font, .horizontal, gridGlyphs, &advances, gridGlyphs.count)
    if expectedFamily == "Hampe Mono" {
        precondition(advances.map { $0.width } == [600, 600, 1200, 1200], "CoreText grid mismatch")
    }
    let style = CTFontCopyName(font, kCTFontStyleNameKey) as String? ?? ""
    var ligatureChecks = [[String: Any]]()
    if expectedFamily == "Hampe Mono" {
        let code = "x != y === z -> q"
        for language in ["en", "zh-Hans", "zh-Hant"] {
            var widths = [Double]()
            var counts = [Int]()
            for enabled in [false, true] {
                let attributes: [NSAttributedString.Key: Any] = [
                    NSAttributedString.Key(kCTFontAttributeName as String): font,
                    NSAttributedString.Key(kCTLanguageAttributeName as String): language,
                    NSAttributedString.Key(kCTLigatureAttributeName as String): enabled ? 1 : 0,
                ]
                let attributed = NSAttributedString(string: code, attributes: attributes)
                let line = CTLineCreateWithAttributedString(attributed)
                let width = CTLineGetTypographicBounds(line, nil, nil, nil)
                let runs = CTLineGetGlyphRuns(line) as! [CTRun]
                widths.append(width)
                counts.append(runs.reduce(0) { $0 + CTRunGetGlyphCount($1) })
            }
            precondition(abs(widths[0] - widths[1]) < 0.001, "CoreText ligature width mismatch: \(language)")
            precondition(counts[1] < counts[0], "CoreText failed to apply ligatures: \(language)")
            ligatureChecks.append(["language": language, "offGlyphs": counts[0], "onGlyphs": counts[1], "offWidth": widths[0], "onWidth": widths[1], "passed": true])
        }
    }
    results.append(["file": file.lastPathComponent, "family": family, "style": style, "postscriptName": postscript, "sampleGlyphs": glyphs.count, "gridAdvancesAt1000pt": advances.map { $0.width }, "ligatureLanguageChecks": ligatureChecks, "registeredOnlyInProcess": true, "passed": true])
}
precondition(files.count == 6, "Expected all six font faces")
let data = try JSONSerialization.data(withJSONObject: results, options: [.prettyPrinted, .sortedKeys])
print(String(data: data, encoding: .utf8)!)
