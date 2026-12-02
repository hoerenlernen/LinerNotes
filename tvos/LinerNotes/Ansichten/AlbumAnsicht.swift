// SPDX-License-Identifier: GPL-3.0-only
// Copyright (c) 2026 Goran Ristic and contributors
//
//  AlbumAnsicht.swift
//  Albumseite – nach dem Entwurf „Album" (Design-LinerNotes).
//
//  Links Cover, Titel, Künstler (führt zur Künstlerseite), Eckdaten und
//  die Knöpfe; rechts die Titel. Auswahl eines Titels spielt das Album ab
//  dort; langes Drücken: nur diesen Titel, als Nächstes, anhängen.
//
//  Mitwirkende (Stufe D): je Titel eine Kurzzeile (Musik und Komposition,
//  Klassik: Dirigent, Orchester, Solisten zuerst); hat der Titel den Fokus,
//  stehen die Namen mit Rolle darunter. Nach rechts: „Mitwirkende" öffnet
//  die volle Liste, dort führt jede Person zur Musikerseite. Wer auf allen
//  Titeln steht, erscheint einmal über der Titelliste.
//  „Albumtext" gibt es, wann immer das Album Text hat.
//

import SwiftUI

struct AlbumAnsicht: View {
    @EnvironmentObject var zustand: Zustand
    let albumId: Int
    @State private var seite: AlbumSeite?
    @State private var geladen = false
    @State private var texteOffen = false
    @State private var texte: Albumtexte?
    @FocusState private var fokusTitel: String?

