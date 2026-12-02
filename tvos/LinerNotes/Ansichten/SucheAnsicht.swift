// SPDX-License-Identifier: GPL-3.0-only
// Copyright (c) 2026 Goran Ristic and contributors
//
//  SucheAnsicht.swift
//  Gegliederte Suche (Stufe E, Entwurf „Suche") und „Zuletzt gehört".
//
//  Systemsuche von tvOS (`.searchable`): Tastatur oben, Diktat über die
//  Mikrofontaste der Siri Remote, Ergebnisse erscheinen beim Tippen/Sprechen.
//  Gruppen: Künstler · Alben (je Werk) · Titel · Mitwirkende · Genres;
//  Gruppen ohne Treffer entfallen, „Alle zeigen" öffnet die volle Gruppe.
//  Kennt der Server /api/suche nicht, bleibt die alte Suche (Treffer nach
//  Album gruppiert) – siehe Zustand.suchen.
//
//  Prüfhook: `defaults write org.linernotes.app suche "bob dylan"` füllt das
//  Feld beim Start (nur Simulator-Screenshots).
//

import SwiftUI

struct SucheAnsicht: View {
    @EnvironmentObject var zustand: Zustand
    @State private var text = UserDefaults.standard.string(forKey: "suche") ?? ""

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 44) {
                if text.trimmingCharacters(in: .whitespaces).count < 2 {
                    Text("Dictate with the Siri Remote: hold the microphone button. Results appear as you speak.")
                        .font(Schrift.text(22)).foregroundStyle(Farben.leise)
                }
                if !zustand.suchhinweis.isEmpty {
                    Text(zustand.suchhinweis)
                        .font(Schrift.text(24)).foregroundStyle(Farben.leise)
                }
                if let e = zustand.ergebnis {
                    SuchGruppen(ergebnis: e, text: text)
                } else {
                    ForEach(zustand.suchtreffer) { t in
                        zeile(albumId: t.albumId, album: t.album, artist: t.artist,
                              kuenstlerId: t.kuenstlerId, unter: String(localized: "\(t.anzahl ?? 0) matching tracks"))
                    }
                }

                if text.isEmpty && !zustand.verlauf.isEmpty {
                    VStack(alignment: .leading, spacing: 12) {
                        Abschnitt(titel: String(localized: "Recently Played"))
                        ForEach(zustand.verlauf) { v in
                            zeile(albumId: v.albumId, album: v.album, artist: v.artist,
                                  kuenstlerId: v.kuenstlerId, unter: v.quelle.map { String(localized: "via \($0)") })
                        }
                    }
                }
            }
            .padding(.horizontal, 96).padding(.vertical, 30)
        }
        .background(Farben.grund)
        .searchable(text: $text, prompt: String(localized: "Artist, album, track or musician"))
        .onChange(of: text) { _, neu in zustand.suchen(neu) }
        .onAppear { if !text.isEmpty { zustand.suchen(text) } }
    }

    // MARK: - Zeilen der alten Suche und von „Zuletzt gehört"

    private func zeile(albumId: Int?, album: String?, artist: String?,
                       kuenstlerId: Int?, unter: String?) -> some View {
        HStack(spacing: 20) {
            Group {
                if let albumId {
                    NavigationLink(value: Ziel.album(albumId)) { inhalt(albumId, album, artist, unter) }
                } else {
                    Button { zustand.abspielen(album: album, artist: artist) } label: {
                        inhalt(albumId, album, artist, unter)
                    }
                }
            }
            .buttonStyle(ZeilenStil())
            .contextMenu {
                if zustand.steuerungAn {
                    Button("Play") { abspielen(albumId, album, artist, .ersetzen) }
                    Button("Play Next") { abspielen(albumId, album, artist, .alsNaechstes) }
                    Button("Add to Queue") { abspielen(albumId, album, artist, .anhaengen) }
                }
            }
            if let kuenstlerId, let artist {
                NavigationLink(value: Ziel.kuenstler(kuenstlerId)) { Text("\(artist) ›") }
                    .buttonStyle(VerweisStil(groesse: 24))
            }
            if zustand.steuerungAn {
                Button("Play") { abspielen(albumId, album, artist, .ersetzen) }
                    .buttonStyle(PillenStil(klein: true))
            }
        }
        .focusSection()
    }

    private func inhalt(_ albumId: Int?, _ album: String?, _ artist: String?, _ unter: String?) -> some View {
        HStack(spacing: 24) {
            CoverBild(url: zustand.cover(albumId, groesse: 200), kante: 96, ecke: 8)
            VStack(alignment: .leading, spacing: 4) {
                Text(album ?? "—")
                    .font(Schrift.text(28, .semibold)).foregroundStyle(Farben.titel).lineLimit(1)
                Text([artist, unter].compactMap { $0 }.joined(separator: " · "))
                    .font(Schrift.text(22)).foregroundStyle(Farben.leise).lineLimit(1)
            }
            Spacer(minLength: 0)
        }
    }

    private func abspielen(_ albumId: Int?, _ album: String?, _ artist: String?, _ modus: Zustand.Modus) {
        if let albumId {
            zustand.spielen(albumId: albumId, modus: modus)
        } else if modus == .alsNaechstes {
            zustand.zeige(String(localized: "“Play Next” is not available for this result."))
        } else {
            zustand.abspielen(album: album, artist: artist, ersetzen: modus == .ersetzen)
        }
    }
}

