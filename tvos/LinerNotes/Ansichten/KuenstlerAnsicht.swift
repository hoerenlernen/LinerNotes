// SPDX-License-Identifier: GPL-3.0-only
// Copyright (c) 2026 Goran Ristic and contributors
//
//  KuenstlerAnsicht.swift
//  Künstlerseite – nach dem Entwurf „Kuenstler" (Design-LinerNotes).
//
//  Kopf mit „Alles abspielen" (Studioalben nach Jahr zuerst), darunter je
//  Albumtyp eine Reihe, dann Top-Songs und Ähnliche Künstler (Last.fm, nur
//  was in der Bibliothek liegt), Erscheint auf, Als Komponist. Leere
//  Abschnitte entfallen. „Spielt auf" (Stufe D): Alben anderer Künstler,
//  auf denen die Person laut Tags mitspielt. „Radio" und „Verwandte Künstler" kommen mit
//  Phase 3 bzw. 2 – bis dahin keine Knöpfe ohne Funktion.
//

import SwiftUI

struct KuenstlerAnsicht: View {
    @EnvironmentObject var zustand: Zustand
    let kuenstlerId: Int
    @State private var seite: KuenstlerSeite?
    @State private var geladen = false

    var body: some View {
        ScrollView {
            if let s = seite {
                VStack(alignment: .leading, spacing: 56) {
                    kopf(s)
                    ForEach(s.werke) { g in
                        reihe(g.titel, g.alben)
                    }
                    lastfm(s)
                    if !s.erscheintAuf.isEmpty { reihe(String(localized: "Appears On"), s.erscheintAuf, mitKuenstler: true) }
                    if !s.alsKomponist.isEmpty { reihe(String(localized: "As Composer"), s.alsKomponist, mitKuenstler: true) }
                    if let sp = s.spieltAuf, !sp.isEmpty { reihe(String(localized: "Plays On"), sp, mitKuenstler: true) }
                }
                .padding(.horizontal, 96).padding(.vertical, 40)
            } else if geladen {
                Text("This artist is no longer in the library.")
                    .font(Schrift.text(30)).foregroundStyle(Farben.leise)
                    .padding(96)
            } else {
                ProgressView().padding(120)
            }
        }
        .background(Farben.grund)
        .task(id: kuenstlerId) {
            seite = await zustand.kuenstlerLaden(kuenstlerId)
            geladen = true
        }
    }

    private func kopf(_ s: KuenstlerSeite) -> some View {
        HStack(alignment: .center, spacing: 48) {
            Initialen(name: s.name, kante: 220)
            VStack(alignment: .leading, spacing: 14) {
                Text(s.name)
                    .font(Schrift.titel(76, .bold))
                    .foregroundStyle(Farben.titel)
                    .lineLimit(2).minimumScaleFactor(0.6)
                Text(albenText(s))
                    .font(Schrift.text(26))
                    .foregroundStyle(Farben.leise)
                HStack(spacing: 18) {
                    if zustand.steuerungAn && (s.anzahlAlben ?? 0) > 0 {
                        Button("Play All") { zustand.kuenstlerAlles(s.id) }
                            .buttonStyle(PillenStil(haupt: true))
                    }
                    // dieselbe ID: auch als Musiker auf fremden Alben
                    if !(s.spieltAuf ?? []).isEmpty {
                        NavigationLink(value: Ziel.musiker(s.id)) { Text("As Musician") }
                            .buttonStyle(PillenStil())
                    }
                    Button { zustand.favoritUmschalten(.kuenstler(s.id)) } label: {
                        Image(systemName: zustand.istFavorit(.kuenstler(s.id)) ? "heart.fill" : "heart")
                            .font(.system(size: 28))
                    }
                    .buttonStyle(ZeichenStil(kante: 72))
                    .accessibilityLabel("Favourite")
                    .contextMenu { MerkMenue(art: .kuenstler(s.id)) }
                }
                .padding(.top, 10)
            }
        }
        .focusSection()
    }

    private func albenText(_ s: KuenstlerSeite) -> String {
        let n = s.anzahlAlben ?? 0
        if n == 0 { return String(localized: "In your library as a guest or composer") }
        return n == 1 ? String(localized: "1 album in your library") : String(localized: "\(n) albums in your library")
    }

    private func reihe(_ titel: String, _ alben: [Albumkarte], mitKuenstler: Bool = false) -> some View {
        VStack(alignment: .leading, spacing: 22) {
            Abschnitt(titel: titel)
            ScrollView(.horizontal, showsIndicators: false) {
                LazyHStack(alignment: .top, spacing: 40) {
                    ForEach(alben) { a in
                        AlbumKarte(karte: a, mitKuenstler: mitKuenstler)
                    }
                }
                .padding(.vertical, 24).padding(.horizontal, 8)
            }
            .padding(.horizontal, -8)
        }
        .focusSection()
    }

