// SPDX-License-Identifier: GPL-3.0-only
// Copyright (c) 2026 Goran Ristic and contributors
//
//  RuheAnsicht.swift
//  Ruhemodus (Stufe H) – Entwürfe „Ruhe" und „RuheNotes".
//
//  Läuft Musik und gab es einige Minuten keine Eingabe, zeigt die App das
//  Cover im Vollbild auf einer gedeckten Farbe aus dem Cover, wahlweise mit
//  wechselnden Liner-Notes-Tafeln. Kein Visualizer.
//
//  Eigenes Fenster über allem: Ein Overlay in der Hauptansicht läge unter
//  offenen Vollbildern (Albumtext) und Sheets. Im Ruhefenster hat genau eine
//  unsichtbare Fläche den Fokus; sie beendet den Ruhemodus bei jeder Taste,
//  ohne dass dahinter etwas ausgelöst wird. Play/Pause bleibt Play/Pause.
//
//  Einbrennschutz: Der Inhalt wandert langsam um bis zu ±40 pt; bei Pause
//  wird nach der eingestellten Zeit auf Schwarz abgedunkelt.
//

import Combine
import SwiftUI
import UIKit
import UIKit.UIGestureRecognizerSubclass
import CoreImage

// MARK: - Fenster und Eingabe

@MainActor
final class RuheSteuerung {
    static let shared = RuheSteuerung()
    private var fenster: UIWindow?
    private weak var hauptfenster: UIWindow?
    private var abo: AnyCancellable?

    /// Einmal nach dem Start: Eingabewächter am Hauptfenster, Ruhefenster
    /// folgt `zustand.ruheAktiv`.
    func einrichten(_ zustand: Zustand) {
        guard abo == nil,
              let szene = UIApplication.shared.connectedScenes.compactMap({ $0 as? UIWindowScene }).first,
              let haupt = szene.windows.first(where: \.isKeyWindow) ?? szene.windows.first
        else { return }
        hauptfenster = haupt
        let w = EingabeWaechter { [weak zustand] in zustand?.eingabe() }
        haupt.addGestureRecognizer(w)

        abo = zustand.$ruheAktiv.removeDuplicates().sink { [weak self, weak zustand] an in
            guard let self, let zustand else { return }
            an ? self.zeigen(zustand, szene) : self.verbergen()
        }
    }

    private func zeigen(_ zustand: Zustand, _ szene: UIWindowScene) {
        let w = fenster ?? UIWindow(windowScene: szene)
        w.windowLevel = .normal + 1
        w.rootViewController = UIHostingController(rootView: RuheAnsicht().environmentObject(zustand))
        w.rootViewController?.view.backgroundColor = .black
        w.alpha = 0
        w.makeKeyAndVisible()
        UIView.animate(withDuration: 0.8) { w.alpha = 1 }
        fenster = w
    }

    private func verbergen() {
        guard let w = fenster else { return }
        UIView.animate(withDuration: 0.3, animations: { w.alpha = 0 }) { _ in
            w.isHidden = true
            w.rootViewController = nil
        }
        hauptfenster?.makeKey()
    }
}

/// Bemerkt jede Taste und jede Berührung der Touch-Fläche, ohne selbst
/// etwas zu erkennen: Er schlägt sofort fehl, die Eingabe geht unverändert
/// an Fokus-Engine und Ansichten weiter.
final class EingabeWaechter: UIGestureRecognizer, UIGestureRecognizerDelegate {
    private let melden: () -> Void

    init(melden: @escaping () -> Void) {
        self.melden = melden
        super.init(target: nil, action: nil)
        cancelsTouchesInView = false
        delaysTouchesBegan = false
        delaysTouchesEnded = false
        allowedTouchTypes = [NSNumber(value: UITouch.TouchType.indirect.rawValue)]
        delegate = self
    }

    override func pressesBegan(_ presses: Set<UIPress>, with event: UIPressesEvent) {
        melden()
        state = .failed
    }

    override func touchesBegan(_ touches: Set<UITouch>, with event: UIEvent) {
        melden()
        state = .failed
    }

    func gestureRecognizer(_ g: UIGestureRecognizer,
                           shouldRecognizeSimultaneouslyWith o: UIGestureRecognizer) -> Bool { true }
}

// MARK: - Ansicht

struct RuheAnsicht: View {
    @EnvironmentObject var zustand: Zustand
    @AppStorage(Einstellungen.ruheModusSchluessel) private var modus = "notes"
    @State private var grund = Color(red: 0.165, green: 0.133, blue: 0.078)
    @State private var tafel = 0
    @FocusState private var fokus: Bool

