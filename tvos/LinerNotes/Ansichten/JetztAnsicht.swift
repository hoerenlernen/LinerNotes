// SPDX-License-Identifier: GPL-3.0-only
// Copyright (c) 2026 Goran Ristic and contributors
//
//  JetztAnsicht.swift
//  Es läuft – nach dem Entwurf „Jetzt" (Design-LinerNotes).
//
//  Links das Cover, darunter Transport und Lautstärke. Rechts Album,
//  Künstler (führt zur Künstlerseite), Zustand und Quelle, der laufende
//  Titel groß, Fortschritt, Format, Bitperfekt, Album-DR. Darunter die
//  Wege: Titel (Trackliste), Zum Album, Albumtext.
//
//  „Mehr wie das" (Radio) erscheint erst mit Phase 3 – ein Knopf ohne
//  Funktion wäre schlechter als keiner.
//
//  KEINE Wischgesten für Titelwechsel: `onMoveCommand` fängt jede
//  Richtungsbewegung ab, auch die, mit der man nur den Fokus verschiebt.
//

import SwiftUI

struct JetztAnsicht: View {
    @EnvironmentObject var zustand: Zustand
    @State private var texteOffen = false
    @State private var titelOffen = false

    private var inhalt: Jetzt { zustand.jetzt }

    var body: some View {
        Group {
            if inhalt.gestoppt && inhalt.zuletzt == nil {
                ruheBild
            } else {
                kopf
            }
        }
        .padding(.horizontal, 96)
        .padding(.top, 20)
        .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
        .background(Farben.grund)
        .overlay(alignment: .bottom) { hoerLeiste }
        .fullScreenCover(isPresented: $texteOffen) {
            TexteAnsicht().environmentObject(zustand).wiedergabeTaste(zustand)
        }
        .sheet(isPresented: $titelOffen) {
            TracklisteAnsicht().environmentObject(zustand).wiedergabeTaste(zustand)
        }
    }

    // MARK: Hören lernen

    @ViewBuilder
    private var hoerLeiste: some View {
        if let hl = inhalt.hoerenlernen, let h = hl.hinweis, let text = h.text, !text.isEmpty {
            HStack(alignment: .center, spacing: 22) {
                Circle()
                    .trim(from: 0, to: h.anteil ?? 1)
                    .stroke(Farben.akzent, style: StrokeStyle(lineWidth: 5, lineCap: .round))
                    .rotationEffect(.degrees(-90))
                    .frame(width: 34, height: 34)
                VStack(alignment: .leading, spacing: 6) {
                    Text(text)
                        .font(Schrift.text(32))
                        .foregroundStyle(Farben.titel)
                        .lineLimit(2).minimumScaleFactor(0.8)
                    if let instr = h.instrumente, !instr.isEmpty {
                        Text(instr.joined(separator: " · "))
                            .font(Schrift.text(22))
                            .foregroundStyle(Farben.leise)
                    }
                }
                Spacer(minLength: 0)
            }
            .padding(.horizontal, 60).padding(.vertical, 24)
            .background(Farben.blatt)
            .overlay(alignment: .top) { Rectangle().fill(Farben.linie).frame(height: 2) }
            .transition(.opacity)
            .animation(.easeInOut(duration: 0.7), value: h.id)
            .accessibilityLabel(Text(text))
        }
    }

    // MARK: Ruhe

    private var ruheBild: some View {
        VStack(alignment: .leading, spacing: 20) {
            Text("Nichts läuft.")
                .font(Schrift.titel(64, .bold))
                .foregroundStyle(Farben.titel)
            if let quelle = inhalt.quelle?.name {
                Text("Quelle: \(quelle)")
                    .font(Schrift.text(30))
                    .foregroundStyle(Farben.leise)
            }
        }
        .padding(.top, 120)
    }

    // MARK: Kopf

