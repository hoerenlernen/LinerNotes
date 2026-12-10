// SPDX-License-Identifier: GPL-3.0-only
// Copyright (c) 2026 Goran Ristic and contributors
//
//  UebersichtAnsichten.swift
//  Stufe C: Alben (Entwurf „Alben"), Entdecken (Entwurf „Main"), Genre
//  (Entwurf „Genre"), Künstler A–Z und die Ausgaben eines Werks.
//
//  Eine Karte steht für ein WERK (Hauptausgabe); „2 Ausgaben" zeigt, dass
//  es weitere Pressungen gibt. Auswahl öffnet die Hauptausgabe, langes
//  Drücken: Abspielen (Hauptausgabe), Als Nächstes, Anhängen, Ausgaben.
//

import SwiftUI

// MARK: - Bausteine

/// Buchstabenleiste rechts: springt zum ersten Eintrag des Buchstabens.
struct Buchstabenleiste: View {
    var buchstaben: [String]
    var springen: (String) -> Void
    /// Mit Mini-Steuerleiste beginnt der Index höher und ist enger, sonst
    /// reicht die Höhe für 27 Buchstaben nicht.
    @Environment(\.steuerleisteDa) private var eng: Bool

    var body: some View {
        VStack(spacing: 2) {
            ForEach(buchstaben, id: \.self) { b in
                Button(b) { springen(b) }
                    .buttonStyle(BuchstabenStil())
            }
        }
        .focusSection()
        .padding(.top, eng ? 40 : 180)
    }
}

struct BuchstabenStil: ButtonStyle {
    @Environment(\.isFocused) private var fokussiert: Bool
    /// Mit Mini-Steuerleiste ist weniger Höhe da: 27 Buchstaben × 20 statt 26.
    @Environment(\.steuerleisteDa) private var eng: Bool

    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .font(Schrift.text(fokussiert ? 26 : (eng ? 16 : 19), .semibold))
            .foregroundStyle(fokussiert ? Farben.aufAkzent : Farben.leise)
            .frame(width: 44, height: fokussiert ? 40 : (eng ? 20 : 26))
            .background(Circle().fill(fokussiert ? Farben.akzent : .clear))
            .animation(.easeOut(duration: 0.12), value: fokussiert)
    }
}

/// Kachel eines Genres: 2×2-Collage aus Covern, Name, Anzahl.
struct GenreKachel: View {
    @EnvironmentObject var zustand: Zustand
    var kachel: Kachel

    var body: some View {
        NavigationLink(value: Ziel.genre(kachel.genre ?? "")) {
            HStack(spacing: 24) {
                LazyVGrid(columns: [GridItem(.fixed(100), spacing: 0), GridItem(.fixed(100), spacing: 0)], spacing: 0) {
                    ForEach(0..<4, id: \.self) { i in
                        CoverBild(url: i < kachel.coverIds.count ? zustand.cover(kachel.coverIds[i], groesse: 200) : nil,
                                  kante: 100, ecke: 0)
                    }
                }
                .frame(width: 200, height: 200)
                .clipShape(RoundedRectangle(cornerRadius: 12))
                VStack(alignment: .leading, spacing: 8) {
                    Text(kachel.genre ?? "—")
                        .font(Schrift.titel(34))
                        .foregroundStyle(Farben.titel)
                        .lineLimit(2).minimumScaleFactor(0.7)
                    Text(kachel.alben == 1 ? String(localized: "1 album") : String(localized: "\(kachel.alben) albums"))
                        .font(Schrift.text(22))
                        .foregroundStyle(Farben.leise)
                }
                Spacer(minLength: 0)
            }
            .frame(width: 440, height: 200)
            .background(RoundedRectangle(cornerRadius: 14).fill(Farben.blatt))
        }
        .buttonStyle(KartenStil())
    }
}

/// Werkkarte (Übersichten): wie die Albumkarte, mit Ausgaben.
struct WerkKachel: View {
    var karte: Werkkarte
    var kante: CGFloat = 230

    var body: some View {
        AlbumKarte(karte: karte.alsAlbumkarte, mitKuenstler: true, kante: kante)
    }
}

/// Horizontale Reihe von Werkkarten mit Überschrift.
struct WerkReihe: View {
    var titel: String
    var karten: [Werkkarte]

    var body: some View {
        if !karten.isEmpty {
            VStack(alignment: .leading, spacing: 18) {
                Abschnitt(titel: titel)
                ScrollView(.horizontal, showsIndicators: false) {
                    LazyHStack(alignment: .top, spacing: 40) {
                        ForEach(karten) { k in WerkKachel(karte: k, kante: 240) }
                    }
                    .padding(.vertical, 22).padding(.horizontal, 8)
                }
                .padding(.horizontal, -8)
            }
            .focusSection()
        }
    }
}

private let alleBuchstaben = ["#"] + (65...90).map { String(UnicodeScalar($0)!) }