// MARK: - Gruppen

/// Die gegliederten Treffer nach dem Entwurf: Künstler oben, Alben und Titel
/// nebeneinander, darunter Mitwirkende und Genres.
struct SuchGruppen: View {
    @EnvironmentObject var zustand: Zustand
    let ergebnis: SuchErgebnis
    let text: String

    var body: some View {
        VStack(alignment: .leading, spacing: 44) {
            if let k = ergebnis.kuenstler, !k.isEmpty {
                gruppe(String(localized: "Artists"), "kuenstler", k.count) {
                    ScrollView(.horizontal, showsIndicators: false) {
                        LazyHStack(spacing: 28) {
                            ForEach(k) { PersonPille(id: $0.id, name: $0.name, unter: kuenstlerZeile($0), ziel: .kuenstler($0.id)) }
                        }
                        .padding(.vertical, 20).padding(.horizontal, 8)
                    }
                    .padding(.horizontal, -8)
                }
            }

            let alben = ergebnis.alben ?? []
            let titel = ergebnis.titel ?? []
            if !alben.isEmpty || !titel.isEmpty {
                HStack(alignment: .top, spacing: 80) {
                    if !alben.isEmpty {
                        gruppe(String(localized: "Albums"), "alben", alben.count) {
                            ScrollView(.horizontal, showsIndicators: false) {
                                LazyHStack(alignment: .top, spacing: 36) {
                                    ForEach(alben) { AlbumKarte(karte: $0, mitKuenstler: true, kante: 240) }
                                }
                                .padding(.vertical, 20).padding(.horizontal, 8)
                            }
                            .padding(.horizontal, -8)
                        }
                        .frame(width: titel.isEmpty ? nil : 560, alignment: .leading)
                    }
                    if !titel.isEmpty {
                        gruppe(String(localized: "Track"), "titel", titel.count) {
                            VStack(alignment: .leading, spacing: 6) {
                                ForEach(titel.prefix(alben.isEmpty ? 8 : 5)) { SuchTitelZeile(t: $0) }
                            }
                        }
                    }
                }
            }

            if let m = ergebnis.mitwirkende, !m.isEmpty {
                gruppe(String(localized: "Credits"), "mitwirkende", m.count, quelle: String(localized: "from the file tags")) {
                    ScrollView(.horizontal, showsIndicators: false) {
                        LazyHStack(spacing: 28) {
                            ForEach(m) { p in
                                PersonPille(id: p.id, name: p.name, unter: personZeile(p), ziel: .musiker(p.id))
                            }
                        }
                        .padding(.vertical, 20).padding(.horizontal, 8)
                    }
                    .padding(.horizontal, -8)
                }
            }

            if let g = ergebnis.genres, !g.isEmpty {
                gruppe(String(localized: "Genres"), "genres", g.count) {
                    ScrollView(.horizontal, showsIndicators: false) {
                        HStack(spacing: 20) {
                            ForEach(g) { x in
                                NavigationLink(value: Ziel.genre(x.genre)) {
                                    Text(x.alben.map { "\(x.genre) · \($0)" } ?? x.genre)
                                }
                                .buttonStyle(PillenStil())
                            }
                        }
                        .padding(.vertical, 16).padding(.horizontal, 8)
                    }
                    .padding(.horizontal, -8)
                }
            }
        }
    }