    private let hell = Color(red: 0.965, green: 0.937, blue: 0.882)     // #f6efe1
    private let leise = Color(red: 0.796, green: 0.741, blue: 0.620)    // #cbbd9e

    private var inhalt: Jetzt { zustand.jetzt }
    private var tafeln: [RuheTafel] { modus == "notes" ? zustand.ruheTafeln : [] }
    private var mitNotes: Bool { !tafeln.isEmpty }

    var body: some View {
        ZStack {
            grund.ignoresSafeArea()

            HStack(alignment: .center, spacing: 96) {
                CoverBild(url: coverAdresse, kante: mitNotes ? 640 : 760, ecke: 16, platzhalter: inhalt.album)
                    .shadow(color: .black.opacity(0.45), radius: 50, y: 40)
                    .id(coverAdresse?.absoluteString ?? "")
                    .transition(.opacity)
                VStack(alignment: .leading, spacing: mitNotes ? 14 : 18) {
                    Text(inhalt.titel ?? "—")
                        .font(Schrift.titel(mitNotes ? 64 : 84, .bold)).foregroundStyle(hell)
                        .lineLimit(2).minimumScaleFactor(0.6)
                    if let a = inhalt.artist, !a.isEmpty {
                        Text(a).font(Schrift.text(mitNotes ? 32 : 38, .semibold)).foregroundStyle(hell).lineLimit(1)
                    }
                    if let z = albumZeile {
                        Text(z).font(Schrift.text(mitNotes ? 26 : 30)).foregroundStyle(leise).lineLimit(1)
                    }
                    if mitNotes {
                        tafelKarte(tafeln[tafel % tafeln.count])
                            .id(tafel % tafeln.count)
                            .transition(.opacity)
                            .padding(.top, 44)
                        punkte.padding(.top, 6)
                    }
                    fortschritt.padding(.top, mitNotes ? 36 : 40)
                }
                .frame(maxWidth: .infinity, alignment: .leading)
            }
            .padding(.horizontal, mitNotes ? 140 : 160)
            .animation(.easeInOut(duration: 1), value: coverAdresse)
            .modifier(Wandern())

            // Abdunkeln bei Pause (Einbrennschutz).
            Color.black.opacity(zustand.abgedunkelt ? 1 : 0)
                .ignoresSafeArea()
                .animation(.easeInOut(duration: 2), value: zustand.abgedunkelt)

            // Die einzige fokussierbare Fläche: fängt jede Taste ab.
            Button { zustand.eingabe() } label: { Color.clear.frame(maxWidth: .infinity, maxHeight: .infinity) }
                .buttonStyle(UnsichtbarStil())
                .focused($fokus)
                .onMoveCommand { _ in zustand.eingabe() }
                .onExitCommand { zustand.eingabe() }
                .onPlayPauseCommand { zustand.umschalten() }
        }
        .onAppear { fokus = true }
        .task(id: coverAdresse) { await farbeAusCover() }
        .task(id: tafeln) { await tafelnWechseln() }
    }

    // MARK: Teile

    private func tafelKarte(_ t: RuheTafel) -> some View {
        VStack(alignment: .leading, spacing: 14) {
            if let k = t.kopf, !k.isEmpty {
                Text(k.uppercased()).font(Schrift.text(20, .semibold)).tracking(2.4).foregroundStyle(leise)
            }
            if let n = t.titel, !n.isEmpty {
                Text(n).font(Schrift.titel(52, .semibold)).foregroundStyle(hell).lineLimit(1).minimumScaleFactor(0.6)
            }
            if let s = t.text, !s.isEmpty {
                Text(t.art == "text" ? String(localized: "“\(s)”") : s)
                    .font(t.art == "text" ? Schrift.titel(30) : Schrift.text(26))
                    .foregroundStyle(Color(red: 0.886, green: 0.839, blue: 0.741))
                    .lineSpacing(6).lineLimit(5)
                    .fixedSize(horizontal: false, vertical: true)
            }
            if let h = t.herkunft, !h.isEmpty {
                Text(h).font(Schrift.text(18)).foregroundStyle(leise)
            }
        }
        .padding(.horizontal, 40).padding(.vertical, 36)
        .frame(maxWidth: 860, alignment: .leading)
        .background(RoundedRectangle(cornerRadius: 16).fill(hell.opacity(0.08)))
        .overlay(RoundedRectangle(cornerRadius: 16).stroke(hell.opacity(0.16), lineWidth: 1))
    }

    private var punkte: some View {
        HStack(spacing: 12) {
            ForEach(Array(tafeln.indices), id: \.self) { i in
                Capsule().fill(i == tafel % tafeln.count ? hell : hell.opacity(0.3))
                    .frame(width: i == tafel % tafeln.count ? 28 : 10, height: 10)
            }
        }
        .accessibilityLabel("Panel \(tafel % max(tafeln.count, 1) + 1) of \(tafeln.count)")
    }