/// Kopf eines Buchstabenabschnitts im Raster (über die volle Breite).
struct AbschnittsKopf: View {
    var buchstabe: String

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            Text(buchstabe).font(Schrift.titel(40)).foregroundStyle(Farben.titel)
            Rectangle().fill(Farben.linie).frame(height: 2)
        }
        .padding(.top, 18)
        .frame(maxWidth: .infinity, alignment: .leading)
    }
}

// MARK: - Alben

struct AlbenAnsicht: View {
    @EnvironmentObject var zustand: Zustand

    enum Sortierung: String, CaseIterable, Identifiable {
        case interpretAuf, interpretAb, titelAuf, titelAb, jahrAlt, jahrNeu
        case zuletzt, haeufig, dr, zufaellig
        var id: String { rawValue }
        var name: String {
            switch self {
            case .interpretAuf: return String(localized: "Artist A–Z")
            case .interpretAb:  return String(localized: "Artist Z–A")
            case .titelAuf:     return String(localized: "Album Title A–Z")
            case .titelAb:      return String(localized: "Album Title Z–A")
            case .jahrAlt:      return String(localized: "Release Year: Oldest")
            case .jahrNeu:      return String(localized: "Release Year: Newest")
            case .zuletzt:      return String(localized: "Recently Played")
            case .haeufig:      return String(localized: "Most Played")
            case .dr:           return String(localized: "Dynamic Range (DR)")
            case .zufaellig:    return String(localized: "Shuffle")
            }
        }
        var server: (String, String) {
            switch self {
            case .interpretAuf: return ("interpret", "auf")
            case .interpretAb:  return ("interpret", "ab")
            case .titelAuf:     return ("titel", "auf")
            case .titelAb:      return ("titel", "ab")
            case .jahrAlt:      return ("jahr", "auf")
            case .jahrNeu:      return ("jahr", "ab")
            case .zuletzt:      return ("zuletzt_gehoert", "auf")
            case .haeufig:      return ("haeufig_gehoert", "auf")
            case .dr:           return ("dr", "ab")
            case .zufaellig:    return ("zufaellig", "auf")
            }
        }
        var mitBuchstaben: Bool { [.interpretAuf, .interpretAb, .titelAuf, .titelAb].contains(self) }
    }

    struct Fokus: Equatable {
        var genre: String?
        var jahrzehnt: Int?
        var typ: String?
        var nieGehoert = false
        var gemerkt = false
        var einzeln = false

        var name: String {
            var teile: [String] = []
            if let genre { teile.append(genre) }
            if let jahrzehnt { teile.append(String(jahrzehnt) + "er") }
            if let typ { teile.append(AlbenAnsicht.typName(typ)) }
            if nieGehoert { teile.append(String(localized: "never played")) }
            if gemerkt { teile.append("gemerkt") }
            if einzeln { teile.append(String(localized: "editions separately")) }
            return teile.isEmpty ? String(localized: "all") : teile.joined(separator: " · ")
        }

        var abfrage: [URLQueryItem] {
            var a: [URLQueryItem] = []
            if let genre { a.append(URLQueryItem(name: "genre", value: genre)) }
            if let jahrzehnt { a.append(URLQueryItem(name: "jahrzehnt", value: String(jahrzehnt))) }
            if let typ { a.append(URLQueryItem(name: "typ", value: typ)) }
            if nieGehoert { a.append(URLQueryItem(name: "nie_gehoert", value: "true")) }
            if gemerkt { a.append(URLQueryItem(name: "gemerkt", value: "true")) }
            if einzeln { a.append(URLQueryItem(name: "ausgaben", value: "einzeln")) }
            return a
        }
    }

    /// „1970er“ / „1970s“ – Jahrzehnt nach Systemsprache.
    static func jahrzehnt(_ j: Int?) -> String {
        let zahl = String(j ?? 0)
        return String(localized: "\(zahl)s", comment: "Decade, e.g. 1970s")
    }

    static func typName(_ typ: String) -> String {
        switch typ {
        case "studio": return String(localized: "Studio Albums")
        case "live": return String(localized: "Live")
        case "compilation": return String(localized: "Compilations")
        case "ep_single": return String(localized: "EPs and Singles")
        case "soundtrack": return String(localized: "Soundtracks")
        default: return String(localized: "Other")
        }
    }

    @State private var sortierung: Sortierung = .interpretAuf
    @AppStorage(Einstellungen.haeufigSchluessel) private var haeufigZeigen = true
    @State private var fokus = Fokus()
    @State private var eintraege: [Werkkarte] = []
    @State private var gesamt = 0
    @State private var buchstaben: [String: Int] = [:]
    @State private var facetten: Facetten?
    @State private var laedt = false