    /// Abschnitt mit Überschrift und – wenn es mehr gibt – „Alle zeigen".
    private func gruppe<Inhalt: View>(_ titel: String, _ schluessel: String, _ gezeigt: Int,
                                      quelle: String? = nil,
                                      @ViewBuilder inhalt: () -> Inhalt) -> some View {
        VStack(alignment: .leading, spacing: 14) {
            HStack(alignment: .firstTextBaseline, spacing: 24) {
                Abschnitt(titel: titel, quelle: quelle)
                let n = ergebnis.anzahl(schluessel)
                if n > gezeigt && ergebnis.aehnlich != true {
                    NavigationLink(value: Ziel.suchgruppe(gruppe: schluessel, text: text)) {
                        Text("All \(n) ›")
                    }
                    .buttonStyle(VerweisStil(groesse: 22))
                }
            }
            inhalt()
        }
        .focusSection()
    }

    private func kuenstlerZeile(_ k: SuchKuenstler) -> String {
        var teile = [(k.alben ?? 0) == 1 ? String(localized: "1 album") : String(localized: "\(k.alben ?? 0) albums")]
        if let t = k.titelMit, t > 0 { teile.append(String(localized: "Musician on \(t) tracks")) }
        return teile.joined(separator: " · ")
    }
}

func personZeile(_ p: SuchPerson) -> String {
    var teile: [String] = []
    if let r = p.rollen, !r.isEmpty { teile.append(r.prefix(2).joined(separator: ", ")) }
    if let t = p.titel { teile.append(t == 1 ? String(localized: "1 track") : String(localized: "\(t) tracks")) }
    return teile.joined(separator: " · ")
}

/// Runde Pille mit Initialen (Entwurf: Künstler-Treffer).
struct PersonPille: View {
    let id: Int
    let name: String
    let unter: String
    let ziel: Ziel

    var body: some View {
        NavigationLink(value: ziel) {
            HStack(spacing: 24) {
                Initialen(name: name, kante: 110)
                VStack(alignment: .leading, spacing: 4) {
                    Text(name).font(Schrift.text(30, .semibold)).foregroundStyle(Farben.titel).lineLimit(1)
                    Text(unter).font(Schrift.text(21)).foregroundStyle(Farben.leise).lineLimit(1)
                }
                .frame(maxWidth: 360, alignment: .leading)
            }
            .padding(14).padding(.trailing, 20)
            .background(Capsule().fill(Farben.blatt))
        }
        .buttonStyle(KartenStil())
        .contextMenu {
            if case .kuenstler(let k) = ziel { MerkMenue(art: .kuenstler(k)) }
        }
    }
}

/// Titelzeile: Auswahl spielt nur diesen Titel; Anhängen daneben,
/// mehr im Kontextmenü (Als Nächstes, Zum Album, Zum Künstler).
struct SuchTitelZeile: View {
    @EnvironmentObject var zustand: Zustand
    let t: SuchTitel

    var body: some View {
        HStack(spacing: 16) {
            Button { spielen(.ersetzen) } label: {
                HStack(spacing: 20) {
                    CoverBild(url: zustand.cover(t.albumId, groesse: 120), kante: 64, ecke: 6)
                    VStack(alignment: .leading, spacing: 3) {
                        Text(t.titel).font(Schrift.text(27, .semibold)).foregroundStyle(Farben.titel).lineLimit(1)
                        Text([t.artist, t.album].compactMap { $0 }.joined(separator: " · "))
                            .font(Schrift.text(21)).foregroundStyle(Farben.leise).lineLimit(1)
                    }
                    Spacer(minLength: 0)
                    Text(zeitText(t.dauerS)).font(Schrift.text(21).monospacedDigit()).foregroundStyle(Farben.leise)
                }
            }
            .buttonStyle(ZeilenStil())
            .contextMenu {
                if zustand.steuerungAn {
                    Button("Play") { spielen(.ersetzen) }
                    Button("Play Next") { spielen(.alsNaechstes) }
                    Button("Add to Queue") { spielen(.anhaengen) }
                }
                if let p = t.pfad { MerkMenue(art: .titel(pfad: p)) }
                Button("Add to Playlist…") {
                    zustand.zuPlaylist(HinzuAuftrag(titel: t.titel, unter: t.artist, trackIds: [t.trackId]))
                }
                Button("Go to Album") { zustand.zeige(.album(t.albumId)) }
                if let k = t.kuenstlerId { Button("Go to Artist") { zustand.zeige(.kuenstler(k)) } }
            }
            if zustand.steuerungAn {
                Button("Add to Queue") { spielen(.anhaengen) }
                    .buttonStyle(PillenStil(klein: true))
            }
        }
        .focusSection()
    }