    private var kopf: some View {
        HStack(alignment: .top, spacing: 80) {
            VStack(spacing: 28) {
                CoverBild(url: coverAdresse, kante: 640, ecke: 14, platzhalter: anzeigeAlbum)
                    .shadow(color: Farben.schatten.opacity(0.18), radius: 30, y: 30)
                if zustand.steuerungAn {
                    bedienung.frame(width: 640)
                }
            }
            .focusSection()

            VStack(alignment: .leading, spacing: 16) {
                Text(anzeigeAlbum)
                    .font(Schrift.titel(44))
                    .foregroundStyle(Farben.titel)
                    .lineLimit(2).minimumScaleFactor(0.6)

                kuenstlerVerweis

                if let zeile = mitwirkendenZeile {
                    Text(zeile)
                        .font(Schrift.text(24))
                        .foregroundStyle(Farben.leise)
                        .lineLimit(1)
                }

                HStack(spacing: 14) {
                    Plakette(text: zustandsWort, art: .flaeche)
                    if let quelle = inhalt.quelle?.name {
                        Plakette(text: "Quelle: \(quelle)", art: .flaeche)
                    }
                }
                .padding(.top, 10)

                if let werk = werkDesLaufenden {
                    Text(werk)
                        .font(Schrift.text(28, .medium))
                        .foregroundStyle(Farben.akzentText)
                        .lineLimit(2)
                }

                Text(satzDesLaufenden)
                    .font(Schrift.titel(84, .bold))
                    .foregroundStyle(Farben.titel)
                    .lineLimit(2).minimumScaleFactor(0.5)

                if let unterzeile {
                    Text(unterzeile)
                        .font(Schrift.text(26))
                        .foregroundStyle(Farben.leise)
                        .lineLimit(1)
                }

                Fortschritt(position: zustand.position, dauer: inhalt.zeit?.dauerS)
                    .padding(.top, 6)

                plaketten

                wege.padding(.top, 14)

                Spacer(minLength: 0)
            }
            .frame(maxWidth: .infinity, alignment: .leading)
            .focusSection()
        }
    }

    @ViewBuilder
    private var kuenstlerVerweis: some View {
        if let artist = anzeigeArtist, !artist.isEmpty {
            if let kid = inhalt.kuenstlerId ?? inhalt.zuletzt?.kuenstlerId {
                NavigationLink(value: Ziel.kuenstler(kid)) {
                    Text("\(artist) ›")
                }
                .buttonStyle(VerweisStil())
                .padding(.leading, -16)
            } else {
                Text(artist)
                    .font(Schrift.text(34, .semibold))
                    .foregroundStyle(Farben.akzent)
            }
        }
    }

    private var plaketten: some View {
        HStack(spacing: 14) {
            if let q = inhalt.qualitaet { Plakette(text: q) }
            if let bp = inhalt.bitperfekt, let text = bp.text {
                Plakette(text: text, art: bp.stand == "bitperfekt" ? .akzent : .rahmen)
            }
            if let dr = inhalt.dr, let wert = dr.dr {
                Plakette(text: "Album-DR \(wert)", art: .akzent)
            }
        }
    }

    private var wege: some View {
        HStack(spacing: 18) {
            if !(inhalt.tracks ?? inhalt.zuletzt?.tracks ?? []).isEmpty {
                Button("Titel") { titelOffen = true }
                    .buttonStyle(PillenStil())
            }
            if let id = inhalt.albumId ?? inhalt.zuletzt?.albumId {
                NavigationLink(value: Ziel.album(id)) { Text("Zum Album") }
                    .buttonStyle(PillenStil())
            }
            if hatTexte {
                Button("Albumtext") { texteOffen = true }
                    .buttonStyle(PillenStil())
            }
        }
    }

    // MARK: Bedienung

    private var bedienung: some View {
        // Passt genau unter das 640er Cover (Entwurf: Transport links,
        // Lautstärke und Herz rechts).
        HStack(spacing: 18) {
            symbol("backward.end.fill", "Vorheriger Titel", kante: 80, gedaempft: !zustand.kannZurueck) { zustand.zurueck() }
            Button { zustand.umschalten() } label: {
                Image(systemName: inhalt.spieltAb ? "pause.fill" : "play.fill")
                    .font(.system(size: 44))
            }
            .buttonStyle(ZeichenStil(haupt: true, kante: 104))
            .accessibilityLabel(inhalt.spieltAb ? "Pause" : "Wiedergabe")
            symbol("forward.end.fill", "Nächster Titel", kante: 80, gedaempft: !zustand.kannWeiter) { zustand.weiter() }

            Spacer(minLength: 8)

            symbol("minus", "Leiser", kante: 64) { zustand.leiser() }
            // Druck auf die Zahl schaltet stumm (und zurück). Stumm zeigt
            // den durchgestrichenen Lautsprecher, auch wenn Roon stumm schaltete.
            Button { zustand.stumm() } label: {
                Group {
                    if stumm {
                        Image(systemName: "speaker.slash.fill").font(.system(size: 26))
                    } else {
                        Text(lautstaerkeText).font(Schrift.text(30, .semibold).monospacedDigit())
                    }
                }
                .foregroundStyle(stumm ? Farben.orange : Farben.text)
            }
            .buttonStyle(ZahlStil())
            .accessibilityLabel(stumm ? "Ton an" : "Stumm")
            symbol("plus", "Lauter", kante: 64) { zustand.lauter() }
            symbol(zustand.laufenderGemerkt ? "heart.fill" : "heart",
                   zustand.laufenderGemerkt ? "Nicht mehr merken" : "Merken", kante: 64) {
                zustand.merkenUmschalten()
            }
        }
    }