    var body: some View {
        ScrollViewReader { blick in
            HStack(alignment: .top, spacing: 20) {
                ScrollView {
                    VStack(alignment: .leading, spacing: 26) {
                        kopf.id("oben")
                        if eintraege.isEmpty && !laedt {
                            Text("No albums for this selection.")
                                .font(Schrift.text(28)).foregroundStyle(Farben.leise)
                        }
                        raster
                    }
                    .padding(.leading, 96).padding(.vertical, 30)
                }
                if sortierung.mitBuchstaben && !buchstaben.isEmpty {
                    Buchstabenleiste(buchstaben: alleBuchstaben.filter { buchstaben[$0] != nil }) { b in
                        withAnimation { blick.scrollTo("b-\(b)", anchor: .top) }
                    }
                    .padding(.trailing, 30)
                }
            }
        }
        .background(Farben.grund)
        .task(id: "\(sortierung.rawValue)|\(fokus.abfrage.map { "\($0.name)=\($0.value ?? "")" }.joined(separator: "&"))") {
            await laden()
        }
    }

    private var kopf: some View {
        HStack(alignment: .bottom) {
            VStack(alignment: .leading, spacing: 6) {
                Text("Albums").font(Schrift.titel(72)).foregroundStyle(Farben.titel)
                Text(gesamt == 1 ? String(localized: "1 album") : String(localized: "\(gesamt) albums"))
                    .font(Schrift.text(24)).foregroundStyle(Farben.leise)
            }
            Spacer()
            HStack(spacing: 18) {
                fokusMenue
                Menu {
                    ForEach(Sortierung.allCases.filter { haeufigZeigen || $0 != .haeufig }) { s in
                        Button { sortierung = s } label: {
                            if s == sortierung { Label(s.name, systemImage: "checkmark") } else { Text(s.name) }
                        }
                    }
                } label: { Text("Sort: \(sortierung.name) ▾") }
                .buttonStyle(PillenStil(klein: true))
            }
            .padding(.trailing, 20)
        }
        .focusSection()
    }

    private var fokusMenue: some View {
        Menu {
            Button("All") { fokus = Fokus(einzeln: fokus.einzeln) }
            if let f = facetten {
                Menu("Genre") {
                    ForEach(f.genres.prefix(40), id: \.self) { g in
                        Button("\(g.genre ?? "") (\(g.alben))") { fokus.genre = g.genre }
                    }
                }
                Menu("Decade") {
                    ForEach(f.jahrzehnte, id: \.self) { j in
                        Button("\(Self.jahrzehnt(j.jahrzehnt)) (\(j.alben))") { fokus.jahrzehnt = j.jahrzehnt }
                    }
                }
                Menu("Type") {
                    ForEach(f.typen, id: \.self) { t in
                        Button("\(AlbenAnsicht.typName(t.typ ?? "")) (\(t.alben))") { fokus.typ = t.typ }
                    }
                }
            }
            Button(fokus.nieGehoert ? String(localized: "✓ Never Played") : String(localized: "Never Played")) { fokus.nieGehoert.toggle() }
            Button(fokus.gemerkt ? String(localized: "✓ Saved") : String(localized: "Saved")) { fokus.gemerkt.toggle() }
            Button(fokus.einzeln ? String(localized: "✓ Editions Separately") : String(localized: "editions separately")) { fokus.einzeln.toggle() }
        } label: { Text("Filter: \(fokus.name)") }
        .buttonStyle(PillenStil(klein: true))
    }

    /// Abschnitte je Buchstabe (bei Interpret/Titel), sonst ein Raster.
    ///
    /// EIN Raster mit Abschnittsköpfen, nicht ein Raster je Buchstabe: in
    /// getrennten Lazy-Rastern fand der Fokus die noch nicht gezeichneten
    /// Karten des nächsten Abschnitts nicht, das Scrollen blieb hängen.
    @ViewBuilder
    private var raster: some View {
        let spalten = Array(repeating: GridItem(.fixed(230), spacing: 40), count: 6)
        if sortierung.mitBuchstaben {
            LazyVGrid(columns: spalten, alignment: .leading, spacing: 36) {
                ForEach(abschnitte, id: \.0) { buchstabe, karten in
                    Section {
                        ForEach(karten) { k in WerkKachel(karte: k) }
                    } header: {
                        AbschnittsKopf(buchstabe: buchstabe).id("b-\(buchstabe)")
                    }
                }
            }
        } else {
            LazyVGrid(columns: spalten, alignment: .leading, spacing: 36) {
                ForEach(eintraege) { k in WerkKachel(karte: k) }
            }
        }
    }

    private var abschnitte: [(String, [Werkkarte])] {
        let grenzen = buchstaben.sorted { $0.value < $1.value }
        return grenzen.enumerated().map { i, b in
            let ende = i + 1 < grenzen.count ? grenzen[i + 1].value : eintraege.count
            let von = min(b.value, eintraege.count), bis = min(ende, eintraege.count)
            return (b.key, von < bis ? Array(eintraege[von..<bis]) : [])
        }.filter { !$0.1.isEmpty }
    }

