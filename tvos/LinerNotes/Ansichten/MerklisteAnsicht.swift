// SPDX-License-Identifier: GPL-3.0-only
// Copyright (c) 2026 Goran Ristic and contributors
//
//  MerklisteAnsicht.swift
//  Gemerkt – nach dem Entwurf „Gemerkt" (Design-LinerNotes), Stufe G:
//  zwei Listen. Favoriten (Herz) = Navidrome-Sterne für Titel, Alben und
//  Künstler; Später hören = eigene Liste. Filter Alle/Titel/Alben/Künstler.
//
//  Kopf: Alle abspielen, Zufällig, Sortieren. Je Titel: Auswahl spielt ihn
//  sofort; die fokussierte Zeile öffnet sich und zeigt „Als Nächstes",
//  „Anhängen", „Zum Album" und das Herz (nach rechts erreichbar). Langes
//  Drücken öffnet dieselben Wege als Kontextmenü.
//
//  Gespielt wird per ID (Album + Disc/Nummer), aufgelöst beim Server.
//  Titel ohne Bibliotheksdatei (über Roon gemerkt) laufen über die
//  Titelsuche des Servers; „Als Nächstes" gibt es für sie nicht.
//

import SwiftUI

struct MerklisteAnsicht: View {
    @EnvironmentObject var zustand: Zustand
    @FocusState private var fokus: String?
    @State private var sortierung: Sortierung = .zuletzt
    @State private var liste: Liste = .favoriten
    @State private var filter: Filter = .alle
    @State private var daten: GemerktAntwort?
    @State private var alleTitel = false

    enum Sortierung: String, CaseIterable, Identifiable {
        case zuletzt, interpret, titel, album
        var id: String { rawValue }
        var name: String {
            switch self {
            case .zuletzt:   return String(localized: "recently saved")
            case .interpret: return String(localized: "Artist")
            case .titel:     return String(localized: "Track")
            case .album:     return String(localized: "Album")
            }
        }
    }
    enum Liste { case favoriten, spaeter }
    enum Filter: String, CaseIterable, Identifiable {
        case alle, titel, alben, kuenstler
        var id: String { rawValue }
        var name: String {
            switch self {
            case .alle:      return String(localized: "All")
            case .titel:     return String(localized: "Tracks")
            case .alben:     return String(localized: "Albums")
            case .kuenstler: return String(localized: "Artists")
            }
        }
    }

    private var eintraege: [Merkeintrag] {
        let liste = zustand.merkliste
        switch sortierung {
        case .zuletzt:   return liste
        case .interpret: return liste.sorted { ($0.artist ?? "").localizedCaseInsensitiveCompare($1.artist ?? "") == .orderedAscending }
        case .titel:     return liste.sorted { ($0.titel ?? "").localizedCaseInsensitiveCompare($1.titel ?? "") == .orderedAscending }
        case .album:     return liste.sorted { ($0.album ?? "").localizedCaseInsensitiveCompare($1.album ?? "") == .orderedAscending }
        }
    }