    @ViewBuilder
    private func lastfm(_ s: KuenstlerSeite) -> some View {
        let top = s.topSongs ?? []
        let aehnlich = s.aehnlich ?? []
        if !top.isEmpty || !aehnlich.isEmpty {
            HStack(alignment: .top, spacing: 80) {
                if !top.isEmpty {
                    VStack(alignment: .leading, spacing: 18) {
                        Abschnitt(titel: String(localized: "Top Songs"), quelle: String(localized: "Source: Last.fm · your library only"))
                        VStack(alignment: .leading, spacing: 4) {
                            ForEach(Array(top.prefix(8).enumerated()), id: \.element.id) { i, t in
                                Button {
                                    zustand.spielen(albumId: t.albumId, disc: t.disc, nr: t.nr, einzeln: true)
                                } label: {
                                    HStack(spacing: 22) {
                                        Text("\(i + 1)")
                                            .font(Schrift.text(26, .semibold).monospacedDigit())
                                            .foregroundStyle(Farben.leise)
                                            .frame(width: 40, alignment: .trailing)
                                        VStack(alignment: .leading, spacing: 2) {
                                            Text(t.titel).font(Schrift.text(28, .semibold))
                                                .foregroundStyle(Farben.titel).lineLimit(1)
                                            Text("from \(t.album ?? "")").font(Schrift.text(22))
                                                .foregroundStyle(Farben.leise).lineLimit(1)
                                        }
                                        Spacer(minLength: 0)
                                    }
                                }
                                .buttonStyle(ZeilenStil())
                                .contextMenu {
                                    Button("Play Now") { zustand.spielen(albumId: t.albumId, disc: t.disc, nr: t.nr, einzeln: true) }
                                    Button("Play Next") { zustand.spielen(albumId: t.albumId, disc: t.disc, nr: t.nr, einzeln: true, modus: .alsNaechstes) }
                                    Button("Add to Queue") { zustand.spielen(albumId: t.albumId, disc: t.disc, nr: t.nr, einzeln: true, modus: .anhaengen) }
                                }
                            }
                        }
                    }
                    .frame(maxWidth: 820, alignment: .leading)
                    .focusSection()
                }
                if !aehnlich.isEmpty {
                    VStack(alignment: .leading, spacing: 18) {
                        Abschnitt(titel: String(localized: "Similar Artists"), quelle: String(localized: "Source: Last.fm"))
                        LazyVGrid(columns: Array(repeating: GridItem(.fixed(200), spacing: 30), count: 4),
                                  alignment: .leading, spacing: 30) {
                            ForEach(aehnlich.prefix(8)) { k in
                                NavigationLink(value: Ziel.kuenstler(k.id)) {
                                    VStack(spacing: 14) {
                                        Initialen(name: k.name, kante: 150)
                                        Text(k.name).font(Schrift.text(24, .semibold))
                                            .foregroundStyle(Farben.text)
                                            .lineLimit(2).multilineTextAlignment(.center)
                                            .frame(width: 200)
                                    }
                                }
                                .buttonStyle(KartenStil())
                            }
                        }
                    }
                    .focusSection()
                }
            }
        }
    }
}

/// Albumkarte: Cover, Titel, Jahr. Auswahl öffnet die Albumseite, langes
/// Drücken spielt oder hängt an.
struct AlbumKarte: View {
    @EnvironmentObject var zustand: Zustand
    let karte: Albumkarte
    var mitKuenstler = false
    var kante: CGFloat = 260
    /// zusätzliche Angabe in der Unterzeile (Musikerseite: „3 Titel")
    var zusatz: String? = nil

    var body: some View {
        NavigationLink(value: Ziel.album(karte.albumId)) {
            VStack(alignment: .leading, spacing: 10) {
                CoverBild(url: zustand.cover(karte.albumId, groesse: 300), kante: kante,
                          ecke: 12, platzhalter: karte.album)
                    .overlay(alignment: .bottomLeading) {
                        if let n = karte.ausgaben, n > 1 {
                            Text("\(n) editions")
                                .font(Schrift.text(18, .semibold))
                                .foregroundStyle(Farben.aufAkzent)
                                .padding(.horizontal, 12).padding(.vertical, 6)
                                .background(Capsule().fill(Farben.akzent))
                                .padding(10)
                        }
                    }
                Text(karte.album ?? "—")
                    .font(Schrift.text(24, .semibold))
                    .foregroundStyle(Farben.titel)
                    .lineLimit(2)
                    .frame(width: kante, alignment: .leading)
                Text(unterzeile)
                    .font(Schrift.text(20))
                    .foregroundStyle(Farben.leise)
                    .lineLimit(1)
                    .frame(width: kante, alignment: .leading)
            }
        }
        .buttonStyle(KartenStil())
        .contextMenu {
            if zustand.steuerungAn {
                // Werkkarte: immer die Hauptausgabe; sonst dieses Album
                Button("Play") { spielen(.ersetzen) }
                Button("Play Next") { spielen(.alsNaechstes) }
                Button("Add to Queue") { spielen(.anhaengen) }
            }
            MerkMenue(art: .album(karte.albumId))
            Button("Add to Playlist…") {
                zustand.zuPlaylist(HinzuAuftrag(titel: karte.album ?? "", unter: karte.artist, albumId: karte.albumId))
            }
            if let w = karte.werkId, (karte.ausgaben ?? 1) > 1 {
                Button("View Editions") { zustand.zeige(.werk(w)) }
            }
        }
    }


    private func spielen(_ modus: Zustand.Modus) {
        if let w = karte.werkId, (karte.ausgaben ?? 1) > 1 {
            zustand.spielen(werkId: w, modus: modus)
        } else {
            zustand.spielen(albumId: karte.albumId, modus: modus)
        }
    }

    private var unterzeile: String {
        var teile: [String] = []
        if mitKuenstler, let a = karte.artist { teile.append(a) }
        if let j = karte.jahr { teile.append(String(j)) }
        if let z = zusatz { teile.append(z) }
        return teile.joined(separator: " · ")
    }
}