    /// Erste Seite sofort, der Rest im Hintergrund (die Buchstabenleiste
    /// braucht die ganze Liste).
    private func laden() async {
        laedt = true
        let (sort, richtung) = sortierung.server
        var seite = 0
        var alle: [Werkkarte] = []
        while !Task.isCancelled {
            guard let a = await zustand.albenLaden(sort: sort, richtung: richtung,
                                                   filter: fokus.abfrage, seite: seite) else { break }
            if seite == 0 {
                gesamt = a.gesamt
                buchstaben = a.buchstaben ?? [:]
                if facetten == nil { facetten = a.facetten }
            }
            alle += a.eintraege
            eintraege = alle
            if alle.count >= a.gesamt || a.eintraege.isEmpty { break }
            seite += 1
        }
        laedt = false
    }
}

// MARK: - Entdecken

struct EntdeckenAnsicht: View {
    @EnvironmentObject var zustand: Zustand
    @State private var daten: EntdeckenAntwort?
    @AppStorage(Einstellungen.haeufigSchluessel) private var haeufigZeigen = true
    @AppStorage(Einstellungen.nameSchluessel) private var name = ""

    /// Startseite (Entwurf „Main"). Reihen in fester Reihenfolge; ist eine
    /// leer, steht dort ein Hinweis statt einer Lücke.
    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 52) {
                VStack(alignment: .leading, spacing: 10) {
                    Text(gruss).font(Schrift.titel(64, .bold)).foregroundStyle(Farben.titel)
                    if let j = daten?.jahrestag { jahrestagZeile(j) }
                }
                if let d = daten {
                    if let a = d.albumDesTages { albumDesTagesBlock(a) }
                    werkReihe(String(localized: "Recently Played"), String(localized: "pick up where you left off"), d.weiterhoeren,
                              leer: String(localized: "Nothing played yet – once listening data is available, this shows where to continue."))
                    werkReihe(String(localized: "Recently Added"), nil, d.neuHinzugefuegt ?? [],
                              leer: String(localized: "New albums appear here after the next import."))
                    spaeterReihe(d.spaeter)
                    if haeufigZeigen { wocheReihe(d.woche) }
                    PlaylistenReihe(leerHinweis: true)
                    genreReihe(d.genres)
                    jahrzehntReihe(d.jahrzehnte)
                } else {
                    ProgressView().padding(120)
                }
            }
            .padding(.horizontal, 96).padding(.vertical, 30)
        }
        .background(Farben.grund)
        .task {
            daten = await zustand.entdeckenLaden()
            await zustand.merkstatusLaden()
        }
        .onChange(of: zustand.merkstatus.spaeter.album) { _, _ in
            Task { daten = await zustand.entdeckenLaden() }
        }
    }

    private var gruss: String {
        let h = Calendar.current.component(.hour, from: Date())
        let n = name.trimmingCharacters(in: .whitespaces)
        if n.isEmpty {
            return h < 11 ? String(localized: "Good Morning") : (h < 18 ? String(localized: "Good Afternoon") : String(localized: "Good Evening"))
        }
        return h < 11 ? String(localized: "Good Morning, \(n)")
            : (h < 18 ? String(localized: "Good Afternoon, \(n)") : String(localized: "Good Evening, \(n)"))
    }

    /// Album des Tages: großes Cover, Grund der Wahl, Abspielen / Zum Album.
    private func albumDesTagesBlock(_ a: AlbumDesTages) -> some View {
        let zeile = [a.artist, a.jahr.map(String.init), a.genre].compactMap { $0 }.filter { !$0.isEmpty }
        let grund: String? = a.grund == "nie" ? String(localized: "Never played so far")
            : (a.grund == "lange" ? String(localized: "Not played for over a year") : nil)
        return VStack(alignment: .leading, spacing: 18) {
            kopf(String(localized: "Album of the Day"), nil)
            HStack(alignment: .center, spacing: 56) {
                CoverBild(url: zustand.cover(a.albumId, groesse: 600), kante: 340, ecke: 14, platzhalter: a.album ?? "")
                    .shadow(color: Farben.schatten.opacity(0.18), radius: 24, y: 20)
                VStack(alignment: .leading, spacing: 14) {
                    Text(a.album ?? "—").font(Schrift.titel(52, .bold)).foregroundStyle(Farben.titel).lineLimit(2)
                    Text(zeile.joined(separator: " · ")).font(Schrift.text(28)).foregroundStyle(Farben.text).lineLimit(1)
                    if let grund {
                        Text(grund).font(Schrift.text(24)).foregroundStyle(Farben.akzentText)
                    }
                    HStack(spacing: 18) {
                        Button { zustand.spielen(albumId: a.albumId) } label: {
                            Label("Play", systemImage: "play.fill")
                        }
                        .buttonStyle(PillenStil(haupt: true))
                        NavigationLink(value: Ziel.album(a.albumId)) { Text("Go to Album") }
                            .buttonStyle(PillenStil())
                    }
                    .padding(.top, 12)
                }
                Spacer(minLength: 0)
            }
        }
        .focusSection()
    }

    /// Ein Satz unter der Begrüßung, führt zum Album; die Quelle steht dabei.
    private func jahrestagZeile(_ j: Jahrestag) -> some View {
        let wer = j.artist ?? ""
        let satz = j.jahre == 1
            ? String(localized: "A year ago today, \(wer) released “\(j.album)”.")
            : String(localized: "\(j.jahre) years ago today, \(wer) released “\(j.album)”.")
        return HStack(alignment: .firstTextBaseline, spacing: 18) {
            NavigationLink(value: Ziel.album(j.albumId)) {
                Text(satz + " ›").lineLimit(1)
            }
            .buttonStyle(VerweisStil(groesse: 30, neutral: true))
            .padding(.leading, -16)
            Text(String(localized: "Source: \(j.quelle ?? "MusicBrainz")"))
                .font(Schrift.text(20)).foregroundStyle(Farben.leise)
        }
        .focusSection()
    }

    private func kopf(_ titel: String, _ quelle: String?) -> some View {
        Abschnitt(titel: titel, quelle: quelle)
    }

    private func hinweis(_ text: String, symbol: String = "music.note") -> some View {
        HStack(spacing: 22) {
            Image(systemName: symbol).font(.system(size: 34)).foregroundStyle(Farben.leise)
            Text(text).font(Schrift.text(24)).foregroundStyle(Farben.leise)
                .fixedSize(horizontal: false, vertical: true)
        }
        .padding(28)
        .frame(maxWidth: 1200, alignment: .leading)
        .background(RoundedRectangle(cornerRadius: 16).fill(Farben.blatt))
    }

    @ViewBuilder
    private func werkReihe(_ titel: String, _ quelle: String?, _ karten: [Werkkarte], leer: String) -> some View {
        VStack(alignment: .leading, spacing: 18) {
            kopf(titel, quelle)
            if karten.isEmpty {
                hinweis(leer)
            } else {
                ScrollView(.horizontal, showsIndicators: false) {
                    LazyHStack(alignment: .top, spacing: 40) {
                        ForEach(karten) { k in WerkKachel(karte: k, kante: 240) }
                    }
                    .padding(.vertical, 22).padding(.horizontal, 8)
                }
                .padding(.horizontal, -8)
            }
        }
        .focusSection()
    }

    @ViewBuilder
    private func spaeterReihe(_ teil: MerkTeil?) -> some View {
        VStack(alignment: .leading, spacing: 18) {
            HStack(alignment: .firstTextBaseline, spacing: 24) {
                kopf(String(localized: "Listen Later"), nil)
                if let t = teil, !t.leer {
                    Button("All ›") { zustand.reiter = 5 }.buttonStyle(VerweisStil(groesse: 22))
                }
            }
            if let t = teil, !t.leer {
                ScrollView(.horizontal, showsIndicators: false) {
                    LazyHStack(alignment: .top, spacing: 40) {
                        ForEach(t.alben ?? []) { AlbumKarte(karte: $0, mitKuenstler: true, kante: 240) }
                        ForEach(t.kuenstler ?? []) { KuenstlerKreis(k: $0) }
                        ForEach(t.titel ?? []) { TitelKarte(t: $0) }
                    }
                    .padding(.vertical, 22).padding(.horizontal, 8)
                }
                .padding(.horizontal, -8)
            } else {
                hinweis(String(localized: "Nothing saved yet. Press and hold an album, artist or track → “Listen Later”. ")
                        + String(localized: "Everything saved for later is also under Saved."), symbol: "bookmark")
            }
        }
        .focusSection()
    }

    @ViewBuilder
    private func wocheReihe(_ w: Woche?) -> some View {
        VStack(alignment: .leading, spacing: 18) {
            kopf(String(localized: "Your Week"), String(localized: "from your listening history, last 7 days"))
            if let w, !w.kuenstler.isEmpty || !w.alben.isEmpty {
                HStack(alignment: .top, spacing: 80) {
                    VStack(alignment: .leading, spacing: 10) {
                        Text("Artists").font(Schrift.text(22, .semibold)).foregroundStyle(Farben.leise)
                        ForEach(w.kuenstler, id: \.schluessel) { k in
                            NavigationLink(value: Ziel.kuenstler(k.id ?? 0)) {
                                HStack(spacing: 18) {
                                    Initialen(name: k.name ?? "?", kante: 64)
                                    Text(k.name ?? "—").font(Schrift.text(26, .semibold)).foregroundStyle(Farben.titel)
                                        .lineLimit(1)
                                    Spacer(minLength: 10)
                                    Text(minuten(k.sekunden)).font(Schrift.text(22).monospacedDigit())
                                        .foregroundStyle(Farben.leise)
                                }
                                .frame(width: 640)
                            }
                            .buttonStyle(ZeilenStil())
                        }
                    }
                    VStack(alignment: .leading, spacing: 10) {
                        Text("Albums").font(Schrift.text(22, .semibold)).foregroundStyle(Farben.leise)
                        ForEach(w.alben, id: \.schluessel) { a in
                            NavigationLink(value: Ziel.album(a.albumId ?? 0)) {
                                HStack(spacing: 18) {
                                    CoverBild(url: zustand.cover(a.albumId, groesse: 120), kante: 64, ecke: 6)
                                    VStack(alignment: .leading, spacing: 2) {
                                        Text(a.album ?? "—").font(Schrift.text(24, .semibold))
                                            .foregroundStyle(Farben.titel).lineLimit(1)
                                        Text(a.artist ?? "").font(Schrift.text(20)).foregroundStyle(Farben.leise).lineLimit(1)
                                    }
                                    Spacer(minLength: 10)
                                    Text(minuten(a.sekunden)).font(Schrift.text(22).monospacedDigit())
                                        .foregroundStyle(Farben.leise)
                                }
                                .frame(width: 700)
                            }
                            .buttonStyle(ZeilenStil())
                        }
                    }
                }
            } else {
                hinweis(String(localized: "Nothing played in the last 7 days – or the listening data has not been synced yet (nightly)."),
                        symbol: "clock")
            }
        }
        .focusSection()
    }

    private func minuten(_ s: Int) -> String {
        let m = Int((Double(s) / 60).rounded())
        return m >= 60 ? String(localized: "\(m / 60) h \(m % 60) min") : String(localized: "\(m) min")
    }

    @ViewBuilder
    private func genreReihe(_ g: [Kachel]) -> some View {
        VStack(alignment: .leading, spacing: 22) {
            Abschnitt(titel: String(localized: "Genres"))
            ScrollView(.horizontal, showsIndicators: false) {
                LazyHStack(spacing: 40) {
                    ForEach(g) { GenreKachel(kachel: $0) }
                }
                .padding(.vertical, 22).padding(.horizontal, 8)
            }
            .padding(.horizontal, -8)
        }
        .focusSection()
    }

    @ViewBuilder
    private func jahrzehntReihe(_ j: [Kachel]) -> some View {
        VStack(alignment: .leading, spacing: 22) {
            Abschnitt(titel: String(localized: "Decades"))
            ScrollView(.horizontal, showsIndicators: false) {
                HStack(spacing: 24) {
                    ForEach(j) { x in
                        NavigationLink(value: Ziel.jahrzehnt(x.jahrzehnt ?? 0)) {
                            Text(verbatim: AlbenAnsicht.jahrzehnt(x.jahrzehnt))
                        }
                        .buttonStyle(PillenStil())
                    }
                }
                .padding(.vertical, 14).padding(.horizontal, 8)
            }
            .padding(.horizontal, -8)
        }
        .focusSection()
    }
}