    private func zeigt(_ f: Filter) -> Bool { filter == .alle || filter == f }

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 34) {
                kopf
                umschalter
                if liste == .favoriten { favoriten } else { spaeterListe }
            }
            .padding(.horizontal, 96).padding(.vertical, 30)
        }
        .background(Farben.grund)
        .task { await laden() }
        .onChange(of: zustand.merkstatus.spaeter.album + zustand.merkstatus.favorit.album
                  + zustand.merkstatus.spaeter.kuenstler + zustand.merkstatus.favorit.kuenstler) { _, _ in
            Task { daten = await zustand.gemerktLaden() }
        }
        .onChange(of: zustand.merkstatus.spaeter.titel) { _, _ in Task { daten = await zustand.gemerktLaden() } }
    }

    private func laden() async {
        daten = await zustand.gemerktLaden()
        await zustand.merklisteLaden()
        await zustand.merkstatusLaden()
    }

    private var kopf: some View {
        HStack(alignment: .bottom) {
            Text("Saved").font(Schrift.titel(72)).foregroundStyle(Farben.titel)
            Spacer()
            if zustand.steuerungAn && liste == .favoriten && !zustand.merkliste.isEmpty {
                HStack(spacing: 18) {
                    Button("Play All Tracks") { zustand.merklisteAbspielen() }
                        .buttonStyle(PillenStil(haupt: true))
                    Button("Shuffle") { zustand.merklisteAbspielen(zufaellig: true) }
                        .buttonStyle(PillenStil())
                    Menu {
                        ForEach(Sortierung.allCases) { s in Button(s.name) { sortierung = s } }
                    } label: { Text("Sort: \(sortierung.name) ▾") }
                    .buttonStyle(PillenStil())
                }
            }
        }
        .focusSection()
    }

    private var umschalter: some View {
        VStack(alignment: .leading, spacing: 14) {
            HStack(spacing: 30) {
                HStack(spacing: 10) {
                    Button("Favourites") { liste = .favoriten }.buttonStyle(PillenStil(haupt: liste == .favoriten))
                    Button("Listen Later") { liste = .spaeter }.buttonStyle(PillenStil(haupt: liste == .spaeter))
                }
                HStack(spacing: 10) {
                    ForEach(Filter.allCases) { f in
                        Button(f.name) { filter = f }.buttonStyle(PillenStil(haupt: filter == f, klein: true))
                    }
                }
            }
            Text(liste == .favoriten ? String(localized: "Favourites = heart, synced with Navidrome stars")
                                     : String(localized: "Listen Later = your own list; playing removes nothing"))
                .font(Schrift.text(22)).foregroundStyle(Farben.leise)
        }
        .focusSection()
    }

    @ViewBuilder
    private var favoriten: some View {
        let alben = daten?.favoriten?.alben ?? []
        let kuenstler = daten?.favoriten?.kuenstler ?? []
        if zeigt(.titel) {
            VStack(alignment: .leading, spacing: 12) {
                Abschnitt(titel: String(localized: "Track"))
                if zustand.merkliste.isEmpty {
                    leer(String(localized: "No tracks yet. The heart on “Now Playing” or “Favourite” in the context menu puts them here."))
                } else {
                    let zeigen = (alleTitel || filter == .titel) ? eintraege : Array(eintraege.prefix(6))
                    LazyVStack(alignment: .leading, spacing: 6) {
                        ForEach(zeigen) { e in zeile(e) }
                    }
                    if zeigen.count < eintraege.count {
                        Button("All \(eintraege.count) tracks ›") { alleTitel = true }
                            .buttonStyle(VerweisStil(groesse: 24))
                    }
                }
            }
        }
        if zeigt(.alben) { albenReihe(alben, leerText: String(localized: "No favourite albums yet.")) }
        if zeigt(.kuenstler) { kuenstlerReihe(kuenstler, leerText: String(localized: "No favourite artists yet.")) }
    }

    @ViewBuilder
    private var spaeterListe: some View {
        let t = daten?.spaeter
        if zeigt(.titel) {
            VStack(alignment: .leading, spacing: 12) {
                Abschnitt(titel: String(localized: "Track"))
                if (t?.titel ?? []).isEmpty {
                    leer(String(localized: "No tracks saved for later."))
                } else {
                    ScrollView(.horizontal, showsIndicators: false) {
                        LazyHStack(alignment: .top, spacing: 40) { ForEach(t?.titel ?? []) { TitelKarte(t: $0) } }
                            .padding(.vertical, 22).padding(.horizontal, 8)
                    }
                    .padding(.horizontal, -8)
                }
            }
            .focusSection()
        }
        if zeigt(.alben) { albenReihe(t?.alben ?? [], leerText: String(localized: "No albums saved for later.")) }
        if zeigt(.kuenstler) { kuenstlerReihe(t?.kuenstler ?? [], leerText: String(localized: "No artists saved for later.")) }
    }

    private func albenReihe(_ alben: [Albumkarte], leerText: String) -> some View {
        VStack(alignment: .leading, spacing: 12) {
            Abschnitt(titel: String(localized: "Albums"))
            if alben.isEmpty {
                leer(leerText)
            } else {
                ScrollView(.horizontal, showsIndicators: false) {
                    LazyHStack(alignment: .top, spacing: 40) {
                        ForEach(alben) { AlbumKarte(karte: $0, mitKuenstler: true, kante: 240) }
                    }
                    .padding(.vertical, 22).padding(.horizontal, 8)
                }
                .padding(.horizontal, -8)
            }
        }
        .focusSection()
    }

    private func kuenstlerReihe(_ k: [MerkKuenstler], leerText: String) -> some View {
        VStack(alignment: .leading, spacing: 12) {
            Abschnitt(titel: String(localized: "Artists"))
            if k.isEmpty {
                leer(leerText)
            } else {
                ScrollView(.horizontal, showsIndicators: false) {
                    LazyHStack(alignment: .top, spacing: 40) { ForEach(k) { KuenstlerKreis(k: $0) } }
                        .padding(.vertical, 22).padding(.horizontal, 8)
                }
                .padding(.horizontal, -8)
            }
        }
        .focusSection()
    }

    private func leer(_ text: String) -> some View {
        Text(text).font(Schrift.text(24)).foregroundStyle(Farben.leise)
            .padding(24).frame(maxWidth: 1200, alignment: .leading)
            .background(RoundedRectangle(cornerRadius: 14).fill(Farben.blatt))
    }

    private func offen(_ e: Merkeintrag) -> Bool {
        fokus?.hasPrefix("\(e.id)|") ?? false
    }

    private func zeile(_ e: Merkeintrag) -> some View {
        let auf = offen(e)
        return HStack(spacing: 18) {
            Button { spielen(e, .ersetzen) } label: {
                HStack(spacing: 28) {
                    CoverBild(url: zustand.cover(e.albumId, groesse: 200), kante: auf ? 96 : 80, ecke: 8)
                    VStack(alignment: .leading, spacing: 4) {
                        Text(e.titel ?? "—")
                            .font(Schrift.text(auf ? 30 : 28, .semibold))
                            .foregroundStyle(Farben.titel)
                            .lineLimit(1)
                        Text([e.artist, e.album].compactMap { $0 }.joined(separator: " · "))
                            .font(Schrift.text(22))
                            .foregroundStyle(Farben.leise)
                            .lineLimit(1)
                    }
                    Spacer(minLength: 10)
                    if e.dateiFehlt == true {
                        Text("File missing").font(Schrift.text(20)).foregroundStyle(Farben.orange)
                    }
                    if !auf {
                        Image(systemName: "heart.fill").font(.system(size: 24)).foregroundStyle(Farben.herz)
                    }
                }
            }
            .buttonStyle(ZeilenStil())
            .focused($fokus, equals: "\(e.id)|zeile")
            .contextMenu { aktionen(e) }

            if auf && zustand.steuerungAn {
                if e.albumId != nil && e.nr != nil {
                    Button("Play Next") { spielen(e, .alsNaechstes) }
                        .buttonStyle(PillenStil(klein: true))
                        .focused($fokus, equals: "\(e.id)|naechstes")
                }
                Button("Add to Queue") { spielen(e, .anhaengen) }
                    .buttonStyle(PillenStil(klein: true))
                    .focused($fokus, equals: "\(e.id)|anhaengen")
                if let id = e.albumId {
                    NavigationLink(value: Ziel.album(id)) { Text("Go to Album") }
                        .buttonStyle(PillenStil(klein: true))
                        .focused($fokus, equals: "\(e.id)|album")
                }
                Button { zustand.merkenUmschalten(pfad: e.pfad) } label: {
                    Image(systemName: "heart.fill").font(.system(size: 24))
                }
                .buttonStyle(ZeichenStil(kante: 60))
                .focused($fokus, equals: "\(e.id)|herz")
                .accessibilityLabel("Remove from Favourites")
            }
        }
        .focusSection()
        .animation(.easeOut(duration: 0.15), value: auf)
    }

    @ViewBuilder
    private func aktionen(_ e: Merkeintrag) -> some View {
        Button("Play Now") { spielen(e, .ersetzen) }
        if e.albumId != nil && e.nr != nil {
            Button("Play Next") { spielen(e, .alsNaechstes) }
        }
        Button("Add to Queue") { spielen(e, .anhaengen) }
        Button("Add to Playlist…") {
            if let a = e.albumId, let nr = e.nr {
                zustand.zuPlaylist(HinzuAuftrag(titel: e.titel ?? "", unter: e.artist, stelle: (a, e.disc ?? 1, nr)))
            } else {
                zustand.zuPlaylist(HinzuAuftrag(titel: e.titel ?? "", unter: e.artist, pfad: e.pfad))
            }
        }
        if let p = e.pfad {
            Button(zustand.istSpaeter(.titel(pfad: p)) ? String(localized: "Remove from Listen Later") : String(localized: "Listen Later")) {
                zustand.spaeterUmschalten(.titel(pfad: p))
            }
        }
        Button("No longer a favourite", role: .destructive) { zustand.merkenUmschalten(pfad: e.pfad) }
    }

    private func spielen(_ e: Merkeintrag, _ modus: Zustand.Modus) {
        if let id = e.albumId, let nr = e.nr {
            zustand.spielen(albumId: id, disc: e.disc, nr: nr, einzeln: true, modus: modus)
        } else if modus == .alsNaechstes {
            zustand.zeige(String(localized: "“Play Next” is not available for this track."))
        } else {
            zustand.abspielen(album: e.album, artist: e.artist, titel: e.titel,
                              ersetzen: modus == .ersetzen)
        }
    }
}
