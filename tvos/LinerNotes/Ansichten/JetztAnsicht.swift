// SPDX-License-Identifier: GPL-3.0-only
// Copyright (c) 2026 Goran Ristic and contributors
//
//  JetztAnsicht.swift
//  Es läuft – nach dem Entwurf „JetztNeu" (Design-LinerNotes, 02.12.2026).
//
//  Links Cover, Wiedergabe, Lautstärke, Merken. Rechts der Titel groß,
//  Künstler › (Künstlerseite), Album · Jahr · Titel x von y › (Album),
//  Fortschritt mit Format · bitperfekt · DR in einer Zeile, Mitwirkende des
//  Titels (2 Spalten, höchstens 4, zur Musikerseite), drei Zeilen aus dem
//  Albumtext. Knöpfe: Albumtext lesen (als Ebene), Titelliste.
//
//  „Mix ab hier“: ähnliche Titel folgen nach dem laufenden (Server ruft die
//  Ähnlichkeitssuche auf). Nur sichtbar, wenn der Server es kann und ein
//  Titel aus der Bibliothek läuft.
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
            Text("Nothing is playing.")
                .font(Schrift.titel(64, .bold))
                .foregroundStyle(Farben.titel)
            if let quelle = inhalt.quelle?.name {
                Text("Source: \(quelle)")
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
                if let werk = werkDesLaufenden {
                    Text(werk)
                        .font(Schrift.text(28, .medium))
                        .foregroundStyle(Farben.akzentText)
                        .lineLimit(2)
                }

                Text(satzDesLaufenden)
                    .font(Schrift.titel(72, .bold))
                    .foregroundStyle(Farben.titel)
                    .lineLimit(2).minimumScaleFactor(0.5)

                kuenstlerVerweis
                albumVerweis

                Fortschritt(position: zustand.position, dauer: inhalt.zeit?.dauerS, mitte: formatZeile)
                    .padding(.top, 6)

                mitwirkendeBlock
                albumtextBlock

                wege.padding(.top, 10)

                Spacer(minLength: 0)
            }
            .frame(maxWidth: .infinity, alignment: .leading)
            .focusSection()
        }
    }

    // MARK: Verweise und Blöcke (Entwurf „JetztNeu")

    /// „Album · Jahr · Titel 3 von 9 ›“ – führt zum Album.
    @ViewBuilder
    private var albumVerweis: some View {
        let jahr = (inhalt.jahr ?? "").prefix(4)
        let pos: String? = {
            guard let t = zustand.titelInfo, let p = t.position, let n = t.anzahl, n > 1 else { return nil }
            return String(localized: "Track \(p) of \(n)")
        }()
        let teile = [anzeigeAlbum, jahr.isEmpty ? nil : String(jahr), pos].compactMap { $0 }
        if let id = inhalt.albumId ?? inhalt.zuletzt?.albumId {
            NavigationLink(value: Ziel.album(id)) {
                Text(teile.joined(separator: " · ") + " ›").lineLimit(1)
            }
            .buttonStyle(VerweisStil(groesse: 26, neutral: true))
            .padding(.leading, -16)
        } else {
            Text(teile.joined(separator: " · ")).font(Schrift.text(26)).foregroundStyle(Farben.text).lineLimit(1)
        }
    }

    /// FLAC 16 Bit / 44,1 kHz · bitperfekt · DR 9
    private var formatZeile: String? {
        var teile: [String] = []
        if let q = inhalt.qualitaet, !q.isEmpty { teile.append(q) }
        if inhalt.bitperfekt?.stand == String(localized: "bit-perfect") { teile.append(String(localized: "bit-perfect")) }
        if let dr = inhalt.dr?.dr { teile.append("DR \(dr)") }
        return teile.isEmpty ? nil : teile.joined(separator: " · ")
    }

    /// Mitwirkende des Titels, zwei Spalten, höchstens vier; der Rest über
    /// „Alle Mitwirkenden“. Ohne Index-Treffer die Klassik-Angaben aus den
    /// Tags (ohne Verweis).
    @ViewBuilder
    private var mitwirkendeBlock: some View {
        let leute = zustand.titelInfo?.mitwirkende ?? []
        if !leute.isEmpty {
            Text("Credits").font(Schrift.text(20, .semibold)).tracking(2).textCase(.uppercase)
                .foregroundStyle(Farben.leise).padding(.top, 14)
            LazyVGrid(columns: [GridItem(.flexible(), spacing: 40, alignment: .leading),
                                GridItem(.flexible(), spacing: 40, alignment: .leading)],
                      alignment: .leading, spacing: 10) {
                ForEach(leute.prefix(4)) { p in
                    NavigationLink(value: Ziel.musiker(p.id)) {
                        VStack(alignment: .leading, spacing: 2) {
                            Text(p.rolle).font(Schrift.text(20)).foregroundStyle(Farben.leise).lineLimit(1)
                            Text(p.name + " ›").font(Schrift.text(28, .semibold)).lineLimit(1)
                        }
                    }
                    .buttonStyle(VerweisStil(groesse: 26, neutral: true))
                }
            }
            .padding(.leading, -16)
            if leute.count > 4, let aid = inhalt.albumId {
                NavigationLink(value: Ziel.mitwirkende(albumId: aid, trackId: zustand.titelInfo?.trackId,
                                                       titel: satzDesLaufenden)) {
                    Text("All Credits (\(leute.count)) ›")
                }
                .buttonStyle(VerweisStil(groesse: 26, neutral: true))
                .padding(.leading, -16)
            }
        } else if let zeile = mitwirkendenZeile {
            Text(zeile).font(Schrift.text(24)).foregroundStyle(Farben.leise).lineLimit(1).padding(.top, 10)
        }
    }

    /// Erster Albumtext (kein Künstlertext, keine Besetzungsliste).
    private var albumtextAuszug: String? {
        (inhalt.eigene ?? []).first { $0.liste == nil && $0.textart != "kuenstler" && $0.textart != "diskografie"
            && !$0.text.isEmpty }?.text
    }

    @ViewBuilder
    private var albumtextBlock: some View {
        if let text = albumtextAuszug {
            Text("From the Album Notes").font(Schrift.text(20, .semibold)).tracking(2).textCase(.uppercase)
                .foregroundStyle(Farben.leise).padding(.top, 14)
            Text(text.replacingOccurrences(of: "\n\n", with: " "))
                .font(Schrift.titel(28, .regular)).foregroundStyle(Farben.text)
                .lineSpacing(6).lineLimit(3)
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

    private var wege: some View {
        HStack(spacing: 18) {
            if zustand.steuerungAn && zustand.mixAn && !inhalt.gestoppt && inhalt.aktuellerPfad != nil {
                Button { zustand.mixStarten() } label: {
                    Label("Mix from Here", systemImage: "sparkles")
                }
                .buttonStyle(PillenStil())
            }
            if hatTexte {
                Button("Read Album Notes") { texteOffen = true }
                    .buttonStyle(PillenStil())
            }
            if !(inhalt.tracks ?? inhalt.zuletzt?.tracks ?? []).isEmpty {
                Button("Track List") { titelOffen = true }
                    .buttonStyle(PillenStil())
            }
        }
    }

    // MARK: Bedienung

    private var bedienung: some View {
        // Passt genau unter das 640er Cover (Entwurf: Transport links,
        // Lautstärke und Herz rechts).
        HStack(spacing: 18) {
            symbol("backward.end.fill", String(localized: "Previous Track"), kante: 80, gedaempft: !zustand.kannZurueck) { zustand.zurueck() }
            Button { zustand.umschalten() } label: {
                Image(systemName: inhalt.spieltAb ? "pause.fill" : "play.fill")
                    .font(.system(size: 44))
            }
            .buttonStyle(ZeichenStil(haupt: true, kante: 104))
            .accessibilityLabel(inhalt.spieltAb ? String(localized: "Pause") : String(localized: "Play"))
            symbol("forward.end.fill", String(localized: "Next Track"), kante: 80, gedaempft: !zustand.kannWeiter) { zustand.weiter() }

            Spacer(minLength: 8)

            symbol("minus", String(localized: "Volume Down"), kante: 64) { zustand.leiser() }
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
            .accessibilityLabel(stumm ? String(localized: "Unmute") : String(localized: "Mute"))
            symbol("plus", String(localized: "Volume Up"), kante: 64) { zustand.lauter() }
            symbol(zustand.laufenderGemerkt ? "heart.fill" : "heart",
                   zustand.laufenderGemerkt ? String(localized: "Remove from Favourites") : String(localized: "Add to Favourites"), kante: 64) {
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