/// Künstler als runde Karte (Gemerkt, Später hören).
struct KuenstlerKreis: View {
    @EnvironmentObject var zustand: Zustand
    let k: MerkKuenstler

    var body: some View {
        NavigationLink(value: Ziel.kuenstler(k.id)) {
            VStack(spacing: 12) {
                if let c = k.coverId {
                    CoverBild(url: zustand.cover(c, groesse: 300), kante: 200, ecke: 100).clipShape(Circle())
                } else {
                    Initialen(name: k.name, kante: 200)
                }
                Text(k.name).font(Schrift.text(23, .semibold)).foregroundStyle(Farben.titel)
                    .lineLimit(2).multilineTextAlignment(.center).frame(width: 220)
            }
        }
        .buttonStyle(KartenStil())
        .contextMenu { MerkMenue(art: .kuenstler(k.id)) }
    }
}

/// Einzelner Titel als Karte (Später hören): Auswahl spielt ihn.
struct TitelKarte: View {
    @EnvironmentObject var zustand: Zustand
    let t: MerkTitel

    var body: some View {
        Button { spielen(.ersetzen) } label: {
            VStack(alignment: .leading, spacing: 10) {
                CoverBild(url: zustand.cover(t.albumId, groesse: 300), kante: 240, ecke: 12)
                    .overlay(alignment: .bottomLeading) {
                        Text("Track").font(Schrift.text(18, .semibold)).foregroundStyle(Farben.aufAkzent)
                            .padding(.horizontal, 12).padding(.vertical, 6)
                            .background(Capsule().fill(Farben.akzent)).padding(10)
                    }
                Text(t.titel ?? "—").font(Schrift.text(24, .semibold)).foregroundStyle(Farben.titel)
                    .lineLimit(2).frame(width: 240, alignment: .leading)
                Text(t.artist ?? "").font(Schrift.text(20)).foregroundStyle(Farben.leise)
                    .lineLimit(1).frame(width: 240, alignment: .leading)
            }
        }
        .buttonStyle(KartenStil())
        .contextMenu {
            if zustand.steuerungAn {
                Button("Play Now") { spielen(.ersetzen) }
                Button("Play Next") { spielen(.alsNaechstes) }
                Button("Add to Queue") { spielen(.anhaengen) }
            }
            MerkMenue(art: .titel(pfad: t.pfad))
            if let a = t.albumId { Button("Go to Album") { zustand.zeige(.album(a)) } }
        }
    }

