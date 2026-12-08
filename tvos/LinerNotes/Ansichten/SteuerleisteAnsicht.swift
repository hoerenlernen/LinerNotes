// SPDX-License-Identifier: GPL-3.0-only
// Copyright (c) 2026 Goran Ristic and contributors
//
//  SteuerleisteAnsicht.swift
//  Mini-Steuerleiste – Entwurf „Steuerleiste".
//
//  Auf allen Seiten außer „Es läuft“ (dort gibt es die volle Bedienung)
//  unten, solange etwas läuft oder pausiert. Sie sitzt als Einzug am
//  unteren Rand (safeAreaInset): Listen scrollen über ihr zu Ende, und erst
//  von der untersten Reihe führt ein Wisch nach unten in die Leiste; nach
//  oben geht es zurück zur Seite. Links/Rechts wandern innerhalb der Leiste.
//
//  Lautstärke in Einzelschritten über den Server (SetVolume, Schrittweite
//  und Gerätelimit prüft der Server). Fortschritt aus dem NOTIFY-Zustand.
//

import SwiftUI

extension View {
    /// Hängt die Mini-Steuerleiste unten an (nur wenn etwas läuft und die
    /// Steuerung an ist).
    func steuerleiste() -> some View { modifier(SteuerleistenEinzug()) }
}

/// Ist die Leiste sichtbar? Seiten mit fester Höhe (Buchstabenindex)
/// rücken dann enger zusammen.
private struct SteuerleisteDaSchluessel: EnvironmentKey { static let defaultValue = false }
extension EnvironmentValues {
    var steuerleisteDa: Bool {
        get { self[SteuerleisteDaSchluessel.self] }
        set { self[SteuerleisteDaSchluessel.self] = newValue }
    }
}

private struct SteuerleistenEinzug: ViewModifier {
    @EnvironmentObject var zustand: Zustand

    /// Vorerst aus (TV-Test 08.12.: so nicht nutzbar). Code bleibt für die
    /// Überarbeitung; `true` schaltet die Leiste wieder ein.
    static let an = false

    private var sichtbar: Bool { Self.an && zustand.steuerungAn && !zustand.jetzt.gestoppt }

    func body(content: Content) -> some View {
        content
            .environment(\.steuerleisteDa, sichtbar)
            .safeAreaInset(edge: .bottom, spacing: 0) {
                if sichtbar {
                    SteuerleisteAnsicht()
                        .padding(.horizontal, 60).padding(.bottom, 40).padding(.top, 12)
                        // Fläche bis zum Rand: Listen scheinen unter der Leiste nicht durch.
                        .background(Farben.grund.ignoresSafeArea(edges: .bottom))
                        .transition(.move(edge: .bottom).combined(with: .opacity))
                }
            }
            .animation(.easeInOut(duration: 0.3), value: sichtbar)
    }
}

struct SteuerleisteAnsicht: View {
    @EnvironmentObject var zustand: Zustand

    private var inhalt: Jetzt { zustand.jetzt }

    var body: some View {
        HStack(spacing: 28) {
            CoverBild(url: coverAdresse, kante: 92, ecke: 10)

            VStack(alignment: .leading, spacing: 6) {
                Text(inhalt.titel ?? "—")
                    .font(Schrift.text(28, .semibold)).foregroundStyle(Farben.titel).lineLimit(1)
                Text([inhalt.artist, inhalt.album].compactMap { $0 }.filter { !$0.isEmpty }.joined(separator: " · "))
                    .font(Schrift.text(22)).foregroundStyle(Farben.leise).lineLimit(1)
                fortschritt.padding(.top, 6)
            }
            .frame(width: 520, alignment: .leading)

            HStack(spacing: 22) {
                knopf("backward.end.fill", String(localized: "Previous"), gedaempft: !zustand.kannZurueck) { zustand.zurueck() }
                Button { zustand.umschalten() } label: {
                    Image(systemName: inhalt.spieltAb ? "pause.fill" : "play.fill").font(.system(size: 38))
                }
                .buttonStyle(ZeichenStil(haupt: true, kante: 100))
                .accessibilityLabel(inhalt.spieltAb ? String(localized: "Pause") : String(localized: "Play"))
                knopf("forward.end.fill", String(localized: "Next"), gedaempft: !zustand.kannWeiter) { zustand.weiter() }
            }
            .frame(maxWidth: .infinity)

            HStack(spacing: 16) {
                knopf("minus", String(localized: "Volume Down")) { zustand.leiser() }
                VStack(spacing: 2) {
                    Text(lautstaerkeText).font(Schrift.text(36, .bold).monospacedDigit())
                        .foregroundStyle(stumm ? Farben.orange : Farben.titel)
                    Text("Volume").font(Schrift.text(18)).foregroundStyle(Farben.leise)
                }
                .frame(width: 110)
                .accessibilityElement(children: .combine)
                knopf("plus", String(localized: "Volume Up")) { zustand.lauter() }
            }

            if let raum = zustand.raum {
                Rectangle().fill(Farben.linie).frame(width: 1, height: 80)
                VStack(alignment: .leading, spacing: 4) {
                    Text("Plays On").font(Schrift.text(18)).foregroundStyle(Farben.leise)
                    Text(raum).font(Schrift.text(24, .semibold)).foregroundStyle(Farben.titel).lineLimit(1)
                }
                .fixedSize()
            }
        }
        .padding(.horizontal, 36)
        .frame(height: 140)
        .background(RoundedRectangle(cornerRadius: 28).fill(Farben.blatt2))
        .overlay(RoundedRectangle(cornerRadius: 28).stroke(Farben.linie, lineWidth: 1))
        .shadow(color: Farben.schatten.opacity(0.10), radius: 20, y: 12)
        .focusSection()
    }

    private func knopf(_ name: String, _ beschreibung: String, gedaempft: Bool = false,
                       tun: @escaping () -> Void) -> some View {
        Button(action: tun) {
            Image(systemName: name).font(.system(size: 32)).opacity(gedaempft ? 0.4 : 1)
        }
        .buttonStyle(ZeichenStil(kante: 84))
        .accessibilityLabel(beschreibung)
    }

    private var fortschritt: some View {
        let dauer = inhalt.zeit?.dauerS ?? 0
        let anteil = dauer > 0 ? min(max(zustand.position / dauer, 0), 1) : 0
        return GeometryReader { g in
            ZStack(alignment: .leading) {
                Capsule().fill(Farben.linie)
                Capsule().fill(Farben.akzent).frame(width: g.size.width * anteil)
            }
        }
        .frame(height: 4)
    }

    private var stumm: Bool { zustand.lautstaerke?.stumm ?? false }

    private var lautstaerkeText: String {
        guard let l = zustand.lautstaerke else { return "—" }
        if l.stumm ?? false { return "stumm" }
        return "\(l.wert ?? 0)"
    }

    private var coverAdresse: URL? {
        if let id = inhalt.albumId { return zustand.cover(id, groesse: 200) }
        if let extern = inhalt.coverExtern,
           let kodiert = extern.addingPercentEncoding(withAllowedCharacters: .urlQueryAllowed) {
            return URL(string: "\(zustand.basis.absoluteString)/api/cover-extern?url=\(kodiert)")
        }
        return nil
    }
}
