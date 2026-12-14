// Draws the Ganttly app icon and writes it into the macOS and Windows runners.
//
//   swift scripts/make_icon.swift
//
// The icon is drawn in code (CoreGraphics) so every size is rendered sharp,
// and the 16/32 px sizes get a simplified drawing that stays legible.

import AppKit
import CoreGraphics
import Foundation

let root = URL(fileURLWithPath: #filePath).deletingLastPathComponent().deletingLastPathComponent()
let macDir = root.appendingPathComponent("src/macos/Runner/Assets.xcassets/AppIcon.appiconset")
let icoPath = root.appendingPathComponent("src/windows/runner/resources/app_icon.ico")
let previewPath = root.appendingPathComponent("docs/images/icon.png")

func rgb(_ hex: UInt32, _ a: CGFloat = 1) -> CGColor {
  CGColor(srgbRed: CGFloat((hex >> 16) & 0xFF) / 255, green: CGFloat((hex >> 8) & 0xFF) / 255,
          blue: CGFloat(hex & 0xFF) / 255, alpha: a)
}

enum Style { case mac, windows }

/// Renders the icon at `px` square. Drawing uses a 0...1 unit space, origin top-left.
func render(_ px: Int, style: Style) -> CGImage {
  let s = CGFloat(px)
  let ctx = CGContext(data: nil, width: px, height: px, bitsPerComponent: 8, bytesPerRow: 0,
                      space: CGColorSpace(name: CGColorSpace.sRGB)!,
                      bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue)!
  ctx.translateBy(x: 0, y: s)
  ctx.scaleBy(x: s, y: -s)  // unit space, y down
  ctx.interpolationQuality = .high

  let small = px <= 32
  let tiny = px <= 16

  // Tile: macOS follows Apple's grid (824/1024 with room for a shadow);
  // Windows uses nearly the full canvas.
  let inset: CGFloat = style == .mac ? 100.0 / 1024 : (tiny ? 0 : 1.0 / 32)
  let tile = CGRect(x: inset, y: inset, width: 1 - 2 * inset, height: 1 - 2 * inset)
  let radius = tile.width * (style == .mac ? 0.225 : 0.18)
  let tilePath = CGPath(roundedRect: tile, cornerWidth: radius, cornerHeight: radius, transform: nil)

  if style == .mac && !small {
    ctx.saveGState()
    ctx.setShadow(offset: CGSize(width: 0, height: 10.0 / 1024), blur: 20.0 / 1024 * s,
                  color: rgb(0x000000, 0.35))
    ctx.addPath(tilePath); ctx.setFillColor(rgb(0x2A3BB7)); ctx.fillPath()
    ctx.restoreGState()
  }

  // Indigo gradient background (the app's seed colour is #3D5AFE).
  ctx.saveGState()
  ctx.addPath(tilePath); ctx.clip()
  let bg = CGGradient(colorsSpace: CGColorSpace(name: CGColorSpace.sRGB),
                      colors: [rgb(0x6A7DFF), rgb(0x3D5AFE), rgb(0x1E2A9C)] as CFArray,
                      locations: [0, 0.45, 1])!
  ctx.drawLinearGradient(bg, start: CGPoint(x: tile.minX, y: tile.minY),
                         end: CGPoint(x: tile.maxX, y: tile.maxY), options: [])

  func X(_ u: CGFloat) -> CGFloat { tile.minX + u * tile.width }
  func Y(_ u: CGFloat) -> CGFloat { tile.minY + u * tile.height }

  // Faint timeline columns.
  if !small {
    ctx.setStrokeColor(rgb(0xFFFFFF, 0.10)); ctx.setLineWidth(tile.width * 0.008)
    for u in stride(from: CGFloat(0.2), through: 0.8, by: 0.15) {
      ctx.move(to: CGPoint(x: X(u), y: Y(0.12))); ctx.addLine(to: CGPoint(x: X(u), y: Y(0.88)))
    }
    ctx.strokePath()
  }

  // Three cascading task bars: (start, end, row centre, colour).
  let barH: CGFloat = tiny ? 0.2 : (small ? 0.19 : 0.135)
  let bars: [(CGFloat, CGFloat, CGFloat, UInt32)] = tiny
    ? [(0.12, 0.58, 0.22, 0xFFFFFF), (0.34, 0.78, 0.5, 0xFFC94D), (0.52, 0.88, 0.78, 0x5CE1B6)]
    : [(0.15, 0.55, 0.27, 0xFFFFFF), (0.38, 0.74, 0.5, 0xFFC94D), (0.58, 0.85, 0.73, 0x5CE1B6)]

  // Dependency arrows: end of one bar, down to the start of the next.
  if !small {
    ctx.setStrokeColor(rgb(0xFFFFFF, 0.85)); ctx.setLineWidth(tile.width * 0.022)
    ctx.setLineCap(.round); ctx.setLineJoin(.round)
    for i in 0..<(bars.count - 1) {
      let a = bars[i], b = bars[i + 1]
      let x = X(b.0 - 0.06)
      let y0 = Y(a.2 + barH / 2), y1 = Y(b.2)
      ctx.move(to: CGPoint(x: x, y: y0 - tile.height * 0.0))
      ctx.addLine(to: CGPoint(x: x, y: y1))
      ctx.addLine(to: CGPoint(x: X(b.0) - tile.width * 0.035, y: y1))
      ctx.strokePath()
      // arrow head
      let tip = CGPoint(x: X(b.0) - tile.width * 0.008, y: y1)
      let h = tile.width * 0.035
      ctx.move(to: tip)
      ctx.addLine(to: CGPoint(x: tip.x - h, y: tip.y - h * 0.8))
      ctx.addLine(to: CGPoint(x: tip.x - h, y: tip.y + h * 0.8))
      ctx.closePath(); ctx.setFillColor(rgb(0xFFFFFF, 0.85)); ctx.fillPath()
    }
  }

  for (i, b) in bars.enumerated() {
    let r = CGRect(x: X(b.0), y: Y(b.2 - barH / 2), width: X(b.1) - X(b.0), height: tile.height * barH)
    let rr = r.height * (tiny ? 0.25 : 0.32)
    if !small {
      ctx.saveGState()
      ctx.setShadow(offset: CGSize(width: 0, height: tile.width * 0.012), blur: tile.width * 0.03 * s,
                    color: rgb(0x0A1150, 0.35))
      ctx.addPath(CGPath(roundedRect: r, cornerWidth: rr, cornerHeight: rr, transform: nil))
      ctx.setFillColor(rgb(b.3)); ctx.fillPath()
      ctx.restoreGState()
      // Progress fill on the first bar, like a Started task.
      if i == 0 {
        ctx.saveGState()
        ctx.addPath(CGPath(roundedRect: r, cornerWidth: rr, cornerHeight: rr, transform: nil)); ctx.clip()
        ctx.setFillColor(rgb(0xC9D1FF))
        ctx.fill(CGRect(x: r.minX + r.width * 0.62, y: r.minY, width: r.width, height: r.height))
        ctx.restoreGState()
      }
    } else {
      ctx.addPath(CGPath(roundedRect: r, cornerWidth: rr, cornerHeight: rr, transform: nil))
      ctx.setFillColor(rgb(b.3)); ctx.fillPath()
    }
  }

  ctx.restoreGState()

  // Subtle top highlight on the tile edge.
  if !small {
    ctx.addPath(tilePath); ctx.setStrokeColor(rgb(0xFFFFFF, 0.18)); ctx.setLineWidth(tile.width * 0.006)
    ctx.strokePath()
  }
  return ctx.makeImage()!
}

func png(_ img: CGImage) -> Data {
  NSBitmapImageRep(cgImage: img).representation(using: .png, properties: [:])!
}

// macOS app icon set.
for size in [16, 32, 64, 128, 256, 512, 1024] {
  try png(render(size, style: .mac)).write(to: macDir.appendingPathComponent("app_icon_\(size).png"))
}
try png(render(512, style: .mac)).write(to: previewPath)

// Windows .ico with PNG-compressed entries (supported since Vista).
let icoSizes = [16, 24, 32, 48, 64, 128, 256]
let images = icoSizes.map { png(render($0, style: .windows)) }
var ico = Data()
func u16(_ v: Int) { var x = UInt16(v).littleEndian; ico.append(Data(bytes: &x, count: 2)) }
func u32(_ v: Int) { var x = UInt32(v).littleEndian; ico.append(Data(bytes: &x, count: 4)) }
u16(0); u16(1); u16(icoSizes.count)
var offset = 6 + 16 * icoSizes.count
for (size, data) in zip(icoSizes, images) {
  ico.append(UInt8(size >= 256 ? 0 : size)); ico.append(UInt8(size >= 256 ? 0 : size))
  ico.append(0); ico.append(0); u16(1); u16(32); u32(data.count); u32(offset)
  offset += data.count
}
for d in images { ico.append(d) }
try ico.write(to: icoPath)
print("Wrote \(macDir.path), \(icoPath.path), \(previewPath.path)")