    private func spielen(_ m: Zustand.Modus) {
        guard let a = t.albumId, let nr = t.nr else { return }
        zustand.spielen(albumId: a, disc: t.disc, nr: nr, einzeln: true, modus: m)
    }
}

// MARK: - Genre / Jahrzehnt

/// Alben eines Genres (mit Jahrzehnt-Fokus) oder eines Jahrzehnts.
struct GenreAnsicht: View {
    @EnvironmentObject var zustand: Zustand
    var genre: String?
    var jahrzehnt: Int?
    @State private var fokusJahrzehnt: Int?
    @State private var jahrzehnte: [Kachel] = []
    @State private var eintraege: [Werkkarte] = []
    @State private var gesamt = 0

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 30) {
                VStack(alignment: .leading, spacing: 6) {
                    Text(genre != nil ? String(localized: "Discover › Genres") : String(localized: "Discover › Decades"))
                        .font(Schrift.text(24)).foregroundStyle(Farben.leise)
                    Text(verbatim: genre ?? AlbenAnsicht.jahrzehnt(jahrzehnt))
                        .font(Schrift.titel(80)).foregroundStyle(Farben.titel)
                    Text(gesamt == 1 ? String(localized: "1 album") : String(localized: "\(gesamt) albums"))
                        .font(Schrift.text(24)).foregroundStyle(Farben.leise)
                }
                if genre != nil && jahrzehnte.count > 1 {
                    HStack(spacing: 16) {
                        Text("Filter").font(Schrift.text(24)).foregroundStyle(Farben.leise)
                        ScrollView(.horizontal, showsIndicators: false) {
                            HStack(spacing: 14) {
                                Button("all") { fokusJahrzehnt = nil }
                                    .buttonStyle(PillenStil(haupt: fokusJahrzehnt == nil, klein: true))
                                ForEach(jahrzehnte) { j in
                                    Button(String(j.jahrzehnt ?? 0) + "er") { fokusJahrzehnt = j.jahrzehnt }
                                        .buttonStyle(PillenStil(haupt: fokusJahrzehnt == j.jahrzehnt, klein: true))
                                }
                            }
                            .padding(.vertical, 12).padding(.horizontal, 8)
                        }
                    }
                    .focusSection()
                }
                LazyVGrid(columns: Array(repeating: GridItem(.fixed(280), spacing: 44), count: 5),
                          alignment: .leading, spacing: 36) {
                    ForEach(eintraege) { k in WerkKachel(karte: k, kante: 280) }
                }
            }
            .padding(.horizontal, 96).padding(.vertical, 30)
        }
        .background(Farben.grund)
        .task { if let genre { jahrzehnte = await zustand.jahrzehnteLaden(genre: genre) } }
        .task(id: fokusJahrzehnt) { await laden() }
    }

    private func laden() async {
        var filter: [URLQueryItem] = []
        if let genre { filter.append(URLQueryItem(name: "genre", value: genre)) }
        if let j = jahrzehnt ?? fokusJahrzehnt { filter.append(URLQueryItem(name: "jahrzehnt", value: String(j))) }
        var seite = 0
        var alle: [Werkkarte] = []
        while !Task.isCancelled {
            guard let a = await zustand.albenLaden(sort: "jahr", richtung: "auf", filter: filter, seite: seite) else { break }
            gesamt = a.gesamt
            alle += a.eintraege
            eintraege = alle
            if alle.count >= a.gesamt || a.eintraege.isEmpty { break }
            seite += 1
        }
    }
}