    private func spielen(_ modus: Zustand.Modus) {
        guard zustand.steuerungAn else {
            zustand.zeige(.album(t.albumId))
            return
        }
        zustand.spielen(albumId: t.albumId, disc: t.disc, nr: t.nr, einzeln: true, modus: modus)
    }
}

// MARK: - Eine Gruppe vollständig

struct SuchGruppeAnsicht: View {
    @EnvironmentObject var zustand: Zustand
    let gruppe: String
    let text: String
    @State private var kuenstler: [SuchKuenstler] = []
    @State private var alben: [Albumkarte] = []
    @State private var titel: [SuchTitel] = []
    @State private var personen: [SuchPerson] = []
    @State private var genres: [SuchGenre] = []
    @State private var geladen = false

    private var ueberschrift: String {
        ["kuenstler": String(localized: "Artists"), "alben": String(localized: "Albums"), "titel": String(localized: "Track"),
         "mitwirkende": String(localized: "Credits"), "genres": String(localized: "Genres")][gruppe] ?? gruppe
    }

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 30) {
                VStack(alignment: .leading, spacing: 8) {
                    Text(ueberschrift).font(Schrift.titel(56, .bold)).foregroundStyle(Farben.titel)
                    Text("“\(text)”").font(Schrift.text(28)).foregroundStyle(Farben.leise)
                }
                if !geladen { ProgressView() }
                switch gruppe {
                case "kuenstler":
                    raster { ForEach(kuenstler) { k in
                        PersonPille(id: k.id, name: k.name,
                                    unter: (k.alben ?? 0) == 1 ? String(localized: "1 album") : String(localized: "\(k.alben ?? 0) albums"), ziel: .kuenstler(k.id))
                    } }
                case "mitwirkende":
                    raster { ForEach(personen) { p in
                        PersonPille(id: p.id, name: p.name, unter: personZeile(p), ziel: .musiker(p.id))
                    } }
                case "alben":
                    LazyVGrid(columns: Array(repeating: GridItem(.fixed(260), spacing: 40), count: 6),
                              alignment: .leading, spacing: 44) {
                        ForEach(alben) { AlbumKarte(karte: $0, mitKuenstler: true) }
                    }
                case "titel":
                    LazyVStack(alignment: .leading, spacing: 6) { ForEach(titel) { SuchTitelZeile(t: $0) } }
                default:
                    raster { ForEach(genres) { g in
                        NavigationLink(value: Ziel.genre(g.genre)) { Text("\(g.genre) · \(g.alben ?? 0)") }
                            .buttonStyle(PillenStil())
                    } }
                }
            }
            .padding(.horizontal, 96).padding(.vertical, 40)
        }
        .background(Farben.grund)
        .task(id: gruppe + text) {
            switch gruppe {
            case "kuenstler": kuenstler = await zustand.suchgruppe(gruppe, text, SuchKuenstler.self)
            case "alben": alben = await zustand.suchgruppe(gruppe, text, Albumkarte.self)
            case "titel": titel = await zustand.suchgruppe(gruppe, text, SuchTitel.self)
            case "mitwirkende": personen = await zustand.suchgruppe(gruppe, text, SuchPerson.self)
            default: genres = await zustand.suchgruppe(gruppe, text, SuchGenre.self)
            }
            geladen = true
        }
    }

    private func raster<Inhalt: View>(@ViewBuilder _ inhalt: () -> Inhalt) -> some View {
        LazyVGrid(columns: [GridItem(.adaptive(minimum: 520), spacing: 28)], alignment: .leading, spacing: 28) {
            inhalt()
        }
    }
}