    private var stumm: Bool { zustand.lautstaerke?.stumm ?? false }

    private func symbol(_ name: String, _ beschreibung: String, kante: CGFloat = 88,
                        gedaempft: Bool = false, tun: @escaping () -> Void) -> some View {
        Button(action: tun) {
            Image(systemName: name)
                .font(.system(size: kante * 0.38))
                .opacity(gedaempft ? 0.4 : 1)
        }
        .buttonStyle(ZeichenStil(kante: kante))
        .accessibilityLabel(beschreibung)
    }

    private var lautstaerkeText: String {
        guard let l = zustand.lautstaerke else { return "—" }
        if l.stumm ?? false { return "stumm" }
        return "\(l.wert ?? 0)"
    }

    // MARK: Ableitungen

    private var hatTexte: Bool {
        !(inhalt.eigene ?? []).isEmpty || !(inhalt.lyrics ?? "").isEmpty
            || (inhalt.hoerenlernen?.hatInhalt ?? false)
    }

    private var coverAdresse: URL? {
        if let id = inhalt.albumId ?? inhalt.zuletzt?.albumId {
            return zustand.cover(id)
        }
        if let extern = inhalt.coverExtern,
           let kodiert = extern.addingPercentEncoding(withAllowedCharacters: .urlQueryAllowed) {
            return URL(string: "\(zustand.basis.absoluteString)/api/cover-extern?url=\(kodiert)")
        }
        return nil
    }

    private var anzeigeAlbum: String { inhalt.album ?? inhalt.zuletzt?.album ?? "—" }
    private var anzeigeArtist: String? { inhalt.artist ?? inhalt.zuletzt?.artist }

    private var zustandsWort: String {
        if inhalt.gestoppt { return "Gestoppt" }
        if inhalt.pausiert { return "Pause" }
        return "Spielt"
    }

    /// „Dirigent: …" usw. – nur, was der Server zum Titel mitgibt.
    private var mitwirkendenZeile: String? {
        guard let leute = inhalt.mitwirkende, !leute.isEmpty else { return nil }
        return leute.prefix(3).map { "\($0.rolle): \($0.name)" }.joined(separator: " · ")
    }

    private var werkDesLaufenden: String? {
        guard let pfad = inhalt.aktuellerPfad, let gruppen = inhalt.werke?.gruppen else { return nil }
        return gruppen.first(where: { $0.tracks.contains(where: { $0.pfad == pfad }) })?.werk
    }

    private var satzDesLaufenden: String {
        if let pfad = inhalt.aktuellerPfad, let gruppen = inhalt.werke?.gruppen {
            for gruppe in gruppen {
                if let t = gruppe.tracks.first(where: { $0.pfad == pfad }) { return t.beschriftung }
            }
        }
        return inhalt.titel ?? inhalt.zuletzt?.titel ?? "—"
    }

    /// „Titel 2 · Komposition: …". Leere Werte erzeugen keine Beschriftung,
    /// die Tracknummer ohne führende Nullen.
    private var unterzeile: String? {
        var teile: [String] = []
        if let nr = inhalt.tracknummer?.trimmingCharacters(in: .whitespaces), !nr.isEmpty {
            teile.append("Titel \(Int(nr).map(String.init) ?? nr)")
        }
        if let i = inhalt.interpret?.trimmingCharacters(in: .whitespaces), !i.isEmpty, i != inhalt.artist {
            teile.append(i)
        }
        if let k = inhalt.komponist?.trimmingCharacters(in: .whitespaces), !k.isEmpty {
            teile.append("Komposition: \(k)")
        }
        return teile.isEmpty ? nil : teile.joined(separator: " · ")
    }
}

/// Lautstärkezahl als Knopf: ohne Fläche, beim Fokus Akzentkreis.
struct ZahlStil: ButtonStyle {
    @Environment(\.isFocused) private var fokussiert: Bool

    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .foregroundStyle(fokussiert ? Farben.aufAkzent : Farben.text)
            .frame(width: 72, height: 64)
            .background(Capsule().fill(fokussiert ? Farben.akzent : .clear))
            .scaleEffect(fokussiert ? 1.1 : 1)
            .animation(.easeOut(duration: 0.15), value: fokussiert)
            .opacity(configuration.isPressed ? 0.8 : 1)
    }
}