    var body: some View {
        Group {
            if let s = seite {
                HStack(alignment: .top, spacing: 80) {
                    seitenleiste(s)
                        .frame(width: 560)
                        .focusSection()
                    ScrollView {
                        VStack(alignment: .leading, spacing: 4) {
                            if let alle = s.aufAllenTiteln, !alle.isEmpty { aufAllen(s, alle) }
                            titel(s)
                            if !s.ausgaben.isEmpty { ausgaben(s.ausgaben) }
                        }
                        .padding(.vertical, 20)
                    }
                    .focusSection()
                }
                .padding(.horizontal, 96).padding(.top, 30)
            } else if geladen {
                Text("This album is no longer in the library.")
                    .font(Schrift.text(30)).foregroundStyle(Farben.leise)
                    .padding(96)
            } else {
                ProgressView().padding(120)
            }
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
        .background(Farben.grund)
        .task(id: albumId) {
            seite = await zustand.albumLaden(albumId)
            geladen = true
            texte = await zustand.albumtexteLaden(albumId)
            // Prüfhaken (Simulator): `defaults write … texte_oeffnen 1`
            if UserDefaults.standard.bool(forKey: "texte_oeffnen"), !(texte?.eigene ?? []).isEmpty {
                texteOffen = true
            }
            // Prüfhaken (Simulator): `defaults write … fokus_titel 2` fokussiert den 3. Titel
            if let n = UserDefaults.standard.object(forKey: "fokus_titel") as? Int,
               let t = seite?.tracks, n < t.count {
                try? await Task.sleep(nanoseconds: 600_000_000)
                fokusTitel = t[n].id
            }
        }
        .fullScreenCover(isPresented: $texteOffen) {
            TexteAnsicht(albumtexte: texte).environmentObject(zustand).wiedergabeTaste(zustand)
        }
    }

    private func seitenleiste(_ s: AlbumSeite) -> some View {
        VStack(alignment: .leading, spacing: 18) {
            CoverBild(url: zustand.cover(s.albumId), kante: 560, ecke: 14, platzhalter: s.album)
                .shadow(color: Farben.schatten.opacity(0.18), radius: 30, y: 24)
            Text(s.album ?? "—")
                .font(Schrift.titel(48, .bold))
                .foregroundStyle(Farben.titel)
                .lineLimit(3).minimumScaleFactor(0.6)
                .padding(.top, 8)
            let eigene = s.albumKuenstler
            if eigene.isEmpty {
                Text(s.artist ?? "").font(Schrift.text(30, .semibold)).foregroundStyle(Farben.leise)
            } else {
                ForEach(eigene) { k in
                    NavigationLink(value: Ziel.kuenstler(k.id)) { Text("\(k.name) ›") }
                        .buttonStyle(VerweisStil(groesse: 30))
                        .padding(.leading, -16)
                }
            }
            Text(eckdaten(s))
                .font(Schrift.text(22))
                .foregroundStyle(Farben.leise)
                .lineLimit(2)
            if zustand.steuerungAn || !(texte?.eigene ?? []).isEmpty {
                // Beschriftungen nie kürzen: passt die Reihe nicht in die
                // Spalte, rutscht sie in zwei Reihen (Foto 28.11.:
                // „Abspiel…", „Anhäng…", „Albumte…").
                ViewThatFits(in: .horizontal) {
                    HStack(spacing: 14) { knoepfe(s) }
                    VStack(alignment: .leading, spacing: 14) {
                        HStack(spacing: 14) { knoepfe(s, nur: 0..<2) }
                        HStack(spacing: 14) { knoepfe(s, nur: 2..<3) }
                    }
                }
                .padding(.top, 6)
            }
        }
    }

    @ViewBuilder
    private func knoepfe(_ s: AlbumSeite, nur bereich: Range<Int> = 0..<3) -> some View {
        if bereich.contains(0), zustand.steuerungAn {
            Button("Play") { zustand.spielen(albumId: s.albumId) }
                .buttonStyle(PillenStil(haupt: true, klein: true)).fixedSize()
                .contextMenu {
                    MerkMenue(art: .album(s.albumId))
                    Button("Add Album to Playlist…") {
                        zustand.zuPlaylist(HinzuAuftrag(titel: s.album ?? "", unter: s.artist, albumId: s.albumId))
                    }
                }
        }
        if bereich.contains(1), zustand.steuerungAn {
            Button("Add to Queue") { zustand.spielen(albumId: s.albumId, modus: .anhaengen) }
                .buttonStyle(PillenStil(klein: true)).fixedSize()
        }
        // „Albumtext" immer, wenn das Album Text hat – nicht nur, wenn es läuft.
        if bereich.contains(2), !(texte?.eigene ?? []).isEmpty {
            Button("Album Notes") { texteOffen = true }
                .buttonStyle(PillenStil(klein: true)).fixedSize()
        }
    }

    private func eckdaten(_ s: AlbumSeite) -> String {
        var teile: [String] = []
        if let j = s.jahr { teile.append(String(j)) }
        if let n = s.anzahlTracks { teile.append(n == 1 ? String(localized: "1 track") : String(localized: "\(n) tracks")) }
        if let d = dauerText(s.dauerS) { teile.append(d) }
        if let f = formatText(bits: s.bits, rate: s.samplerate) { teile.append(f) }
        if let dr = s.dr?.dr { teile.append("DR \(dr)") }
        return teile.joined(separator: " · ")
    }

    @ViewBuilder
    private func titel(_ s: AlbumSeite) -> some View {
        let mehrereDiscs = (s.discs ?? 1) > 1
        ForEach(Array(s.tracks.enumerated()), id: \.element.id) { i, t in
            if mehrereDiscs && (i == 0 || s.tracks[i - 1].disc != t.disc) {
                Text("Disc \(t.disc)")
                    .font(Schrift.text(22, .semibold))
                    .foregroundStyle(Farben.leise)
                    .padding(.top, i == 0 ? 0 : 18).padding(.leading, 24)
            }
            HStack(spacing: 12) {
            Button {
                zustand.spielen(albumId: s.albumId, disc: t.disc, nr: t.nr)
            } label: {
                HStack(spacing: 24) {
                    Text(t.nr.map(String.init) ?? "")
                        .font(Schrift.text(24, .semibold).monospacedDigit())
                        .foregroundStyle(Farben.leise)
                        .frame(width: 44, alignment: .trailing)
                    VStack(alignment: .leading, spacing: 2) {
                        HStack(spacing: 14) {
                            Text(t.titel ?? "—")
                                .font(Schrift.text(28, .semibold))
                                .foregroundStyle(laeuft(s, t) ? Farben.akzent : Farben.titel)
                                .lineLimit(1)
                            if laeuft(s, t) { LaeuftZeichen(spielt: zustand.jetzt.spieltAb) }
                            Spacer(minLength: 12)
                            Text(zeitText(t.dauerS))
                                .font(Schrift.text(22).monospacedDigit())
                                .foregroundStyle(Farben.leise)
                        }
                        if let a = t.artist {
                            Text(a).font(Schrift.text(21)).foregroundStyle(Farben.leise).lineLimit(1)
                        }
                        if let m = t.mitwirkende, !m.kurz.isEmpty {
                            if offen(t) {
                                personen(m)
                            } else {
                                Text(kurzzeile(m)).font(Schrift.text(21))
                                    .foregroundStyle(Farben.leise).lineLimit(1)
                            }
                        }
                    }
                }
            }
            .buttonStyle(ZeilenStil())
            .focused($fokusTitel, equals: t.id)
            .contextMenu {
                if zustand.steuerungAn, let nr = t.nr {
                    Button("Play from Here") { zustand.spielen(albumId: s.albumId, disc: t.disc, nr: nr) }
                    Button("Play Only This Track") { zustand.spielen(albumId: s.albumId, disc: t.disc, nr: nr, einzeln: true) }
                    Button("Play Next") { zustand.spielen(albumId: s.albumId, disc: t.disc, nr: nr, einzeln: true, modus: .alsNaechstes) }
                    Button("Add to Queue") { zustand.spielen(albumId: s.albumId, disc: t.disc, nr: nr, einzeln: true, modus: .anhaengen) }
                }
                if let pfad = t.pfad {
                    MerkMenue(art: .titel(pfad: pfad))
                }
                if let tid = t.trackId {
                    Button("Add to Playlist…") {
                        zustand.zuPlaylist(HinzuAuftrag(titel: t.titel ?? "", unter: s.artist, trackIds: [tid]))
                    }
                }
                Button("Add Album to Playlist…") {
                    zustand.zuPlaylist(HinzuAuftrag(titel: s.album ?? "", unter: s.artist, albumId: s.albumId))
                }
            }
            // nur an der Zeile mit Fokus: nach rechts zur vollen Liste
            if offen(t), let m = t.mitwirkende, (m.gesamt ?? 0) > 0, let tid = t.trackId {
                NavigationLink(value: Ziel.mitwirkende(albumId: s.albumId, trackId: tid, titel: t.titel ?? "")) {
                    Text("Credits \(m.gesamt ?? 0) ›")
                }
                .buttonStyle(PillenStil(klein: true)).fixedSize()
                .focused($fokusTitel, equals: "m-" + t.id)
            }
            if let pfad = t.pfad {
                HerzKnopf(an: gemerkt(t)) { merken(pfad) }
            }
            }
        }
    }

    private func offen(_ t: AlbumTrack) -> Bool {
        fokusTitel == t.id || fokusTitel == "m-" + t.id
    }

    /// Kurzzeile: „Doyle Bramhall II (Gitarre) · Jack Walroth (Mundharmonika) +12"
    private func kurzzeile(_ m: TitelMitwirkende) -> String {
        var t = m.kurz.map { $0.rollen.isEmpty ? $0.name : "\($0.name) (\($0.rollen[0]))" }.joined(separator: " · ")
        if let w = m.weitere, w > 0 { t += "  +\(w)" }
        return t
    }

    /// Aufgeklappt (Fokus auf dem Titel): Namen mit Rolle, wie im Entwurf.
    /// Namen in voller Länge; passen nicht alle, entfallen die hinteren
    /// (die volle Liste liegt rechts).
    private func personen(_ m: TitelMitwirkende) -> some View {
        ViewThatFits(in: .horizontal) {
            ForEach(Array(stride(from: m.kurz.count, through: 1, by: -1)), id: \.self) { n in
                HStack(spacing: 12) {
                    ForEach(m.kurz.prefix(n)) { p in kachel(p) }
                    let rest = (m.weitere ?? 0) + m.kurz.count - n
                    if rest > 0 {
                        Text("+\(rest)").font(Schrift.text(20, .semibold)).foregroundStyle(Farben.leise)
                    }
                }
                .fixedSize()
            }
        }
        .padding(.top, 6)
    }

    private func kachel(_ p: Person) -> some View {
        VStack(alignment: .leading, spacing: 2) {
            Text(p.name).font(Schrift.text(21, .semibold)).foregroundStyle(Farben.titel).lineLimit(1)
            Text(p.rollenKurz).font(Schrift.text(17)).foregroundStyle(Farben.leise).lineLimit(1)
        }
        .padding(.horizontal, 14).padding(.vertical, 7)
        .background(RoundedRectangle(cornerRadius: 10).fill(Farben.blatt))
    }

    /// Wer auf allen Titeln steht – einmal, statt bei jedem Titel.
    private func aufAllen(_ s: AlbumSeite, _ alle: [Person]) -> some View {
        VStack(alignment: .leading, spacing: 12) {
            HStack(alignment: .firstTextBaseline) {
                Text("On all tracks").font(Schrift.text(22, .semibold)).foregroundStyle(Farben.leise)
                Spacer()
            }
            .padding(.leading, 24)
            ScrollView(.horizontal, showsIndicators: false) {
                HStack(spacing: 14) {
                    ForEach(alle) { p in
                        NavigationLink(value: Ziel.musiker(p.id)) {
                            VStack(alignment: .leading, spacing: 2) {
                                Text(p.name).font(Schrift.text(22, .semibold)).lineLimit(1)
                                Text(p.rollenKurz).font(Schrift.text(18)).foregroundStyle(Farben.leise).lineLimit(1)
                            }
                        }
                        .buttonStyle(PillenStil(klein: true))
                    }
                    NavigationLink(value: Ziel.mitwirkende(albumId: s.albumId, trackId: nil, titel: s.album ?? "")) {
                        Text("All Credits")
                    }
                    .buttonStyle(PillenStil(klein: true))
                }
                .padding(.vertical, 14).padding(.horizontal, 24)
            }
        }
        .padding(.bottom, 18)
        .focusSection()
    }

    /// Merkstatus: vom Server geladen, nach eigenem Umschalten lokal
    /// nachgeführt (die Seite lädt dafür nicht neu).
    @State private var umgeschaltet: [String: Bool] = [:]

    private func gemerkt(_ t: AlbumTrack) -> Bool {
        if let p = t.pfad, let wert = umgeschaltet[p] { return wert }
        return t.gemerkt ?? false
    }

    private func merken(_ pfad: String) {
        let vorher = umgeschaltet[pfad] ?? (seite?.tracks.first { $0.pfad == pfad }?.gemerkt ?? false)
        umgeschaltet[pfad] = !vorher
        zustand.merkenUmschalten(pfad: pfad)
    }

    private func laeuft(_ s: AlbumSeite, _ t: AlbumTrack) -> Bool {
        guard zustand.jetzt.albumId == s.albumId, let nr = zustand.jetzt.tracknummer.flatMap({ Int($0) }) else { return false }
        return nr == t.nr
    }

    private func ausgaben(_ liste: [Albumkarte]) -> some View {
        VStack(alignment: .leading, spacing: 18) {
            Abschnitt(titel: liste.count == 1 ? String(localized: "Other Edition") : String(localized: "Other Editions"))
            ScrollView(.horizontal, showsIndicators: false) {
                LazyHStack(spacing: 36) {
                    ForEach(liste) { a in AlbumKarte(karte: a, kante: 200) }
                }
                .padding(.vertical, 20).padding(.horizontal, 8)
            }
        }
        .padding(.top, 40)
        .focusSection()
    }
}