// MARK: - Künstler A–Z

struct KuenstlerListeAnsicht: View {
    @EnvironmentObject var zustand: Zustand
    @State private var eintraege: [KuenstlerZeile] = []
    @State private var buchstaben: [String: Int] = [:]
    @State private var gesamt = 0

    var body: some View {
        ScrollViewReader { blick in
            HStack(alignment: .top, spacing: 20) {
                ScrollView {
                    VStack(alignment: .leading, spacing: 26) {
                        VStack(alignment: .leading, spacing: 6) {
                            Text("Artists").font(Schrift.titel(72)).foregroundStyle(Farben.titel)
                            Text("\(gesamt) artists with their own albums")
                                .font(Schrift.text(24)).foregroundStyle(Farben.leise)
                        }
                        LazyVGrid(columns: Array(repeating: GridItem(.fixed(230), spacing: 40), count: 6),
                                  alignment: .leading, spacing: 36) {
                            ForEach(abschnitte, id: \.0) { b, zeilen in
                                Section {
                                    ForEach(zeilen) { k in karte(k) }
                                } header: {
                                    AbschnittsKopf(buchstabe: b).id("k-\(b)")
                                }
                            }
                        }
                    }
                    .padding(.leading, 96).padding(.vertical, 30)
                }
                if !buchstaben.isEmpty {
                    Buchstabenleiste(buchstaben: alleBuchstaben.filter { buchstaben[$0] != nil }) { b in
                        withAnimation { blick.scrollTo("k-\(b)", anchor: .top) }
                    }
                    .padding(.trailing, 30)
                }
            }
        }
        .background(Farben.grund)
        .task { await laden() }
    }