    private var fortschritt: some View {
        let dauer = inhalt.zeit?.dauerS ?? 0
        let anteil = dauer > 0 ? min(max(zustand.position / dauer, 0), 1) : 0
        return VStack(spacing: 10) {
            GeometryReader { g in
                ZStack(alignment: .leading) {
                    Capsule().fill(hell.opacity(0.22))
                    Capsule().fill(hell).frame(width: g.size.width * anteil)
                }
            }
            .frame(height: 6)
            HStack {
                Text(Self.zeit(zustand.position))
                Spacer()
                Text(dauer > 0 ? Self.zeit(dauer) : "")
            }
            .font(Schrift.text(22).monospacedDigit()).foregroundStyle(leise)
        }
        .frame(width: 640)
    }

    private var albumZeile: String? {
        let jahr = inhalt.jahr.map { String($0.prefix(4)) }.flatMap { $0.isEmpty ? nil : $0 }
        let teile = [inhalt.album, jahr].compactMap { $0 }.filter { !$0.isEmpty }
        return teile.isEmpty ? nil : teile.joined(separator: " · ")
    }

    private var coverAdresse: URL? {
        if let id = inhalt.albumId { return zustand.cover(id) }
        if let extern = inhalt.coverExtern,
           let kodiert = extern.addingPercentEncoding(withAllowedCharacters: .urlQueryAllowed) {
            return URL(string: "\(zustand.basis.absoluteString)/api/cover-extern?url=\(kodiert)")
        }
        return nil
    }

    private static func zeit(_ s: Double) -> String {
        let n = Int(max(0, s))
        return String(format: "%d:%02d", n / 60, n % 60)
    }

    // MARK: Abläufe

    private func tafelnWechseln() async {
        tafel = 0
        guard tafeln.count > 1 else { return }
        while !Task.isCancelled {
            try? await Task.sleep(nanoseconds: 25_000_000_000)
            if Task.isCancelled { return }
            withAnimation(.easeInOut(duration: 1)) { tafel += 1 }
        }
    }

    /// Gedeckte, dunkle Hauptfarbe des Covers (Durchschnitt, Sättigung
    /// und Helligkeit begrenzt), weich überblendet.
    private func farbeAusCover() async {
        guard let url = coverAdresse,
              let (daten, _) = try? await URLSession.shared.data(from: url),
              let farbe = Self.gedeckt(daten) else { return }
        withAnimation(.easeInOut(duration: 1)) { grund = farbe }
    }

    nonisolated static func gedeckt(_ daten: Data) -> Color? {
        guard let bild = CIImage(data: daten),
              let filter = CIFilter(name: "CIAreaAverage",
                                    parameters: [kCIInputImageKey: bild,
                                                 kCIInputExtentKey: CIVector(cgRect: bild.extent)]),
              let aus = filter.outputImage else { return nil }
        var px = [UInt8](repeating: 0, count: 4)
        CIContext(options: [.workingColorSpace: NSNull()])
            .render(aus, toBitmap: &px, rowBytes: 4, bounds: CGRect(x: 0, y: 0, width: 1, height: 1),
                    format: .RGBA8, colorSpace: nil)
        var h: CGFloat = 0, s: CGFloat = 0, b: CGFloat = 0, a: CGFloat = 0
        UIColor(red: CGFloat(px[0]) / 255, green: CGFloat(px[1]) / 255, blue: CGFloat(px[2]) / 255, alpha: 1)
            .getHue(&h, saturation: &s, brightness: &b, alpha: &a)
        return Color(hue: Double(h), saturation: Double(min(s * 0.9, 0.5)), brightness: 0.17)
    }
}

/// Einbrennschutz: Der ganze Inhalt wandert auf einer Lissajous-Bahn um bis
/// zu ±40 pt (Perioden 7 und 11 Minuten). Aus der Uhrzeit berechnet statt
/// animiert: Eine laufende Animation erfasst neu eingeblendete Tafeln nicht,
/// sie stünden sonst versetzt zum übrigen Inhalt.
private struct Wandern: ViewModifier {
    func body(content: Content) -> some View {
        TimelineView(.periodic(from: .now, by: 0.5)) { k in
            let t = k.date.timeIntervalSinceReferenceDate
            content.offset(x: 40 * sin(2 * .pi * t / 420), y: 40 * sin(2 * .pi * t / 660))
        }
    }
}

/// Knopf ohne jede Darstellung (auch kein Fokus-Effekt).
private struct UnsichtbarStil: ButtonStyle {
    func makeBody(configuration: Configuration) -> some View { configuration.label.contentShape(Rectangle()) }
}