    private func karte(_ k: KuenstlerZeile) -> some View {
        NavigationLink(value: Ziel.kuenstler(k.id)) {
            VStack(spacing: 12) {
                ZStack {
                    if let c = k.coverId {
                        CoverBild(url: zustand.cover(c, groesse: 300), kante: 200, ecke: 100)
                            .clipShape(Circle())
                    } else {
                        Initialen(name: k.name, kante: 200)
                    }
                }
                Text(k.name).font(Schrift.text(23, .semibold)).foregroundStyle(Farben.titel)
                    .lineLimit(2).multilineTextAlignment(.center).frame(width: 230)
                Text(k.werke == 1 ? String(localized: "1 album") : String(localized: "\(k.werke) albums"))
                    .font(Schrift.text(20)).foregroundStyle(Farben.leise)
            }
        }
        .buttonStyle(KartenStil())
        .contextMenu { MerkMenue(art: .kuenstler(k.id)) }
    }

    private var abschnitte: [(String, [KuenstlerZeile])] {
        let grenzen = buchstaben.sorted { $0.value < $1.value }
        return grenzen.enumerated().map { i, b in
            let ende = i + 1 < grenzen.count ? grenzen[i + 1].value : eintraege.count
            let von = min(b.value, eintraege.count), bis = min(ende, eintraege.count)
            return (b.key, von < bis ? Array(eintraege[von..<bis]) : [])
        }.filter { !$0.1.isEmpty }
    }

    private func laden() async {
        guard eintraege.isEmpty else { return }
        var seite = 0
        var alle: [KuenstlerZeile] = []
        while !Task.isCancelled {
            guard let a = await zustand.kuenstlerListeLaden(seite: seite) else { break }
            if seite == 0 { gesamt = a.gesamt; buchstaben = a.buchstaben ?? [:] }
            alle += a.eintraege
            eintraege = alle
            if alle.count >= a.gesamt || a.eintraege.isEmpty { break }
            seite += 1
        }
    }
}

// MARK: - Ausgaben eines Werks

struct WerkAnsicht: View {
    @EnvironmentObject var zustand: Zustand
    let werkId: Int
    @State private var seite: WerkSeite?

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 30) {
                if let s = seite {
                    VStack(alignment: .leading, spacing: 6) {
                        Text(s.titel ?? "—").font(Schrift.titel(64, .bold)).foregroundStyle(Farben.titel)
                        Text(verbatim: String(localized: "\(s.ausgaben.count) editions") + (s.jahr.map { " · " + String($0) } ?? ""))
                            .font(Schrift.text(24)).foregroundStyle(Farben.leise)
                    }
                    if zustand.steuerungAn {
                        Button("Play Main Edition") { zustand.spielen(werkId: s.werkId) }
                            .buttonStyle(PillenStil(haupt: true))
                    }
                    ScrollView(.horizontal, showsIndicators: false) {
                        LazyHStack(alignment: .top, spacing: 40) {
                            ForEach(s.ausgaben) { a in
                                if let k = a.karte {
                                    VStack(alignment: .leading, spacing: 8) {
                                        AlbumKarte(karte: k, kante: 260)
                                        Text(a.haupt ? String(localized: "Main Edition") : (a.albumIds.count > 1 ? String(localized: "\(a.albumIds.count) discs") : " "))
                                            .font(Schrift.text(20, .semibold))
                                            .foregroundStyle(a.haupt ? Farben.akzentText : Farben.leise)
                                    }
                                }
                            }
                        }
                        .padding(.vertical, 24).padding(.horizontal, 8)
                    }
                } else {
                    ProgressView().padding(120)
                }
            }
            .padding(.horizontal, 96).padding(.vertical, 30)
        }
        .background(Farben.grund)
        .task(id: werkId) { seite = await zustand.werkLaden(werkId) }
    }
}
